"""Summarize the full 2024–2025 synthetic Weather fixture for rehearsal.

This report generator reads only the deterministic synthetic Parquet fixture.
It is deliberately not an adapter for market or provider data. Every generated
output is labelled synthetic and cannot support real-world source coverage,
forecast skill, settlement validity, or tradeability claims.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping

import duckdb

from weather.research.alignment import align_forecast
from weather.research.cohort_selection import validate_selection
from weather.research.coverage import build_coverage_report
from weather.research.handoff import validate_handoff
from weather.research.screen import screen_candidate
from weather.research.settlement import outcome_join_eligible, validate_mapping


SYNTHETIC_ONLY_NOTICE = (
    "SYNTHETIC ONLY — generated values, quotes, forecasts, outcomes, rules, and cohorts. "
    "Not observed weather, venue data, source coverage, calibrated skill, or a tradeable signal."
)
SCREEN_POLICY = {
    "minimum_calibration_events": 100,
    "maximum_log_loss": 0.693,
    "maximum_spread": 0.10,
    "maximum_quote_age_seconds": 600,
    "minimum_net_edge": 0.02,
    "fill_assumption": "No fill asserted; fixture quote is synthetic and lacks displayed size.",
}


def build_full_synthetic_study(fixture_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    """Create cohort, settlement, coverage, alignment, baseline, calibration,
    screen, storage, and handoff outputs from the full fixture.
    """
    source = Path(fixture_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    manifest_path = source.with_name("synthetic_weather_manifest.json")
    manifest = json.loads(manifest_path.read_text())
    fixture_sha256 = _sha256(source)
    if manifest.get("sha256") != fixture_sha256:
        raise ValueError("Parquet checksum does not match the fixture manifest")
    if manifest.get("fixture_status") != "synthetic" or manifest.get("source_approval_claimed") is not False:
        raise ValueError("input must be the explicitly synthetic, unapproved weather fixture")

    connection = duckdb.connect(database=":memory:")
    connection.read_parquet(str(source)).create_view("fixture")
    _validate_fixture(connection, manifest)

    cohort_rows = _query_dicts(connection, """
        SELECT family, city_id, city, state, us_region, timezone,
               min(right(event_id, 10)) AS event_date_start,
               max(right(event_id, 10)) AS event_date_end,
               count(DISTINCT event_id) AS synthetic_event_count,
               count(*) AS synthetic_forecast_snapshot_rows,
               count(DISTINCT forecast_model) AS synthetic_model_count,
               count(DISTINCT forecast_lead_hours) AS synthetic_lead_count,
               'synthetic_demo_candidate' AS fixture_cohort_status,
               'pending_real_source_and_cohort_review' AS real_research_status
        FROM fixture
        GROUP BY family, city_id, city, state, us_region, timezone
        ORDER BY family, city_id
    """)
    coverage_rows = _query_dicts(connection, """
        SELECT family, city_id, city, state, us_region, timezone,
               min(right(event_id, 10)) AS event_date_start,
               max(right(event_id, 10)) AS event_date_end,
               count(*) AS forecast_snapshot_rows,
               count(DISTINCT event_id) AS event_count,
               count(DISTINCT event_id || '|' || decision_at_utc) AS decision_snapshot_count,
               count(DISTINCT forecast_model) AS model_count,
               count(DISTINCT forecast_lead_hours) AS lead_count,
               count(DISTINCT CASE WHEN yes_bid IS NOT NULL AND yes_ask IS NOT NULL
                                   THEN event_id || '|' || decision_at_utc END) AS quote_complete_snapshots,
               count(DISTINCT CASE WHEN synthetic_outcome IS NOT NULL THEN event_id END) AS outcome_events,
               count(*) FILTER (WHERE alignment_expected_eligible) AS expected_aligned_rows,
               count(*) FILTER (WHERE synthetic_case = 'lookahead_negative_control') AS lookahead_negative_rows,
               count(*) FILTER (WHERE synthetic_case = 'unit_mismatch_negative_control') AS unit_mismatch_rows,
               count(*) FILTER (WHERE synthetic_case = 'timezone_mismatch_negative_control') AS timezone_mismatch_rows,
               count(*) FILTER (WHERE synthetic_case = 'missing_quote_negative_control') AS missing_quote_rows,
               count(*) FILTER (WHERE synthetic_case = 'stale_quote_negative_control') AS stale_quote_rows,
               count(*) FILTER (WHERE quote_age_seconds > 600) AS stale_by_age_rows,
               'synthetic_fixture_only' AS evidence_class
        FROM fixture
        GROUP BY family, city_id, city, state, us_region, timezone
        ORDER BY family, city_id
    """)
    year_rows = _query_dicts(connection, """
        SELECT family, city_id, city, year,
               count(DISTINCT event_id) AS synthetic_event_count,
               count(*) AS synthetic_forecast_snapshot_rows,
               'synthetic_fixture_only' AS evidence_class
        FROM fixture
        GROUP BY family, city_id, city, year
        ORDER BY family, city_id, year
    """)
    alignment_rows = _query_dicts(connection, """
        SELECT family, city_id, city, forecast_model,
               count(*) AS candidate_forecast_rows,
               count(*) FILTER (WHERE alignment_expected_eligible) AS expected_aligned_rows,
               count(*) FILTER (WHERE NOT alignment_expected_eligible) AS expected_rejected_rows,
               count(*) FILTER (WHERE synthetic_case = 'lookahead_negative_control') AS lookahead_negative_rows,
               count(*) FILTER (WHERE synthetic_case = 'unit_mismatch_negative_control') AS unit_mismatch_rows,
               count(*) FILTER (WHERE synthetic_case = 'timezone_mismatch_negative_control') AS timezone_mismatch_rows,
               'synthetic_fixture_only' AS evidence_class
        FROM fixture
        GROUP BY family, city_id, city, forecast_model
        ORDER BY family, city_id, forecast_model
    """)
    baseline_rows = _query_dicts(connection, """
        SELECT family, city_id, city, year, forecast_model, forecast_lead_hours,
               count(*) AS all_rows,
               count(*) FILTER (WHERE alignment_expected_eligible
                                   AND yes_bid IS NOT NULL AND yes_ask IS NOT NULL
                                   AND quote_age_seconds <= 600) AS aligned_fresh_quote_rows,
               avg(forecast_probability) FILTER (WHERE alignment_expected_eligible
                                   AND yes_bid IS NOT NULL AND yes_ask IS NOT NULL
                                   AND quote_age_seconds <= 600) AS mean_synthetic_forecast_probability,
               avg((yes_bid + yes_ask) / 2) FILTER (WHERE alignment_expected_eligible
                                   AND yes_bid IS NOT NULL AND yes_ask IS NOT NULL
                                   AND quote_age_seconds <= 600) AS mean_synthetic_yes_midpoint,
               avg(forecast_probability - (yes_bid + yes_ask) / 2)
                   FILTER (WHERE alignment_expected_eligible
                                   AND yes_bid IS NOT NULL AND yes_ask IS NOT NULL
                                   AND quote_age_seconds <= 600) AS mean_synthetic_gap_vs_midpoint,
               avg(yes_ask - yes_bid) FILTER (WHERE yes_bid IS NOT NULL AND yes_ask IS NOT NULL) AS mean_synthetic_spread,
               'descriptive_synthetic_comparison_not_signal' AS interpretation
        FROM fixture
        GROUP BY family, city_id, city, year, forecast_model, forecast_lead_hours
        ORDER BY family, city_id, year, forecast_model, forecast_lead_hours
    """)
    calibration_rows = _query_dicts(connection, """
        WITH aligned AS (
            SELECT *, right(event_id, 10) AS event_date,
                   row_number() OVER (
                       PARTITION BY family, city_id, forecast_model, forecast_lead_hours
                       ORDER BY right(event_id, 10), event_id
                   ) AS event_rank,
                   count(*) OVER (
                       PARTITION BY family, city_id, forecast_model, forecast_lead_hours
                   ) AS aligned_event_count
            FROM fixture
            WHERE alignment_expected_eligible
        ), holdout AS (
            SELECT * FROM aligned
            WHERE event_rank > aligned_event_count - ceil(aligned_event_count * 0.20)
        )
        SELECT family, city_id, city, forecast_model, forecast_lead_hours,
               count(DISTINCT event_id) AS synthetic_holdout_event_count,
               min(event_date) AS holdout_start,
               max(event_date) AS holdout_end,
               avg(pow(forecast_probability - synthetic_outcome, 2)) AS synthetic_brier_score,
               avg(-(synthetic_outcome * ln(greatest(forecast_probability, 1e-15))
                     + (1 - synthetic_outcome) * ln(greatest(1 - forecast_probability, 1e-15))))
                   AS synthetic_log_loss,
               avg(forecast_probability) AS mean_synthetic_probability,
               avg(synthetic_outcome) AS mean_generated_outcome_rate,
               'synthetic_method_rehearsal_only' AS interpretation
        FROM holdout
        GROUP BY family, city_id, city, forecast_model, forecast_lead_hours
        ORDER BY family, city_id, forecast_model, forecast_lead_hours
    """)
    alignment_examples, alignment_example_summary = _validate_alignment_examples(connection)
    screen_rows = _screen_examples(connection, calibration_rows)
    screen_reason_counts = Counter(
        reason for row in screen_rows for reason in row["reasons"].split(";") if reason
    )

    family_definitions = manifest["family_definitions"]
    settlement_rows = []
    for cohort in cohort_rows:
        definition = family_definitions[cohort["family"]]
        settlement_rows.append({
            "family": cohort["family"],
            "city_id": cohort["city_id"],
            "city": cohort["city"],
            "state": cohort["state"],
            "timezone": cohort["timezone"],
            "variable": definition["variable"],
            "unit": definition["unit"],
            "threshold": definition["threshold"],
            "threshold_operator": definition["threshold_operator"],
            "synthetic_settlement_rule": (
                f"synthetic_outcome = 1 when synthetic_observed_value "
                f"{definition['threshold_operator']} {definition['threshold']} {definition['unit']}"
            ),
            "mapping_status": "fixture_rule_only_not_real_settlement_verification",
            "resolution_authority": "generated_fixture",
            "independent_reviewer": "not_applicable_to_synthetic_fixture",
        })

    cohort_validation = _validate_synthetic_cohorts(cohort_rows)
    settlement_validation = _validate_synthetic_mappings(cohort_rows, family_definitions)
    coverage_validation = _validate_synthetic_coverage(coverage_rows, manifest)
    source_boundary = {
        "fixture_status": "synthetic",
        "fixture_source": "repository-generated offline fixture; no external data provider",
        "external_sources_used": [],
        "source_approval_claimed": False,
        "raw_provider_rows_inspected": False,
        "live_source_collection_allowed": False,
        "second_human_reviewer": "not_applicable_to_synthetic_fixture; required before real raw-source inspection",
        "synthetic_uses": ["pipeline/schema testing", "synthetic analytical demonstrations", "internal dashboard preview"],
        "real_source_status": "blocked_pending_source_specific_terms_and_authorized_review",
        "limitations": [
            "Synthetic fixture use does not authorize any provider source.",
            "Retail-facing production display of actual data remains outside this fixture-only scope.",
        ],
    }

    file_bytes = source.stat().st_size
    storage = {
        "fixture_status": "synthetic",
        "data_file": source.name,
        "row_count": manifest["row_count"],
        "event_count": manifest["event_count"],
        "city_count": manifest["city_count"],
        "family_count": len(manifest["family_definitions"]),
        "years": manifest["years"],
        "byte_count": file_bytes,
        "sha256": fixture_sha256,
        "portable_format": "Parquet",
        "duckdb_query_verified": True,
        "retention_policy": "repository fixture; synthetic only; no provider retention terms apply",
        "external_or_live_data": False,
    }
    _write_json(destination / "storage-validation.json", storage)
    _write_csv(destination / "cohort-register.csv", cohort_rows)
    _write_csv(destination / "coverage-by-cohort.csv", coverage_rows)
    _write_csv(destination / "coverage-by-year.csv", year_rows)
    _write_csv(destination / "settlement-mappings.csv", settlement_rows)
    _write_csv(destination / "forecast-alignment-by-cohort-model.csv", alignment_rows)
    _write_json(destination / "alignment-helper-examples.json", alignment_example_summary | {"examples": alignment_examples})
    _write_csv(destination / "baseline-by-cohort-model-lead-year.csv", baseline_rows)
    _write_csv(destination / "calibration-holdout-by-cohort-model-lead.csv", calibration_rows)
    _write_csv(destination / "paper-screen-examples.csv", screen_rows)
    _write_json(destination / "cohort-selection-validation.json", cohort_validation)
    _write_json(destination / "settlement-validation.json", settlement_validation)
    _write_json(destination / "coverage-helper-validation.json", coverage_validation)
    _write_json(destination / "source-use-boundary.json", source_boundary)

    handoff = {
        "question": "Can the weather research pipeline process multi-family, multi-city events and produce clearly labelled synthetic dashboard summaries?",
        "period": "2024-01-01 through 2025-12-31 (simulated event dates)",
        "family_scopes": [
            {"family": family, "status": "selected", "scope_note": "synthetic fixture demonstration only"}
            for family in sorted(family_definitions)
        ],
        "settlement": {"status": "synthetic_rules_only", "mapping_count": len(settlement_rows)},
        "coverage": {"status": "synthetic_fixture_summary", "cohort_count": len(cohort_rows), "row_count": manifest["row_count"]},
        "comparisons": [{
            "evidence_class": "model_estimate",
            "claim_status": "synthetic",
            "source_use_status": "synthetic_fixture",
            "note": "Aggregated forecast and quote fields are simulated; no market comparison is claimed.",
        }],
        "uncertainty": {"status": "not_empirical", "note": "The generator uses hand-authored synthetic scenarios and outcomes."},
        "costs": {"status": "not_estimated", "note": "No venue fees or executable depth are represented."},
        "storage": storage,
        "limitations": list(manifest["limitations"]) + [
            "Forecast probabilities are generated conditional on synthetic outcomes; holdout scores are a software rehearsal, not out-of-sample skill evidence.",
            "The two calendar years are selected fixture years, not a rolling current two-year real-data window.",
            "Synthetic displayed size and provider fee schedules are absent, so no candidate can be treated as executable.",
        ],
        "deferred_families": [
            {"family": family, "evidence_needed": "A source-supported event catalog, settlement mapping, and forecast/coverage data before a real study."}
            for family in ("heatwave", "cold_snap", "tropical_cyclone", "flood_drought", "seasonal_climate", "cross_location")
        ],
        "reproducibility_refs": ["weather/research/full_synthetic_study.py", "weather/research/fixtures/synthetic_weather_manifest.json"],
        "recommendation": "revise",
        "source_use_status": "synthetic_fixture_only",
    }
    handoff_errors = validate_handoff(handoff)
    if handoff_errors:
        raise AssertionError(f"synthetic handoff failed validation: {handoff_errors}")

    result = {
        "title": "Weather full fixture study report — synthetic only",
        "claim_status": "synthetic",
        "evidence_class": "synthetic_fixture",
        "synthetic_only_notice": SYNTHETIC_ONLY_NOTICE,
        "fixture": {
            "data_file": source.name,
            "manifest_file": manifest_path.name,
            "sha256": fixture_sha256,
            "row_count": manifest["row_count"],
            "event_count": manifest["event_count"],
            "city_count": manifest["city_count"],
            "family_count": len(family_definitions),
            "years": manifest["years"],
            "live_source_used": False,
            "source_approval_claimed": False,
            "live_execution_eligible": False,
        },
        "outputs": {
            "cohort_register": "cohort-register.csv",
            "settlement_mappings": "settlement-mappings.csv",
            "coverage_by_cohort": "coverage-by-cohort.csv",
            "coverage_by_year": "coverage-by-year.csv",
            "forecast_alignment": "forecast-alignment-by-cohort-model.csv",
            "alignment_helper_examples": "alignment-helper-examples.json",
            "baselines": "baseline-by-cohort-model-lead-year.csv",
            "calibration": "calibration-holdout-by-cohort-model-lead.csv",
            "paper_screen": "paper-screen-examples.csv",
            "storage_validation": "storage-validation.json",
            "cohort_selection_validation": "cohort-selection-validation.json",
            "settlement_validation": "settlement-validation.json",
            "coverage_helper_validation": "coverage-helper-validation.json",
            "source_use_boundary": "source-use-boundary.json",
        },
        "alignment_helper_summary": alignment_example_summary,
        "paper_screen": {
            "sample_count": len(screen_rows),
            "eligible_for_paper_review": sum(row["eligible_for_paper_review"] for row in screen_rows),
            "rejection_reasons": dict(sorted(screen_reason_counts.items())),
            "policy": SCREEN_POLICY,
            "interpretation": "synthetic failure-mode rehearsal only; no executable market quotes exist",
        },
        "cohort_selection_validation": cohort_validation,
        "settlement_validation": settlement_validation,
        "coverage_helper_validation": coverage_validation,
        "source_use_boundary": source_boundary,
        "calibration_summary": _summarize_calibration(calibration_rows),
        "handoff": handoff,
        "handoff_validation_errors": handoff_errors,
    }
    _write_json(destination / "synthetic-study-report.json", result)
    _write_html(destination / "dashboard-preview.html", result, cohort_rows, coverage_rows, calibration_rows, baseline_rows)
    connection.close()
    return result


def _validate_fixture(connection: duckdb.DuckDBPyConnection, manifest: Mapping[str, Any]) -> None:
    summary = connection.execute("""
        SELECT count(*) AS row_count,
               count(DISTINCT event_id) AS event_count,
               count(DISTINCT city_id) AS city_count,
               count(DISTINCT family) AS family_count,
               min(year) AS first_year, max(year) AS last_year,
               count(*) FILTER (WHERE fixture_status != 'synthetic'
                                 OR source_mode != 'synthetic'
                                 OR source_use_status != 'synthetic_fixture'
                                 OR is_empirical
                                 OR is_live_execution_eligible) AS mislabeled_rows
        FROM fixture
    """).fetchone()
    if summary != (manifest["row_count"], manifest["event_count"], manifest["city_count"],
                   len(manifest["family_definitions"]), 2024, 2025, 0):
        raise ValueError(f"fixture content disagrees with manifest or synthetic boundary: {summary}")
    bad_alignment = connection.execute("""
        SELECT count(*) FROM fixture
        WHERE alignment_expected_eligible != (
            try_cast(forecast_issued_at_utc AS TIMESTAMPTZ) <= try_cast(decision_at_utc AS TIMESTAMPTZ)
            AND forecast_unit = unit
            AND forecast_timezone = timezone
        )
    """).fetchone()[0]
    if bad_alignment:
        raise ValueError(f"{bad_alignment} alignment control flags disagree with their fixture fields")


def _validate_alignment_examples(connection: duckdb.DuckDBPyConnection) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = connection.execute("""
        SELECT * FROM fixture
        WHERE synthetic_case IN ('normal', 'lookahead_negative_control',
              'unit_mismatch_negative_control', 'timezone_mismatch_negative_control')
        QUALIFY row_number() OVER (PARTITION BY synthetic_case ORDER BY event_id) = 1
        ORDER BY synthetic_case
    """).fetchdf().to_dict(orient="records")
    examples = []
    for row in rows:
        forecast = {
            "issued_at": row["forecast_issued_at_utc"],
            "valid_start": row["valid_start_utc"],
            "valid_end": row["valid_end_utc"],
            "variable": row["variable"],
            "unit": row["forecast_unit"],
            "timezone": row["forecast_timezone"],
            "location_ref": row["location_ref"],
            "model": row["forecast_model"],
            "run_id": row["forecast_run_id"],
        }
        contract = {
            "decision_at": row["decision_at_utc"],
            "valid_start": row["valid_start_utc"],
            "valid_end": row["valid_end_utc"],
            "variable": row["variable"],
            "unit": row["unit"],
            "timezone": row["timezone"],
            "location_ref": row["location_ref"],
        }
        result = align_forecast(forecast, contract)
        if result["eligible"] is not bool(row["alignment_expected_eligible"]):
            raise AssertionError(f"alignment helper disagrees for synthetic case {row['synthetic_case']}")
        examples.append({
            "synthetic_case": row["synthetic_case"],
            "expected_eligible": bool(row["alignment_expected_eligible"]),
            "helper_eligible": result["eligible"],
            "reasons": result["reasons"],
        })
    if len(examples) != 4:
        raise AssertionError("fixture must provide all four alignment-control examples")
    return examples, {
        "candidate_count": len(examples),
        "matched_expected_flags": True,
        "scope": "four direct examples only; fixture-wide expected-flag consistency checked by DuckDB",
    }


def _validate_synthetic_cohorts(cohorts: list[Mapping[str, Any]]) -> dict[str, Any]:
    register = {
        "selection_decision": "pending",
        "cohorts": [
            {
                "cohort_id": f"synthetic-{row['family']}-{row['city_id']}",
                "family": row["family"],
                "status": "candidate",
                "decision_reason": "Fixture cohort only; real source permissions and evidence are not supplied.",
                "geography": f"{row['city']}, {row['state']} (synthetic label)",
                "event_horizon": "daily generated event",
                "source_use_status": "synthetic_fixture",
                "selection_evidence_ref": "synthetic://weather/fixture-manifest",
            }
            for row in cohorts
        ],
    }
    errors = validate_selection(register)
    if errors:
        raise AssertionError(f"synthetic candidate register failed validation: {errors}")
    return {
        "cohort_count": len(cohorts),
        "fixture_selection_status": "candidate_register_valid",
        "real_cohort_selection_decision": "pending",
        "errors": errors,
        "selected_real_cohorts": 0,
    }


def _validate_synthetic_mappings(
    cohorts: list[Mapping[str, Any]], definitions: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    errors = []
    join_eligible_count = 0
    for row in cohorts:
        definition = definitions[row["family"]]
        mapping = {
            "event_key": f"synthetic-{row['family']}-{row['city_id']}",
            "family": row["family"],
            "variable": definition["variable"],
            "unit": definition["unit"],
            "spatial_support_type": "station",
            "spatial_support_ref": f"fixture:us:{row['city_id']}",
            "timezone": row["timezone"],
            "valid_start": "2024-01-01T00:00:00Z",
            "valid_end": "2026-01-01T00:00:00Z",
            "resolution_authority": "generated fixture",
            "resolution_source": "offline hand-authored scenario rule",
            "settlement_rule": (
                f"synthetic outcome = 1 when value {definition['threshold_operator']} "
                f"{definition['threshold']} {definition['unit']}"
            ),
            "rule_version": "weather-synthetic-v2",
            "mapping_status": "provisional",
            "source_use_status": "synthetic_fixture",
        }
        mapping_errors = validate_mapping(mapping)
        if mapping_errors:
            errors.extend(f"{mapping['event_key']}: {error}" for error in mapping_errors)
        join_eligible_count += int(outcome_join_eligible(mapping))
    if errors or join_eligible_count:
        raise AssertionError(f"fixture mapping validation or gate failed: {errors}; eligible={join_eligible_count}")
    return {
        "fixture_mapping_count": len(cohorts),
        "mapping_metadata_valid": True,
        "real_mapping_status": "not_verified",
        "outcome_join_eligible_count": join_eligible_count,
        "errors": errors,
    }


def _validate_synthetic_coverage(
    rows: list[Mapping[str, Any]], manifest: Mapping[str, Any],
) -> dict[str, Any]:
    by_family: dict[str, dict[str, Any]] = {}
    for family in manifest["family_definitions"]:
        group = [row for row in rows if row["family"] == family]
        by_family[family] = {
            "family": family,
            "data_tier": "synthetic_fixture_rows",
            "expected_count": sum(int(row["forecast_snapshot_rows"]) for row in group),
            "observed_count": sum(int(row["forecast_snapshot_rows"]) for row in group),
            "forecast_vintage_count": sum(int(row["expected_aligned_rows"]) for row in group),
            "outcome_count": sum(int(row["outcome_events"]) for row in group),
            "quote_count": sum(int(row["quote_complete_snapshots"]) for row in group),
            "source_use_status": "synthetic_fixture",
            "approval_evidence_ref": None,
            "coverage_start": "2024-01-01",
            "coverage_end": "2025-12-31",
            "evidence_ref": "synthetic://weather/fixture-manifest",
            "estimated_bytes": None,
        }
    summary = build_coverage_report(list(by_family.values()))
    if len(summary) != len(by_family) or any(row["status"] != "blocked_on_rights" for row in summary):
        raise AssertionError("coverage helper must preserve synthetic fixture status without implying approval")
    return {
        "family_count": len(summary),
        "helper_reports": summary,
        "interpretation": "counts describe fixture completeness only; blocked_on_rights is retained for all real-source use",
    }


def _screen_examples(connection: duckdb.DuckDBPyConnection, calibration_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    calibration = {
        (row["family"], row["city_id"], row["forecast_model"], row["forecast_lead_hours"]): row
        for row in calibration_rows
    }
    candidates = connection.execute("""
        SELECT * FROM fixture
        QUALIFY row_number() OVER (
            PARTITION BY family, city_id, forecast_model, forecast_lead_hours
            ORDER BY event_id
        ) = 1
        ORDER BY family, city_id, forecast_model, forecast_lead_hours
    """).fetchdf().to_dict(orient="records")
    results = []
    for row in candidates:
        cal = calibration.get((row["family"], row["city_id"], row["forecast_model"], row["forecast_lead_hours"]))
        candidate = {
            "event_id": row["event_id"],
            "family": row["family"],
            "source_use_status": "synthetic_fixture",
            "source_use_evidence_ref": "synthetic://fixture-only/no-provider-approval",
            "mapping_status": "fixture_rule_only",
            "alignment_eligible": bool(row["alignment_expected_eligible"]),
            "calibration_status": "synthetic_only",
            "chronological_holdout": True,
            "calibration_evidence_ref": "synthetic://fixture-only/no-empirical-calibration",
            "calibration_event_count": cal["synthetic_holdout_event_count"] if cal else 0,
            "holdout_log_loss": cal["synthetic_log_loss"] if cal else None,
            "side": "buy_yes",
            "model_yes_probability": float(row["forecast_probability"]),
            "yes_ask": _maybe_float(row["yes_ask"]),
            "yes_ask_size": None,
            "quote_type": "simulated_top_of_book",
            "settlement_rule_ref": "synthetic://fixture-rule/no-real-settlement-source",
            "fee_per_unit": None,
            "spread": _maybe_float(row["spread"]),
            "decision_at": row["decision_at_utc"],
            "quote_at": row["quote_at_utc"],
            "held_out_outcome": int(row["synthetic_outcome"]),
        }
        screened = screen_candidate(candidate, SCREEN_POLICY)
        results.append({
            "event_id": screened["event_id"],
            "family": screened["family"],
            "forecast_model": screened["forecast_model"],
            "forecast_lead_hours": row["forecast_lead_hours"],
            "fixture_status": "synthetic",
            "eligible_for_paper_review": screened["eligible_for_paper_review"],
            "classification": screened["classification"],
            "reasons": ";".join(screened["reasons"]),
            "live_execution": False,
        })
    return results


def _summarize_calibration(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"group_count": 0, "holdout_events": 0, "brier_score_mean": None, "log_loss_mean": None}
    return {
        "group_count": len(rows),
        "mean_holdout_events_per_group": sum(int(row["synthetic_holdout_event_count"]) for row in rows) / len(rows),
        "brier_score_mean": sum(float(row["synthetic_brier_score"]) for row in rows) / len(rows),
        "log_loss_mean": sum(float(row["synthetic_log_loss"]) for row in rows) / len(rows),
        "interpretation": "synthetic_fixture_only_not_forecast_skill",
    }


def _query_dicts(connection: duckdb.DuckDBPyConnection, query: str) -> list[dict[str, Any]]:
    return connection.execute(query).fetchdf().to_dict(orient="records")


def _write_csv(path: Path, rows: list[Mapping[str, Any]]) -> None:
    if not rows:
        path.write_text("")
        return
    fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, content: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(content, indent=2, sort_keys=True, default=_json_default) + "\n", encoding="utf-8")


def _json_default(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"cannot serialize {type(value).__name__}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_html(path: Path, report: Mapping[str, Any], cohorts: list[Mapping[str, Any]],
                coverage: list[Mapping[str, Any]], calibration: list[Mapping[str, Any]],
                baselines: list[Mapping[str, Any]]) -> None:
    fixture = report["fixture"]
    top = (
        f"<p><b>{fixture['row_count']:,}</b> synthetic forecast/quote snapshots · "
        f"<b>{fixture['event_count']:,}</b> simulated events · {fixture['city_count']} U.S. city labels · "
        f"{fixture['family_count']} families · {fixture['years'][0]}–{fixture['years'][-1]}</p>"
    )
    coverage_table = _html_table(coverage, ["family", "city", "event_count", "forecast_snapshot_rows",
        "quote_complete_snapshots", "expected_aligned_rows", "stale_quote_rows", "missing_quote_rows"])
    calibration_table = _html_table(calibration, ["family", "city", "forecast_model", "forecast_lead_hours",
        "synthetic_holdout_event_count", "synthetic_brier_score", "synthetic_log_loss"])
    baseline_table = _html_table(baselines, ["family", "city", "year", "forecast_model", "forecast_lead_hours",
        "aligned_fresh_quote_rows", "mean_synthetic_forecast_probability", "mean_synthetic_yes_midpoint",
        "mean_synthetic_gap_vs_midpoint"])
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weather synthetic study 2024–2025</title><style>
body{{font:15px/1.5 system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#172033;background:#f8fafc}}
.warning{{background:#fff4d6;border:3px solid #d97706;padding:1rem;border-radius:8px;font-weight:700}}
section{{background:white;border:1px solid #cbd5e1;border-radius:8px;padding:1rem;margin:1rem 0;overflow:auto}}
table{{border-collapse:collapse;font-size:.82rem;white-space:nowrap}}th,td{{padding:.35rem .5rem;border-bottom:1px solid #e2e8f0;text-align:left}}
th{{position:sticky;top:0;background:#e2e8f0}}code{{overflow-wrap:anywhere}}
</style></head><body><h1>Weather multi-city study — synthetic fixture</h1>
<div class="warning">{html.escape(SYNTHETIC_ONLY_NOTICE)}</div>{top}
<p>These forecast probabilities are generated conditional on synthetic outcomes. Calibration values are deliberately only a software rehearsal. No source permission, real settlement, source coverage, or tradeability is established.</p>
<p>Scope is the calendar years 2024–2025 in the generated fixture. This is not a rolling current two-year real-data window. Real cohort selection and source-use status remain pending.</p>
<section><h2>Coverage by family and city</h2>{coverage_table}</section>
<section><h2>Chronological holdout diagnostics</h2><p>Last 20% of aligned synthetic events within each city/family/model/lead group; all event rows remain together. Not evidence of forecast skill.</p>{calibration_table}</section>
<section><h2>Market quote versus forecast baseline</h2><p>Gap = generated model probability minus generated Yes midpoint; descriptive synthetic comparison only.</p>{baseline_table}</section>
<section><h2>Reproduction</h2><p>Run from the repository root: <code>python3 -m weather.research.full_synthetic_study --output weather/research/reports/synthetic-2024-2025</code></p>
<p>Fixture checksum: <code>{html.escape(str(fixture['sha256']))}</code>. Sources used: none; the fixture is generated offline.</p></section>
</body></html>"""
    path.write_text(body, encoding="utf-8")


def _html_table(rows: Iterable[Mapping[str, Any]], columns: list[str]) -> str:
    result = ["<table><thead><tr>"]
    result.extend(f"<th>{html.escape(col)}</th>" for col in columns)
    result.append("</tr></thead><tbody>")
    for row in rows:
        result.append("<tr>")
        result.extend(f"<td>{html.escape(_display(row.get(col)))}</td>" for col in columns)
        result.append("</tr>")
    result.append("</tbody></table>")
    return "".join(result)


def _display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.4f}"
    if hasattr(value, "item"):
        value = value.item()
    return str(value)


def _maybe_float(value: Any) -> float | None:
    if value is None:
        return None
    numeric = float(value)
    return numeric if math.isfinite(numeric) else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default="weather/research/fixtures/synthetic_weather_timeseries.parquet")
    parser.add_argument("--output", default="weather/research/reports/synthetic-2024-2025")
    args = parser.parse_args()
    report = build_full_synthetic_study(args.fixture, args.output)
    print(json.dumps({
        "claim_status": report["claim_status"],
        "fixture": report["fixture"],
        "calibration_summary": report["calibration_summary"],
        "paper_screen": report["paper_screen"],
        "outputs": report["outputs"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
