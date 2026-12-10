"""Deterministic, synthetic-only end-to-end example for the Weather workflow.

This module generates fictitious weather-market records. It does not call a
provider, read the historical prototype snapshots, or grant source permissions.
All approval/reviewer references below are fixture tokens for exercising the
software gates; they are not real approvals or reviewer sign-offs.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import random
from typing import Any

import duckdb

from weather.research.alignment import align_forecast
from weather.research.baseline import compare_models
from weather.research.cohort_selection import validate_selection
from weather.research.coverage import build_coverage_report
from weather.research.dataset import build_manifest, normalize_batch, write_parquet_partition
from weather.research.dashboard import build_chart_rows, build_dashboard_record, render_dashboard_preview
from weather.research.handoff import validate_handoff
from weather.research.screen import screen_candidate, summarize_screen
from weather.research.settlement import outcome_join_eligible, validate_mapping
from weather.research.study import run_weather_study


FIXTURE_VERSION = "weather-synthetic-demo-v1"
SYNTHETIC_APPROVAL_REF = "synthetic://fixture-only/not-a-provider-approval"
SYNTHETIC_REVIEWER_REF = "synthetic://fixture-only/not-a-human-reviewer"
FAMILY_SPECS = (
    {
        "family": "daily_temperature",
        "variable": "daily_max_temperature",
        "unit": "degC",
        "spatial_support_type": "station",
        "location_ref": "SYNTH-STATION-A",
        "resolution_source": "synthetic fixture station A",
        "settlement_rule": "Synthetic outcome is Yes when the generated maximum meets the generated threshold.",
    },
    {
        "family": "precipitation_threshold",
        "variable": "daily_precipitation",
        "unit": "mm",
        "spatial_support_type": "station",
        "location_ref": "SYNTH-STATION-B",
        "resolution_source": "synthetic fixture station B",
        "settlement_rule": "Synthetic outcome is Yes when generated daily precipitation meets the generated threshold.",
    },
    {
        "family": "tropical_cyclone_landfall",
        "variable": "landfall_in_region",
        "unit": "binary_event",
        "spatial_support_type": "polygon",
        "location_ref": "SYNTH-POLYGON-C",
        "resolution_source": "synthetic fixture polygon C",
        "settlement_rule": "Synthetic outcome is Yes when the generated track intersects the generated polygon.",
    },
)

DEFERRED_FAMILIES = (
    "snowfall_threshold",
    "heatwave_duration",
    "cold_snap_duration",
    "wind_or_severe_weather",
    "flood_or_drought",
    "climate_or_seasonal_benchmark",
    "cross_location_event",
)


def build_synthetic_workflow(output_dir: str | Path, *, seed: int = 20261210, events_per_family: int = 24) -> dict[str, Any]:
    """Generate a reproducible multi-family fixture and run the research helpers.

    The fixture deliberately supplies synthetic gate tokens to exercise code
    paths that would require real approval and a real qualified reviewer for
    provider data. The returned report keeps the real-data gate pending.
    """
    if events_per_family < 10:
        raise ValueError("events_per_family must be at least 10 for a chronological holdout demo")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    records: list[dict[str, Any]] = []
    settlement_mappings: list[dict[str, Any]] = []
    coverage_inputs: list[dict[str, Any]] = []
    family_packages: list[dict[str, Any]] = []
    per_family_events: dict[str, list[dict[str, Any]]] = {}
    pair_alignments: list[dict[str, Any]] = []
    dashboard_markets: list[dict[str, Any]] = []
    dashboard_forecasts: list[dict[str, Any]] = []
    dashboard_contracts: list[dict[str, Any]] = []

    for spec in FAMILY_SPECS:
        family = spec["family"]
        cohort_id = f"synthetic-{family}-cohort"
        mapping = _mapping(spec)
        mapping_errors = validate_mapping(mapping)
        if mapping_errors or not outcome_join_eligible(mapping):
            raise AssertionError(f"synthetic settlement fixture failed validation: {family}: {mapping_errors}")
        settlement_mappings.append({
            "family": family,
            "mapping_status": "verified_fixture_only",
            "validation_errors": mapping_errors,
            "outcome_join_eligible_in_fixture": True,
            "evidence_ref": mapping["evidence_ref"],
        })

        events: list[dict[str, Any]] = []
        market_pairs: list[dict[str, Any]] = []
        calibration_records: list[dict[str, Any]] = []
        tier_counts = {
            "contract_metadata": events_per_family,
            "top_of_book_quote": events_per_family,
            "forecast_vintage": events_per_family * 2,
            "settlement_outcome": events_per_family,
        }

        for index in range(events_per_family):
            event_day = date(2026, 1, 1) + timedelta(days=index)
            valid_start = datetime.combine(event_day, time.min, timezone.utc)
            valid_end = valid_start + timedelta(days=1)
            decision_at = valid_start - timedelta(hours=12)
            issued_at = decision_at - timedelta(hours=6)
            event_id = f"SYN-{family}-{index + 1:03d}"
            outcome = int(rng.random() < 0.5)
            model_a_probability = min(0.9, max(0.1, 0.18 + 0.64 * rng.random()))
            model_b_probability = min(0.9, max(0.1, model_a_probability + rng.uniform(-0.08, 0.08)))
            quote_midpoint = min(0.92, max(0.08, model_a_probability + rng.uniform(-0.10, 0.10)))

            # One deliberately wide synthetic disagreement exercises the paper
            # screen. It is generated output, never an observed market quote.
            if index == events_per_family - 1:
                model_a_probability = 0.78
                model_b_probability = 0.72
                quote_midpoint = 0.50

            market = {
                "family": family,
                "cohort_id": cohort_id,
                "event_id": event_id,
                "decision_at": _iso(decision_at),
                "quote_at": _iso(decision_at - timedelta(seconds=30)),
                "quote_type": "top_of_book",
                "yes_bid": round(max(0.01, quote_midpoint - 0.02), 4),
                "yes_ask": round(min(0.99, quote_midpoint + 0.02), 4),
                "no_bid": round(max(0.01, 1 - quote_midpoint - 0.02), 4),
                "no_ask": round(min(0.99, 1 - quote_midpoint + 0.02), 4),
                "yes_ask_size": 8.0,
                "no_ask_size": 7.0,
                "bucket_ladder_complete": True,
                "mapping_status": "verified",
                "source_use_status": "approved",
                "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
                "fixture_status": "synthetic",
            }
            contract = {
                "event_id": event_id,
                "decision_at": _iso(decision_at),
                "valid_start": _iso(valid_start),
                "valid_end": _iso(valid_end),
                "variable": spec["variable"],
                "unit": spec["unit"],
                "timezone": "UTC",
                "location_ref": spec["location_ref"],
            }
            outcome_label = f"{event_id} {family} generated Yes outcome"
            dashboard_markets.append({
                "market_id": event_id,
                "outcome": outcome_label,
                "yes_bid": market["yes_bid"],
                "yes_ask": market["yes_ask"],
                "midpoint": round((market["yes_bid"] + market["yes_ask"]) / 2, 4),
                "quote_time": market["quote_at"],
            })
            dashboard_contracts.append({
                "venue": "Synthetic fixture venue",
                "market_id": event_id,
                "question": f"Generated {family} event {index + 1:03d}: synthetic Yes outcome?",
                "resolution_source": spec["resolution_source"],
                "rule_version": "synthetic-rule-v1",
                "timezone": contract["timezone"],
                "valid_from": event_day.isoformat(),
                "valid_to": event_day.isoformat(),
            })
            forecast_rows = []
            for model_name, probability in (("SyntheticModel-A", model_a_probability), ("SyntheticModel-B", model_b_probability)):
                forecast = {
                    "run_id": f"{event_id}-{model_name}-run-1",
                    "model": model_name,
                    "issued_at": _iso(issued_at),
                    "valid_start": _iso(valid_start),
                    "valid_end": _iso(valid_end),
                    "variable": spec["variable"],
                    "unit": spec["unit"],
                    "timezone": "UTC",
                    "location_ref": spec["location_ref"],
                    "probability": round(probability, 6),
                    "source_use_status": "approved",
                    "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
                    "fixture_status": "synthetic",
                }
                aligned = align_forecast(forecast, contract)
                pair_alignments.append({"family": family, "event_id": event_id, **aligned})
                forecast["alignment_eligible"] = aligned["eligible"]
                forecast_rows.append(forecast)
                dashboard_forecasts.append({
                    "model": model_name,
                    "issued_at": forecast["issued_at"],
                    "valid_time": forecast["valid_start"],
                    "outcome": outcome_label,
                    "probability": forecast["probability"],
                })
                calibration_records.append({
                    "event_id": event_id,
                    "decision_at": _iso(decision_at),
                    "probability": round(probability, 6),
                    "outcome": outcome,
                    "source_use_status": "approved",
                    "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
                    "fixture_status": "synthetic",
                })

                records.append(_record(
                    record_type="forecast",
                    record_key=f"{event_id}/{model_name}",
                    family=family,
                    event_id=event_id,
                    cohort_id=cohort_id,
                    observed_at=decision_at,
                    issued_at=issued_at,
                    valid_start=valid_start,
                    valid_end=valid_end,
                    source_use_status="approved",
                    fixture_status="synthetic",
                    variable=spec["variable"],
                    unit=spec["unit"],
                    location_ref=spec["location_ref"],
                    probability=round(probability, 6),
                    model=model_name,
                    run_id=forecast["run_id"],
                ))

            market_pairs.append({
                "market": market,
                "forecasts": forecast_rows,
                "decision_at": _iso(decision_at),
                "max_quote_age_seconds": 120,
                "transaction_cost": 0.01,
                "candidate_gap_threshold": 0.08,
            })
            event_row = {
                "event_id": event_id,
                "family": family,
                "event_date": event_day.isoformat(),
                "decision_at": _iso(decision_at),
                "outcome": outcome,
                "quote_midpoint": round((market["yes_bid"] + market["yes_ask"]) / 2, 4),
            }
            events.append(event_row)
            records.extend((
                _record("event", event_id, family, event_id, cohort_id, decision_at, issued_at, valid_start, valid_end,
                        "approved", "synthetic", spec["variable"], spec["unit"], spec["location_ref"]),
                _record("contract", f"{event_id}/contract", family, event_id, cohort_id, decision_at, issued_at,
                        valid_start, valid_end, "approved", "synthetic", spec["variable"], spec["unit"], spec["location_ref"]),
                _record("quote", f"{event_id}/quote", family, event_id, cohort_id, decision_at, issued_at,
                        valid_start, valid_end, "approved", "synthetic", spec["variable"], spec["unit"], spec["location_ref"],
                        yes_bid=market["yes_bid"], yes_ask=market["yes_ask"]),
                _record("outcome", f"{event_id}/outcome", family, event_id, cohort_id, decision_at, issued_at,
                        valid_start, valid_end, "approved", "synthetic", spec["variable"], spec["unit"], spec["location_ref"],
                        outcome=outcome),
            ))

        per_family_events[family] = events
        for tier, count in tier_counts.items():
            coverage_inputs.append({
                "family": family,
                "data_tier": tier,
                "expected_count": count,
                "observed_count": count,
                "coverage_start": "2026-01-01",
                "coverage_end": (date(2026, 1, 1) + timedelta(days=events_per_family - 1)).isoformat(),
                "forecast_vintage_count": count if tier == "forecast_vintage" else 0,
                "outcome_count": count if tier == "settlement_outcome" else 0,
                "quote_count": count if tier == "top_of_book_quote" else 0,
                "estimated_bytes": count * 320,
                "capture_mode": "synthetic_fixture",
                "retention_days": 0,
                "source_use_status": "approved",
                "approval_evidence_ref": SYNTHETIC_APPROVAL_REF,
                "evidence_ref": f"synthetic://coverage/{family}/{tier}",
            })

        family_packages.append({
            "family": family,
            "cohort_id": cohort_id,
            "cohort_status": "selected",
            "source_use_status": "approved",
            "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
            "settlement_status": "verified",
            "settlement_evidence_ref": mapping["evidence_ref"],
            "coverage_status": "verified",
            "coverage_evidence_ref": f"synthetic://coverage/{family}",
            "second_reviewer_qualified": True,
            "second_reviewer_ref": SYNTHETIC_REVIEWER_REF,
            "selection_evidence_ref": f"synthetic://selection/{cohort_id}",
            "coverage_summary": {"fixture_status": "synthetic", "event_count": events_per_family},
            "limitations": ["Synthetic fixture only; no provider coverage or reviewer approval is asserted."],
            "market_pairs": market_pairs,
            "calibration_records": calibration_records,
            "fixture_status": "synthetic",
        })

    # The real cohort register stays pending. These candidate rows document
    # that the fixture exercises three families without selecting real cohorts.
    selection_register = {
        "selection_decision": "pending",
        "fixture_status": "synthetic",
        "cohorts": [
            {"cohort_id": f"synthetic-{spec['family']}-cohort", "family": spec["family"],
             "status": "candidate", "decision_reason": "Fixture example only; no real cohort selected."}
            for spec in FAMILY_SPECS
        ] + [
            {"cohort_id": f"deferred-{family}", "family": family, "status": "deferred",
             "decision_reason": "Outside this minimal synthetic fixture."}
            for family in DEFERRED_FAMILIES
        ],
    }
    selection_errors = validate_selection(selection_register)
    if selection_errors:
        raise AssertionError(f"synthetic selection register is invalid: {selection_errors}")

    coverage_report = build_coverage_report(coverage_inputs)
    for row in coverage_report:
        row["fixture_status"] = "synthetic"
        row["interpretation"] = "fixture completeness only; not source history coverage"

    approval = {
        "status": "approved",
        "approval_ref": SYNTHETIC_APPROVAL_REF,
        "permitted_uses": ["internal_analysis", "normalized_retention", "retain_source_ids"],
        "retention_until": "2099-12-31T23:59:59Z",
    }
    normalized = normalize_batch(
        records,
        approval=approval,
        manifest_id=FIXTURE_VERSION,
        schema_version="weather-synthetic-v1",
    )
    retrieved_at = "2026-12-10T00:00:00Z"
    manifest = build_manifest(
        normalized,
        approval=approval,
        manifest_id=FIXTURE_VERSION,
        retrieved_at_utc=retrieved_at,
        retention_until="2099-12-31T23:59:59Z",
    )
    parquet_path = destination / "weather-synthetic-fixture.parquet"
    parquet_write = write_parquet_partition(normalized, parquet_path, approval)
    parquet_query_count = duckdb.connect(":memory:").execute(
        "SELECT count(*) FROM read_parquet(?)", [str(parquet_path)]
    ).fetchone()[0]

    study = run_weather_study(
        family_packages,
        holdout_fraction=0.2,
        min_holdout_events_by_family={spec["family"]: 3 for spec in FAMILY_SPECS},
        reliability_bins=5,
    )
    if study["claim_status"] != "synthetic":
        raise AssertionError("synthetic study output must not claim observed or validated evidence")

    screen_results = []
    for spec, family_output, package in zip(FAMILY_SPECS, study["families"], family_packages):
        last_pair = package["market_pairs"][-1]
        last_forecast = last_pair["forecasts"][0]
        calibration = family_output["calibration"]
        screen_candidate_input = {
            "event_id": last_pair["market"]["event_id"],
            "family": spec["family"],
            "settlement_rule_ref": f"synthetic://settlement/{spec['family']}",
            "model": last_forecast["model"],
            "run_id": last_forecast["run_id"],
            "decision_at": last_pair["decision_at"],
            "quote_at": last_pair["market"]["quote_at"],
            "calibration_evidence_ref": f"synthetic://calibration/{spec['family']}",
            "calibration_status": "validated",
            "chronological_holdout": True,
            "calibration_event_count": calibration["event_count"],
            "holdout_log_loss": calibration["log_loss"],
            "source_use_status": "approved",
            "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
            "mapping_status": "verified",
            "alignment_eligible": last_forecast["alignment_eligible"],
            "side": "buy_yes",
            "model_yes_probability": last_forecast["probability"],
            "yes_ask": last_pair["market"]["yes_ask"],
            "yes_ask_size": last_pair["market"]["yes_ask_size"],
            "quote_type": "top_of_book",
            "fee_per_unit": 0.01,
            "spread": last_pair["market"]["yes_ask"] - last_pair["market"]["yes_bid"],
            "held_out_outcome": per_family_events[spec["family"]][-1]["outcome"],
            "fixture_status": "synthetic",
        }
        screened = screen_candidate(screen_candidate_input, {
            "minimum_calibration_events": 3,
            "maximum_log_loss": 3.0,
            "maximum_quote_age_seconds": 120,
            "maximum_spread": 0.10,
            "minimum_net_edge": 0.05,
            "fill_assumption": "synthetic one-unit fill at generated ask; no queue model",
        })
        screened["fixture_status"] = "synthetic"
        screened["interpretation"] = "generated example only; not a live or observed market opportunity"
        screen_results.append(screened)

    screen_summary = summarize_screen(screen_results)
    screen_summary["fixture_status"] = "synthetic"
    screen_summary["interpretation"] = "generated fixture counts only; not profitability evidence"

    comparison_rows = []
    for family_output in study["families"]:
        for row in family_output["comparisons"][:2]:
            comparison_rows.append({
                **row,
                "evidence_class": "candidate_gap" if row["candidate_gap"] else "model_estimate",
                "claim_status": "synthetic",
                "source_use_status": "synthetic_fixture_only",
            })
    handoff = {
        "question": "Can a multi-family pipeline compare generated market-implied probabilities with generated forecast probabilities?",
        "period": "Synthetic events dated 2026-01-01 through 2026-01-24; generated decision and forecast times.",
        "family_scopes": [
            {"family": spec["family"], "status": "selected", "fixture_status": "synthetic"}
            for spec in FAMILY_SPECS
        ],
        "settlement": {"status": "synthetic_fixture_only", "mapping_count": len(settlement_mappings)},
        "coverage": {"status": "synthetic_fixture_only", "by_family_tier": coverage_report},
        "comparisons": comparison_rows,
        "uncertainty": "Generated outcomes and probabilities do not estimate real weather forecast skill.",
        "costs": {"synthetic_fee_per_unit": 0.01, "fill_assumption": "generated top-of-book only"},
        "storage": {"fixture_parquet": parquet_path.name, "row_count": parquet_query_count,
                    "manifest_sha256": manifest["sha256"], "portable_format": "Parquet"},
        "limitations": [
            "All events, contracts, prices, forecasts, outcomes, approvals, and reviewer references are fictitious.",
            "No source-specific permission, data coverage, real reviewer identity, or empirical finding is established.",
            "The screen is a software-path demonstration; live execution is disabled.",
        ],
        "deferred_families": [
            {"family": family, "evidence_needed": "Source-approved cohort, verified settlement and coverage, forecast match, and qualified review."}
            for family in DEFERRED_FAMILIES
        ],
        "reproducibility_refs": [FIXTURE_VERSION, "weather/research/synthetic_demo.py", f"seed={seed}"],
        "recommendation": "revise",
        "source_use_status": "synthetic_fixture_only",
        "claim_status": "synthetic",
        "live_execution": False,
    }
    handoff_errors = validate_handoff(handoff)
    if handoff_errors:
        raise AssertionError(f"synthetic handoff failed validation: {handoff_errors}")

    dashboard_record = build_dashboard_record(
        study,
        dashboard_markets,
        dashboard_forecasts,
        dashboard_contracts,
        seed=seed,
        events_per_family=events_per_family,
    )
    dashboard_chart_rows = build_chart_rows(dashboard_markets, dashboard_forecasts)
    dashboard_html = render_dashboard_preview(dashboard_chart_rows, dashboard_record)

    result = {
        "fixture_version": FIXTURE_VERSION,
        "fixture_status": "synthetic",
        "seed": seed,
        "events_per_family": events_per_family,
        "families": [spec["family"] for spec in FAMILY_SPECS],
        "raw_provider_data_collected": False,
        "real_source_approval_recorded": False,
        "real_reviewer_recorded": False,
        "real_cohort_selection_decision": "pending",
        "real_data_gate": "pending_source_specific_approval_and_scope",
        "selection_register": selection_register,
        "selection_validation_errors": selection_errors,
        "settlement_mappings": settlement_mappings,
        "alignment_summary": {
            "candidate_pairs": len(pair_alignments),
            "accepted_pairs": sum(row["eligible"] for row in pair_alignments),
            "rejected_pairs": sum(not row["eligible"] for row in pair_alignments),
            "rejection_counts": _count_rejections(pair_alignments),
        },
        "coverage": coverage_report,
        "manifest": manifest,
        "parquet_write": parquet_write,
        "parquet_query_count": parquet_query_count,
        "study": study,
        "screen_results": screen_results,
        "screen_summary": screen_summary,
        "handoff": handoff,
        "handoff_validation_errors": handoff_errors,
        "dashboard_record": dashboard_record,
        "dashboard_chart_row_count": len(dashboard_chart_rows),
        "dashboard_preview": "weather-dashboard-preview.html",
        "limitations": handoff["limitations"],
    }
    _write_json(destination / "synthetic-study.json", result)
    _write_json(destination / "synthetic-manifest.json", manifest)
    _write_json(destination / "synthetic-handoff.json", handoff)
    _write_json(destination / "synthetic-screen.json", {"results": screen_results, "summary": screen_summary})
    _write_json(destination / "weather-dashboard-record.json", dashboard_record)
    _write_json(destination / "weather-dashboard-chart.json", {
        "fixture_status": "synthetic",
        "evidence_class": "model_estimate",
        "claim_status": "synthetic",
        "rows": dashboard_chart_rows,
    })
    (destination / "weather-dashboard-preview.html").write_text(dashboard_html, encoding="utf-8")
    return result


def _mapping(spec: dict[str, str]) -> dict[str, Any]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return {
        "event_key": f"SYNTH-{spec['family']}-mapping",
        "family": spec["family"],
        "variable": spec["variable"],
        "unit": spec["unit"],
        "spatial_support_type": spec["spatial_support_type"],
        "spatial_support_ref": spec["location_ref"],
        "timezone": "UTC",
        "valid_start": _iso(start),
        "valid_end": _iso(start + timedelta(days=1)),
        "resolution_authority": "Synthetic Fixture Authority",
        "resolution_source": spec["resolution_source"],
        "settlement_rule": spec["settlement_rule"],
        "rule_version": "synthetic-v1",
        "mapping_status": "verified",
        "reviewer_ref": SYNTHETIC_REVIEWER_REF,
        "evidence_ref": f"synthetic://settlement/{spec['family']}",
        "source_use_status": "approved",
        "source_use_evidence_ref": SYNTHETIC_APPROVAL_REF,
        "fixture_status": "synthetic",
    }


def _record(
    record_type: str,
    record_key: str,
    family: str,
    event_id: str,
    cohort_id: str,
    observed_at: datetime,
    issued_at: datetime,
    valid_start: datetime,
    valid_end: datetime,
    source_use_status: str,
    fixture_status: str,
    variable: str,
    unit: str,
    location_ref: str,
    *,
    probability: float | None = None,
    outcome: int | None = None,
    yes_bid: float | None = None,
    yes_ask: float | None = None,
    model: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    return {
        "record_type": record_type,
        "record_key": record_key,
        "family": family,
        "event_id": event_id,
        "cohort_id": cohort_id,
        "source_use_status": source_use_status,
        "fixture_status": fixture_status,
        "observed_at_utc": _iso(observed_at),
        "issued_at_utc": _iso(issued_at),
        "valid_start_utc": _iso(valid_start),
        "valid_end_utc": _iso(valid_end),
        "variable": variable,
        "unit": unit,
        "location_ref": location_ref,
        "probability": probability,
        "outcome": outcome,
        "yes_bid": yes_bid,
        "yes_ask": yes_ask,
        "model": model,
        "run_id": run_id,
        "source_record_id": f"SYNTH-ROW-{record_type}-{record_key}",
    }


def _count_rejections(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        for reason in row["reasons"]:
            counts[reason] = counts.get(reason, 0) + 1
    return counts


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="directory for generated synthetic outputs")
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--events-per-family", type=int, default=24)
    args = parser.parse_args()
    result = build_synthetic_workflow(args.output, seed=args.seed, events_per_family=args.events_per_family)
    print(json.dumps({
        "fixture_version": result["fixture_version"],
        "claim_status": result["study"]["claim_status"],
        "family_count": result["study"]["family_count"],
        "parquet_query_count": result["parquet_query_count"],
        "candidate_count": result["screen_summary"]["candidate_count"],
        "paper_review_eligible_count": result["screen_summary"]["eligible_candidate_count"],
        "real_data_gate": result["real_data_gate"],
        "output_dir": str(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
