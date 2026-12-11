"""Regression checks for breeder corroboration and cohort boundaries."""

import json
import subprocess
import sys
import unittest

from source_registry import HERE, TRANCHE_EVIDENCE, TRANCHE_REVIEW, load_registry, read, resolve


class WCRTrancheTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()

    def test_rechecked_catalog_matches_and_explicit_conflicts(self):
        profile = self.registry["families"]["varieties:reconciled_profile_links"]
        self.assertEqual(profile["unique"], 117)
        self.assertEqual(profile["states"], {"imported": 93, "unresolved": 22, "conflicting": 2})
        review = read(TRANCHE_REVIEW)["candidates"]
        self.assertEqual(len(review), 44)
        self.assertEqual(len(read(TRANCHE_EVIDENCE)["records"]), 20)
        self.assertEqual(resolve(self.registry, "Roubi 4", kind="cultivar")["status"], "ambiguous")
        for query, record in (
            ("KP423", "cultivar:kp423"),
            ("NARO-Kituza Robusta 2", "cultivar:kr-2"),
            ("Jackson 2/1257", "cultivar:jackson-2-1257"),
            ("T5175", "cultivar:t5175"),
            ("Tekisic", "cultivar:tekisic"),
            ("Perdenia", "cultivar:perdenia"),
            ("SA 237", "cultivar:sa-237"),
        ):
            resolved = resolve(self.registry, query, kind="cultivar")
            self.assertEqual(resolved["status"], "resolved", query)
            self.assertEqual(resolved["candidates"][0]["record_id"], record)
        for query in ("KP423-2", "PI 435212", "T.04257"):
            self.assertEqual(resolve(self.registry, query, kind="cultivar")["status"], "unknown", query)

    def test_breeder_corroboration_resolves_through_cli(self):
        output = subprocess.check_output([
            sys.executable, "-B", str(HERE / "source_registry.py"),
            "resolve", "Obata Red", "--kind", "cultivar", "--source-id", "iac:arabica-descriptors-2004",
        ], text=True)
        result = json.loads(output)
        cultivar, = result["candidates"]
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(cultivar["record_id"], "cultivar:obata-red")
        self.assertEqual(cultivar["cultivar"]["taxon"], "Coffea arabica")

    def test_cohorts_and_protocol_editions_do_not_create_measurements(self):
        items = self.registry["items"].values()
        cohorts = [r for r in items if "wcr:quality_trial_cohorts" in r["family_ids"]]
        protocols = [r for r in items if "wcr:cupping_protocol_editions" in r["family_ids"]]
        self.assertEqual(len(cohorts), 8)
        self.assertEqual(len(protocols), 5)
        self.assertTrue(all(row["status"] != "imported" for row in cohorts + protocols))
        self.assertEqual({r["type"] for r in read(TRANCHE_EVIDENCE)["records"].values()}, {"cultivar"})


if __name__ == "__main__":
    unittest.main()
