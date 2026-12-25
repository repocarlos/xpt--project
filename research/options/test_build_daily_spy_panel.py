import csv
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from build_daily_spy_panel import build_panel


class DailySpyPanelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.output = self.root / "output"
        self.source.mkdir()
        self._write_inputs()

    def tearDown(self):
        self.temp.cleanup()

    def _write_csv(self, name, rows):
        path = self.source / name
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return path

    def _write_inputs(self):
        contracts = [
            {
                "session_date": "2026-08-03", "event_slug": "spy-closes-above-on-august-3-2026",
                "market_id": "1001", "market_slug": "spy-above-650", "question": "SPY closes above $650?",
                "strike": "650", "yes_token_id": "999999999999999999999999999999",
                "resolution_source": "https://pythdata.app/explore/Equity.US.SPY%2FUSD",
                "rule": "YES if final regular-session close is strictly above strike; equality is No.",
                "market_volume_cumulative": "120.5", "payout_type": "binary_yes_no",
                "pm_historical_bid_ask_available": "False", "pm_historical_depth_available": "False",
                "snapshot_target_local": "2026-08-03T15:45:00-04:00", "snapshot_target_utc": "2026-08-03T19:45:00Z",
            },
            {
                "session_date": "2026-08-03", "event_slug": "spy-closes-above-on-august-3-2026",
                "market_id": "1002", "market_slug": "spy-above-655", "question": "SPY closes above $655?",
                "strike": "655", "yes_token_id": "888888888888888888888888888888",
                "resolution_source": "https://pythdata.app/explore/Equity.US.SPY%2FUSD",
                "rule": "YES if final regular-session close is strictly above strike; equality is No.",
                "market_volume_cumulative": "90", "payout_type": "binary_yes_no",
                "pm_historical_bid_ask_available": "False", "pm_historical_depth_available": "False",
                "snapshot_target_local": "2026-08-03T15:45:00-04:00", "snapshot_target_utc": "2026-08-03T19:45:00Z",
            },
        ]
        events = [{
            "session_date": "2026-08-03", "event_slug": "spy-closes-above-on-august-3-2026",
            "event_id": "2001", "event_title": "SPY closes above ___ on August 3?",
            "start_date": "2026-07-31T12:00:00Z", "end_date": "2026-08-03T20:00:00Z",
            "api": "https://gamma-api.polymarket.com/events",
        }]
        snapshots = [{
            "session_date": "2026-08-03", "event_slug": "spy-closes-above-on-august-3-2026",
            "market_id": "1001", "market_slug": "spy-above-650", "strike": "650",
            "yes_token_id": "999999999999999999999999999999", "target_local": "2026-08-03T15:45:00-04:00",
            "target_utc": "2026-08-03T19:45:00Z", "selected_point_epoch": "1785786249",
            "selected_point_time_utc": "2026-08-03T19:44:09Z", "selected_point_age_seconds": "51",
            "yes_price": "0.61", "snapshot_status": "usable", "history_points_in_15m_window": "15",
            "market_volume_cumulative": "120.5", "historical_bid_ask_available": "False",
            "historical_depth_available": "False",
        }]
        for name, rows in (("contracts.csv", contracts), ("events.csv", events), ("snapshots.csv", snapshots)):
            self._write_csv(name, rows)
        files = {}
        for name in ("contracts.csv", "events.csv", "snapshots.csv"):
            path = self.source / name
            files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size}
        (self.source / "manifest.json").write_text(json.dumps({
            "dataset": "synthetic_test_spy_history", "schema_version": "1.0.0",
            "retrieved_at_utc": "2026-12-02T17:18:49.102934Z",
            "rights_basis": "Synthetic unit test data; no observed market data.", "files": files,
        }), encoding="utf-8")

    def test_join_keeps_missing_snapshots_explicit_and_options_unavailable(self):
        panel, manifest = build_panel(
            self.source, self.output,
            generated_at=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(len(panel), 2)
        self.assertEqual(int(panel["pm_snapshot_usable"].fillna(False).sum()), 1)
        self.assertEqual(int((~panel["pm_snapshot_present"].fillna(False)).sum()), 1)
        self.assertTrue(panel["pm_bid"].isna().all())
        self.assertTrue(panel["pm_ask"].isna().all())
        self.assertTrue(panel["listed_option_call_bid"].isna().all())
        self.assertTrue(panel["listed_option_data_status"].eq("unavailable_not_acquired").all())
        self.assertTrue(panel["pm_cumulative_volume_is_snapshot_size"].eq(False).all())
        self.assertEqual(manifest["summary"]["listed_option_rows_unavailable"], 2)
        self.assertTrue((self.output / "daily_spy_pm_options_input_panel.parquet").is_file())
        self.assertTrue((self.output / "manifest.json").is_file())

    def test_snapshot_time_has_utc_and_et_representation(self):
        panel, _ = build_panel(self.source, self.output)
        first = panel.loc[panel["pm_market_id"] == "1001"].iloc[0]
        self.assertEqual(first["pm_selected_price_time_utc"].isoformat(), "2026-08-03T19:44:09+00:00")
        self.assertEqual(first["pm_selected_price_time_et"].isoformat(), "2026-08-03T15:44:09-04:00")

    def test_rejects_source_checksum_mismatch(self):
        with (self.source / "snapshots.csv").open("a", encoding="utf-8") as stream:
            stream.write("tampered\n")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            build_panel(self.source, self.output)

    def test_rejects_duplicate_snapshot_identity(self):
        path = self.source / "snapshots.csv"
        frame = pd.read_csv(path, dtype={"market_id": "string"})
        frame = pd.concat([frame, frame], ignore_index=True)
        frame.to_csv(path, index=False)
        manifest_path = self.source / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"]["snapshots.csv"] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "size_bytes": path.stat().st_size,
        }
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate session/event/market rows"):
            build_panel(self.source, self.output)


if __name__ == "__main__":
    unittest.main()
