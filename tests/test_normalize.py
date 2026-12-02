import json
import unittest
from pathlib import Path

from cross_venue.normalize import normalize_quotes


ROOT = Path(__file__).resolve().parents[1]
PAIR = {
    "match_status": "matched",
    "market_ids": {"polymarket": "fixture-poly-001", "kalshi": "fixture-kalshi-001"},
    "rule_versions": {"polymarket": "synthetic-v1", "kalshi": "synthetic-v1"},
    "target_outcome": {"polymarket": "yes", "kalshi": "yes"},
}


def load_fixture():
    path = ROOT / "cross_venue" / "fixtures" / "paired_quotes.synthetic.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class NormalizeTests(unittest.TestCase):
    def test_fixture_is_synchronized_and_remains_synthetic(self):
        result = normalize_quotes(load_fixture(), {"fixture-pair-001": PAIR}, max_skew_seconds=5)
        self.assertEqual(result["coverage"]["input_observations"], 4)
        self.assertEqual(result["coverage"]["normalized_pairs"], 2)
        self.assertEqual(result["coverage"]["excluded_observations"], 0)
        self.assertTrue(all(row["record_origin"] == "synthetic_fixture" for row in result["pairs"]))
        self.assertEqual(result["pairs"][0]["time_skew_seconds"], 3)

    def test_complement_orientation_swaps_bid_and_ask(self):
        rows = load_fixture()[:2]
        pair = {**PAIR, "target_outcome": {"polymarket": "yes", "kalshi": "no"}}
        result = normalize_quotes(rows, {"fixture-pair-001": pair})
        self.assertEqual(result["pairs"][0]["kalshi_bid"], 0.5)
        self.assertEqual(result["pairs"][0]["kalshi_ask"], 0.52)

    def test_stale_skew_is_excluded_and_counted(self):
        rows = load_fixture()[:2]
        result = normalize_quotes(rows, {"fixture-pair-001": PAIR}, max_skew_seconds=1)
        self.assertEqual(result["coverage"]["normalized_pairs"], 0)
        self.assertEqual(result["coverage"]["exclusions_by_reason"]["timestamp_skew"], 1)
        self.assertEqual(result["coverage"]["exclusions_by_reason"]["unpaired_kalshi_observation"], 1)

    def test_rule_mismatch_is_rejected(self):
        rows = load_fixture()[:2]
        rows[0]["rule_version"] = "other-version"
        result = normalize_quotes(rows, {"fixture-pair-001": PAIR})
        self.assertEqual(result["coverage"]["exclusions_by_reason"]["rule_version_mismatch"], 1)

    def test_observed_record_requires_all_analysis_uses(self):
        rows = load_fixture()[:2]
        rows[0]["record_origin"] = "observed_authorized"
        rows[0]["source_use_status"]["raw_storage"] = "unresolved"
        result = normalize_quotes(rows, {"fixture-pair-001": PAIR})
        self.assertEqual(result["coverage"]["exclusions_by_reason"]["source_use_not_approved"], 1)

    def test_one_sided_quote_is_kept_with_quality_flag(self):
        rows = load_fixture()[:2]
        rows[0]["ask_probability"] = None
        result = normalize_quotes(rows, {"fixture-pair-001": PAIR})
        self.assertIn("polymarket_one_sided_quote", result["pairs"][0]["quality_flags"])
        self.assertEqual(result["coverage"]["quality_flag_counts"]["polymarket_one_sided_quote"], 1)


if __name__ == "__main__":
    unittest.main()
