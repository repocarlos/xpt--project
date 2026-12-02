import json
import unittest
from pathlib import Path

from cross_venue.gaps import compute_gap_metrics, rank_by_absolute_mid_gap
from cross_venue.normalize import normalize_quotes


ROOT = Path(__file__).resolve().parents[1]
PAIR = {
    "match_status": "matched",
    "market_ids": {"polymarket": "fixture-poly-001", "kalshi": "fixture-kalshi-001"},
    "rule_versions": {"polymarket": "synthetic-v1", "kalshi": "synthetic-v1"},
    "target_outcome": {"polymarket": "yes", "kalshi": "yes"},
}


def first_normalized_pair():
    path = ROOT / "cross_venue" / "fixtures" / "paired_quotes.synthetic.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    return normalize_quotes(rows[:2], {"fixture-pair-001": PAIR})["pairs"][0]


class GapMetricTests(unittest.TestCase):
    def test_signed_absolute_spread_and_gross_margins(self):
        metrics = compute_gap_metrics(first_normalized_pair())
        self.assertAlmostEqual(metrics["signed_mid_gap"], 0.03)
        self.assertAlmostEqual(metrics["absolute_mid_gap"], 0.03)
        self.assertAlmostEqual(metrics["polymarket_spread"], 0.02)
        self.assertAlmostEqual(metrics["kalshi_spread"], 0.02)
        self.assertAlmostEqual(metrics["gross_margin_buy_polymarket_sell_kalshi"], -0.05)
        self.assertAlmostEqual(metrics["gross_margin_buy_kalshi_sell_polymarket"], 0.01)
        self.assertAlmostEqual(metrics["min_visible_top_of_book_size"], 80)

    def test_quote_age_and_unassessed_staleness(self):
        pair = first_normalized_pair()
        assessed = compute_gap_metrics(pair, as_of_utc="2026-12-01T12:00:10Z", max_quote_age_seconds=8)
        self.assertIn("polymarket_stale", assessed["quality_flags"])
        self.assertNotIn("kalshi_stale", assessed["quality_flags"])
        unassessed = compute_gap_metrics(pair)
        self.assertIn("staleness_unassessed", unassessed["quality_flags"])

    def test_missing_side_does_not_become_mid_or_both_margin(self):
        pair = first_normalized_pair()
        pair["polymarket_ask"] = None
        metrics = compute_gap_metrics(pair)
        self.assertIsNone(metrics["polymarket_mid"])
        self.assertIsNone(metrics["signed_mid_gap"])
        self.assertIsNone(metrics["gross_margin_buy_polymarket_sell_kalshi"])
        self.assertIsNotNone(metrics["gross_margin_buy_kalshi_sell_polymarket"])

    def test_rank_exposes_absolute_gap_without_hiding_liquidity_flags(self):
        rows = [compute_gap_metrics(first_normalized_pair())]
        ranked = rank_by_absolute_mid_gap(rows)
        self.assertEqual(ranked[0]["pair_id"], "fixture-pair-001")
        self.assertIn("staleness_unassessed", ranked[0]["quality_flags"])
        self.assertEqual(ranked[0]["label"], "synthetic demonstration only")


if __name__ == "__main__":
    unittest.main()
