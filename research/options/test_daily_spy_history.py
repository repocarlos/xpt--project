from datetime import date, datetime, timedelta, timezone
import unittest

from daily_spy_history import (
    candidate_sessions,
    event_slug,
    latest_snapshot_point,
    market_yes_token,
    parse_strike,
    snapshot_target,
)


class DailySpyHistoryTests(unittest.TestCase):
    def test_calendar_excludes_weekends_and_us_market_holidays(self):
        sessions = candidate_sessions(date(2026, 9, 4), date(2026, 9, 8))
        self.assertEqual(sessions, [date(2026, 9, 4), date(2026, 9, 8)])

    def test_event_slug_is_stable(self):
        self.assertEqual(event_slug(date(2026, 8, 3)), "spy-closes-above-on-august-3-2026")

    def test_target_adjusts_for_early_close(self):
        regular = snapshot_target(date(2026, 11, 25))
        early = snapshot_target(date(2026, 11, 27))
        self.assertEqual(regular.strftime("%H:%M"), "15:45")
        self.assertEqual(early.strftime("%H:%M"), "12:45")

    def test_yes_token_follows_outcome_label_not_position_assumption(self):
        market = {"outcomes": '["No", "Yes"]', "clobTokenIds": '["no-id", "yes-id"]'}
        self.assertEqual(market_yes_token(market), "yes-id")

    def test_strike_is_parsed_from_contract_question(self):
        self.assertEqual(parse_strike({"question": "SPY closes above $735.50 on August 3?"}), 735.5)

    def test_selects_last_point_at_or_before_target(self):
        target = datetime(2026, 8, 3, 19, 45, tzinfo=timezone.utc)
        base = int(target.timestamp())
        selected = latest_snapshot_point([
            {"t": base - 120, "p": 0.32},
            {"t": base - 60, "p": 0.35},
            {"t": base + 5, "p": 0.40},
        ], target)
        self.assertEqual(selected["price"], 0.35)
        self.assertEqual(selected["age_seconds"], 60)
        self.assertEqual(selected["snapshot_status"], "usable")

    def test_marks_old_and_missing_points_explicitly(self):
        target = datetime(2026, 8, 3, 19, 45, tzinfo=timezone.utc)
        base = int(target.timestamp())
        stale = latest_snapshot_point([{"t": base - 901, "p": 0.2}], target)
        missing = latest_snapshot_point([], target)
        self.assertEqual(stale["snapshot_status"], "stale")
        self.assertEqual(missing["snapshot_status"], "missing")
        self.assertIsNone(missing["price"])


if __name__ == "__main__":
    unittest.main()
