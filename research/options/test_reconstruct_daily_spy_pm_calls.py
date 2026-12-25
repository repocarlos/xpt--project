import unittest

import pandas as pd

from reconstruct_daily_spy_pm_calls import _integrate_observed, reconstruct_calls


def _row(market_id, strike, raw_price, fit_price=None, *, eligible=True, supported=True, age_time="19:44:00"):
    return {
        "session_date": "2026-08-03",
        "pm_event_id": "event-1",
        "pm_event_slug": "spy-closes-above-on-august-3-2026",
        "pm_market_id": market_id,
        "pm_yes_token_id": f"token-{market_id}",
        "pm_rule_text": "Pyth Close of the final minute of regular trading hours; exactly equal resolves No.",
        "pm_expiry_date": "2026-08-03",
        "pm_terminal_comparison": "close > strike; equality resolves No",
        "pm_threshold_strike": strike,
        "pm_observation_end_utc": "2026-08-03T20:00:00Z",
        "terminal_daily_contract_eligible": eligible,
        "snapshot_usable_for_curve": supported,
        "unsupported_strike_flag": not supported,
        "raw_pm_yes_price": raw_price,
        "monotone_fit_sensitivity_pm_price": fit_price if fit_price is not None else raw_price,
        "pm_selected_price_time_utc": f"2026-08-03T{age_time}Z",
        "pm_snapshot_target_utc": "2026-08-03T19:45:00Z",
        "historical_bid_ask_inferred": False,
        "risk_neutral_probability_inferred": False,
        "snapshot_liquidity_inferred": False,
        "raw_adjacent_upward_violation": False,
    }


class DailySpySyntheticCallTests(unittest.TestCase):
    def test_piecewise_linear_integration_and_discount_convention(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.8),
            _row("m2", 660, 0.4),
            _row("m3", 670, 0.2),
        ])
        calls, summary, manifest = reconstruct_calls(panel)
        row = calls.query(
            "threshold_strike == 650 and curve_scenario == 'raw_pm_yes_price' "
            "and interpolation_method == 'piecewise_linear' "
            "and tail_cap_median_gap_multiple == 1.0 and upper_tail_scenario == 'linear_to_zero'"
        ).iloc[0]
        self.assertAlmostEqual(row.observed_range_integral, 9.0)
        self.assertAlmostEqual(row.upper_tail_integral, 1.0)
        self.assertAlmostEqual(row.pm_price_implied_synthetic_call_diagnostic, 10.0)
        self.assertEqual(row.sensitivity_scenario_count, 18)
        self.assertGreater(row.interpolation_tail_sensitivity_range, 0.0)
        self.assertEqual(row.discount_factor_applied, 1.0)
        self.assertFalse(bool(row.eligible_for_iv_inversion))
        self.assertEqual(len(summary), 1)
        self.assertGreater(summary.iloc[0].max_interpolation_tail_sensitivity_range, 0.0)
        self.assertFalse(manifest["risk_neutral_probability_inferred"])

    def test_interpolation_and_tail_sensitivities_are_separate(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.8),
            _row("m2", 660, 0.4),
            _row("m3", 670, 0.2),
        ])
        calls, _, _ = reconstruct_calls(panel)
        rows = calls.query(
            "threshold_strike == 650 and curve_scenario == 'raw_pm_yes_price' "
            "and tail_cap_median_gap_multiple == 1.0"
        )
        by_key = {(r.interpolation_method, r.upper_tail_scenario): r for r in rows.itertuples()}
        self.assertAlmostEqual(by_key["piecewise_linear", "linear_to_zero"].pm_price_implied_synthetic_call_diagnostic, 10.0)
        self.assertAlmostEqual(by_key["left_step", "linear_to_zero"].pm_price_implied_synthetic_call_diagnostic, 13.0)
        self.assertAlmostEqual(by_key["right_step", "linear_to_zero"].pm_price_implied_synthetic_call_diagnostic, 7.0)
        tails = [by_key["piecewise_linear", name].pm_price_implied_synthetic_call_diagnostic
                 for name in ("linear_to_zero", "linear_to_half", "flat_to_cap")]
        self.assertEqual(tails, sorted(tails))
        self.assertTrue(all("No discount adjustment" in r.discounting_convention for r in rows.itertuples()))

    def test_raw_and_isotonic_scenarios_remain_separate_when_raw_is_nonmonotone(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.9, 0.9),
            _row("m2", 660, 0.5, 0.65),
            _row("m3", 670, 0.8, 0.65),
        ])
        calls, _, _ = reconstruct_calls(panel)
        chosen = calls.query(
            "threshold_strike == 660 and interpolation_method == 'piecewise_linear' "
            "and tail_cap_median_gap_multiple == 1.0 and upper_tail_scenario == 'linear_to_zero'"
        )
        raw = chosen.loc[chosen.curve_scenario == "raw_pm_yes_price"].iloc[0]
        fitted = chosen.loc[chosen.curve_scenario == "monotone_fit_sensitivity_pm_price"].iloc[0]
        self.assertFalse(bool(raw.curve_scenario_is_nonincreasing))
        self.assertTrue(bool(fitted.curve_scenario_is_nonincreasing))
        self.assertNotEqual(raw.pm_price_implied_synthetic_call_diagnostic,
                            fitted.pm_price_implied_synthetic_call_diagnostic)
        self.assertFalse(bool(fitted.eligible_for_iv_inversion))

    def test_path_or_unsupported_row_suppresses_the_session(self):
        panel = pd.DataFrame([
            _row("m1", 650, 0.8),
            _row("m2", 660, 0.5, eligible=False, supported=False),
            _row("m3", 670, 0.2),
        ])
        calls, summary, _ = reconstruct_calls(panel)
        self.assertTrue(calls.empty)
        self.assertEqual(summary.iloc[0].reconstruction_status, "suppressed")
        self.assertIn("unsupported", summary.iloc[0].suppression_reason)

    def test_price_only_guard_rejects_claimed_risk_neutral_input(self):
        row = _row("m1", 650, 0.8)
        row["risk_neutral_probability_inferred"] = True
        with self.assertRaisesRegex(ValueError, "price-only evidence guard"):
            reconstruct_calls(pd.DataFrame([row]))

    def test_integration_rejects_outside_coverage_and_duplicate_strikes(self):
        with self.assertRaisesRegex(ValueError, "within.*observed strikes"):
            _integrate_observed([10, 20], [0.8, 0.4], 5, "piecewise_linear")
        panel = pd.DataFrame([
            _row("m1", 650, 0.8),
            _row("m2", 650, 0.6),
            _row("m3", 660, 0.4),
        ])
        calls, summary, _ = reconstruct_calls(panel)
        self.assertTrue(calls.empty)
        self.assertEqual(summary.iloc[0].suppression_reason, "duplicate_threshold_strike")


if __name__ == "__main__":
    unittest.main()
