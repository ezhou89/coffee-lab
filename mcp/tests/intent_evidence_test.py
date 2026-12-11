"""Exercise the audited coffee questions at both MCP entry points."""
import asyncio
import os
import unittest
from unittest.mock import patch

from coffee_mcp.server import coffee_brew_experiment, coffee_brew_recommendation

def run(request):
    return asyncio.run(coffee_brew_experiment(request))

class IntentEvidenceTest(unittest.TestCase):
    def setUp(self):
        offline = patch.dict(os.environ, {"COFFEE_OFFICIAL_LOOKUP": "off"})
        offline.start()
        self.addCleanup(offline.stop)

    def test_measured_ph_is_not_a_tasting_trial(self):
        result = run("How can I raise the measured pH of hot brewed Folgers Classic Roast in my drip machine? I mean pH, not perceived sourness.")
        self.assertIsNone(result["trial"])
        self.assertEqual(result["intent_scope"]["measurement"], "ph")
        self.assertEqual([o["descriptor"] for o in result["observations"]], ["pH"])

    def test_thin_folgers_keeps_body_and_does_not_dilute(self):
        result = run("My Folgers Classic Roast is thin and sour from my drip machine. How do I make it less sour next brew without making it thinner?")
        self.assertNotEqual((result["trial"] or {}).get("variable"), "serving_temperature")
        self.assertTrue(any(o["descriptor"] == "body" and o["direction"] == "preserve" for o in result["observations"]))
        self.assertIn("extraction", " ".join(result["limitations"]).lower())

    def test_strong_folgers_brew_goal_differs_from_finished_cup(self):
        finished = run("My already brewed cup of Folgers Classic Roast from a drip machine is strong and sour. Can I add water to make it less sour?")
        new = run("My Folgers Classic Roast from a drip machine is strong and sour. How do I make my next brew less sour?")
        self.assertEqual(finished["trial"]["variable"], "serving_strength")
        self.assertNotIn((new["trial"] or {}).get("variable"), ("serving_strength", "serving_temperature"))

    def test_same_bag_chocolate_taste_keeps_bitterness_separate(self):
        result = run("How do I get more chocolate taste out of this bag of Starbucks Pike Place Roast Ground in my drip machine without increasing bitterness?")
        self.assertEqual(result["trial"]["variable"], "brew_dose")
        self.assertEqual({o["descriptor"] for o in result["observations"]}, {"cocoa", "bitterness"})
        rows = [e for c in result["source_evidence"] for e in c["evidence"]]
        self.assertIn("10.1111/1750-3841.15326", " ".join(r["source_url"] for r in rows))
        self.assertIn("chocolate flavor intensity", rows[0]["endpoint"])

    def test_aroma_does_not_inherit_chocolate_taste_result(self):
        result = run("How do I get more chocolate aroma out of this bag of Starbucks Pike Place Roast Ground in my drip machine?")
        self.assertIsNone(result["trial"])

    def test_noticing_chocolate_is_not_rated_chocolate_intensity(self):
        result = run("How do I make the chocolate easier to notice without increasing bitterness in my medium roast from a drip machine?")
        self.assertEqual(result["intent_scope"]["sensory_goal"], "detection")
        self.assertIsNone(result["trial"])

    def test_explicit_dark_roast_overrides_product_listing(self):
        result = run("This Pike Place Roast Ground bag is labeled dark roast. How do I brew it to get more chocolate taste in my drip machine?")
        self.assertIsNone(result["trial"])

    def test_rejected_replacement_keeps_the_existing_bag(self):
        prompt = "How do I brew this bag of Starbucks Pike Place Roast Ground in my drip machine for more chocolate taste?"
        baseline = run(prompt)
        for wording in (
            "Rather than buying another bag, " + prompt,
            "I don't want to buy another bag. " + prompt,
            prompt + " I don't want to buy another bag.",
            "Without buying a new bag, " + prompt,
        ):
            with self.subTest(wording=wording):
                actual = run(wording)
                self.assertEqual(actual["intent_scope"]["operation"], "brew")
                self.assertEqual(actual["trial"], baseline["trial"])

    def test_alternative_and_blend_are_not_brew_trials(self):
        cases = [
            ("I have this bag of Starbucks Pike Place Roast, but I'd like something more chocolatey.", "clarify"),
            ("Find another bag more chocolatey than Starbucks Pike Place Roast.", "replace"),
            ("What can I blend with Starbucks Pike Place Roast for more chocolate?", "blend"),
        ]
        for request, scope in cases:
            with self.subTest(request=request):
                result = run(request)
                self.assertEqual(result["intent_scope"]["operation"], scope)
                self.assertIsNone(result["trial"])

    def test_cold_vs_hot_immersion_uses_same_coffee_and_both_endpoints(self):
        result = run("For the same coffee, should I try hot or cold full immersion to make it less sour and less bitter? I can brew either way and serve both cold.")
        self.assertEqual(result["trial"]["variable"], "method")
        self.assertEqual({o["descriptor"] for o in result["observations"]}, {"sourness", "bitterness"})
        self.assertIn("same cold temperature", result["trial"]["procedure"])

    def test_hot_drip_is_not_silently_treated_as_hot_immersion(self):
        result = run("Compare hot drip from my coffee maker with cold full immersion for less sourness.")
        self.assertIsNone(result["trial"])

    def test_cold_baseline_does_not_reverse_grade_of_evidence(self):
        result = run("I brew cold full immersion. Would switching to hot full immersion make the same coffee less sour?")
        self.assertIsNone(result["trial"])

    def test_compatibility_tool_does_not_resurrect_generic_dilution(self):
        result = asyncio.run(coffee_brew_recommendation(
            "Folgers Classic Roast", "less sour next brew without making it thinner",
            baseline="thin and sour", brew_method="automatic_drip",
        ))
        self.assertIsNone(result["experiment"])
        self.assertNotEqual(result["status"], "taste_comparison")
