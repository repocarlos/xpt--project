import json
import shutil
import tempfile
import unittest
from pathlib import Path

from weather.research.full_synthetic_study import build_full_synthetic_study


class FullSyntheticStudyTests(unittest.TestCase):
    def test_full_2024_2025_fixture_generates_synthetic_only_study_outputs(self):
        repository_root = Path(__file__).resolve().parents[3]
        fixture = repository_root / "weather/research/fixtures/synthetic_weather_timeseries.parquet"
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report"
            report = build_full_synthetic_study(fixture, output)

            self.assertEqual("synthetic", report["claim_status"])
            self.assertEqual(350880, report["fixture"]["row_count"])
            self.assertEqual(29240, report["fixture"]["event_count"])
            self.assertEqual(10, report["fixture"]["city_count"])
            self.assertEqual([2024, 2025], report["fixture"]["years"])
            self.assertFalse(report["fixture"]["source_approval_claimed"])
            self.assertFalse(report["fixture"]["live_execution_eligible"])

            cohorts = (output / "cohort-register.csv").read_text().splitlines()
            self.assertEqual(41, len(cohorts))
            coverage = (output / "coverage-by-cohort.csv").read_text().splitlines()
            self.assertEqual(41, len(coverage))
            calibration = (output / "calibration-holdout-by-cohort-model-lead.csv").read_text().splitlines()
            self.assertEqual(481, len(calibration))
            self.assertEqual(480, report["calibration_summary"]["group_count"])
            self.assertEqual(0, report["paper_screen"]["eligible_for_paper_review"])
            self.assertEqual(480, report["paper_screen"]["sample_count"])
            self.assertIn("source_use_unapproved", report["paper_screen"]["rejection_reasons"])
            self.assertIn("displayed_ask_size_missing", report["paper_screen"]["rejection_reasons"])
            self.assertEqual(40, report["cohort_selection_validation"]["cohort_count"])
            self.assertEqual("pending", report["cohort_selection_validation"]["real_cohort_selection_decision"])
            self.assertEqual(40, report["settlement_validation"]["fixture_mapping_count"])
            self.assertEqual(0, report["settlement_validation"]["outcome_join_eligible_count"])
            self.assertEqual(4, report["coverage_helper_validation"]["family_count"])
            self.assertFalse(report["source_use_boundary"]["source_approval_claimed"])
            self.assertEqual([], report["source_use_boundary"]["external_sources_used"])
            self.assertEqual([], report["handoff_validation_errors"])
            self.assertTrue((output / "dashboard-preview.html").is_file())

            saved = json.loads((output / "synthetic-study-report.json").read_text())
            self.assertEqual("synthetic_fixture", saved["evidence_class"])
            self.assertIn("SYNTHETIC ONLY", saved["synthetic_only_notice"])

    def test_checksum_mismatch_fails_before_analysis(self):
        repository_root = Path(__file__).resolve().parents[3]
        fixture = repository_root / "weather/research/fixtures/synthetic_weather_timeseries.parquet"
        original_manifest = json.loads(fixture.with_name("synthetic_weather_manifest.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            isolated_fixture = Path(tmp) / fixture.name
            shutil.copy2(fixture, isolated_fixture)
            (isolated_fixture.parent / "synthetic_weather_manifest.json").write_text(
                json.dumps(dict(original_manifest, sha256="0" * 64))
            )
            with self.assertRaisesRegex(ValueError, "checksum"):
                build_full_synthetic_study(isolated_fixture, Path(tmp) / "report")


if __name__ == "__main__":
    unittest.main()
