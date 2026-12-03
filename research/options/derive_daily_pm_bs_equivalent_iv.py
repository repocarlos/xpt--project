#!/usr/bin/env python3
"""Quality-gated PM-price-implied Black–Scholes-equivalent IV diagnostics.

The transformer requires an authorized, timestamp-aligned SPY spot/rate/
dividend input file. Without it, it emits suppressed rows rather than filling
values. Any IV is a model-equivalent transformation of assumption-dependent PM
synthetic calls, not listed-option IV, a risk-neutral probability, or a forecast.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import ndtr


IV_SCHEMA_VERSION = "1.0.0"
INPUT_COLUMNS = (
    "session_date", "underlying", "spot_timestamp_utc", "underlying_spot",
    "risk_free_rate_continuous", "dividend_yield_continuous", "spot_reference",
    "spot_source", "rate_source", "dividend_source", "rights_status",
)
CALL_COLUMNS = (
    "session_date", "underlying", "pm_snapshot_target_timestamp_utc",
    "pm_terminal_settlement_timestamp_utc", "threshold_strike",
    "pm_price_implied_synthetic_call_diagnostic", "curve_scenario",
    "curve_scenario_is_nonincreasing", "interpolation_method",
    "tail_cap_median_gap_multiple", "upper_tail_scenario",
    "sensitivity_scenario_count", "interpolation_tail_sensitivity_range",
    "eligible_for_iv_inversion",
)
YEAR_SECONDS_ACT_365F = 365.0 * 24 * 60 * 60


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normal_call(spot: float, strike: float, rate: float, dividend_yield: float,
                 years: float, sigma: float) -> float:
    if years <= 0:
        raise ValueError("years to expiry must be positive")
    if sigma <= 0:
        return max(spot * math.exp(-dividend_yield * years) - strike * math.exp(-rate * years), 0.0)
    root_t = math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - dividend_yield + 0.5 * sigma * sigma) * years) / (sigma * root_t)
    d2 = d1 - sigma * root_t
    return spot * math.exp(-dividend_yield * years) * float(ndtr(d1)) - strike * math.exp(-rate * years) * float(ndtr(d2))


def invert_bs_call(
    call_value: float,
    spot: float,
    strike: float,
    rate: float,
    dividend_yield: float,
    years: float,
    *,
    max_sigma: float = 5.0,
    price_tolerance: float = 1e-9,
) -> tuple[float | None, str]:
    """Invert a European spot-Black–Scholes call, returning IV decimal/status."""
    vals = (call_value, spot, strike, rate, dividend_yield, years, max_sigma)
    if any(not math.isfinite(float(v)) for v in vals):
        return None, "non_finite_input"
    if spot <= 0 or strike <= 0 or years <= 0 or max_sigma <= 0:
        return None, "invalid_spot_strike_or_maturity"
    lower = max(spot * math.exp(-dividend_yield * years) - strike * math.exp(-rate * years), 0.0)
    upper = spot * math.exp(-dividend_yield * years)
    if call_value < lower - price_tolerance:
        return None, "below_black_scholes_lower_bound"
    if call_value > upper + price_tolerance:
        return None, "above_black_scholes_upper_bound"
    if call_value <= lower + price_tolerance:
        return 0.0, "zero_volatility_boundary"
    if call_value >= upper - price_tolerance:
        return None, "no_finite_iv_at_upper_bound"
    at_cap = _normal_call(spot, strike, rate, dividend_yield, years, max_sigma)
    if call_value > at_cap:
        return None, "above_configured_volatility_cap"
    try:
        sigma = brentq(
            lambda vol: _normal_call(spot, strike, rate, dividend_yield, years, vol) - call_value,
            1e-10, max_sigma, xtol=1e-12, rtol=1e-12, maxiter=200,
        )
    except (ValueError, RuntimeError, OverflowError):
        return None, "root_solver_failed"
    return float(sigma), "ok"


def _parse_utc(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, errors="coerce")


def _static_arbitrage_flags(calls: pd.DataFrame, tolerance: float = 1e-8) -> pd.DataFrame:
    """Check discrete call monotonicity and convexity within scenario slices."""
    out = calls.copy()
    out["call_grid_nonincreasing"] = False
    out["call_grid_convex"] = False
    keys = ["session_date", "curve_scenario", "interpolation_method",
            "tail_cap_median_gap_multiple", "upper_tail_scenario"]
    for _, group in out.groupby(keys, dropna=False, sort=False):
        group = group.sort_values("threshold_strike", kind="stable")
        strikes = group["threshold_strike"].astype(float).to_numpy()
        values = group["pm_price_implied_synthetic_call_diagnostic"].astype(float).to_numpy()
        nonincreasing = len(values) >= 2 and bool(np.all(np.diff(values) <= tolerance))
        slopes = np.diff(values) / np.diff(strikes) if len(values) >= 2 and np.all(np.diff(strikes) > 0) else np.array([])
        convex = len(slopes) >= 2 and bool(np.all(np.diff(slopes) >= -tolerance))
        out.loc[group.index, "call_grid_nonincreasing"] = nonincreasing
        out.loc[group.index, "call_grid_convex"] = convex
    return out


def derive_iv(
    calls: pd.DataFrame,
    market_inputs: pd.DataFrame | None = None,
    *,
    max_spot_skew_seconds: int = 60,
    max_iv_scenario_width: float = 0.05,
    min_strikes: int = 5,
    max_sigma: float = 5.0,
    generated_at: datetime | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    missing_calls = sorted(set(CALL_COLUMNS) - set(calls.columns))
    if missing_calls:
        raise ValueError(f"Synthetic-call input missing columns: {', '.join(missing_calls)}")
    if min_strikes < 3 or max_spot_skew_seconds < 0 or max_iv_scenario_width < 0:
        raise ValueError("Invalid IV qualification thresholds")
    if calls.duplicated(["session_date", "threshold_strike", "curve_scenario", "interpolation_method",
                         "tail_cap_median_gap_multiple", "upper_tail_scenario"]).any():
        raise ValueError("Synthetic-call input contains duplicate scenario cells")

    out = calls.copy()
    out["threshold_strike"] = pd.to_numeric(out["threshold_strike"], errors="coerce")
    out["pm_price_implied_synthetic_call_diagnostic"] = pd.to_numeric(
        out["pm_price_implied_synthetic_call_diagnostic"], errors="coerce"
    )
    out["pm_snapshot_target_timestamp_utc"] = _parse_utc(out["pm_snapshot_target_timestamp_utc"])
    out["pm_terminal_settlement_timestamp_utc"] = _parse_utc(out["pm_terminal_settlement_timestamp_utc"])
    out["gro48_iv_eligibility_before_underlying_inputs"] = out["eligible_for_iv_inversion"]
    out["eligible_for_iv_inversion"] = False
    if market_inputs is None or market_inputs.empty:
        input_frame = pd.DataFrame(columns=INPUT_COLUMNS)
    else:
        missing_inputs = sorted(set(INPUT_COLUMNS) - set(market_inputs.columns))
        if missing_inputs:
            raise ValueError(f"Underlying input missing columns: {', '.join(missing_inputs)}")
        input_frame = market_inputs.copy()
        if input_frame.duplicated(["session_date", "underlying"]).any():
            raise ValueError("Underlying input must have one row per date and underlying")
        input_frame["spot_timestamp_utc"] = _parse_utc(input_frame["spot_timestamp_utc"])
        for col in ("underlying_spot", "risk_free_rate_continuous", "dividend_yield_continuous"):
            input_frame[col] = pd.to_numeric(input_frame[col], errors="coerce")

    out = out.merge(input_frame, on=["session_date", "underlying"], how="left", validate="many_to_one")
    out["spot_timestamp_utc"] = pd.to_datetime(out["spot_timestamp_utc"], utc=True, errors="coerce")
    out["spot_time_skew_seconds"] = (
        out["spot_timestamp_utc"] - out["pm_snapshot_target_timestamp_utc"]
    ).dt.total_seconds().abs()
    out["time_to_expiry_seconds"] = (
        out["pm_terminal_settlement_timestamp_utc"] - out["pm_snapshot_target_timestamp_utc"]
    ).dt.total_seconds()
    out["time_to_expiry_act_365f_years"] = out["time_to_expiry_seconds"] / YEAR_SECONDS_ACT_365F
    out["forward_from_spot_carry"] = np.nan
    out["candidate_bs_equivalent_iv_decimal"] = np.nan
    out["candidate_inversion_status"] = "missing_underlying_market_inputs"
    out["iv_qualification_status"] = "withheld_missing_underlying_market_inputs"
    out["pm_bs_equivalent_iv_decimal"] = np.nan
    out["pm_iv_sensitivity_min"] = np.nan
    out["pm_iv_sensitivity_max"] = np.nan
    out["pm_iv_sensitivity_width"] = np.nan
    out["iv_quality_gate_pass"] = False

    def market_input_reason(row: pd.Series) -> str:
        if input_frame.empty:
            return "missing_underlying_market_inputs"
        if pd.isna(row.get("spot_timestamp_utc")) or pd.isna(row.get("underlying_spot")):
            return "missing_underlying_spot_or_timestamp"
        if pd.isna(row.get("risk_free_rate_continuous")) or pd.isna(row.get("dividend_yield_continuous")):
            return "missing_rate_or_dividend_input"
        if str(row.get("rights_status", "")).strip().lower() != "approved":
            return "underlying_data_rights_not_approved"
        ref = str(row.get("spot_reference", "")).lower()
        if "pyth" not in ref or "spy" not in ref:
            return "spot_reference_not_aligned_to_pyth_spy_event"
        if not str(row.get("spot_source", "")).strip() or not str(row.get("rate_source", "")).strip() or not str(row.get("dividend_source", "")).strip():
            return "missing_market_input_provenance"
        numeric_inputs = (row["underlying_spot"], row["risk_free_rate_continuous"],
                          row["dividend_yield_continuous"], row["spot_time_skew_seconds"],
                          row["time_to_expiry_act_365f_years"])
        if any(pd.isna(value) or not math.isfinite(float(value)) for value in numeric_inputs):
            return "non_finite_or_missing_numeric_input"
        if float(row["spot_time_skew_seconds"]) > max_spot_skew_seconds:
            return "spot_timestamp_outside_alignment_tolerance"
        if float(row["time_to_expiry_act_365f_years"]) <= 0:
            return "snapshot_at_or_after_contract_settlement"
        if float(row["underlying_spot"]) <= 0:
            return "invalid_spot"
        return "ok"

    out["market_input_status"] = out.apply(market_input_reason, axis=1)
    for idx, row in out.iterrows():
        reason = row["market_input_status"]
        if reason != "ok":
            out.at[idx, "candidate_inversion_status"] = reason
            out.at[idx, "iv_qualification_status"] = f"withheld_{reason}"
            continue
        years = float(row["time_to_expiry_act_365f_years"])
        spot = float(row["underlying_spot"])
        rate = float(row["risk_free_rate_continuous"])
        dividend = float(row["dividend_yield_continuous"])
        strike = float(row["threshold_strike"])
        price = float(row["pm_price_implied_synthetic_call_diagnostic"])
        out.at[idx, "forward_from_spot_carry"] = spot * math.exp((rate - dividend) * years)
        sigma, status = invert_bs_call(price, spot, strike, rate, dividend, years, max_sigma=max_sigma)
        out.at[idx, "candidate_bs_equivalent_iv_decimal"] = sigma if sigma is not None else np.nan
        out.at[idx, "candidate_inversion_status"] = status

    # A displayable cell must be supported by the whole scenario family, a
    # monotone digital source, and static-arbitrage-consistent call grids.
    out = _static_arbitrage_flags(out)
    group_keys = ["session_date", "threshold_strike", "curve_scenario"]
    scenario_summaries: list[dict[str, Any]] = []
    scenario_groups = out.groupby(group_keys, sort=False, dropna=False)
    for key, group in scenario_groups:
        valid_iv = group["candidate_bs_equivalent_iv_decimal"].dropna().astype(float)
        scenario_count = int(group["sensitivity_scenario_count"].min()) if len(group) else 0
        required_scenarios = scenario_count
        all_inverted = len(valid_iv) == len(group) and len(group) >= required_scenarios > 0
        iv_min = float(valid_iv.min()) if len(valid_iv) else None
        iv_max = float(valid_iv.max()) if len(valid_iv) else None
        iv_width = iv_max - iv_min if iv_min is not None and iv_max is not None else None
        monotone = bool(group["curve_scenario_is_nonincreasing"].map(lambda x: str(x).lower() in {"true", "1"}).all())
        static_ok = bool(group["call_grid_nonincreasing"].all() and group["call_grid_convex"].all())
        strike_count = int(out[(out["session_date"] == key[0]) & (out["curve_scenario"] == key[2])]["threshold_strike"].nunique())
        complete_family = len(group) == required_scenarios and required_scenarios == 18
        gates = {
            "market_inputs_present": bool(group["market_input_status"].eq("ok").all()),
            "curve_monotone": monotone,
            "static_arbitrage_checks": static_ok,
            "minimum_strike_coverage": strike_count >= min_strikes,
            "tail_interpolation_scenarios_complete": complete_family,
            "all_scenarios_invert": all_inverted,
            "iv_sensitivity_width_within_limit": iv_width is not None and iv_width <= max_iv_scenario_width,
        }
        qualifies = all(gates.values())
        if qualifies:
            status = "qualified_pm_bs_equivalent_sensitivity_midpoint"
            representative = float(valid_iv.median())
        elif group["market_input_status"].eq("missing_underlying_market_inputs").all():
            status = "withheld_missing_underlying_market_inputs"
            representative = np.nan
        elif not gates["market_inputs_present"]:
            status = "withheld_missing_or_unapproved_market_inputs"
            representative = np.nan
        elif not monotone or not static_ok:
            status = "withheld_curve_monotonicity_or_static_arbitrage"
            representative = np.nan
        elif not gates["iv_sensitivity_width_within_limit"]:
            status = "withheld_iv_sensitivity_too_wide"
            representative = np.nan
        else:
            status = "withheld_incomplete_or_unsupported_scenario_family"
            representative = np.nan
        mask = (out["session_date"] == key[0]) & (out["threshold_strike"] == key[1]) & (out["curve_scenario"] == key[2])
        out.loc[mask, "pm_iv_sensitivity_min"] = iv_min if iv_min is not None else np.nan
        out.loc[mask, "pm_iv_sensitivity_max"] = iv_max if iv_max is not None else np.nan
        out.loc[mask, "pm_iv_sensitivity_width"] = iv_width if iv_width is not None else np.nan
        out.loc[mask, "pm_bs_equivalent_iv_decimal"] = representative
        out.loc[mask, "iv_qualification_status"] = status
        out.loc[mask, "iv_quality_gate_pass"] = qualifies
        out.loc[mask, "eligible_for_iv_inversion"] = qualifies
        scenario_summaries.append({
            "session_date": key[0], "threshold_strike": key[1], "curve_scenario": key[2],
            "scenario_count": len(group), "iv_sensitivity_min": iv_min, "iv_sensitivity_max": iv_max,
            "iv_sensitivity_width": iv_width, "qualified": qualifies, "status": status,
            "gates": gates,
        })

    result = out.copy()
    session_rows: list[dict[str, Any]] = []
    for session_date, group in result.groupby("session_date", sort=True, dropna=False):
        statuses = group.groupby("curve_scenario")["iv_quality_gate_pass"].any().to_dict()
        session_rows.append({
            "session_date": session_date,
            "scenario_rows": int(len(group)),
            "rows_with_candidate_iv": int(group["candidate_bs_equivalent_iv_decimal"].notna().sum()),
            "qualified_surface_cells": int(group.drop_duplicates(["threshold_strike", "curve_scenario"])["iv_quality_gate_pass"].sum()),
            "raw_curve_surface_qualified": bool(statuses.get("raw_pm_yes_price", False)),
            "fit_curve_surface_qualified": bool(statuses.get("monotone_fit_sensitivity_pm_price", False)),
            "listed_spy_comparator_status": "unavailable_not_acquired_or_model_reviewed",
            "common_model_delta_iv_available": False,
            "interpretation": "Any qualified value is PM-price-implied BS-equivalent sensitivity, not forecast, traded IV, or risk-neutral probability.",
        })
    session_summary = pd.DataFrame(session_rows)
    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        raise ValueError("generated_at must be timezone-aware")
    manifest = {
        "dataset": "daily_spy_pm_bs_equivalent_iv_diagnostics",
        "schema_version": IV_SCHEMA_VERSION,
        "generated_at_utc": generated_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "scenario_rows": int(len(result)),
        "sessions": int(result["session_date"].nunique()),
        "candidate_iv_rows": int(result["candidate_bs_equivalent_iv_decimal"].notna().sum()),
        "qualified_iv_cells": int(result.drop_duplicates(["session_date", "threshold_strike", "curve_scenario"])["iv_quality_gate_pass"].sum()),
        "pricing_model": "European spot Black-Scholes; continuous rate/dividend inputs; ACT/365F time",
        "spot_reference_requirement": "time-aligned Pyth SPY reference; spot timestamp within configured skew threshold",
        "rights_requirement": "market input rights_status must be approved",
        "max_spot_timestamp_skew_seconds": max_spot_skew_seconds,
        "minimum_strikes": min_strikes,
        "maximum_tail_interpolation_iv_scenario_width": max_iv_scenario_width,
        "max_sigma_decimal": max_sigma,
        "listed_spy_comparator_status": "unavailable_not_acquired_or_model_reviewed",
        "common_model_delta_iv_available": False,
        "risk_neutral_claim": False,
        "executable_gap_claim_supported": False,
        "storage_status": "Local working output only; no observed inputs committed to Git or uploaded to XPT Files.",
        "suppression_status_counts": result["iv_qualification_status"].value_counts(dropna=False).to_dict(),
    }
    return result, session_summary, manifest


def build(calls_path: Path | str, output_dir: Path | str, market_inputs_path: Path | str | None = None,
          *, max_spot_skew_seconds: int = 60, max_iv_scenario_width: float = 0.05,
          min_strikes: int = 5) -> dict[str, Any]:
    calls_path, output_dir = Path(calls_path), Path(output_dir)
    calls = pd.read_parquet(calls_path)
    inputs = None
    input_hash = None
    if market_inputs_path is not None:
        market_inputs_path = Path(market_inputs_path)
        if market_inputs_path.suffix.lower() == ".parquet":
            inputs = pd.read_parquet(market_inputs_path)
        else:
            inputs = pd.read_csv(market_inputs_path, dtype={"session_date": "string", "underlying": "string"})
        input_hash = sha256_file(market_inputs_path)
    result, summary, manifest = derive_iv(
        calls, inputs, max_spot_skew_seconds=max_spot_skew_seconds,
        max_iv_scenario_width=max_iv_scenario_width, min_strikes=min_strikes,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "daily_spy_pm_bs_equivalent_iv_diagnostics.parquet": result,
        "daily_spy_pm_bs_equivalent_iv_session_summary.parquet": summary,
    }
    for name, frame in outputs.items():
        target = output_dir / name
        temp = target.with_suffix(target.suffix + ".tmp")
        frame.to_parquet(temp, index=False, compression="zstd", engine="pyarrow")
        os.replace(temp, target)
    manifest["calls_input_file"] = calls_path.name
    manifest["calls_input_sha256"] = sha256_file(calls_path)
    manifest["market_inputs_file"] = Path(market_inputs_path).name if market_inputs_path else None
    manifest["market_inputs_sha256"] = input_hash
    manifest["files"] = {
        name: {"sha256": sha256_file(output_dir / name), "size_bytes": (output_dir / name).stat().st_size}
        for name in outputs
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_calls_parquet", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--market-inputs", type=Path, help="Authorized SPY spot/rates/dividend CSV or Parquet; omit to produce withheld rows")
    parser.add_argument("--max-spot-skew-seconds", type=int, default=60)
    parser.add_argument("--max-iv-scenario-width", type=float, default=0.05, help="Maximum absolute IV spread across 18 tail/interpolation scenarios")
    parser.add_argument("--min-strikes", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(build(args.synthetic_calls_parquet, args.output_dir, args.market_inputs,
                           max_spot_skew_seconds=args.max_spot_skew_seconds,
                           max_iv_scenario_width=args.max_iv_scenario_width,
                           min_strikes=args.min_strikes), indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
