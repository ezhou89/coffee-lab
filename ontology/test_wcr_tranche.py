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
        self.assertEqual(profile["states"], {"imported": 86, "unresolved": 29, "conflicting": 2})
        review = read(TRANCHE_REVIEW)["candidates"]
        self.assertEqual(len(review), 44)
        self.assertEqual(len(read(TRANCHE_EVIDENCE)["records"]), 13)
        self.assertEqual(resolve(self.registry, "Roubi 4", kind="cultivar")["status"], "ambiguous")
        self.assertEqual(resolve(self.registry, "KP423", kind="cultivar")["status"], "indexed")
        self.assertEqual(resolve(self.registry, "Tekisic", kind="cultivar")["status"], "indexed")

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
