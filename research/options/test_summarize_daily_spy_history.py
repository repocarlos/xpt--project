import csv
import tempfile
import unittest
from pathlib import Path

from summarize_daily_spy_history import summarize


def write_rows(path: Path, rows):
    fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class SummaryTests(unittest.TestCase):
    def test_reports_price_curve_violations_and_missing_book_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_rows(root / "events.csv", [{
                "session_date": "2026-08-03", "event_found": "True", "resolution_source": "https://pyth.example", "event_volume_cumulative": "100"
            }])
            rule = 'Pyth final minute regular trading hours; prices exactly equal resolves to "No"; last valid Pyth price fallback; does not trade at all'
            write_rows(root / "contracts.csv", [
                {"session_date": "2026-08-03", "market_volume_cumulative": "0", "rule": rule},
                {"session_date": "2026-08-03", "market_volume_cumulative": "10", "rule": rule},
            ])
            write_rows(root / "snapshots.csv", [
                {"session_date": "2026-08-03", "snapshot_status": "usable", "selected_point_age_seconds": "30", "strike": "100", "yes_price": "0.6"},
                {"session_date": "2026-08-03", "snapshot_status": "usable", "selected_point_age_seconds": "60", "strike": "101", "yes_price": "0.7"},
            ])
            write_rows(root / "history_points.csv", [{"point_epoch": "1"}])

            result = summarize(root)

        self.assertEqual(result["upward_yes_price_steps_as_strike_increases"], 1)
        self.assertEqual(result["fully_nonincreasing_curves"], 0)
        self.assertEqual(result["snapshot_status_counts"], {"usable": 2})
        self.assertEqual(result["zero_cumulative_volume_contracts"], 1)
        self.assertFalse(result["historical_bid_ask_or_depth_available"])
        self.assertEqual(result["rule_check_counts_out_of_contract_rows"]["strict_equality_resolves_no"], 2)


if __name__ == "__main__":
    unittest.main()
