import csv
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


PAGE = Path(__file__).with_name("index.html")


class OptionsStudyPrototypeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.browser_context = sync_playwright().start()
        self.browser = self.browser_context.chromium.launch()
        self.page = self.browser.new_page()
        self.external_requests = []
        self.page.on("request", lambda request: self.external_requests.append(request.url)
                     if request.url.startswith(("http://", "https://")) else None)
        self.page.goto(PAGE.as_uri())

    def tearDown(self):
        self.browser.close()
        self.browser_context.stop()
        self.temp_dir.cleanup()

    def test_synthetic_partial_and_stale_example_is_labeled_and_accessible(self):
        self.page.get_by_role("button", name="Show synthetic example").click()
        self.assertIn("Synthetic example", self.page.locator("#data-label").inner_text())
        self.assertEqual(self.page.locator("#observation-rows tr").count(), 6)
        self.assertIn("Stale/unsupported", self.page.locator("#observation-rows").inner_text())
        self.assertIn("missing_price_point", self.page.locator("#observation-rows").inner_text())
        self.assertEqual(self.page.locator("#pm-iv-status").inner_text(), "Unavailable")
        self.assertEqual(self.page.locator("#listed-iv-status").inner_text(), "Unavailable")
        self.assertEqual(self.page.locator("#delta-status").inner_text(), "Not calculated")
        self.assertEqual(self.page.locator("table caption").count(), 1)
        self.assertGreater(self.page.locator("thead th[scope='col']").count(), 0)
        self.assertEqual(self.page.locator("tbody th[scope='row']").count(), 6)
        self.assertEqual(self.page.locator("svg[role='img']").count(), 1)
        self.assertEqual(self.external_requests, [])

    def test_uploaded_model_mismatch_does_not_show_delta_iv(self):
        fields = [
            "session_date", "pm_threshold_strike", "pm_yes_price_point",
            "pm_selected_price_time_utc", "pm_snapshot_target_local",
            "pm_selected_point_age_seconds", "pm_resolution_source", "pm_rule_text",
            "pm_expiry_date", "pm_snapshot_usable", "pm_event_title",
            "pm_terminal_comparison", "iv_quality_gate_pass", "pm_bs_equivalent_iv_decimal",
            "listed_option_data_status", "listed_option_vendor_iv",
            "listed_option_display_rights_status", "listed_option_model_status",
            "common_model_delta_iv_available", "delta_iv",
        ]
        record = {
            "session_date": "2026-08-03", "pm_threshold_strike": 100,
            "pm_yes_price_point": 0.5, "pm_selected_price_time_utc": "2026-08-03T19:44:00Z",
            "pm_snapshot_target_local": "2026-08-03 15:45 ET", "pm_selected_point_age_seconds": 45,
            "pm_resolution_source": "Synthetic fixture", "pm_rule_text": "strict close above K",
            "pm_expiry_date": "2026-08-03", "pm_snapshot_usable": "true",
            "pm_event_title": "Synthetic model-mismatch test", "pm_terminal_comparison": "close > K",
            "iv_quality_gate_pass": "true", "pm_bs_equivalent_iv_decimal": 0.25,
            "listed_option_data_status": "available", "listed_option_vendor_iv": 0.30,
            "listed_option_display_rights_status": "unresolved", "listed_option_model_status": "reviewed",
            "common_model_delta_iv_available": "false", "delta_iv": "",
        }
        csv_path = Path(self.temp_dir.name) / "fixture.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerow(record)
        self.page.locator("#csv-file").set_input_files(str(csv_path))
        self.assertEqual(self.page.locator("#pm-iv-status").inner_text(), "Model-gated values present")
        self.assertEqual(self.page.locator("#listed-iv-status").inner_text(), "Unavailable")
        record["listed_option_display_rights_status"] = "approved"
        approved_path = Path(self.temp_dir.name) / "approved-fixture.csv"
        with approved_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerow(record)
        self.page.locator("#csv-file").set_input_files(str(approved_path))
        self.assertEqual(self.page.locator("#listed-iv-status").inner_text(), "Listed observations present")
        self.assertEqual(self.page.locator("#delta-status").inner_text(), "Not calculated")
        self.assertEqual(self.external_requests, [])


if __name__ == "__main__":
    unittest.main()
