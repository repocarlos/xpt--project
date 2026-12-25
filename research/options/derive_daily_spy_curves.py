#!/usr/bin/env python3
"""Derive raw daily SPY PM close-above price curves and diagnostics.

The source is sampled historical YES-token prices, not archived order books.
Outputs retain those observations and add coverage/shape diagnostics plus a
separately labeled decreasing-isotonic fit for sensitivity only. They are not
risk-neutral probabilities, quote bands, or evidence of executable prices.
Empirical output belongs in local working storage, never in Git or XPT Files.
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
    "underlying", "session_date", "pm_event_id", "pm_event_slug",
    "pm_event_title", "pm_market_id", "pm_market_slug", "pm_question",
    "pm_yes_token_id", "pm_resolution_source", "pm_rule_text",
    "pm_payout_type", "pm_terminal_comparison", "pm_threshold_strike",
    "pm_expiry_date", "pm_snapshot_target_local", "pm_snapshot_target_utc",
    "pm_selected_price_time_utc", "pm_selected_point_age_seconds",
    "pm_yes_price_point", "pm_snapshot_usable", "pm_snapshot_issue_code",
    "pm_market_volume_cumulative", "pm_bid", "pm_ask",
    "pm_historical_bid_available", "pm_historical_ask_available",
    "pm_historical_depth_available", "pm_historical_size_available",
    "pm_volume_interpretation", "pm_price_source_api", "pm_rights_basis",
    "pm_rights_status",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _as_bool(value: Any) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def terminal_close_above_reason(row: pd.Series) -> str:
    """Return empty only for the specifically verified daily terminal payoff."""
    reasons: list[str] = []
    underlying = str(row.get("underlying", "")).strip().upper()
    slug = " ".join(
        str(row.get(name, "") or "").lower()
        for name in ("pm_event_slug", "pm_market_slug", "pm_question")
    )
    rule = str(row.get("pm_rule_text", "")).lower()
    comparison = str(row.get("pm_terminal_comparison", "")).strip().lower()
    source = str(row.get("pm_resolution_source", "")).lower()
    session_date = str(row.get("session_date", ""))[:10]
    expiry_date = str(row.get("pm_expiry_date", ""))[:10]

    if underlying != "SPY":
        reasons.append("underlying_not_SPY")
    if str(row.get("pm_payout_type", "")).lower() != "binary_yes_no":
        reasons.append("payout_not_binary_yes_no")
    if comparison != "close > strike; equality resolves no":
        reasons.append("terminal_comparison_not_verified_strict_close_above")
    if "close" not in rule or "final minute of regular trading hours" not in rule:
        reasons.append("rule_missing_terminal_regular_session_close")
    if "exactly equal" not in rule or "no" not in rule:
        reasons.append("rule_missing_strict_equality_resolves_no")
    # Resolution-source fields are commonly just the Pyth feed URL; the rule
    # text itself names the Close series and timestamp convention.
    if "pyth" not in source or "close" not in rule:
        reasons.append("resolution_source_not_verified_pyth_close")
    if pd.isna(row.get("pm_yes_token_id")) or not str(row.get("pm_yes_token_id", "")).strip():
        reasons.append("missing_yes_source_token")
    if not session_date or expiry_date != session_date:
        reasons.append("expiry_not_same_session_date")
    if any(word in slug for word in ("hit", "touch", "intraday high", "intraday low")):
        reasons.append("path_dependent_market_excluded")
    return ";".join(reasons)


def _decreasing_isotonic(values: list[float]) -> list[float]:
    """Unweighted L2 pool-adjacent-violators fit, constrained nonincreasing."""
    # Each block stores [mean, count]. Merge adjacent blocks whenever a
    # lower-strike mean is below the next higher-strike mean.
    blocks: list[list[float]] = []
    for value in values:
        blocks.append([float(value), 1.0])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            left, right = blocks[-2], blocks[-1]
            count = left[1] + right[1]
            mean = (left[0] * left[1] + right[0] * right[1]) / count
            blocks[-2:] = [[mean, count]]
    result: list[float] = []
    for mean, count in blocks:
        result.extend([mean] * int(count))
    return result


def derive_curves(
    panel: pd.DataFrame,
    *,
    max_age_seconds: int = 900,
    generated_at: datetime | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    missing = sorted(set(REQUIRED_COLUMNS) - set(panel.columns))
    if missing:
        raise ValueError(f"Panel missing required columns: {', '.join(missing)}")
    if panel.duplicated(["session_date", "pm_event_id", "pm_market_id"]).any():
        raise ValueError("Panel contains duplicate session/event/market rows")
    book_flags = (
        "pm_historical_bid_available", "pm_historical_ask_available",
        "pm_historical_depth_available", "pm_historical_size_available",
    )
    for name in book_flags:
        if panel[name].map(_as_bool).any():
            raise ValueError(f"Unexpected historical PM book availability: {name}")
    for name in ("pm_bid", "pm_ask"):
        if panel[name].notna().any():
            raise ValueError(f"Unexpected PM quote field in price-history panel: {name}")

    out = panel.copy()
    out["pm_threshold_strike"] = pd.to_numeric(out["pm_threshold_strike"], errors="coerce")
    out["pm_yes_price_point"] = pd.to_numeric(out["pm_yes_price_point"], errors="coerce")
    out["pm_selected_point_age_seconds"] = pd.to_numeric(
        out["pm_selected_point_age_seconds"], errors="coerce"
    )
    out["pm_selected_price_time_utc"] = pd.to_datetime(
        out["pm_selected_price_time_utc"], utc=True, errors="coerce"
    )
    out["pm_snapshot_target_utc"] = pd.to_datetime(
        out["pm_snapshot_target_utc"], utc=True, errors="coerce"
    )
    out["contract_exclusion_reason"] = out.apply(terminal_close_above_reason, axis=1)
    out["terminal_daily_contract_eligible"] = out["contract_exclusion_reason"].eq("")
    price = out["pm_yes_price_point"]
    age = out["pm_selected_point_age_seconds"]
    out["snapshot_usable_for_curve"] = (
        out["terminal_daily_contract_eligible"]
        & out["pm_snapshot_usable"].map(_as_bool)
        & out["pm_threshold_strike"].notna()
        & price.between(0.0, 1.0, inclusive="both")
        & age.between(0, max_age_seconds, inclusive="both")
        & out["pm_selected_price_time_utc"].notna()
        & out["pm_snapshot_target_utc"].notna()
    )
    out["unsupported_strike_flag"] = ~out["snapshot_usable_for_curve"]
    out["unsupported_strike_reason"] = ""
    out.loc[~out["terminal_daily_contract_eligible"], "unsupported_strike_reason"] = out.loc[
        ~out["terminal_daily_contract_eligible"], "contract_exclusion_reason"
    ]
    bad_snapshot = out["terminal_daily_contract_eligible"] & ~out["snapshot_usable_for_curve"]
    out.loc[bad_snapshot, "unsupported_strike_reason"] = out.loc[
        bad_snapshot, "pm_snapshot_issue_code"
    ].fillna("invalid_or_stale_price_observation")
    out.loc[bad_snapshot & out["unsupported_strike_reason"].eq("none"), "unsupported_strike_reason"] = (
        "invalid_or_stale_price_observation"
    )
    out["raw_pm_yes_price"] = out["pm_yes_price_point"]
    out["raw_pm_yes_price_kind"] = "historical CLOB price point; PM price convention only"
    out["raw_price_difference_from_previous_supported_strike"] = pd.NA
    out["raw_adjacent_upward_violation"] = False
    out["monotone_fit_sensitivity_pm_price"] = pd.NA
    out["monotone_fit_method"] = "unweighted L2 decreasing isotonic; sensitivity only; no extrapolation"
    out["absolute_fit_adjustment"] = pd.NA
    out["historical_bid_ask_inferred"] = False
    out["risk_neutral_probability_inferred"] = False
    out["snapshot_liquidity_inferred"] = False

    summary_rows: list[dict[str, Any]] = []
    for session_date, group in out.groupby("session_date", sort=True, dropna=False):
        # Sorting is stable and numeric. Only eligible, fresh observed points
        # participate; unsupported rows remain in the row-level output.
        valid = group.loc[group["snapshot_usable_for_curve"]].sort_values(
            "pm_threshold_strike", kind="stable"
        )
        indices = valid.index.tolist()
        values = valid["raw_pm_yes_price"].astype(float).tolist()
        strikes = valid["pm_threshold_strike"].astype(float).tolist()
        deltas: list[float | None] = [None] * len(valid)
        violations = [False] * len(valid)
        for position in range(1, len(valid)):
            delta = values[position] - values[position - 1]
            deltas[position] = delta
            violations[position] = delta > 1e-12
        for idx, delta, violation in zip(indices, deltas, violations):
            out.at[idx, "raw_price_difference_from_previous_supported_strike"] = delta
            out.at[idx, "raw_adjacent_upward_violation"] = violation

        fit = _decreasing_isotonic(values) if len(values) >= 2 else []
        for idx, fitted, observed in zip(indices, fit, values):
            out.at[idx, "monotone_fit_sensitivity_pm_price"] = fitted
            out.at[idx, "absolute_fit_adjustment"] = abs(fitted - observed)

        gaps = [strikes[i] - strikes[i - 1] for i in range(1, len(strikes))]
        raw_monotone = len(values) >= 2 and not any(violations)
        summary_rows.append({
            "session_date": str(session_date),
            "contract_rows": int(len(group)),
            "terminal_daily_contract_rows": int(group["terminal_daily_contract_eligible"].sum()),
            "supported_price_points": int(len(valid)),
            "unsupported_strike_rows": int(group["unsupported_strike_flag"].sum()),
            "supported_strike_min": min(strikes) if strikes else None,
            "supported_strike_max": max(strikes) if strikes else None,
            "supported_strike_gaps": [float(value) for value in gaps],
            "supported_strike_gap_max": max(gaps) if gaps else None,
            "supported_strike_gap_median": float(pd.Series(gaps).median()) if gaps else None,
            "raw_adjacent_comparisons": max(0, len(values) - 1),
            "raw_adjacent_upward_violation_count": int(sum(violations)),
            "raw_curve_nonincreasing": bool(raw_monotone),
            "monotone_fit_status": "available_sensitivity_only" if fit else "not_enough_supported_strikes",
            "fit_mean_absolute_adjustment": float(pd.Series([abs(a-b) for a,b in zip(fit, values)]).mean()) if fit else None,
            "fit_max_absolute_adjustment": max([abs(a-b) for a,b in zip(fit, values)], default=None),
            "historical_pm_bid_ask_rows": 0,
            "historical_pm_depth_rows": 0,
            "cumulative_volume_used_as_liquidity": False,
            "interpretation": "Observed PM price points; not risk-neutral probability or executable quotes.",
        })

    summary = pd.DataFrame(summary_rows)
    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        raise ValueError("generated_at must be timezone-aware")
    manifest = {
        "dataset": "daily_spy_pm_curve_diagnostics",
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": generated_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "input_row_count": int(len(panel)),
        "session_count": int(out["session_date"].nunique()),
        "eligible_terminal_contract_count": int(out["terminal_daily_contract_eligible"].sum()),
        "supported_price_point_count": int(out["snapshot_usable_for_curve"].sum()),
        "unsupported_strike_count": int(out["unsupported_strike_flag"].sum()),
        "historical_pm_bid_ask_available": False,
        "historical_pm_depth_available": False,
        "risk_neutral_probability_inferred": False,
        "executable_gap_claim_supported": False,
        "fit_interpretation": "Unweighted L2 decreasing isotonic fit over supported strikes only; diagnostic sensitivity, not observation, quote band, or event probability.",
        "storage_status": "Local working output only; not Git and not XPT Files.",
    }
    return out.sort_values(["session_date", "pm_threshold_strike"], kind="stable", na_position="last").reset_index(drop=True), summary, manifest


def build(input_path: Path | str, output_dir: Path | str, *, max_age_seconds: int = 900) -> dict[str, Any]:
    input_path, output_dir = Path(input_path), Path(output_dir)
    panel = pd.read_parquet(input_path)
    diagnostics, summary, manifest = derive_curves(panel, max_age_seconds=max_age_seconds)
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "daily_spy_pm_curve_diagnostics.parquet": diagnostics,
        "daily_spy_pm_curve_session_summary.parquet": summary,
    }
    for filename, frame in files.items():
        destination = output_dir / filename
        temp = destination.with_suffix(destination.suffix + ".tmp")
        frame.to_parquet(temp, index=False, compression="zstd", engine="pyarrow")
        os.replace(temp, destination)
    manifest["input_file"] = input_path.name
    manifest["input_sha256"] = sha256_file(input_path)
    manifest["max_snapshot_age_seconds"] = int(max_age_seconds)
    manifest["files"] = {
        name: {"sha256": sha256_file(output_dir / name), "size_bytes": (output_dir / name).stat().st_size}
        for name in files
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_panel", type=Path, help="Local GRO-46 Parquet input panel")
    parser.add_argument("output_dir", type=Path, help="Local working output directory; do not publish empirical rows")
    parser.add_argument("--max-age-seconds", type=int, default=900)
    args = parser.parse_args()
    if args.max_age_seconds < 0:
        parser.error("--max-age-seconds must be nonnegative")
    print(json.dumps(build(args.input_panel, args.output_dir, max_age_seconds=args.max_age_seconds), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
