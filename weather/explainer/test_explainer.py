"""Unit tests for the weather reading card. Run: python3 -m unittest weather.explainer.test_explainer"""
from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from weather.explainer import calibration
from weather.explainer.build_card import build
from weather.explainer.compare import compare, explanation_checks, headline, kalshi_taker_fee
from weather.explainer.contracts import KALSHI_NYC_HIGH, POLYMARKET_NYC_HIGH, same_underlying
from weather.explainer.fetch_kalshi import quote_at
from weather.explainer.forecast import NBMForecast, bin_probability, parse_bulletin
from weather.explainer.ladder import bin_from_kalshi, check_ladder, market_view

ROOT = Path(__file__).resolve().parents[1]


def market(ticker, kind, floor=None, cap=None, bid=0.0, ask=0.01, volume=1000):
    return {"ticker": ticker, "event_ticker": "KXHIGHNY-TEST", "strike_type": kind, "floor_strike": floor,
            "cap_strike": cap, "yes_bid_dollars": bid, "yes_ask_dollars": ask, "volume_24h_fp": volume,
            "rules_primary": "maximum temperature recorded at New York City (CLINYC)"}


def ladder(prices):
    """prices: list of (bid, ask) for <=59, 60-61, 62-63, 64-65, >=66."""
    specs = [("T60", "less", None, 60), ("B60.5", "between", 60, 61), ("B62.5", "between", 62, 63),
             ("B64.5", "between", 64, 65), ("T65", "greater", 65, None)]
    return [bin_from_kalshi(market(t, k, f, c, b, a)) for (t, k, f, c), (b, a) in zip(specs, prices)]


def nbm(mean=61, sd=1, cycle="2026-10-28 01:00"):
    return NBMForecast("KNYC", cycle, "2026-10-29 00:00", mean, sd,
                       {"p10": mean - 2, "p25": mean - 1, "p50": mean, "p75": mean + 1, "p90": mean + 1})


class FeeTests(unittest.TestCase):
    def test_kalshi_published_examples(self):
        self.assertAlmostEqual(kalshi_taker_fee(0.50) * 100, 1.75)
        self.assertAlmostEqual(kalshi_taker_fee(0.10) * 100, 0.63)
        self.assertAlmostEqual(kalshi_taker_fee(0.01, contracts=1), 0.01)  # rounds up to a cent


class LadderTests(unittest.TestCase):
    def test_kalshi_strike_encoding(self):
        bins = ladder([(0.1, 0.12)] * 5)
        self.assertEqual([(b.low, b.high) for b in bins], [(None, 59), (60, 61), (62, 63), (64, 65), (66, None)])
        self.assertEqual(check_ladder(bins), [])

    def test_gap_detected(self):
        bins = [b for b in ladder([(0.1, 0.12)] * 5) if b.low != 62]
        self.assertTrue(any("gap" in p for p in check_ladder(bins)))

    def test_normalised_distribution_sums_to_one(self):
        view = market_view(ladder([(0.19, 0.2), (0.6, 0.61), (0.23, 0.25), (0, 0.01), (0, 0.01)]))
        self.assertAlmostEqual(sum(b.implied for b in view.bins), 1.0)
        self.assertGreater(view.overround, 0)
        self.assertEqual(view.most_likely.short_label(), "60–61°F")


class ForecastTests(unittest.TestCase):
    def test_bins_partition_probability(self):
        total = sum(bin_probability(lo, hi, 61.3, 1.7) for lo, hi in [(None, 59), (60, 61), (62, 63), (64, None)])
        self.assertAlmostEqual(total, 1.0)

    def test_rounding_bounds_contain_central(self):
        for f in nbm().bins(ladder([(0.1, 0.12)] * 5)):
            self.assertLessEqual(f.low_bound, f.probability + 1e-12)
            self.assertGreaterEqual(f.high_bound, f.probability - 1e-12)

    def test_parse_repository_bulletin(self):
        text = (ROOT / "nbm_knyc_nbp_bulletin.txt").read_text()
        fields = parse_bulletin(text)["fields"]
        self.assertEqual((fields["TXNMN"], fields["TXNSD"], fields["TXNP1"]), (61, 1, 59))


