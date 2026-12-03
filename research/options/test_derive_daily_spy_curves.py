import unittest

import pandas as pd

from derive_daily_spy_curves import _decreasing_isotonic, derive_curves


def _row(market_id, strike, price, *, age=60, slug=None, rule=None, usable=True):
    return {
        "underlying": "SPY",
        "session_date": "2026-08-03",
        "pm_event_id": "event-1",
        "pm_event_slug": "spy-closes-above-on-august-3-2026",
        "pm_event_title": "SPY closes above K on August 3",
        "pm_market_id": market_id,
        "pm_market_slug": slug or f"spy-closes-above-{strike}-on-august-3-2026",
        "pm_question": f"SPY closes above ${strike} on August 3?",
        "pm_yes_token_id": f"yes-{market_id}",
        "pm_resolution_source": "https://pythdata.app/explore/Equity.US.SPY%2FUSD",
        "pm_rule_text": rule or (
            'This market resolves Yes if the Close is higher. If exactly equal, No. '
            'For a standard full session, use the final minute of regular trading hours.'
        ),
        "pm_payout_type": "binary_yes_no",
        "pm_terminal_comparison": "close > strike; equality resolves No",
        "pm_threshold_strike": strike,
        "pm_expiry_date": "2026-08-03",
        "pm_snapshot_target_local": "2026-08-03T15:45:00-04:00",
        "pm_snapshot_target_utc": "2026-08-03T19:45:00Z",
        "pm_selected_price_time_utc": "2026-08-03T19:44:00Z",
        "pm_selected_point_age_seconds": age,
        "pm_yes_price_point": price,
        "pm_snapshot_usable": usable,
        "pm_snapshot_issue_code": "none" if usable else "stale_snapshot",
        "pm_market_volume_cumulative": 50.0,
        "pm_bid": pd.NA,
        "pm_ask": pd.NA,
        "pm_historical_bid_available": False,
        "pm_historical_ask_available": False,
        "pm_historical_depth_available": False,
        "pm_historical_size_available": False,
        "pm_volume_interpretation": "aggregate diagnostic; not snapshot liquidity",
        "pm_price_source_api": "https://clob.polymarket.com/prices-history",
        "pm_rights_basis": "Synthetic unit test data",
        "pm_rights_status": "synthetic only",
    }


class DailySpyCurveTests(unittest.TestCase):
    def test_decreasing_isotonic_pools_only_the_violating_block(self):
        self.assertEqual(_decreasing_isotonic([0.9, 0.7, 0.8, 0.2]), [0.9, 0.75, 0.75, 0.2])

    def test_reports_raw_violation_and_separate_fit_without_quote_claims(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.9),
            _row("m2", 655, 0.7),
            _row("m3", 660, 0.8),
            _row("m4", 665, 0.2),
        ])
        result, summary, manifest = derive_curves(panel)
        self.assertEqual(int(summary.iloc[0]["raw_adjacent_upward_violation_count"]), 1)
        self.assertFalse(bool(summary.iloc[0]["raw_curve_nonincreasing"]))
        fitted = result["monotone_fit_sensitivity_pm_price"].astype(float).tolist()
        self.assertEqual(fitted, [0.9, 0.75, 0.75, 0.2])
        self.assertTrue(result["raw_pm_yes_price"].equals(result["pm_yes_price_point"]))
        self.assertTrue((result["historical_bid_ask_inferred"] == False).all())
        self.assertTrue((result["risk_neutral_probability_inferred"] == False).all())
        self.assertFalse(manifest["executable_gap_claim_supported"])

    def test_path_event_and_stale_row_are_preserved_but_unsupported(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.8),
            _row("m2", 655, 0.6, age=1200),
            _row("m3", 660, 0.4, slug="what-price-will-spy-hit-in-november-2026"),
        ])
        result, summary, manifest = derive_curves(panel, max_age_seconds=900)
        self.assertEqual(len(result), 3)
        self.assertEqual(int(result["snapshot_usable_for_curve"].sum()), 1)
        self.assertEqual(int(result["unsupported_strike_flag"].sum()), 2)
        self.assertIn("stale", result.loc[result["pm_market_id"] == "m2", "unsupported_strike_reason"].iloc[0])
        self.assertIn("path_dependent_market_excluded", result.loc[result["pm_market_id"] == "m3", "unsupported_strike_reason"].iloc[0])
        self.assertEqual(int(summary.iloc[0]["supported_price_points"]), 1)
        self.assertEqual(manifest["eligible_terminal_contract_count"], 2)

    def test_missing_price_remains_unsupported_and_fit_does_not_extrapolate(self):
        row = _row("m1", 650, None)
        result, summary, _ = derive_curves(pd.DataFrame([row]))
        self.assertTrue(bool(result.iloc[0]["unsupported_strike_flag"]))
        self.assertTrue(pd.isna(result.iloc[0]["monotone_fit_sensitivity_pm_price"]))
        self.assertEqual(summary.iloc[0]["monotone_fit_status"], "not_enough_supported_strikes")

    def test_refuses_unexpected_historical_book_fields(self):
        row = _row("m1", 650, 0.8)
        row["pm_bid"] = 0.7
        with self.assertRaisesRegex(ValueError, "Unexpected PM quote field"):
            derive_curves(pd.DataFrame([row]))


if __name__ == "__main__":
    unittest.main()
