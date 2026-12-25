import unittest

import pandas as pd

from stress_daily_spy_assumptions import select_snapshot_points, select_strike_window


class StressDailySpyAssumptionsTests(unittest.TestCase):
    def test_asof_selection_never_uses_future_price(self):
        panel = pd.DataFrame({
            "session_date": ["2026-08-03"],
            "pm_market_id": ["m1"],
            "pm_threshold_strike": [100.0],
            "pm_observation_end_utc": ["2026-08-03T20:00:00Z"],
        })
        history = pd.DataFrame({
            "session_date": ["2026-08-03", "2026-08-03"],
            "market_id": ["m1", "m1"],
            "point_epoch": [1785785370, 1785785430],
            "yes_price": [0.4, 0.6],
        })
        result = select_snapshot_points(panel, history, 30, max_age_seconds=120)
        self.assertAlmostEqual(result.loc[0, "pm_yes_price_point"], 0.4)
        self.assertEqual(result.loc[0, "pm_selected_point_age_seconds"], 30)
        self.assertTrue(result.loc[0, "pm_snapshot_usable"])

    def test_stale_or_missing_asof_points_remain_unsupported(self):
        panel = pd.DataFrame({
            "session_date": ["2026-08-03", "2026-08-03"],
            "pm_market_id": ["m1", "m2"],
            "pm_threshold_strike": [100.0, 105.0],
            "pm_observation_end_utc": ["2026-08-03T20:00:00Z"] * 2,
        })
        history = pd.DataFrame({
            "session_date": ["2026-08-03"],
            "market_id": ["m1"],
            "point_epoch": [1785785220],
            "yes_price": [0.4],
        })
        result = select_snapshot_points(panel, history, 30, max_age_seconds=60)
        self.assertFalse(result.loc[0, "pm_snapshot_usable"])
        self.assertEqual(result.loc[0, "pm_snapshot_issue_code"], "history_point_too_old")
        self.assertFalse(result.loc[1, "pm_snapshot_usable"])
        self.assertEqual(result.loc[1, "pm_snapshot_issue_code"], "no_prior_history_point")

    def test_target_tracks_early_close_settlement(self):
        panel = pd.DataFrame({
            "session_date": ["2026-11-27"],
            "pm_market_id": ["m1"],
            "pm_threshold_strike": [100.0],
            "pm_observation_end_utc": ["2026-11-27T18:00:00Z"],
        })
        history = pd.DataFrame({
            "session_date": ["2026-11-27"],
            "market_id": ["m1"],
            "point_epoch": [1795800600],
            "yes_price": [0.4],
        })
        result = select_snapshot_points(panel, history, 30, max_age_seconds=60)
        self.assertEqual(result.loc[0, "pm_snapshot_target_utc"], "2026-11-27T17:30:00Z")
        self.assertEqual(result.loc[0, "pm_snapshot_target_local"], "2026-11-27T12:30:00-05:00")
        self.assertTrue(result.loc[0, "pm_snapshot_usable"])

    def test_strike_windows_are_centered_by_rank_not_labeled_atm(self):
        panel = pd.DataFrame({
            "session_date": ["2026-08-03"] * 11,
            "pm_threshold_strike": list(range(100, 155, 5)),
        })
        result = select_strike_window(panel, 7)
        self.assertEqual(result["pm_threshold_strike"].tolist(), [110, 115, 120, 125, 130, 135, 140])


if __name__ == "__main__":
    unittest.main()