class CompareTests(unittest.TestCase):
    def test_market_far_from_forecast_is_flagged_not_called_an_edge(self):
        view = market_view(ladder([(0.02, 0.03), (0.05, 0.06), (0.1, 0.11), (0.4, 0.42), (0.4, 0.42)]))
        rows = compare(view, nbm())
        checks = explanation_checks(view, nbm(), KALSHI_NYC_HIGH, datetime(2026, 10, 28, 5, tzinfo=timezone.utc), rows)
        head = headline(view, nbm(), rows, checks)
        self.assertEqual(head["verdict"], "different")
        self.assertIn("ordinary causes", head["verdict_text"])
        self.assertTrue(any(r["paper_candidate"] for r in rows))  # forecast bound clears full cost
        self.assertEqual(next(c for c in checks if c.id == "rounding").status, "check")

    def test_stale_forecast_flagged(self):
        view = market_view(ladder([(0.19, 0.2), (0.6, 0.61), (0.23, 0.25), (0, 0.01), (0, 0.01)]))
        rows = compare(view, nbm())
        checks = explanation_checks(view, nbm(), KALSHI_NYC_HIGH, datetime(2026, 10, 28, 15, tzinfo=timezone.utc), rows)
        self.assertEqual(next(c for c in checks if c.id == "freshness").status, "check")

    def test_venues_are_different_bets(self):
        same, note = same_underlying(KALSHI_NYC_HIGH, POLYMARKET_NYC_HIGH)
        self.assertFalse(same)
        self.assertIn("LaGuardia", note)


class RepositorySnapshotTests(unittest.TestCase):
    def test_october_28_snapshot_is_within_rounding(self):
        card = build(ROOT / "kalshi_market_snapshot.json", ROOT / "nbm_knyc_nbp_summary.json")
        self.assertEqual(card["headline"]["verdict"], "consistent")
        cold = next(r for r in card["rows"] if r["high"] == 59)
        self.assertGreater(cold["market_probability"], cold["forecast_probability"])  # the apparent "edge"
        self.assertLessEqual(cold["market_probability"], cold["forecast_high"])        # ...is within rounding
        json.dumps(card)


class CalibrationTests(unittest.TestCase):
    def test_reliability_and_brier(self):
        rows = [{"event_ticker": f"E{i}", "lead": "day_before_noon", "yes_bid": 0.79, "yes_ask": 0.81,
                 "result": "yes" if i < 8 else "no", "forecast_probability": 0.7} for i in range(10)]
        out = calibration.score(rows)
        lead = out["leads"][0]
        self.assertEqual(lead["n"], 10)
        self.assertAlmostEqual(lead["bins"][0]["frequency"], 0.8)
        self.assertAlmostEqual(lead["brier_market"], (8 * 0.2 ** 2 + 2 * 0.8 ** 2) / 10)
        self.assertLess(lead["bins"][0]["ci_low"], 0.8)

    def test_wilson_bounds(self):
        lo, hi = calibration.wilson(0, 20)
        self.assertEqual(lo, 0.0)
        self.assertGreater(hi, 0.1)


class FetchTests(unittest.TestCase):
    def test_quote_at_never_looks_ahead(self):
        rows = [{"end_period_ts": 100, "yes_bid": {"close_dollars": "0.40"}, "yes_ask": {"close_dollars": "0.42"}},
                {"end_period_ts": 200, "yes_bid": {"close_dollars": "0.90"}, "yes_ask": {"close_dollars": "0.92"}}]
        self.assertEqual(quote_at(rows, 150)[:2], (0.40, 0.42))
        self.assertEqual(quote_at(rows, 50), (None, None, None))

    def test_integer_cent_candles(self):
        rows = [{"end_period_ts": 1, "yes_bid": {"close": 1}, "yes_ask": {"close": 2}}]
        self.assertEqual(quote_at(rows, 5)[:2], (0.01, 0.02))


if __name__ == "__main__":
    unittest.main()
