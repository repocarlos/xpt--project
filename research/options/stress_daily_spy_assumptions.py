#!/usr/bin/env python3
"""Stress daily SPY PM price-only slices using the available intraday history.

This tool re-selects observed CLOB price points at a few fixed intraday targets,
then runs the existing raw/isotonic curve and synthetic-call sensitivity
diagnostics on full and central strike windows. It never infers historical
books or liquidity, and it deliberately withholds any IV result without
authorized, aligned spot/rate/dividend inputs.

Outputs are empirical research data and must remain in local working storage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from derive_daily_spy_curves import derive_curves  # noqa: E402
from reconstruct_daily_spy_pm_calls import reconstruct_calls  # noqa: E402

SCHEMA_VERSION = "1.0.0"
SNAPSHOT_OFFSETS_MINUTES = (29, 24, 19, 15)
STRIKE_WINDOW_SIZES = (11, 9, 7)
MAX_POINT_AGE_SECONDS = 120
NY = ZoneInfo("America/New_York")


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _target_utc(settlement_utc: Any, minutes_before_settlement: int) -> pd.Timestamp | None:
    settlement = pd.to_datetime(settlement_utc, utc=True, errors="coerce")
    if pd.isna(settlement):
        return None
    return pd.Timestamp(settlement) - pd.Timedelta(minutes=minutes_before_settlement)


def select_snapshot_points(
    panel: pd.DataFrame,
    history: pd.DataFrame,
    minutes_before_settlement: int,
    *,
    max_age_seconds: int = MAX_POINT_AGE_SECONDS,
) -> pd.DataFrame:
    """Select the latest observed point at/before each session target.

    The selection is an as-of sample, not interpolation. Future observations
    are never selected. Rows without a sufficiently fresh prior point remain
    unsupported.
    """
    required_history = {"session_date", "market_id", "point_epoch", "yes_price"}
    if missing := sorted(required_history - set(history.columns)):
        raise ValueError(f"History missing columns: {', '.join(missing)}")
    required_panel = {"session_date", "pm_market_id", "pm_threshold_strike", "pm_observation_end_utc"}
    if missing := sorted(required_panel - set(panel.columns)):
        raise ValueError(f"Panel missing columns: {', '.join(missing)}")
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds must be nonnegative")

    out = panel.copy()
    hist = history.copy()
    hist["session_date"] = hist["session_date"].astype(str).str[:10]
    hist["market_id"] = hist["market_id"].astype(str)
    hist["point_epoch"] = pd.to_numeric(hist["point_epoch"], errors="coerce")
    hist["yes_price"] = pd.to_numeric(hist["yes_price"], errors="coerce")
    hist["point_time_utc"] = pd.to_datetime(hist["point_epoch"], unit="s", utc=True, errors="coerce")
    out["session_date"] = out["session_date"].astype(str).str[:10]
    out["pm_market_id"] = out["pm_market_id"].astype(str)

    selected: list[dict[str, Any]] = []
    lookup = {(str(day), str(market)): group.sort_values("point_epoch", kind="stable")
              for (day, market), group in hist.groupby(["session_date", "market_id"], sort=False)}
    for row in out.itertuples(index=False):
        day = str(getattr(row, "session_date"))[:10]
        target = _target_utc(getattr(row, "pm_observation_end_utc"), minutes_before_settlement)
        candidates = lookup.get((day, str(getattr(row, "pm_market_id"))))
        choice = None
        if target is not None and candidates is not None:
            eligible = candidates.loc[candidates["point_time_utc"] <= target]
            if not eligible.empty:
                choice = eligible.iloc[-1]
        age: float | None = None
        usable = False
        price: float | None = None
        point_time: pd.Timestamp | None = None
        point_epoch: int | None = None
        issue = "no_prior_history_point"
        if target is None:
            issue = "missing_settlement_timestamp"
        if choice is not None and target is not None:
            point_time = choice["point_time_utc"]
            age = (target - point_time).total_seconds()
            point_epoch = int(choice["point_epoch"])
            price = float(choice["yes_price"])
            usable = 0 <= age <= max_age_seconds and 0 <= price <= 1
            issue = "none" if usable else ("history_point_too_old" if age > max_age_seconds else "invalid_price")
        target_local = target.tz_convert(NY).isoformat() if target is not None else None
        selected.append({
            "target": target,
            "local": target_local,
            "point_time": point_time,
            "point_epoch": point_epoch,
            "age": age,
            "price": price,
            "usable": usable,
            "issue": issue,
        })

    out["pm_snapshot_target_local"] = [item["local"] for item in selected]
    out["pm_snapshot_target_utc"] = [item["target"].isoformat().replace("+00:00", "Z") if item["target"] is not None else None for item in selected]
    out["pm_selected_price_time_utc"] = [
        item["point_time"].isoformat().replace("+00:00", "Z") if item["point_time"] is not None else None
        for item in selected
    ]
    out["pm_selected_price_epoch"] = [item["point_epoch"] for item in selected]
    out["pm_selected_point_age_seconds"] = [item["age"] for item in selected]
    out["pm_yes_price_point"] = [item["price"] for item in selected]
    out["pm_snapshot_usable"] = [item["usable"] for item in selected]
    out["pm_snapshot_issue_code"] = [item["issue"] for item in selected]
    out["pm_snapshot_status_source"] = ["asof_price_history_sample" if item["usable"] else "unavailable" for item in selected]
    out["pm_snapshot_present"] = [item["price"] is not None for item in selected]
    out["pm_price_in_unit_interval"] = [item["price"] is not None and 0 <= item["price"] <= 1 for item in selected]
    out["pm_snapshot_fresh_under_threshold"] = [item["age"] is not None and item["age"] <= max_age_seconds for item in selected]
    out["pm_snapshot_status_source"] = pd.Series(out["pm_snapshot_status_source"], dtype="string")
    out["pm_snapshot_issue_code"] = pd.Series(out["pm_snapshot_issue_code"], dtype="string")
    out["pm_selected_price_time_utc"] = pd.Series(out["pm_selected_price_time_utc"], dtype="string")
    out["pm_selected_price_epoch"] = pd.array(out["pm_selected_price_epoch"], dtype="Int64")
    out["pm_selected_point_age_seconds"] = pd.to_numeric(out["pm_selected_point_age_seconds"], errors="coerce")
    out["pm_yes_price_point"] = pd.to_numeric(out["pm_yes_price_point"], errors="coerce")
    for field in ("pm_bid", "pm_ask", "pm_bid_size", "pm_ask_size"):
        if field in out:
            out[field] = pd.NA
    for field in ("pm_historical_bid_available", "pm_historical_ask_available",
                  "pm_historical_depth_available", "pm_historical_size_available"):
        if field in out:
            out[field] = False
    return out


def select_strike_window(panel: pd.DataFrame, size: int) -> pd.DataFrame:
    """Keep a centered ordinal strike window; no ATM claim without spot."""
    if size not in STRIKE_WINDOW_SIZES:
        raise ValueError(f"size must be one of {STRIKE_WINDOW_SIZES}")
    selected = []
    for _, group in panel.groupby("session_date", sort=False):
        ordered = group.sort_values("pm_threshold_strike", kind="stable")
        if len(ordered) <= size:
            selected.append(ordered)
            continue
        start = (len(ordered) - size) // 2
        selected.append(ordered.iloc[start:start + size])
    return pd.concat(selected, ignore_index=True) if selected else panel.iloc[0:0].copy()


def run_stress(panel: pd.DataFrame, history: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    summaries: list[pd.DataFrame] = []
    sensitivity_rows: list[pd.DataFrame] = []
    total_selection_rows = 0
    for offset in SNAPSHOT_OFFSETS_MINUTES:
        selected_panel = select_snapshot_points(panel, history, offset)
        total_selection_rows += len(selected_panel)
        for window_size in STRIKE_WINDOW_SIZES:
            window = select_strike_window(selected_panel, window_size)
            curves, curve_summary, _ = derive_curves(window, max_age_seconds=MAX_POINT_AGE_SECONDS)
            calls, _, _ = reconstruct_calls(curves, min_strikes=5)
            summary = curve_summary.copy()
            group_stats = window.groupby("session_date").agg(
                target_price_rows=("pm_yes_price_point", "count"),
                point_age_median_seconds=("pm_selected_point_age_seconds", "median"),
                point_age_max_seconds=("pm_selected_point_age_seconds", "max"),
                historical_bid_available_rows=("pm_historical_bid_available", "sum"),
                historical_ask_available_rows=("pm_historical_ask_available", "sum"),
                historical_depth_available_rows=("pm_historical_depth_available", "sum"),
            ).reset_index()
            summary = summary.merge(group_stats, on="session_date", how="left", validate="one_to_one")
            summary["minutes_before_settlement"] = offset
            summary["strike_window_size"] = window_size
            summary["strike_selection_method"] = "centered ordinal strike ranks; not spot/moneyness based"
            summary["max_point_age_seconds_gate"] = MAX_POINT_AGE_SECONDS
            summary["iv_status"] = "withheld_missing_authorized_aligned_spot_rate_dividend_inputs"
            summary["listed_comparator_status"] = "unavailable_not_acquired_or_model_reviewed"
            summary["executable_gap_supported"] = False
            summaries.append(summary)

            if calls.empty:
                sensitivity_rows.append(pd.DataFrame([{
                    "session_date": day, "minutes_before_settlement": offset,
                    "strike_window_size": window_size, "curve_source": source,
                    "supported_call_cells": 0, "median_call_integral_range": None,
                    "max_call_integral_range": None, "median_call_range_fraction": None,
                    "interpolation_tail_scenarios": 0,
                } for day in sorted(window["session_date"].unique()) for source in
                   ("raw_pm_yes_price", "monotone_fit_sensitivity_pm_price")]))
                continue

            per_cell = (calls.groupby(["session_date", "threshold_strike", "curve_scenario"], as_index=False)
                        .agg(call_min=("pm_price_implied_synthetic_call_diagnostic", "min"),
                             call_max=("pm_price_implied_synthetic_call_diagnostic", "max"),
                             scenario_count=("pm_price_implied_synthetic_call_diagnostic", "count")))
            per_cell["call_range"] = per_cell["call_max"] - per_cell["call_min"]
            per_cell["range_fraction_of_mid"] = per_cell["call_range"] / per_cell[["call_min", "call_max"]].mean(axis=1).replace(0, pd.NA)
            by_session = (per_cell.groupby(["session_date", "curve_scenario"], as_index=False)
                          .agg(supported_call_cells=("call_range", "count"),
                               median_call_integral_range=("call_range", "median"),
                               max_call_integral_range=("call_range", "max"),
                               median_call_range_fraction=("range_fraction_of_mid", "median"),
                               interpolation_tail_scenarios=("scenario_count", "min")))
            by_session = by_session.rename(columns={"curve_scenario": "curve_source"})
            by_session["minutes_before_settlement"] = offset
            by_session["strike_window_size"] = window_size
            sensitivity_rows.append(by_session)

    all_summaries = pd.concat(summaries, ignore_index=True)
    all_sensitivity = pd.concat(sensitivity_rows, ignore_index=True)
    high_level = []
    for (offset, size), group in all_summaries.groupby(["minutes_before_settlement", "strike_window_size"], sort=True):
        high_level.append({
            "minutes_before_settlement": int(offset),
            "strike_window_size": int(size),
            "session_count": int(group["session_date"].nunique()),
            "sessions_with_all_supported_strikes": int((group["supported_price_points"] == size).sum()),
            "median_raw_upward_violations": float(group["raw_adjacent_upward_violation_count"].median()),
            "sessions_raw_nonincreasing": int(group["raw_curve_nonincreasing"].map(lambda x: str(x).lower() in {"true", "1"}).sum()),
            "median_isotonic_fit_mae": float(group["fit_mean_absolute_adjustment"].median()),
            "max_isotonic_fit_adjustment": float(group["fit_max_absolute_adjustment"].max()),
            "median_max_price_point_age_seconds": float(group["point_age_max_seconds"].median()),
            "sessions_with_any_historical_book_fields": int(((group["historical_bid_available_rows"] > 0)
                                                              | (group["historical_ask_available_rows"] > 0)
                                                              | (group["historical_depth_available_rows"] > 0)).sum()),
            "sessions_with_supported_pm_iv": 0,
            "listed_comparator_rows": 0,
            "executable_gap_claim_supported": False,
        })
    manifest = {
        "dataset": "daily_spy_pm_assumption_stress_diagnostics",
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "input_panel_rows": int(len(panel)),
        "history_rows": int(len(history)),
        "session_count": int(panel["session_date"].nunique()),
        "selected_snapshot_row_count_across_targets": int(total_selection_rows),
        "snapshot_offsets_before_settlement_minutes": list(SNAPSHOT_OFFSETS_MINUTES),
        "maximum_history_point_age_seconds": MAX_POINT_AGE_SECONDS,
        "strike_windows": list(STRIKE_WINDOW_SIZES),
        "strike_window_method": "central ordinal strikes, not ATM/moneyness-based because no aligned spot is available",
        "curve_sources": ["raw_pm_yes_price", "monotone_fit_sensitivity_pm_price"],
        "interpolation_and_tail_scenarios": "Existing GRO-48 set: 3 interpolation rules x 2 tail cap widths x 3 endpoint assumptions = 18 scenarios per strike/source.",
        "discount_forward_rate_dividend_stresses": "Not run as empirical model inputs: no authorized, synchronized spot/rates/dividend sample exists. GRO-49 withheld all IV cells. No hypothetical input series was substituted.",
        "pm_data_evidence": "Historical YES price points only; historical bid/ask, depth, and size are unavailable. Cumulative volume is not used as liquidity.",
        "rights_basis": "PM use is recorded as user's educational-use representation; not independently determined.",
        "listed_options": "No Cboe SPY chain acquired. Coverage, configured price, retention/derived-display rights, and American/dividend-aware common model remain unresolved.",
        "observed_price_rows_are_not_iv": True,
        "risk_neutral_probability_inferred": False,
        "executable_gap_claim_supported": False,
        "storage_status": "Local working storage only; empirical outputs excluded from Git and XPT Files.",
        "stress_summary": high_level,
    }
    return all_summaries, all_sensitivity, manifest


def build(panel_path: Path, history_path: Path, output_dir: Path) -> dict[str, Any]:
    panel, history = pd.read_parquet(panel_path), pd.read_csv(history_path)
    summary, sensitivity, manifest = run_stress(panel, history)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "daily_spy_assumption_stress.parquet": summary,
        "daily_spy_call_sensitivity.parquet": sensitivity,
    }
    for filename, frame in outputs.items():
        destination = output_dir / filename
        temp = destination.with_suffix(destination.suffix + ".tmp")
        frame.to_parquet(temp, index=False, compression="zstd", engine="pyarrow")
        os.replace(temp, destination)
    manifest.update({
        "panel_input_file": panel_path.name,
        "panel_input_sha256": sha256_file(panel_path),
        "history_input_file": history_path.name,
        "history_input_sha256": sha256_file(history_path),
        "files": {name: {"sha256": sha256_file(output_dir / name),
                         "size_bytes": (output_dir / name).stat().st_size} for name in outputs},
    })
    (output_dir / "manifest.json").write_text(json.dumps(_json_safe(manifest), indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path, help="Local GRO-46 PM panel Parquet")
    parser.add_argument("history", type=Path, help="Local CLOB price-history CSV")
    parser.add_argument("output_dir", type=Path, help="Local output folder")
    args = parser.parse_args()
    print(json.dumps(_json_safe(build(args.panel, args.history, args.output_dir)), indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
