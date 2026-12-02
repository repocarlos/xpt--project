import unittest
from datetime import date, timedelta

from cross_venue.validation import (
    event_temporal_split,
    lead_lag_diagnostics,
    score_resolved_events,
    sensitivity_analysis,
    summarize_gap_persistence,
)


def synthetic_events(group_count=12, rows_per_group=2):
    start = date(2026, 1, 1)
    rows = []
    for index in range(group_count):
        resolved = (start + timedelta(days=index)).isoformat() + "T12:00:00Z"
        outcome = index % 2
        for contract in range(rows_per_group):
            rows.append({
                "record_origin": "synthetic_fixture",
                "match_status": "matched",
                "event_group_id": f"event-{index:02d}",
                "contract_id": f"contract-{index:02d}-{contract}",
                "resolved_at_utc": resolved,
                "outcome": outcome,
                "p_polymarket": 0.65 if outcome else 0.35,
                "p_kalshi": 0.55 if outcome else 0.45,
            })
    return rows


class OutcomeValidationTests(unittest.TestCase):
    def test_temporal_split_keeps_correlated_rows_in_one_partition(self):
        split = event_temporal_split(synthetic_events(8, 3), test_fraction=0.25)
        train_groups = {row["event_group_id"] for row in split["train"]}
        test_groups = {row["event_group_id"] for row in split["test"]}
        self.assertFalse(train_groups & test_groups)
        self.assertEqual(len(split["test_event_groups"]), 2)
        self.assertTrue(all(len([r for r in split["test"] if r["event_group_id"] == g]) == 3 for g in test_groups))

    def test_scores_report_groups_uncertainty_and_synthetic_status(self):
        result = score_resolved_events(synthetic_events())
        self.assertEqual(result["status"], "synthetic_demonstration_only")
        self.assertEqual(result["train_event_groups"], 9)
        self.assertEqual(result["test_event_groups"], 3)
        self.assertEqual(result["test_records"], 6)
        self.assertFalse(result["event_group_overlap"])
        self.assertFalse(result["sample_adequate"])
        self.assertEqual(len(result["difference_95pct_normal_interval"]), 2)
        self.assertLess(result["mean_test_brier"]["polymarket"], result["mean_test_brier"]["kalshi"])

    def test_too_few_event_groups_is_not_scored_as_validation(self):
        result = score_resolved_events(synthetic_events(1), minimum_test_event_groups=1)
        self.assertEqual(result["status"], "insufficient_event_groups")

    def test_unapproved_observed_outcomes_are_rejected(self):
        row = synthetic_events(2, 1)[0]
        row["record_origin"] = "observed_authorized"
        row["source_use_status"] = {"internal_research": "approved", "raw_storage": "unresolved", "derivation": "approved", "team_sharing": "approved"}
        with self.assertRaisesRegex(ValueError, "lacks approval"):
            score_resolved_events([row])

    def test_persistence_reports_threshold_and_sample_status(self):
        rows = [
            {"record_origin": "synthetic_fixture", "observed_at_utc": "2026-12-01T12:00:00Z", "signed_mid_gap": 0.02},
            {"record_origin": "synthetic_fixture", "observed_at_utc": "2026-12-01T12:00:30Z", "signed_mid_gap": 0.01},
        ]
        result = summarize_gap_persistence(rows, minimum_absolute_gap=0.015)
        self.assertEqual(result["status"], "insufficient_sample")
        self.assertEqual(result["fraction_above_threshold"], 0.5)
        self.assertEqual(result["record_origin"], "synthetic_fixture")

    def test_lead_lag_refuses_small_sample(self):
        result = lead_lag_diagnostics([0.1, 0.2, 0.3], [0.1, 0.2, 0.3], minimum_observations=5)
        self.assertEqual(result["status"], "insufficient_sample")
        self.assertIsNone(result["leading_venue_claim"])

    def test_sensitivity_reports_included_and_excluded_rows(self):
        rows = synthetic_events(12, 1)
        for index, row in enumerate(rows):
            row["time_skew_seconds"] = 1 if index < 9 else 10
            row["quality_flags"] = ["stale"] if index == 0 else []
        result = sensitivity_analysis(rows, max_skew_seconds=[2, 20], excluded_quality_flags=[(), ("stale",)])
        self.assertEqual(result["status"], "synthetic_demonstration_only")
        self.assertEqual(len(result["scenarios"]), 4)
        self.assertEqual(result["scenarios"][0]["included_records"], 9)
        self.assertEqual(result["scenarios"][1]["included_records"], 8)
        self.assertEqual(result["scenarios"][2]["included_records"], 12)


if __name__ == "__main__":
    unittest.main()
