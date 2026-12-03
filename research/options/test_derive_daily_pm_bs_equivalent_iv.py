import unittest
from itertools import product

import pandas as pd

from derive_daily_pm_bs_equivalent_iv import _normal_call, derive_iv, invert_bs_call


def _scenario_rows(*, curve_scenario="monotone_fit_sensitivity_pm_price", monotone=True,
                   strikes=(99.5, 100.0, 100.5), sigma=0.25,
                   years=900 / (365 * 24 * 60 * 60), expiry="2026-08-03T20:00:00Z"):
    rows = []
    spot, rate, dividend = 100.0, 0.02, 0.01
    combos = list(product(("piecewise_linear", "left_step", "right_step"), (1.0, 2.0),
                          ("linear_to_zero", "linear_to_half", "flat_to_cap")))
    for strike in strikes:
        call = _normal_call(spot, strike, rate, dividend, years, sigma)
        for interp, cap_multiple, tail in combos:
            rows.append({
                "session_date": "2026-08-03", "underlying": "SPY",
                "pm_snapshot_target_timestamp_utc": "2026-08-03T19:45:00Z",
                "pm_terminal_settlement_timestamp_utc": expiry,
                "threshold_strike": strike,
                "pm_price_implied_synthetic_call_diagnostic": call,
                "curve_scenario": curve_scenario,
                "curve_scenario_is_nonincreasing": monotone,
                "interpolation_method": interp,
                "tail_cap_median_gap_multiple": cap_multiple,
                "upper_tail_scenario": tail,
                "sensitivity_scenario_count": 18,
                "interpolation_tail_sensitivity_range": 0.0,
                "eligible_for_iv_inversion": False,
            })
    return pd.DataFrame(rows)


def _market_input(*, rights="approved", timestamp="2026-08-03T19:45:00Z", reference="Pyth Equity.US.SPY/USD"):
    return pd.DataFrame([{
        "session_date": "2026-08-03", "underlying": "SPY",
        "spot_timestamp_utc": timestamp, "underlying_spot": 100.0,
        "risk_free_rate_continuous": 0.02, "dividend_yield_continuous": 0.01,
        "spot_reference": reference, "spot_source": "synthetic licensed test feed",
        "rate_source": "synthetic rate fixture", "dividend_source": "synthetic dividend fixture",
        "rights_status": rights,
    }])


class DailyPmBsEquivalentIvTests(unittest.TestCase):
    def test_bs_call_iv_round_trip(self):
        sigma = 0.4
        price = _normal_call(100, 102, 0.03, 0.01, 0.5, sigma)
        inverted, status = invert_bs_call(price, 100, 102, 0.03, 0.01, 0.5)
        self.assertEqual(status, "ok")
        self.assertAlmostEqual(inverted, sigma, places=9)

    def test_price_bounds_and_zero_volatility_boundary(self):
        iv, status = invert_bs_call(-1, 100, 100, 0, 0, 0.5)
        self.assertIsNone(iv)
        self.assertEqual(status, "below_black_scholes_lower_bound")
        iv, status = invert_bs_call(101, 100, 100, 0, 0, 0.5)
        self.assertIsNone(iv)
        self.assertEqual(status, "above_black_scholes_upper_bound")
        iv, status = invert_bs_call(0, 100, 100, 0, 0, 0.5)
        self.assertEqual(iv, 0.0)
        self.assertEqual(status, "zero_volatility_boundary")

    def test_complete_synthetic_fixture_produces_bs_equivalent_sensitivity(self):
        calls = _scenario_rows()
        result, summary, manifest = derive_iv(calls, _market_input(), min_strikes=3)
        self.assertTrue(result["iv_quality_gate_pass"].all())
        self.assertTrue(result["eligible_for_iv_inversion"].all())
        self.assertTrue((result["gro48_iv_eligibility_before_underlying_inputs"] == False).all())
        self.assertTrue(result["pm_bs_equivalent_iv_decimal"].notna().all())
        self.assertTrue((result["pm_iv_sensitivity_width"] <= 0.05).all())
        self.assertAlmostEqual(float(result["pm_bs_equivalent_iv_decimal"].iloc[0]), 0.25, places=8)
        self.assertAlmostEqual(float(result["time_to_expiry_act_365f_years"].iloc[0]), 900 / (365 * 24 * 60 * 60))
        self.assertFalse(manifest["common_model_delta_iv_available"])
        self.assertEqual(summary.iloc[0]["listed_spy_comparator_status"], "unavailable_not_acquired_or_model_reviewed")

    def test_missing_underlying_inputs_suppress_all_iv_cells(self):
        calls = _scenario_rows()
        result, summary, manifest = derive_iv(calls)
        self.assertTrue(result["pm_bs_equivalent_iv_decimal"].isna().all())
        self.assertFalse(result["iv_quality_gate_pass"].any())
        self.assertTrue(result["iv_qualification_status"].str.contains("missing_underlying_market_inputs").all())
        self.assertEqual(manifest["candidate_iv_rows"], 0)
        self.assertEqual(int(summary.iloc[0]["qualified_surface_cells"]), 0)

    def test_unapproved_or_misaligned_spot_is_suppressed(self):
        calls = _scenario_rows()
        for market_input, expected in (
            (_market_input(rights="user-represented"), "underlying_data_rights_not_approved"),
            (_market_input(timestamp="2026-08-03T19:47:00Z"), "spot_timestamp_outside_alignment_tolerance"),
            (_market_input(reference="SPY consolidated tape"), "spot_reference_not_aligned_to_pyth_spy_event"),
        ):
            result, _, _ = derive_iv(calls, market_input)
            self.assertTrue(result["pm_bs_equivalent_iv_decimal"].isna().all())
            self.assertIn(expected, set(result["candidate_inversion_status"]))

    def test_nonmonotone_raw_curve_is_withheld_but_not_removed(self):
        calls = _scenario_rows(curve_scenario="raw_pm_yes_price", monotone=False)
        result, _, _ = derive_iv(calls, _market_input())
        self.assertTrue(result["candidate_bs_equivalent_iv_decimal"].notna().all())
        self.assertTrue(result["pm_bs_equivalent_iv_decimal"].isna().all())
        self.assertTrue(result["iv_qualification_status"].eq("withheld_curve_monotonicity_or_static_arbitrage").all())

    def test_early_close_maturity_uses_explicit_settlement_timestamp(self):
        calls = _scenario_rows(expiry="2026-11-27T18:00:00Z")
        calls["session_date"] = "2026-11-27"
        calls["pm_snapshot_target_timestamp_utc"] = "2026-11-27T17:45:00Z"
        market = _market_input(timestamp="2026-11-27T17:45:00Z")
        market["session_date"] = "2026-11-27"
        result, _, _ = derive_iv(calls, market)
        expected = 900 / (365 * 24 * 60 * 60)
        self.assertAlmostEqual(float(result["time_to_expiry_act_365f_years"].iloc[0]), expected)

    def test_rejects_duplicate_underlying_inputs(self):
        calls = _scenario_rows()
        market = pd.concat([_market_input(), _market_input()], ignore_index=True)
        with self.assertRaisesRegex(ValueError, "one row per date and underlying"):
            derive_iv(calls, market)


if __name__ == "__main__":
    unittest.main()
