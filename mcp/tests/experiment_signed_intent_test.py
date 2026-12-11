"""Check signed guardrails and two-sided identity on ordinary coffee requests."""

import os
import unittest
from unittest.mock import patch

from coffee_mcp.experiment_identity import resolve_experiment_products
from coffee_mcp.experiment_intent import parse_experiment_intent


def directions(intent):
    return {item["descriptor"]: (item["direction"], item.get("constraint_polarity"))
            for item in intent["targets"]}


class SignedIntentTest(unittest.TestCase):
    def setUp(self):
        off = patch.dict(os.environ, {"COFFEE_OFFICIAL_LOOKUP": "off"})
        off.start()
        self.addCleanup(off.stop)

    def test_brewer_with_product_and_negated_increase(self):
        intent = parse_experiment_intent(
            "On a V60 with Counter Culture Apollo, how can I bring out its flowers and citrus "
            "without making it more sour?"
        )
        self.assertEqual(intent["subject"]["name"], "Counter Culture Apollo")
        self.assertEqual(intent["subject"]["brew_method"], "pour_over")
        self.assertEqual(directions(intent), {
            "floral": ("increase", None), "citrus": ("increase", None),
            "sourness": ("preserve", "avoid_increase"),
        })

    def test_adversative_clause_does_not_lose_the_protection(self):
        intent = parse_experiment_intent(
            "My Café La Llave from a moka pot tastes too bitter, but I don’t want to lose the cocoa."
        )
        self.assertEqual(intent["subject"]["name"], "Café La Llave")
        self.assertEqual(intent["subject"]["brew_method"], "moka")
        self.assertEqual(directions(intent), {
            "bitterness": ("decrease", None), "cocoa": ("preserve", "avoid_decrease"),
        })

    def test_positive_counterexample_and_coordinated_guards(self):
        for sentence, expected in (
            ("More cocoa without more bitterness.",
             {"cocoa": ("increase", None), "bitterness": ("preserve", "avoid_increase")}),
            ("More bitterness without losing citrus.",
             {"bitterness": ("increase", None), "citrus": ("preserve", "avoid_decrease")}),
            ("Bring out floral aroma without losing cocoa or adding bitterness.",
             {"floral": ("increase", None), "cocoa": ("preserve", "avoid_decrease"),
              "bitterness": ("preserve", "avoid_increase")}),
            ("Without more or less sourness, I want more cocoa.",
             {"sourness": ("preserve", "maintain"), "cocoa": ("increase", None)}),
            ("Without a scale, I want more cocoa.",
             {"cocoa": ("increase", None)}),
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(directions(parse_experiment_intent(sentence)), expected)

    def test_named_cafe_reference_uses_its_own_source(self):
        intent = parse_experiment_intent(
            "Can I make a Starbucks Pike Place K-Cup taste more like a brewed Pike Place "
            "from the Starbucks café without losing cocoa?"
        )
        products = resolve_experiment_products(intent)
        pod = products["subject"]["candidates"][0]
        served = products["reference"]["candidates"][0]
        self.assertEqual((pod["format"], served["format"]), ("k_cup", "brewed"))
        self.assertEqual((pod["id"], served["id"]),
                         ("product:starbucks:pike-place:k-cup", "product:starbucks:pike-place:cafe-brew"))
        self.assertNotIn("tasting_notes", pod.get("facts", {}))
        self.assertFalse(products["same_product"])

    def test_cafe_purchase_is_not_a_served_drink(self):
        intent = parse_experiment_intent(
            "Compare Pike Place K-Cup with Pike Place ground coffee from the Starbucks café."
        )
        self.assertEqual(intent["reference"]["format"], "ground")
        products = resolve_experiment_products(intent)
        self.assertEqual(products["reference"]["candidates"][0]["format"], "ground")

    def test_unsupported_served_identity_stays_unverified(self):
        intent = parse_experiment_intent(
            "I want my Pike Place K-Cup to taste like a brewed Night Orchard from a café."
        )
        self.assertEqual(intent["reference"]["format"], "brewed")
        self.assertEqual(resolve_experiment_products(intent)["reference"]["reason"],
                         "served_listing_not_reviewed")

    def test_reference_name_does_not_capture_repeated_subject_from_later_sentence(self):
        intent = parse_experiment_intent(
            "Compare Onyx Monarch with An Unreviewed Blend. I want more cocoa in Monarch."
        )
        self.assertEqual(intent["reference"]["name"], "Unreviewed Blend")

    def test_compare_with_keeps_served_reference_and_negative_cap(self):
        intent = parse_experiment_intent(
            "How does my Hologram compare with a served cup of Hologram at the café? "
            "I'd like more orange but no extra bitterness."
        )
        self.assertEqual(intent["reference"]["format"], "brewed")
        target = next(row for row in intent["targets"] if row["descriptor"] == "bitterness")
        self.assertEqual(target["constraint_polarity"], "avoid_increase")
