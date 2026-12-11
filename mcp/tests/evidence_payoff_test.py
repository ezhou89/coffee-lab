"""Check that research scope and identity separation change the trial selected."""

import unittest
from unittest.mock import patch

from coffee_mcp.recommendation import recommend_brew


class EvidencePayoffTest(unittest.TestCase):
    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_strength_trial_for_matching_drip_flavor_evidence(self, _lookup):
        response = recommend_brew("Synthetic unverified bag", "less bitterness", "Automatic drip")
        self.assertEqual(response["experiment"]["intervention"], "post_brew_dilution")
        self.assertEqual(response["product"]["candidates"], [])
        self.assertEqual(response["evidence_path"]["lot"]["status"], "unverified")
        link, = response["evidence_path"]["study_links"]
        self.assertEqual(link["join_scope"], "same_preparation_condition")
        self.assertEqual(link["panel_outcome"], "bitter intensity")
        self.assertEqual(link["compound_measurements"], "not_measured")
        self.assertEqual(link["liking"], "not_measured")

    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_immersion_trial_only_with_matching_method_and_endpoint(self, _lookup):
        chosen = recommend_brew("Synthetic unverified bag", "more floral", "French press")
        unsuitable = recommend_brew("Synthetic unverified bag", "more floral", "Espresso")
        self.assertEqual(chosen["experiment"]["intervention"], "immersion_workflow")
        self.assertEqual(chosen["evidence_path"]["study_links"][0]["panel_outcome"], "floral intensity")
        self.assertEqual(unsuitable["experiment"]["intervention"], "tasting_temperature")
        self.assertEqual(unsuitable["studies"], [])

    def test_guide_choice_keeps_published_versions_and_scope(self):
        response = recommend_brew("Onyx Monarch", "more fruit", "Kalita Wave")
        path = response["evidence_path"]
        self.assertEqual(response["experiment"]["intervention"], "recipe_baseline")
        self.assertEqual(path["recipe_baseline_id"], "recipe:onyx:monarch:kalita-25-400")
        variants = {row["scope"]: row for row in path["recipe_options"]}
        general = variants["general_method_shown_for_product"]
        self.assertEqual((general["printed_ratio"], general["mass_ratio"]), ("1:15", 15.625))
        self.assertTrue(general["ratio_discrepancy"])
        self.assertEqual(path["lot"]["status"], "unverified")
        self.assertIn("complete recipes", response["experiment"]["steps"][-1])

    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_finished_cup_wins_over_brew_workflow(self, _lookup):
        response = recommend_brew("Synthetic unverified bag", "more floral", "French press", baseline="already brewed")
        self.assertEqual(response["experiment"]["intervention"], "post_brew_dilution")
        self.assertEqual(response["studies"], [])
        self.assertIsNone(response["equipment"]["question"])

    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_verified_or_ambiguous_cultivar_stays_separate_from_bag(self, _lookup):
        verified = recommend_brew("Synthetic package", "more floral", cultivar_label="Obata Red")
        ambiguous = recommend_brew("Synthetic package", "more floral", cultivar_label="Roubi 4")
        reference = verified["evidence_path"]["cultivar_reference"]
        self.assertEqual(reference["status"], "identified")
        self.assertEqual(reference["bag_link"], "unverified")
        self.assertEqual(verified["product"]["status"], "unverified")
        alternatives = ambiguous["evidence_path"]["cultivar_reference"]
        self.assertEqual(alternatives["status"], "ambiguous")
        self.assertEqual(len(alternatives["candidates"]), 2)

    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_cold_vs_drip_evidence_preserves_the_tie_and_unmatched_bag(self, _lookup):
        response = recommend_brew("Synthetic package", "less bitter", "cold brew versus automatic drip")
        self.assertEqual(response["experiment"]["intervention"], "brew_method_comparison")
        study = response["evidence_path"]["study_links"][0]
        self.assertEqual(study["join_scope"], "preparation_protocol")
        self.assertEqual(study["user_bag_equivalence"], "unverified")
        pairs = study["paired_scores"]
        self.assertEqual(len(pairs), 4)
        self.assertTrue(any(row["cold-brew"]["mean"] == row["coffee-maker"]["mean"] for row in pairs))

    @patch("coffee_mcp.recommendation.lookup_official_product", return_value=("disabled", []))
    def test_comparison_normalizes_filter_names_and_respects_scope(self, _lookup):
        alternate = recommend_brew("Synthetic package", "less bitter", "electric filter versus refrigerated immersion")
        typed = recommend_brew(
            "Synthetic package", "less bitter if I switch to cold brew", brew_method="automatic_drip",
        )
        moka = recommend_brew("Synthetic package", "less bitter", "moka pot versus refrigerated immersion")
        self.assertEqual(alternate["experiment"]["intervention"], "brew_method_comparison")
        self.assertEqual(typed["experiment"]["intervention"], "brew_method_comparison")
        self.assertEqual(moka["experiment"]["intervention"], "tasting_temperature")
        self.assertEqual(moka["studies"], [])

    def test_home_method_provenance_does_not_carry_into_the_cafe_cup(self):
        home = recommend_brew("Starbucks At Home Pike Place Roast Ground", "more cocoa")
        cafe = recommend_brew("Pike Place Brewed Coffee", "more cocoa")
        self.assertEqual(home["product"]["status"], "graph_match")
        guide, = home["evidence_path"]["home_recipe_baselines"]
        self.assertEqual(guide["relationship"], "format_compatible_generic_guide")
        self.assertIn("10 g of coffee and 180 mL", home["experiment"]["steps"][0])
        self.assertNotIn("home_recipe_baselines", cafe["evidence_path"])
        self.assertEqual(cafe["evidence_path"]["prepared_cup"]["status"], "unmeasured")
