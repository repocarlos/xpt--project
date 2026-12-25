#!/usr/bin/env python3
"""Reconstruct assumption-dependent synthetic calls from daily SPY PM prices.

This is an exploratory integral of nominal PM YES prices, not a listed option
price or a risk-neutral valuation. It reports interpolation and upper-tail
scenarios separately, never extrapolates below observed strike coverage, and
keeps empirical outputs in local working storage only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


SCHEMA_VERSION = "1.0.0"
REQUIRED_COLUMNS = (
    "session_date", "pm_event_id", "pm_event_slug", "pm_market_id",
    "pm_yes_token_id", "pm_rule_text", "pm_expiry_date",
    "pm_terminal_comparison", "pm_threshold_strike",
    "pm_observation_end_utc", "terminal_daily_contract_eligible", "snapshot_usable_for_curve",
    "unsupported_strike_flag", "raw_pm_yes_price",
    "monotone_fit_sensitivity_pm_price", "pm_selected_price_time_utc",
    "pm_snapshot_target_utc", "historical_bid_ask_inferred",
    "risk_neutral_probability_inferred", "snapshot_liquidity_inferred",
)
INTERPOLATIONS = ("piecewise_linear", "left_step", "right_step")
TAIL_END_FRACTIONS = (("linear_to_zero", 0.0), ("linear_to_half", 0.5), ("flat_to_cap", 1.0))
TAIL_CAP_MULTIPLIERS = (1.0, 2.0)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _truthy(value: Any) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _integrate_observed(strikes: list[float], prices: list[float], start: float, method: str) -> float:
    """Integrate on [start, max(strikes)] using only observed support."""
    if method not in INTERPOLATIONS:
        raise ValueError(f"interpolation must be one of {INTERPOLATIONS}")
    if len(strikes) < 2 or start < strikes[0] or start > strikes[-1]:
        raise ValueError("integration start must be within at least two observed strikes")
    if any(b <= a for a, b in zip(strikes, strikes[1:])):
        raise ValueError("strikes must be strictly increasing")
    if len(strikes) != len(prices):
        raise ValueError("strikes and prices must have equal length")
    total = 0.0
    for left_index in range(len(strikes) - 1):
        left, right = strikes[left_index], strikes[left_index + 1]
        segment_left = max(start, left)
        if right <= segment_left:
            continue
        width = right - segment_left
        p_left, p_right = prices[left_index], prices[left_index + 1]
        if method == "piecewise_linear":
            t0 = (segment_left - left) / (right - left)
            p0 = p_left + t0 * (p_right - p_left)
            total += width * (p0 + p_right) / 2.0
        elif method == "left_step":
            total += width * p_left
        else:
            total += width * p_right
    return total


def reconstruct_calls(
    curves: pd.DataFrame,
    *,
    min_strikes: int = 3,
    generated_at: datetime | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    missing = sorted(set(REQUIRED_COLUMNS) - set(curves.columns))
    if missing:
        raise ValueError(f"Curve diagnostics missing required columns: {', '.join(missing)}")
    if min_strikes < 2:
        raise ValueError("min_strikes must be at least 2")
    if curves.duplicated(["session_date", "pm_event_id", "pm_market_id"]).any():
        raise ValueError("Curve diagnostics contain duplicate session/event/market rows")
    for field in (
        "historical_bid_ask_inferred", "risk_neutral_probability_inferred",
        "snapshot_liquidity_inferred",
    ):
        if curves[field].map(_truthy).any():
            raise ValueError(f"Input violates price-only evidence guard: {field}")

    data = curves.copy()
    data["pm_threshold_strike"] = pd.to_numeric(data["pm_threshold_strike"], errors="coerce")
    data["raw_pm_yes_price"] = pd.to_numeric(data["raw_pm_yes_price"], errors="coerce")
    data["monotone_fit_sensitivity_pm_price"] = pd.to_numeric(
        data["monotone_fit_sensitivity_pm_price"], errors="coerce"
    )
    data["pm_selected_price_time_utc"] = pd.to_datetime(
        data["pm_selected_price_time_utc"], utc=True, errors="coerce"
    )
    data["pm_snapshot_target_utc"] = pd.to_datetime(data["pm_snapshot_target_utc"], utc=True, errors="coerce")
    data["pm_observation_end_utc"] = pd.to_datetime(data["pm_observation_end_utc"], utc=True, errors="coerce")
    outputs: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []

    for session_date, group in data.groupby("session_date", sort=True, dropna=False):
        group = group.sort_values("pm_threshold_strike", kind="stable", na_position="last")
        eligible = group[
            group["terminal_daily_contract_eligible"].map(_truthy)
            & group["snapshot_usable_for_curve"].map(_truthy)
            & ~group["unsupported_strike_flag"].map(_truthy)
        ]
        eligible = eligible.dropna(subset=["pm_threshold_strike", "raw_pm_yes_price"])
        strikes = eligible["pm_threshold_strike"].astype(float).tolist()
        raw_prices = eligible["raw_pm_yes_price"].astype(float).tolist()
        fit_prices = eligible["monotone_fit_sensitivity_pm_price"].astype(float).tolist()
        all_rows_supported = len(eligible) == len(group)
        unique_strikes = len(set(strikes)) == len(strikes)
        supported = all_rows_supported and unique_strikes and len(strikes) >= min_strikes
        exclusion_reason = ""
        if not all_rows_supported:
            exclusion_reason = "session_contains_ineligible_or_unsupported_contract_rows"
        elif not unique_strikes:
            exclusion_reason = "duplicate_threshold_strike"
        elif (eligible["pm_snapshot_target_utc"].nunique(dropna=True) != 1
              or eligible["pm_observation_end_utc"].nunique(dropna=True) != 1):
            supported = False
            exclusion_reason = "snapshot_or_settlement_timestamp_not_unique"
        elif len(strikes) < min_strikes:
            exclusion_reason = "too_few_supported_strikes"
        if supported and (len(fit_prices) != len(strikes) or any(pd.isna(x) for x in fit_prices)):
            supported = False
            exclusion_reason = "monotone_fit_missing_for_supported_strike"

        timestamps = eligible["pm_selected_price_time_utc"].dropna()
        targets = eligible["pm_snapshot_target_utc"].dropna()
        actual_span = (timestamps.max() - timestamps.min()).total_seconds() if len(timestamps) else None
        target_count = int(targets.nunique())
        settlement_times = eligible["pm_observation_end_utc"].dropna()
        settlement_count = int(settlement_times.nunique())
        gaps = [b - a for a, b in zip(strikes, strikes[1:])]
        median_gap = float(pd.Series(gaps).median()) if gaps else None
        violation_count = int(eligible.get("raw_adjacent_upward_violation", pd.Series(dtype=bool)).map(_truthy).sum())
        raw_monotone = bool(len(raw_prices) >= 2 and all(b <= a + 1e-12 for a, b in zip(raw_prices, raw_prices[1:])))
        fit_monotone = bool(len(fit_prices) >= 2 and all(b <= a + 1e-12 for a, b in zip(fit_prices, fit_prices[1:])))
        source_market_ids = json.dumps(eligible["pm_market_id"].astype(str).tolist(), separators=(",", ":"))
        source_tokens = json.dumps(eligible["pm_yes_token_id"].astype(str).tolist(), separators=(",", ":"))
        input_rules_sha256 = hashlib.sha256("\n".join(eligible["pm_rule_text"].astype(str)).encode()).hexdigest()

        if supported:
            high_strike = strikes[-1]
            for i, strike in enumerate(strikes):
                for price_source, prices, monotone in (
                    ("raw_pm_yes_price", raw_prices, raw_monotone),
                    ("monotone_fit_sensitivity_pm_price", fit_prices, fit_monotone),
                ):
                    for interpolation in INTERPOLATIONS:
                        observed = _integrate_observed(strikes, prices, strike, interpolation)
                        for cap_multiple in TAIL_CAP_MULTIPLIERS:
                            cap_width = float(median_gap) * cap_multiple
                            cap = high_strike + cap_width
                            terminal_price = prices[-1]
                            for tail_name, fraction in TAIL_END_FRACTIONS:
                                tail_value = cap_width * (terminal_price + fraction * terminal_price) / 2.0
                                outputs.append({
                                    "session_date": str(session_date),
                                    "underlying": "SPY",
                                    "expiry_date": str(eligible.iloc[0]["pm_expiry_date"]),
                                    "pm_snapshot_target_timestamp_utc": eligible.iloc[0]["pm_snapshot_target_utc"].isoformat(),
                                    "pm_terminal_settlement_timestamp_utc": eligible.iloc[0]["pm_observation_end_utc"].isoformat(),
                                    "threshold_strike": strike,
                                    "input_strike_min": strikes[0],
                                    "input_strike_max": high_strike,
                                    "integration_domain_start": strike,
                                    "observed_integration_end": high_strike,
                                    "upper_tail_cap": cap,
                                    "tail_cap_median_gap_multiple": cap_multiple,
                                    "curve_scenario": price_source,
                                    "curve_scenario_is_nonincreasing": monotone,
                                    "raw_curve_adjacent_upward_violation_count": violation_count,
                                    "interpolation_method": interpolation,
                                    "upper_tail_scenario": tail_name,
                                    "upper_tail_endpoint_fraction_of_last_price": fraction,
                                    "upper_tail_beyond_cap": "zero imposed beyond disclosed cap scenario",
                                    "observed_range_integral": observed,
                                    "upper_tail_integral": tail_value,
                                    "pm_price_implied_synthetic_call_diagnostic": observed + tail_value,
                                    "cash_payout_per_yes_claim": 1.0,
                                    "discount_factor_applied": 1.0,
                                    "discounting_convention": "No discount adjustment applied; nominal PM YES price is not established as a discounted state price.",
                                    "price_convention": "Nominal PM YES price per $1 binary payout, treated as a digital state-price proxy only for this sensitivity calculation.",
                                    "lower_tail_handling": "No lower-tail extrapolation; strikes below observed minimum are withheld.",
                                    "call_value_units": "underlying USD per share equivalent (integrated PM price convention)",
                                    "eligible_for_iv_inversion": False,
                                    "interpretation": "PM-price-implied synthetic-call diagnostic; not a traded option, risk-neutral value, or probability.",
                                    "cross_section_actual_quote_time_span_seconds": actual_span,
                                    "cross_section_target_timestamp_count": target_count,
                                    "market_ids_json": source_market_ids,
                                    "yes_token_ids_json": source_tokens,
                                    "contract_rules_sha256": input_rules_sha256,
                                })

        summaries.append({
            "session_date": str(session_date),
            "contract_rows": int(len(group)),
            "supported_threshold_count": int(len(strikes)),
            "observed_strike_min": min(strikes) if strikes else None,
            "observed_strike_max": max(strikes) if strikes else None,
            "median_observed_strike_gap": median_gap,
            "raw_curve_adjacent_upward_violation_count": violation_count,
            "raw_curve_nonincreasing": raw_monotone,
            "monotone_fit_nonincreasing": fit_monotone,
            "actual_observation_time_span_seconds": actual_span,
            "target_timestamp_count": target_count,
            "settlement_timestamp_count": settlement_count,
            "synthetic_call_rows": int(len(strikes) * len(INTERPOLATIONS) * len(TAIL_CAP_MULTIPLIERS) * len(TAIL_END_FRACTIONS) * 2) if supported else 0,
            "reconstruction_status": "assumption_sensitivity_available" if supported else "suppressed",
            "suppression_reason": exclusion_reason,
            "iv_inversion_supported": False,
            "interpretation": "PM price convention only; not a risk-neutral distribution or executable option quote.",
        })

    calls = pd.DataFrame(outputs)
    if not calls.empty:
        sensitivity = (
            calls.groupby(["session_date", "threshold_strike", "curve_scenario"], as_index=False)
            ["pm_price_implied_synthetic_call_diagnostic"]
            .agg(sensitivity_min="min", sensitivity_max="max", sensitivity_scenario_count="count")
        )
        sensitivity["interpolation_tail_sensitivity_range"] = (
            sensitivity["sensitivity_max"] - sensitivity["sensitivity_min"]
        )
        calls = calls.merge(
            sensitivity,
            on=["session_date", "threshold_strike", "curve_scenario"],
            how="left",
            validate="many_to_one",
        )
        for item in summaries:
            session_sensitivity = sensitivity[sensitivity["session_date"] == item["session_date"]]
            ranges = session_sensitivity["interpolation_tail_sensitivity_range"]
            item["sensitivity_cells"] = int(len(session_sensitivity))
            item["median_interpolation_tail_sensitivity_range"] = float(ranges.median())
            item["max_interpolation_tail_sensitivity_range"] = float(ranges.max())
    else:
        for item in summaries:
            item["sensitivity_cells"] = 0
            item["median_interpolation_tail_sensitivity_range"] = None
            item["max_interpolation_tail_sensitivity_range"] = None
    summary = pd.DataFrame(summaries)
    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        raise ValueError("generated_at must be timezone-aware")
    manifest = {
        "dataset": "daily_spy_pm_synthetic_call_diagnostics",
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": generated_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "input_row_count": int(len(data)),
        "session_count": int(data["session_date"].nunique()),
        "supported_session_count": int((summary["reconstruction_status"] == "assumption_sensitivity_available").sum()),
        "synthetic_call_row_count": int(len(calls)),
        "price_convention": "Nominal PM YES price per $1 binary payout; not established as a discounted state price.",
        "cash_payout_per_yes_claim": 1.0,
        "discount_factor_applied": 1.0,
        "discounting_note": "No discount adjustment is applied; this does not assert risk-neutral or present-value equivalence.",
        "interpolation_scenarios": list(INTERPOLATIONS),
        "upper_tail_scenarios": [
            {"cap_multiple_of_median_gap": multiple, "endpoint_fractions": {name: fraction for name, fraction in TAIL_END_FRACTIONS}, "beyond_cap": "zero imposed"}
            for multiple in TAIL_CAP_MULTIPLIERS
        ],
        "lower_tail_handling": "No extrapolation below minimum observed strike; cells below coverage are withheld.",
        "risk_neutral_probability_inferred": False,
        "listed_option_quote": False,
        "eligible_for_iv_inversion": False,
        "executable_gap_claim_supported": False,
        "storage_status": "Local working output only; no observed data committed to Git or uploaded to XPT Files.",
    }
    return calls, summary, manifest


def build(input_path: Path | str, output_dir: Path | str, *, min_strikes: int = 3) -> dict[str, Any]:
    input_path, output_dir = Path(input_path), Path(output_dir)
    curves = pd.read_parquet(input_path)
    calls, summary, manifest = reconstruct_calls(curves, min_strikes=min_strikes)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "daily_spy_pm_synthetic_calls.parquet": calls,
        "daily_spy_pm_synthetic_call_session_summary.parquet": summary,
    }
    for filename, frame in outputs.items():
        destination = output_dir / filename
        temp = destination.with_suffix(destination.suffix + ".tmp")
        frame.to_parquet(temp, index=False, compression="zstd", engine="pyarrow")
        os.replace(temp, destination)
    manifest["input_file"] = input_path.name
    manifest["input_sha256"] = sha256_file(input_path)
    manifest["minimum_supported_strikes_per_session"] = min_strikes
    manifest["files"] = {
        name: {"sha256": sha256_file(output_dir / name), "size_bytes": (output_dir / name).stat().st_size}
        for name in outputs
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_curve_diagnostics", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--min-strikes", type=int, default=3)
    args = parser.parse_args()
    if args.min_strikes < 2:
        parser.error("--min-strikes must be at least 2")
    print(json.dumps(build(args.input_curve_diagnostics, args.output_dir, min_strikes=args.min_strikes), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
