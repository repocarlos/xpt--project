"""Integration checks for the explicitly synthetic Weather demonstration."""

from __future__ import annotations

import tempfile
import unittest
import json
from pathlib import Path

import duckdb

from weather.research.synthetic_demo import build_synthetic_workflow


class SyntheticDemoTests(unittest.TestCase):
    def test_end_to_end_outputs_are_synthetic_and_real_gates_stay_pending(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = build_synthetic_workflow(temporary)

            self.assertEqual(result["fixture_status"], "synthetic")
            self.assertEqual(result["study"]["claim_status"], "synthetic")
            self.assertEqual(result["study"]["family_count"], 3)
            self.assertEqual(result["real_data_gate"], "pending_source_specific_approval_and_scope")
            self.assertFalse(result["raw_provider_data_collected"])
            self.assertFalse(result["real_source_approval_recorded"])
            self.assertFalse(result["real_reviewer_recorded"])
            self.assertEqual(result["real_cohort_selection_decision"], "pending")
            self.assertEqual(result["selection_validation_errors"], [])
            self.assertEqual(result["handoff_validation_errors"], [])
            self.assertEqual(result["alignment_summary"]["rejected_pairs"], 0)
            self.assertEqual(result["parquet_query_count"], result["manifest"]["row_count"])
            self.assertEqual(result["screen_summary"]["candidate_count"], 3)
            self.assertFalse(any(row["live_execution"] for row in result["screen_results"]))
            dashboard = result["dashboard_record"]
            self.assertEqual(dashboard["schema_version"], "1.0.0")
            self.assertEqual(dashboard["study_type"], "weather_probability_comparison")
            self.assertEqual(dashboard["evidence_status"], "descriptive")
            self.assertEqual(
                set(dashboard),
                {
                    "schema_version", "study_id", "study_type", "sector", "title", "research_question",
                    "example_notice", "contract_scope", "data_coverage", "method", "findings", "uncertainty",
                    "limitations", "evidence_status", "updated_at", "sources", "reproducibility", "domain",
                },
            )
            self.assertIn("SYNTHETIC PREVIEW ONLY", dashboard["example_notice"])
            self.assertEqual(len(dashboard["domain"]["market_probabilities"]), 72)
            self.assertEqual(len(dashboard["domain"]["forecast_probabilities"]), 144)
            self.assertEqual(result["dashboard_chart_row_count"], 144)
            self.assertTrue(all("synthetic" in metric["definition"].lower() for metric in dashboard["findings"]["metrics"]))
            self.assertEqual(
                set(dashboard["domain"]["market_probabilities"][0]),
                {"market_id", "outcome", "yes_bid", "yes_ask", "midpoint", "quote_time"},
            )
            self.assertEqual(
                set(dashboard["domain"]["forecast_probabilities"][0]),
                {"model", "issued_at", "valid_time", "outcome", "probability"},
            )
            self.assertTrue(all(
                metric["metric"] in {"brier_score", "log_loss"}
                for metric in dashboard["domain"]["calibration"]
            ))

            for family in result["study"]["families"]:
                self.assertEqual(family["claim_status"], "synthetic")
                self.assertEqual(family["calibration_status"], "scored")
                self.assertEqual(family["calibration"]["event_count"], 5)
            for row in result["coverage"]:
                self.assertEqual(row["fixture_status"], "synthetic")
                self.assertEqual(row["family_readiness"], "not_assessed")

            parquet_path = Path(temporary) / "weather-synthetic-fixture.parquet"
            queried_count = duckdb.connect(":memory:").execute(
                "SELECT count(*) FROM read_parquet(?)", [str(parquet_path)]
            ).fetchone()[0]
            self.assertEqual(queried_count, 432)
            self.assertTrue((Path(temporary) / "synthetic-study.json").is_file())
            self.assertTrue((Path(temporary) / "synthetic-handoff.json").is_file())
            preview = Path(temporary) / "weather-dashboard-preview.html"
            self.assertTrue(preview.is_file())
            html = preview.read_text(encoding="utf-8")
            self.assertIn("SYNTHETIC PREVIEW ONLY", html)
            self.assertIn("Market Yes midpoint", html)
            self.assertIn("Forecast probability", html)
            self.assertIn("weather-dashboard-record.json", html)
            chart_data = json.loads((Path(temporary) / "weather-dashboard-chart.json").read_text(encoding="utf-8"))
            self.assertEqual(chart_data["fixture_status"], "synthetic")
            self.assertTrue(all(row["claim_status"] == "synthetic" for row in chart_data["rows"]))

    def test_seed_produces_same_normalized_manifest(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            one = build_synthetic_workflow(first, seed=17)
            two = build_synthetic_workflow(second, seed=17)
            self.assertEqual(one["manifest"]["sha256"], two["manifest"]["sha256"])


if __name__ == "__main__":
    unittest.main()
