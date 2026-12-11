#!/usr/bin/env python3
"""Pack the generated Weather fixture into a compact static dashboard bundle."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq

EXPECTED_SHA256 = "08e98da56972b7b42bd8093a7e1410ea0b1823c191aa17c40c85c9da220afead"
MODEL_NAMES = ["fixture-model-a", "fixture-model-b", "fixture-model-c"]
COLUMNS = [
    "fixture_status", "source_mode", "is_empirical", "is_live_execution_eligible",
    "synthetic_case", "family", "event_id", "year", "city", "state", "us_region",
    "variable", "unit", "threshold", "threshold_operator", "timezone",
    "valid_start_utc", "valid_end_utc", "decision_at_utc", "quote_at_utc",
    "quote_age_seconds", "quote_type", "yes_bid", "yes_ask", "no_bid", "no_ask",
    "spread", "forecast_model", "forecast_issued_at_utc", "forecast_probability",
    "forecast_value", "forecast_uncertainty", "forecast_lead_hours",
    "alignment_expected_eligible", "synthetic_observed_value", "synthetic_outcome",
]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def build(source: Path, output: Path) -> dict:
    actual_sha = digest(source)
    if actual_sha != EXPECTED_SHA256:
        raise ValueError(f"fixture checksum mismatch: {actual_sha}")

    parquet = pq.ParquetFile(source)
    events: dict[str, dict] = {}
    row_count = 0
    for batch in parquet.iter_batches(columns=COLUMNS, batch_size=32768):
        for row in batch.to_pylist():
            row_count += 1
            if row["fixture_status"] != "synthetic" or row["source_mode"] != "synthetic":
                raise ValueError("non-synthetic row found in the dashboard fixture")
            if row["is_empirical"] or row["is_live_execution_eligible"]:
                raise ValueError("fixture claims empirical or live-execution eligibility")
            event_id = row["event_id"]
            event = events.get(event_id)
            event_fields = [
                row["family"], row["city"], row["state"], row["us_region"], row["year"],
                row["variable"], row["unit"], row["threshold"], row["threshold_operator"],
                row["timezone"], row["valid_start_utc"], row["valid_end_utc"],
                row["synthetic_observed_value"], row["synthetic_outcome"],
            ]
            if event is None:
                event = {"id": event_id, "meta": event_fields, "snapshots": {}}
                events[event_id] = event
            elif event["meta"] != event_fields:
                raise ValueError(f"inconsistent event metadata: {event_id}")

            snapshot_key = row["decision_at_utc"]
            snapshot = event["snapshots"].get(snapshot_key)
            quote = [
                row["forecast_lead_hours"], row["quote_at_utc"], row["quote_age_seconds"],
                row["quote_type"], row["yes_bid"], row["yes_ask"], row["no_bid"],
                row["no_ask"], row["spread"],
            ]
            if snapshot is None:
                snapshot = {"quote": quote, "models": {}}
                event["snapshots"][snapshot_key] = snapshot
            elif snapshot["quote"] != quote:
                raise ValueError(f"inconsistent quote snapshot: {event_id} {snapshot_key}")

            model_name = row["forecast_model"]
            if model_name not in MODEL_NAMES or model_name in snapshot["models"]:
                raise ValueError(f"invalid or duplicate forecast model: {model_name}")
            snapshot["models"][model_name] = [
                row["forecast_probability"], row["forecast_value"],
                row["forecast_uncertainty"], row["forecast_issued_at_utc"],
                row["alignment_expected_eligible"], row["synthetic_case"],
            ]

    if row_count != parquet.metadata.num_rows or len(events) != 29240:
        raise ValueError(f"unexpected fixture dimensions: rows={row_count}, events={len(events)}")

    packed_events = []
    for event_id in sorted(events):
        event = events[event_id]
        packed_snapshots = []
        for decision_at in sorted(event["snapshots"]):
            snapshot = event["snapshots"][decision_at]
            if set(snapshot["models"]) != set(MODEL_NAMES):
                raise ValueError(f"incomplete model set: {event_id} {decision_at}")
            packed_snapshots.append([
                decision_at, snapshot["quote"],
                [snapshot["models"][model] for model in MODEL_NAMES],
            ])
        packed_events.append([event["id"], event["meta"], packed_snapshots])

    payload = {
        "meta": {
            "claim_status": "synthetic",
            "fixture_sha256": actual_sha,
            "row_count": row_count,
            "event_count": len(packed_events),
            "city_count": 10,
            "family_count": 4,
            "years": [2024, 2025],
            "models": MODEL_NAMES,
            "source_used": False,
            "empirical": False,
            "live_execution_eligible": False,
            "schema": {
                "event": ["id", "metadata", "snapshots"],
                "event_metadata": ["family", "city", "state", "region", "year", "variable", "unit", "threshold", "operator", "timezone", "valid_start_utc", "valid_end_utc", "synthetic_observed_value", "synthetic_outcome"],
                "snapshot": ["decision_at_utc", "quote", "models"],
                "quote": ["lead_hours", "quote_at_utc", "quote_age_seconds", "quote_type", "yes_bid", "yes_ask", "no_bid", "no_ask", "spread"],
                "model": ["probability", "value", "uncertainty", "issued_at_utc", "alignment_eligible", "synthetic_case"],
            },
        },
        "events": packed_events,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=9, mtime=0) as compressed:
            compressed.write(json.dumps(payload, separators=(",", ":"), allow_nan=False).encode())
    return {
        "output": str(output),
        "compressed_bytes": output.stat().st_size,
        "rows": row_count,
        "events": len(packed_events),
        "snapshots": sum(len(event[2]) for event in packed_events),
        "sha256": actual_sha,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.fixture, args.output), indent=2))


if __name__ == "__main__":
    main()
