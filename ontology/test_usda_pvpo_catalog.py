"""Guard the distinction between registration evidence and cup measurements."""

from copy import deepcopy
from pathlib import Path
import unittest

from usda_pvpo_catalog import diff, load


class UsdaPvpoCatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = load(Path(__file__).with_name("usda-pvpo-coffee.json"))

    def test_experimental_names_are_attributed_to_registration_ids(self):
        rows = {row["experimental_name"]: row for row in self.catalog["records"]}
        self.assertEqual(set(rows), {"KSA-38", "KSA-52", "Siren 1"})
        self.assertEqual(rows["KSA-38"]["registered_name"], "Jazan Light")
        self.assertEqual(rows["KSA-38"]["application_number"], "202300026")
        self.assertEqual(self.catalog["coffee_registration_rows_imported"], 3)
        self.assertEqual(self.catalog["prepared_cup_rows_imported"], 0)

    def test_workbook_row_movement_does_not_change_registration(self):
        new = deepcopy(self.catalog)
        new["records"][0]["source_row"] += 10
        new["artifact_sha256"] = "different"
        result = diff(self.catalog, new)
        self.assertEqual(result, {
            "added": [], "removed": [], "changed": {}, "artifact_changed": True,
        })
        new["records"][0]["certificate_status"] = "Other status"
        self.assertEqual(diff(self.catalog, new)["changed"], {
            new["records"][0]["id"]: ["certificate_status"],
        })


if __name__ == "__main__":
    unittest.main()
