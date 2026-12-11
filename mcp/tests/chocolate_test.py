"""Run with PYTHONPATH=src python -m unittest discover -s tests -p chocolate_test.py."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from coffee_mcp.chocolate import suggest_chocolate_brew


_FROST = {
    "source": "Frost, Ristenpart and Guinard (2020)",
    "url": "https://doi.org/10.1111/1750-3841.15326",
    "applicability": "Medium-roast drip coffee in the study.",
    "finding": "Dark-chocolate flavor decreased as brew strength increased.",
    "limitations": "One coffee.",
}

_DRYAD = {
    "source": "Ristenpart, Cotter and Guinard (2023)",
    "url": "https://doi.org/10.25338/B8993H",
    "applicability": "Two target-strength levels in a consumer drip study.",
    "finding": "More dark-chocolate checkboxes at higher target strength.",
    "limitations": "Checkboxes, with a separate overall liking rating.",
}


class ChocolateAdvisorTest(unittest.TestCase):
    def test_bundled_study_supports_one_controlled_comparison(self):
        unrelated = {**_FROST, "source": "Unrelated study", "url": "https://example.org"}
        with tempfile.TemporaryDirectory() as package:
            resource = Path(package) / "chocolate_evidence.json"
            resource.write_text(
                json.dumps({"records": [None, unrelated, _FROST, _DRYAD]}), encoding="utf-8"
            )
            with patch("coffee_mcp.chocolate.files", return_value=Path(package)):
                result = suggest_chocolate_brew(
                    " Automatic Drip ", "medium-roast", "My usual cup tastes too strong."
                )
        self.assertEqual(result["status"], "suggestion")
        self.assertEqual(result["evidence"], [_FROST, _DRYAD])
        self.assertIn("60 mL into each", result["steps"][0])
        self.assertIn("5 mL (1 teaspoon)", result["steps"][1])
        self.assertIn("after brewing", result["steps"][1])
        self.assertIn("same temperature", result["steps"][2])
        self.assertIn("extracted from the grounds was the same", result["limitations"][0])

    def test_known_model_and_method_labels_are_accepted(self):
        for brewer in (
            "Moccamaster KBGV Select drip",
            "drip coffee (Moccamaster KBGV Select)",
            "Moccamaster KBGV Select (automatic drip)",
            "Automatic drip, Moccamaster KBGV Select",
            "Moccamaster drip coffee maker",
        ):
            with self.subTest(brewer=brewer):
                result = suggest_chocolate_brew(brewer, "medium roast", "too strong")
                self.assertEqual(result["status"], "suggestion")

    def test_selected_method_works_without_a_model_and_rejects_conflicts(self):
        result = suggest_chocolate_brew(roast="medium roast", brew_method="automatic_drip")
        self.assertEqual(result["status"], "suggestion")
        for brewer in ("espresso", "Moccamaster KBGV Select drip / espresso"):
            with self.subTest(brewer=brewer):
                result = suggest_chocolate_brew(brewer, "medium", brew_method="automatic_drip")
                self.assertEqual(result["status"], "unsupported")
                self.assertFalse(result["steps"])

    def test_missing_inputs_and_out_of_scope_inputs_have_no_recipe(self):
        cases = [
            ("", "", "", "needs_input", ["brewer", "roast"]),
            ("drip", "medium", "Not too strong", "taste_comparison", []),
            ("drip", "medium", "Strong but balanced", "taste_comparison", []),
            ("drip", "medium-dark", "Too strong", "unsupported", []),
            ("V60", "medium", "Too strong", "unsupported", []),
            ("espresso", "medium", "Too strong", "unsupported", []),
            ("Moccamaster KBGV Select drip / espresso", "medium", "Too strong", "unsupported", []),
            ("Moccamaster KBGV Select (espresso)", "medium", "Too strong", "unsupported", []),
            ("Moccamaster KBGV Select, not drip", "medium", "Too strong", "unsupported", []),
            ("espresso or Moccamaster drip", "medium", "Too strong", "unsupported", []),
            ("Please use my Moccamaster drip", "medium", "Too strong", "unsupported", []),
            ("Moccamaster KBGV Select drip", "", "", "needs_input", ["roast"]),
            ("Moccamaster KBGV Select drip", "Peet's Big Bang", "", "unsupported", []),
        ]
        with patch("coffee_mcp.chocolate.files") as package_files:
            for brewer, roast, baseline, status, missing in cases:
                with self.subTest(brewer=brewer, roast=roast, baseline=baseline):
                    result = suggest_chocolate_brew(brewer, roast, baseline)
                    self.assertEqual(result["status"], status)
                    self.assertEqual(result["missing"], missing)
                    self.assertEqual(result["steps"], [])
                    self.assertEqual(result["evidence"], [])
            package_files.assert_not_called()

    def test_unavailable_evidence_does_not_produce_a_sourced_adjustment(self):
        with tempfile.TemporaryDirectory() as package:
            with patch("coffee_mcp.chocolate.files", return_value=Path(package)):
                missing = suggest_chocolate_brew("drip", "medium", "too strong")
                resource = Path(package) / "chocolate_evidence.json"
                resource.write_text("{", encoding="utf-8")
                invalid = suggest_chocolate_brew("drip", "medium", "too strong")
                resource.write_text(json.dumps({"records": [_FROST]}), encoding="utf-8")
                incomplete = suggest_chocolate_brew("drip", "medium", "too strong")
        for result in (missing, invalid, incomplete):
            self.assertEqual(result["status"], "unsupported")
            self.assertEqual(result["evidence"], [])
            self.assertEqual(result["steps"], [])
