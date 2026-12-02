import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "cross_venue" / "schemas"


class StorageContractTests(unittest.TestCase):
    def test_schemas_parse_and_use_draft_2020_12(self):
        for path in sorted(SCHEMAS.glob("*.json")):
            with self.subTest(schema=path.name):
                schema = json.loads(path.read_text())
                self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertIn("required", schema)
                self.assertIn("source_use_status", schema["properties"])

    def test_synthetic_manifest_has_no_real_collection_claim(self):
        manifest = json.loads((ROOT / "cross_venue" / "fixtures" / "manifest.synthetic.json").read_text())
        self.assertEqual(manifest["record_origin"], "synthetic_fixture")
        self.assertIsNone(manifest["collected_at_utc"])
        self.assertIsNone(manifest["storage_uri"])
        self.assertIsNone(manifest["sha256"])
        self.assertTrue(all(status == "not_applicable" for status in manifest["source_use_status"].values()))

    def test_schema_has_use_gate_for_observed_records(self):
        for name in ("candidate-pair.v1.schema.json", "quote-observation.v1.schema.json"):
            with self.subTest(schema=name):
                schema = json.loads((SCHEMAS / name).read_text())
                gate = schema["allOf"][0]
                self.assertEqual(gate["if"]["properties"]["record_origin"]["const"], "observed_authorized")
                self.assertEqual(gate["then"]["properties"]["match_status"]["const"], "matched")
                required = gate["then"]["properties"]["source_use_status"]["properties"]
                self.assertEqual(required["raw_storage"]["const"], "approved")
                self.assertEqual(required["team_sharing"]["const"], "approved")
                self.assertNotIn("dashboard_display", required)


if __name__ == "__main__":
    unittest.main()
