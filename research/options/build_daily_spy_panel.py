#!/usr/bin/env python3
"""Build a provenance-preserving, PM-only input panel from the approved sample.

The historical Polymarket CLOB endpoint supplies sampled YES prices, not past
order books. This builder deliberately leaves PM quote sides and listed-option
observations empty. It does not fetch network data or calculate IVs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd


SCHEMA_VERSION = "1.0.0"
ET = ZoneInfo("America/New_York")
OPTIONS_UNAVAILABLE_REASON = (
    "No Cboe study chain acquired: exact 2026 coverage, configured price, and "
    "applicable research/storage/derived-display terms remain unconfirmed."
)
REFERENCE_UNVERIFIED_REASON = (
    "Pyth event close has not been reconciled row-by-row with the official SPY reference."
)

REQUIRED_FILES = ("manifest.json", "contracts.csv", "events.csv", "snapshots.csv")
IDENTITY_COLUMNS = ("session_date", "event_slug", "market_id")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(
        path,
        dtype={
            "session_date": "string",
            "event_slug": "string",
            "event_id": "string",
            "market_id": "string",
            "market_slug": "string",
            "yes_token_id": "string",
        },
    )


def _require_columns(frame: pd.DataFrame, name: str, columns: tuple[str, ...]) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"{name} is missing required columns: {', '.join(missing)}")


def _require_keys(value: dict[str, Any], name: str, keys: tuple[str, ...]) -> None:
    missing = sorted(set(keys) - set(value))
    if missing:
        raise ValueError(f"{name} is missing required keys: {', '.join(missing)}")


def _verify_source_manifest(input_dir: Path, manifest: dict[str, Any]) -> dict[str, str]:
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise ValueError("Source manifest must contain a 'files' object")
    checked: dict[str, str] = {}
    for name, expected in files.items():
        source = input_dir / name
        if not source.is_file():
            raise FileNotFoundError(f"Manifest input is absent: {name}")
        actual = sha256_file(source)
        if actual != expected.get("sha256"):
            raise ValueError(f"SHA-256 mismatch for source input: {name}")
        if expected.get("size_bytes") != source.stat().st_size:
            raise ValueError(f"Size mismatch for source input: {name}")
        checked[name] = actual
    return checked


def _truthy_series(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().str.lower().isin({"true", "1", "yes"})


def build_panel(
    input_dir: Path | str,
    output_dir: Path | str,
    *,
    max_age_seconds: int = 900,
    generated_at: datetime | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Join contracts, events and selected snapshots; write a PM-only panel.

    Output is a local working artifact. It is not a canonical team archive and
    the caller must not publish it or commit its rows into Git.
    """
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()
    for name in REQUIRED_FILES:
        if not (input_dir / name).is_file():
            raise FileNotFoundError(f"Required source file is absent: {name}")

    source_manifest = _read_json(input_dir / "manifest.json")
    input_hashes = _verify_source_manifest(input_dir, source_manifest)
    contracts = _read_csv(input_dir / "contracts.csv")
    events = _read_csv(input_dir / "events.csv")
    snapshots = _read_csv(input_dir / "snapshots.csv")

    _require_columns(
        contracts,
        "contracts.csv",
        (
            "session_date", "event_slug", "market_id", "market_slug", "question",
            "strike", "yes_token_id", "resolution_source", "rule",
            "market_volume_cumulative", "payout_type", "snapshot_target_local",
            "snapshot_target_utc", "pm_historical_bid_ask_available",
            "pm_historical_depth_available",
        ),
    )
    _require_columns(
        snapshots,
        "snapshots.csv",
        (
            "session_date", "event_slug", "market_id", "target_local", "target_utc",
            "selected_point_epoch", "selected_point_time_utc",
            "selected_point_age_seconds", "yes_price", "snapshot_status",
            "history_points_in_15m_window", "market_volume_cumulative",
            "historical_bid_ask_available", "historical_depth_available",
        ),
    )
    _require_columns(
        events,
        "events.csv",
        ("session_date", "event_slug", "event_id", "event_title", "end_date", "api"),
    )
    _require_keys(source_manifest, "manifest.json", ("dataset", "retrieved_at_utc", "rights_basis", "files"))

    for frame_name, frame in (("contracts.csv", contracts), ("snapshots.csv", snapshots)):
        if frame.duplicated(list(IDENTITY_COLUMNS)).any():
            raise ValueError(f"{frame_name} has duplicate session/event/market rows")
    if events.duplicated(["session_date", "event_slug"]).any():
        raise ValueError("events.csv has duplicate session/event rows")

    # This source is a historical price series. If an input unexpectedly claims
    # historical book fields, keep this price-only pipeline from mixing them in.
    for column in ("pm_historical_bid_ask_available", "pm_historical_depth_available"):
        if _truthy_series(contracts[column]).any():
            raise ValueError(f"{column} unexpectedly reports historical PM book data")
    for column in ("historical_bid_ask_available", "historical_depth_available"):
        if _truthy_series(snapshots[column]).any():
            raise ValueError(f"{column} unexpectedly reports historical PM book data")

    joined = contracts.merge(
        snapshots,
        on=list(IDENTITY_COLUMNS),
        how="left",
        validate="one_to_one",
        suffixes=("_contract", "_snapshot"),
        indicator="snapshot_join",
    )
    joined = joined.merge(
        events[["session_date", "event_slug", "event_id", "event_title", "start_date", "end_date", "api"]],
        on=["session_date", "event_slug"],
        how="left",
        validate="many_to_one",
        indicator="event_join",
    )

    if not (joined["event_join"] == "both").all():
        missing = int((joined["event_join"] != "both").sum())
        raise ValueError(f"{missing} contract rows have no matching event metadata")

    actual_utc = pd.to_datetime(joined["selected_point_time_utc"], utc=True, errors="coerce")
    target_utc = pd.to_datetime(
        joined["target_utc"].fillna(joined["snapshot_target_utc"]), utc=True, errors="coerce"
    )
    age = pd.to_numeric(joined["selected_point_age_seconds"], errors="coerce")
    price = pd.to_numeric(joined["yes_price"], errors="coerce")
    snapshot_present = joined["snapshot_join"].eq("both")
    price_in_range = price.ge(0) & price.le(1)
    fresh = age.ge(0) & age.le(max_age_seconds)
    usable = snapshot_present & joined["snapshot_status"].eq("usable") & price_in_range & fresh

    issue = pd.Series("none", index=joined.index, dtype="string")
    issue.loc[~snapshot_present] = "missing_snapshot"
    issue.loc[snapshot_present & age.isna()] = "missing_point_age"
    issue.loc[snapshot_present & age.notna() & age.lt(0)] = "invalid_negative_point_age"
    issue.loc[snapshot_present & age.gt(max_age_seconds)] = "stale_snapshot"
    issue.loc[snapshot_present & price.isna()] = "missing_price_point"
    issue.loc[snapshot_present & price.notna() & ~price_in_range] = "price_outside_unit_interval"
    issue.loc[snapshot_present & joined["snapshot_status"].ne("usable")] = "source_status_not_usable"

    target_local = joined["target_local"].fillna(joined["snapshot_target_local"])
    cumulative_volume = pd.to_numeric(
        joined["market_volume_cumulative_snapshot"].fillna(
            joined["market_volume_cumulative_contract"]
        ),
        errors="coerce",
    )
    event_end_utc = pd.to_datetime(joined["end_date"], utc=True, errors="coerce")
    actual_et = actual_utc.dt.tz_convert(ET)

    panel = pd.DataFrame(
        {
            "panel_schema_version": pd.Series(SCHEMA_VERSION, index=joined.index, dtype="string"),
            "underlying": pd.Series("SPY", index=joined.index, dtype="string"),
            "session_date": joined["session_date"].astype("string"),
            "pm_event_id": joined["event_id"].astype("string"),
            "pm_event_slug": joined["event_slug"].astype("string"),
            "pm_event_title": joined["event_title"].astype("string"),
            "pm_market_id": joined["market_id"].astype("string"),
            "pm_market_slug": joined["market_slug_contract"].astype("string"),
            "pm_question": joined["question"].astype("string"),
            "pm_yes_token_id": joined["yes_token_id_contract"].astype("string"),
            "pm_resolution_source": joined["resolution_source"].astype("string"),
            "pm_rule_text": joined["rule"].astype("string"),
            "pm_payout_type": joined["payout_type"].astype("string"),
            "pm_yes_payout_usd_if_yes": pd.Series(1.0, index=joined.index, dtype="Float64"),
            "pm_yes_payout_usd_if_no": pd.Series(0.0, index=joined.index, dtype="Float64"),
            "pm_terminal_comparison": pd.Series("close > strike; equality resolves No", index=joined.index, dtype="string"),
            "pm_threshold_strike": pd.to_numeric(joined["strike_contract"], errors="coerce").astype("Float64"),
            "pm_expiry_date": joined["session_date"].astype("string"),
            "pm_observation_end_utc": event_end_utc,
            "pm_snapshot_target_local": target_local.astype("string"),
            "pm_snapshot_target_utc": target_utc,
            "pm_selected_price_time_utc": actual_utc,
            "pm_selected_price_time_et": actual_et,
            "pm_selected_price_epoch": pd.to_numeric(joined["selected_point_epoch"], errors="coerce").astype("Int64"),
            "pm_selected_point_age_seconds": age.astype("Float64"),
            "pm_yes_price_point": price.astype("Float64"),
            "pm_price_observation_kind": pd.Series("historical CLOB price point", index=joined.index, dtype="string"),
            "pm_history_points_in_window": pd.to_numeric(joined["history_points_in_15m_window"], errors="coerce").astype("Int64"),
            "pm_market_volume_cumulative": cumulative_volume.astype("Float64"),
            "pm_volume_interpretation": pd.Series("aggregate diagnostic; not snapshot liquidity", index=joined.index, dtype="string"),
            "pm_snapshot_status_source": joined["snapshot_status"].astype("string"),
            "pm_snapshot_present": snapshot_present.astype("boolean"),
            "pm_price_in_unit_interval": price_in_range.astype("boolean"),
            "pm_snapshot_fresh_under_threshold": fresh.astype("boolean"),
            "pm_snapshot_usable": usable.astype("boolean"),
            "pm_snapshot_issue_code": issue,
            "pm_historical_bid_available": pd.Series(False, index=joined.index, dtype="boolean"),
            "pm_historical_ask_available": pd.Series(False, index=joined.index, dtype="boolean"),
            "pm_historical_depth_available": pd.Series(False, index=joined.index, dtype="boolean"),
            "pm_historical_size_available": pd.Series(False, index=joined.index, dtype="boolean"),
            "pm_bid": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "pm_ask": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "pm_bid_size": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "pm_ask_size": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "pm_cumulative_volume_is_snapshot_size": pd.Series(False, index=joined.index, dtype="boolean"),
            "pm_rights_basis": pd.Series(source_manifest["rights_basis"], index=joined.index, dtype="string"),
            "pm_rights_status": pd.Series("user representation; not independently determined", index=joined.index, dtype="string"),
            "event_source_api": joined["api"].astype("string"),
            "pm_price_source_api": pd.Series("https://clob.polymarket.com/prices-history", index=joined.index, dtype="string"),
            "source_retrieved_at_utc": pd.to_datetime(source_manifest["retrieved_at_utc"], utc=True),
            "listed_option_data_status": pd.Series("unavailable_not_acquired", index=joined.index, dtype="string"),
            "listed_option_unavailable_reason": pd.Series(OPTIONS_UNAVAILABLE_REASON, index=joined.index, dtype="string"),
            "listed_option_candidate_style": pd.Series("American", index=joined.index, dtype="string"),
            "listed_option_candidate_settlement": pd.Series("physical", index=joined.index, dtype="string"),
            "listed_option_candidate_expiry_date": joined["session_date"].astype("string"),
            "listed_option_symbol": pd.Series(pd.NA, index=joined.index, dtype="string"),
            "listed_option_expiry_date": pd.Series(pd.NA, index=joined.index, dtype="string"),
            "listed_option_call_bid": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "listed_option_call_ask": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "listed_option_call_bid_size": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "listed_option_call_ask_size": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "listed_option_vendor_iv": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "underlying_spot_bid": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "underlying_spot_ask": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "underlying_forward": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "risk_free_rate": pd.Series(pd.NA, index=joined.index, dtype="Float64"),
            "dividend_inputs": pd.Series(pd.NA, index=joined.index, dtype="string"),
            "listed_option_reference_match_status": pd.Series(REFERENCE_UNVERIFIED_REASON, index=joined.index, dtype="string"),
            "panel_storage_status": pd.Series("local working copy; not canonical archive or shared dataset", index=joined.index, dtype="string"),
        }
    ).sort_values(["session_date", "pm_threshold_strike"], kind="stable", ignore_index=True)

    # Assert source semantics at the output boundary. These are important
    # guardrails: no source price points can become quoted bid/ask observations.
    if not panel["pm_bid"].isna().all() or not panel["pm_ask"].isna().all():
        raise AssertionError("Price-only PM history must never populate bid/ask fields")
    if not panel["listed_option_call_bid"].isna().all() or panel["listed_option_data_status"].ne("unavailable_not_acquired").any():
        raise AssertionError("Unacquired listed options must remain explicitly unavailable")

    generated_at = generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        raise ValueError("generated_at must be timezone-aware")
    generated_at = generated_at.astimezone(timezone.utc)
    output_dir.mkdir(parents=True, exist_ok=True)

    panel_path = output_dir / "daily_spy_pm_options_input_panel.parquet"
    tmp_panel_path = panel_path.with_suffix(".parquet.tmp")
    panel.to_parquet(tmp_panel_path, index=False, compression="zstd", engine="pyarrow")
    os.replace(tmp_panel_path, panel_path)

    summary = {
        "panel_schema_version": SCHEMA_VERSION,
        "row_count": int(len(panel)),
        "sessions": int(panel["session_date"].nunique()),
        "usable_pm_rows": int(panel["pm_snapshot_usable"].fillna(False).sum()),
        "missing_or_stale_pm_rows": int((~panel["pm_snapshot_usable"].fillna(False)).sum()),
        "pm_rows_with_observed_bid_ask": int(panel["pm_bid"].notna().sum() + panel["pm_ask"].notna().sum()),
        "listed_option_rows_observed": int(panel["listed_option_call_bid"].notna().sum()),
        "listed_option_rows_unavailable": int(panel["listed_option_data_status"].eq("unavailable_not_acquired").sum()),
        "data_interpretation": "PM sampled prices only; not bid/ask, depth, or executable liquidity.",
        "storage_status": "Local working copy only; not committed to Git or uploaded to XPT.",
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    output_hashes = {
        panel_path.name: {"sha256": sha256_file(panel_path), "size_bytes": panel_path.stat().st_size},
        summary_path.name: {"sha256": sha256_file(summary_path), "size_bytes": summary_path.stat().st_size},
    }
    output_manifest = {
        "dataset": "daily_spy_pm_options_input_panel",
        "panel_schema_version": SCHEMA_VERSION,
        "generated_at_utc": generated_at.isoformat().replace("+00:00", "Z"),
        "source_dataset": source_manifest.get("dataset"),
        "source_schema_version": source_manifest.get("schema_version"),
        "source_retrieved_at_utc": source_manifest.get("retrieved_at_utc"),
        "rights_basis": source_manifest.get("rights_basis"),
        "rights_note": "The PM basis is recorded as the user's representation, not an independent legal determination.",
        "source_manifest_sha256": sha256_file(input_dir / "manifest.json"),
        "input_file_checksums": input_hashes,
        "max_snapshot_age_seconds": int(max_age_seconds),
        "options_source_status": "not acquired; order-specific coverage, price, and use terms remain unconfirmed",
        "options_unavailable_reason": OPTIONS_UNAVAILABLE_REASON,
        "storage_status": "local working copy; not canonical archive, not Git, and not uploaded/shared through XPT",
        "files": output_hashes,
        "summary": summary,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(output_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return panel, output_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path, help="Directory with the checksummed PM source files")
    parser.add_argument("output_dir", type=Path, help="Local working directory for the Parquet panel and manifest")
    parser.add_argument("--max-age-seconds", type=int, default=900)
    args = parser.parse_args()
    if args.max_age_seconds < 0:
        parser.error("--max-age-seconds must be nonnegative")
    _, manifest = build_panel(args.input_dir, args.output_dir, max_age_seconds=args.max_age_seconds)
    print(json.dumps(manifest["summary"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
