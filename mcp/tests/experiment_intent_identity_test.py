"""Focused request-level checks with the real packed Coffee Lab graph."""

import os
import unittest
from unittest.mock import patch

from coffee_mcp.experiment_identity import resolve_experiment_products
from coffee_mcp.experiment_intent import parse_experiment_intent


class ExperimentIntentIdentityTest(unittest.TestCase):
    def setUp(self):
        offline = patch.dict(os.environ, {"COFFEE_OFFICIAL_LOOKUP": "off"})
        offline.start()
        self.addCleanup(offline.stop)

    def test_apollo_retains_both_modalities_and_equipment(self):
        intent = parse_experiment_intent(
            "I brew Counter Culture Apollo in a V60. Can I turn up the floral aroma "
            "and citrus flavor? I can only split this one brew."
        )
        self.assertEqual(intent["subject"]["name"], "Counter Culture Apollo")
        self.assertEqual(intent["subject"]["brew_method"], "pour_over")
        self.assertEqual(
            [(item["wording"], item["modality"], item["direction"]) for item in intent["targets"]],
            [("floral", "aroma", "increase"), ("citrus", "flavor", "increase")],
        )
        self.assertIn("one_brew_only", {item["kind"] for item in intent["constraints"]})

    def test_one_descriptor_in_two_modalities_stays_two_measures(self):
        intent = parse_experiment_intent("How do I get more floral aroma and flavor from Onyx Monarch?")
        self.assertEqual(
            [(item["modality"], item["direction"]) for item in intent["targets"]],
            [("aroma", "increase"), ("flavor", "increase")],
        )

    def test_reference_pod_and_cafe_never_share_facts(self):
        intent = parse_experiment_intent(
            "Can I make my Pike Place K-Cup taste like the Starbucks café cup, "
            "with less bitterness without losing cocoa?"
        )
        self.assertEqual(intent["relation"], "match")
        self.assertEqual([item["direction"] for item in intent["targets"]], ["decrease", "preserve"])
        products = resolve_experiment_products(intent)
        pod = products["subject"]["candidates"][0]
        served = products["reference"]["candidates"][0]
        self.assertEqual((pod["format"], served["format"]), ("k_cup", "brewed"))
        self.assertNotIn("tasting_notes", pod.get("facts", {}))
        self.assertIn("tasting_notes", served["facts"])
        self.assertIs(products["same_product"], False)

    def test_unqualified_family_and_generic_pod_are_typed_ambiguity(self):
        intent = parse_experiment_intent(
            "Compare Starbucks Pike Place pods with the café cup."
        )
        products = resolve_experiment_products(intent)
        self.assertEqual(products["subject"]["status"], "ambiguous")
        formats = {row["format"] for row in products["subject"]["candidates"]}
        self.assertEqual(formats, {"k_cup", "nespresso_original", "vertuo"})
        self.assertEqual(products["reference"]["status"], "graph_match")
        self.assertIsNone(products["same_product"])

    def test_different_named_products_remain_distinct_without_format_guess(self):
        intent = parse_experiment_intent(
            "Compare Onyx Monarch whole bean with Counter Culture Hologram whole bean."
        )
        products = resolve_experiment_products(intent)
        self.assertEqual(products["subject"]["candidates"][0]["id"], "product:onyx:monarch")
        self.assertEqual(products["reference"]["candidates"][0]["id"], "product:counter-culture:hologram")
        self.assertIs(products["same_product"], False)

    def test_same_product_with_two_public_aliases_matches_canonical_id(self):
        intent = parse_experiment_intent("Compare Counter Culture Coffee Hologram with Hologram.")
        products = resolve_experiment_products(intent)
        self.assertIs(products["same_product"], True)
        self.assertIsNot(products["subject"]["candidates"][0], products["reference"]["candidates"][0])

    def test_scope_failure_preserves_target_and_avoids_product_lookup(self):
        intent = parse_experiment_intent("Make my Apollo into a latte with more citrus flavor.")
        self.assertEqual(intent["status"], "out_of_scope")
        self.assertEqual(intent["targets"][0]["modality"], "flavor")
        with patch("coffee_mcp.experiment_identity.lookup_official_product") as lookup:
            products = resolve_experiment_products(intent)
        lookup.assert_not_called()
        self.assertEqual(products["subject"]["status"], "not_requested")

    def test_earlier_user_brewer_does_not_turn_into_later_reference_method(self):
        intent = parse_experiment_intent(
            "My Onyx Monarch in a moka pot tastes bitter. Could paper-filter advice help?"
        )
        self.assertEqual(intent["subject"]["brew_method"], "moka")

    def test_flat_white_and_black_with_milk_chocolate_note_are_distinct(self):
        self.assertEqual(parse_experiment_intent(
            "My Apollo with milk chocolate notes should stay black."
        )["status"], "ready")
        self.assertEqual(parse_experiment_intent(
            "Make a flat white with this bag."
        )["status"], "out_of_scope")

    def test_postpositive_goal_and_cost_condition_keep_distinct_directions(self):
        intent = parse_experiment_intent(
            "I want bergamot and rose to stand out. I won't sacrifice cacao."
        )
        self.assertEqual(
            {item["descriptor"]: item["direction"] for item in intent["targets"]},
            {"citrus": "increase", "floral": "increase", "cocoa": "preserve"},
        )
        intent = parse_experiment_intent("Can I reduce the bitterness if it costs the cacao?")
        self.assertEqual(
            {item["descriptor"]: item["direction"] for item in intent["targets"]},
            {"bitterness": "decrease", "cocoa": "preserve"},
        )

    def test_relative_cafe_comparison_identifies_reference_separately(self):
        intent = parse_experiment_intent(
            "Pike Place at the cafe tasted sweeter than my Pike Place pods. Can I match it?"
        )
        self.assertEqual(intent["relation"], "match")
        self.assertEqual(intent["subject"]["format"], "pod")
        self.assertEqual(intent["reference"]["format"], "brewed")

    def test_product_name_does_not_override_explicit_moka_brewer(self):
        intent = parse_experiment_intent(
            "My Cafe Espresso Reserve in the moka pot is too bitter."
        )
        self.assertEqual(intent["subject"]["brew_method"], "moka")

    def test_same_listing_cannot_confirm_formats_the_graph_does_not_state(self):
        intent = parse_experiment_intent("Compare Hologram whole bean with Counter Culture Coffee Hologram pods.")
        products = resolve_experiment_products(intent)
        self.assertEqual(products["subject"]["reason"], "format_unverified")
        self.assertEqual(products["reference"]["reason"], "format_unverified")
        self.assertIsNone(products["same_product"])

    def test_request_format_does_not_resolve_region_variants_with_no_format(self):
        products = resolve_experiment_products(parse_experiment_intent(
            "Compare Monarch whole bean with Onyx Monarch pods."
        ))
        self.assertEqual(products["subject"]["status"], "ambiguous")
        self.assertEqual(products["subject"]["reason"], "format_unverified")
        self.assertIsNone(products["same_product"])

    def test_prepared_reference_does_not_share_retail_identity(self):
        intent = parse_experiment_intent(
            "Compare Apollo beans with the Apollo prepared cup. "
            "I want more citrus without taking away cocoa."
        )
        products = resolve_experiment_products(intent)
        self.assertEqual(intent["reference"]["format"], "brewed")
        self.assertIsNone(products["same_product"])
        self.assertEqual(
            {item["descriptor"]: item["direction"] for item in intent["targets"]},
            {"citrus": "increase", "cocoa": "preserve"},
        )

    def test_own_excess_bitterness_implies_reduction_without_losing_cocoa(self):
        intent = parse_experiment_intent(
            "My Kimbo in the moka pot tastes too bitter. I want to keep the cocoa."
        )
        self.assertEqual(
            {target["descriptor"]: target["direction"] for target in intent["targets"]},
            {"bitterness": "decrease", "cocoa": "preserve"},
        )

    def test_qualified_and_neutral_bitterness_are_observations(self):
        for sentence in (
            "My coffee tastes bitter.",
            "My coffee tastes more bitter than the reference.",
            "My coffee tastes too bitter next to the café cup.",
            "My coffee tastes too bitter if I let it cool.",
            "If my coffee tastes too bitter, I will write it down.",
            "My coffee is not too bitter.",
        ):
            with self.subTest(sentence=sentence):
                intent = parse_experiment_intent(sentence)
                directions = [target["direction"] for target in intent["targets"]
                              if target["descriptor"] == "bitterness"]
                self.assertEqual(directions, ["observe"])
