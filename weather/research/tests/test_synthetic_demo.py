"""Integration checks for the explicitly synthetic Weather demonstration."""

from __future__ import annotations

import tempfile
import unittest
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

    def test_seed_produces_same_normalized_manifest(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            one = build_synthetic_workflow(first, seed=17)
            two = build_synthetic_workflow(second, seed=17)
            self.assertEqual(one["manifest"]["sha256"], two["manifest"]["sha256"])


if __name__ == "__main__":
    unittest.main()
