"""Focused tests for claims and request separation in the recommendation adapter."""

import io
import json
import unittest
from unittest.mock import Mock, patch

from coffee_mcp.official_product import Catalog, _catalog_details, lookup_official_product
from coffee_mcp.recommendation import _recipe_variant, recommend_brew


class RecommendationTest(unittest.TestCase):
    def test_catalog_lookup_only_requests_a_fixed_public_url(self):
        opener = Mock()
        opener.open.side_effect = lambda *_args, **_kwargs: io.BytesIO(
            json.dumps({"products": []}).encode()
        )
        catalog = Catalog("Example Coffee", "example.org", "coffee")
        with patch("coffee_mcp.official_product._CATALOGS", (catalog,)):
            with patch("coffee_mcp.official_product.build_opener", return_value=opener):
                status, rows = lookup_official_product("Example private-context-marker")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.org/collections/coffee/products.json?limit=250")
        self.assertIsNone(request.data)
        self.assertEqual((status, rows), ("no_credible_match", []))

    def test_conflicting_catalog_roast_tags_do_not_guess_a_roast(self):
        roast, _ = _catalog_details({"tags": ["Roast: Medium", "Roast: Medium Dark"]})
        self.assertIsNone(roast)

    def test_failed_identity_keeps_one_experiment_and_no_product_claim(self):
        with patch("coffee_mcp.recommendation._graph_lookup", return_value=("unresolved", [], None)):
            with patch("coffee_mcp.recommendation.lookup_official_product", return_value=("unavailable", [])):
                result = recommend_brew("Synthetic bag name", "more fruit")
        self.assertEqual(result["product"]["status"], "unverified")
        self.assertEqual(result["product"]["candidates"], [])
        self.assertEqual(result["studies"], [])
        self.assertEqual(result["experiment"]["intervention"], "tasting_temperature")
        self.assertIn("fruit note", result["experiment"]["compare"][0])

    def test_pike_place_request_needs_no_brew_equipment_to_compare_finished_cups(self):
        result = recommend_brew("Starbucks Pike Place", "How do I make Starbucks Pike Place more chocolatey?")
        self.assertEqual(result["product"]["status"], "ambiguous")
        self.assertEqual(len(result["product"]["candidates"]), 9)
        self.assertEqual(result["product"]["family_context"]["id"], "family:starbucks:pike-place")
        self.assertEqual(result["experiment"]["intervention"], "post_brew_dilution")
        self.assertIsNone(result["equipment"]["question"])
        self.assertEqual(len(result["studies"]), 2)
        self.assertTrue(any("Neither study tested Pike Place" in line for line in result["study_limits"]))

    def test_recipe_discrepancy_preserves_printed_and_derived_ratios(self):
        recipe = {"facts": {"printed_ratio": "1:14", "mass_ratio_water_per_coffee": 15.5}}
        reviewed = _recipe_variant(recipe)
        self.assertEqual(reviewed["facts"]["printed_ratio"], "1:14")
        self.assertEqual(reviewed["facts"]["mass_ratio_water_per_coffee"], 15.5)
        self.assertTrue(reviewed["facts"]["ratio_discrepancy"])
        self.assertNotIn("ratio_discrepancy", recipe["facts"])
