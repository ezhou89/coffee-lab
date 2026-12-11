"""Verify source-specific identity and deterministic coverage intake."""

import json
import subprocess
import sys
import unittest

from source_registry import HERE, diff, load_registry, resolve


class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()

    def test_pike_place_requires_both_channel_and_format(self):
        rows = resolve(self.registry, "Pike Place")
        self.assertEqual(rows["status"], "ambiguous")
        self.assertEqual(len(rows["candidates"]), 9)
        brewed = resolve(self.registry, "Pike Place", kind="brewed_menu_item")
        row, = brewed["candidates"]
        self.assertEqual(brewed["status"], "resolved")
        self.assertEqual(row["format"], "brewed")
        self.assertNotIn("recipe_variants", row)
        self.assertNotIn("sensory_observations", row)
        self.assertEqual(row["facts"]["tasting_notes"], ["cocoa", "praline"])
        family = self.registry["product_families"]["family:starbucks:pike-place"]
        self.assertEqual(len(family["member_ids"]), 9)
        self.assertEqual(len(family["references"]), 4)
        packaged = resolve(self.registry, "Starbucks Shop Pike Place Roast Whole Bean")
        product, = packaged["candidates"]
        self.assertEqual(product["facts"], {
            "roast": "medium", "tasting_notes": ["cocoa", "rich praline"],
            "tasting_notes_basis": "roaster_reported",
        })
        self.assertEqual(product["references"][0]["url"],
                         "https://www.shop.starbucks.com/products/starbucks-pike-place-roast")

    def test_installed_projection_matches_ledger_products(self):
        projection = HERE.parent / "mcp" / "src" / "coffee_mcp" / "source_registry.json"
        projected = json.loads(projection.read_text(encoding="utf-8"))
        self.assertEqual(projected, {"schema_version": 1, "identities": {
            key: row for key, row in self.registry["identities"].items()
            if row["kind"] in {"product", "recipe", "brewed_menu_item"}
        }, "product_families": self.registry["product_families"]})

    def test_monarch_sources_preserve_conflicting_kalita_parameters(self):
        variants = resolve(self.registry, "Monarch Kalita", kind="recipe")
        self.assertEqual(variants["status"], "ambiguous")
        self.assertEqual({(r["facts"]["dose_g"], r["facts"]["water_g"]) for r in variants["candidates"]},
                         {(25, 400), (16, 250)})
        scoped = resolve(self.registry, "Monarch Kalita", kind="recipe",
                         source_id="recipe:onyx:monarch:kalita-16-250")
        row, = scoped["candidates"]
        self.assertEqual(row["facts"]["printed_ratio"], "1:15")
        self.assertEqual(row["facts"]["mass_ratio_water_per_coffee"], 15.625)
        self.assertEqual(row["recipe_scope"], "general_method_shown_for_product")
        primary, = resolve(self.registry, "product:onyx:monarch")["candidates"]
        self.assertEqual(len(primary["recipe_variants"]), 2)

    def test_kasp_adds_identity_without_resolving_combined_label_or_roubi_conflicts(self):
        result = resolve(self.registry, "Anacafe 14", kind="cultivar")
        self.assertEqual(result["status"], "resolved")
        row, = result["candidates"]
        self.assertEqual(row["cultivar"]["source"], "wcr:kasp-cc0-reference-2023")
        self.assertEqual(row["cultivar"]["taxon"], "Coffea arabica")
        roubi = resolve(self.registry, "Roubi 4", kind="cultivar")
        self.assertEqual(roubi["status"], "ambiguous")
        self.assertEqual({r["slug"] for r in roubi["candidates"]}, {"roubi-3", "roubi-4"})
        composite, = [row for row in self.registry["items"].values()
                      if row.get("selector") == "Variety=PacasTekisic"]
        self.assertEqual(composite["status"], "conflicting")
        self.assertNotIn("identity_id", composite)

    def test_family_denominators_and_diff_from_real_entry_point(self):
        index = self.registry
        self.assertEqual(index["families"]["varieties:reconciled_profile_links"]["unique"], 117)
        self.assertEqual(index["families"]["wcr:kasp_variety_codes"]["source_rows"], 1420)
        self.assertEqual(index["families"]["starbucks:recipe_overview"]["advertised"], 180)
        self.assertTrue(index["families"]["onyx:en-us:coffee_collection"]["terminal_verified"])
        before = json.loads(subprocess.check_output(
            [sys.executable, "-B", str(HERE / "source_registry.py"), "build"], text=True))
        self.assertTrue(all(not ids for group in diff(before, index).values() for ids in group.values()))
        probe = {**index, "items": dict(index["items"])}
        url = "https://example.com/new-public-source"
        probe["items"][url] = {"status": "unresolved"}
        self.assertEqual(diff(before, probe)["items"]["added"], [url])


if __name__ == "__main__":
    unittest.main()
