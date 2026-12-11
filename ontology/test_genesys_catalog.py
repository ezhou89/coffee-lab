"""Source-scope regression checks using the reviewed metadata snapshot."""

from copy import deepcopy
from pathlib import Path
import unittest

from genesys_catalog import changes, read_snapshot, validate


class GenesysCatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = read_snapshot(Path(__file__).with_name("genesys-coffee.json"))

    def test_snapshot_does_not_turn_counts_into_observations(self):
        rows = {row["id"]: row for row in self.catalog["records"]}
        self.assertEqual(len(rows), 14)
        self.assertEqual(rows["genesys:coffee"]["accession_count"], 9722)
        cnra = rows["genesys:0cf17564-3962-4f8b-b9ac-f67223c0a0b7"]
        self.assertEqual(cnra["evidence_class"], "plant_morphology_and_caffeine_content")
        self.assertEqual(cnra["reference_pages"], 41)
        self.assertTrue(all(row["artifact_rows_imported"] == 0 for row in rows.values()))

    def test_refresh_diff_uses_stable_ids_and_names_changed_fields(self):
        new = deepcopy(self.catalog)
        self.assertEqual(changes(self.catalog, new), {"added": [], "changed": {}, "removed": []})
        row = next(row for row in new["records"] if row["id"] == "genesys:CRI001")
        row["url"] += "/"
        self.assertEqual(changes(self.catalog, new)["changed"], {"genesys:CRI001": ["url"]})

    def test_failed_facet_reconciliation_rejects_snapshot(self):
        row = next(row for row in self.catalog["records"] if row["id"] == "genesys:CIV063")
        row["accession_count"] += 1
        with self.assertRaisesRegex(ValueError, "facets do not reconcile"):
            validate(self.catalog)


if __name__ == "__main__":
    unittest.main()
