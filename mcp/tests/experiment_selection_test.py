import unittest

from coffee_mcp.experiment_selection import SelectionIntent, select_intervention


class ExperimentSelectionAcceptance(unittest.TestCase):
    def test_cafe_gap_gets_one_isolated_strength_trial_with_cocoa_veto(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="cafe_match", direction="match",
            reference_difference="weaker", preserve_flavor="cocoa",
            feasible=("method", "brew_temperature", "serving_strength"),
            comparator_method="cold_immersion",
        ))
        trial = result["first_trial"]
        self.assertEqual(result["status"], "trial")
        self.assertEqual(trial["control"], "serving_strength")
        self.assertEqual(trial["scope"], "isolated_serving_strength")
        self.assertEqual(trial["observations"], ["strength", "cocoa aroma", "cocoa taste"])
        self.assertIn("café cup", trial["comparator"])
        self.assertIn("undiluted", trial["procedure"])
        self.assertIn("baseline", trial["next_steps"]["protected_flavor_weaker"])
        self.assertIn("closer", trial["next_steps"]["goal_improves"])
        self.assertNotIn("recipe", trial["procedure"])

    def test_unknown_cafe_direction_has_a_reference_diagnostic(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="cafe_match", direction="match",
            preserve_flavor="cocoa", feasible=("serving_strength",),
        ))
        self.assertEqual(result["status"], "abstain")
        self.assertIsNone(result["first_trial"])
        self.assertIn("cocoa aroma", result["diagnostic"]["observations"])
        self.assertIn("weaker or stronger", result["diagnostic"]["procedure"])

    def test_a_stronger_finished_cup_is_not_promised(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="cafe_match", direction="match",
            reference_difference="stronger", feasible=("serving_strength",),
        ))
        self.assertIsNone(result["first_trial"])

    def test_immersion_does_not_average_conflicting_study_directions(self):
        result = select_intervention(SelectionIntent(
            method="hot_immersion", endpoint="bitterness", direction="decrease",
            comparator_method="cold_immersion", feasible=("method",),
            preserve_flavor="cocoa",
        ))
        trial = result["first_trial"]
        self.assertEqual(trial["scope"], "whole_preparation")
        method = next(row for row in result["comparisons"] if row["control"] == "method")
        self.assertEqual(method["status"], "conditional")
        study, contrast = method["evidence"]
        self.assertEqual(study["endpoint"], "bitterness_intensity")
        self.assertEqual(study["direction_for_comparison"], "lower")
        self.assertEqual(contrast["fit"], "different_conditions")
        narino = next(pair for pair in contrast["pairs"] if pair["study_coffee"] == "narino")
        self.assertEqual(narino["measures"]["taste_bitter"]["direction"], "higher")
        self.assertTrue(narino["measures"]["taste_bitter"]["shared_comparison_group"])
        self.assertEqual(narino["measures"]["aroma_cocoa"]["direction"], "higher")
        self.assertEqual(narino["measures"]["taste_cocoa"]["direction"], "lower")
        self.assertIn("baseline", trial["next_steps"]["protected_flavor_weaker"])

    def test_cold_grind_uses_matched_time_and_keeps_cocoa_as_guardrail(self):
        intent = SelectionIntent(
            method="cold_immersion", endpoint="strength", direction="decrease",
            cold_brew_temperature_c=20, cold_brew_hours=14, current_grind="coarse",
            feasible=("grind",), preserve_flavor="cocoa",
        )
        result = select_intervention(intent)
        self.assertEqual(result["first_trial"]["control"], "grind")
        self.assertIn("medium", result["first_trial"]["procedure"])
        comparison = next(row for row in result["comparisons"] if row["control"] == "grind")
        self.assertEqual(comparison["evidence"][0]["endpoint"], "total_dissolved_solids")
        self.assertIsNone(select_intervention(intent, graph={})["first_trial"])

    def test_grind_direction_does_not_transfer_to_home_hot_drip_or_refrigerated_immersion(self):
        for method in ("automatic_drip", "cold_immersion"):
            with self.subTest(method=method):
                result = select_intervention(SelectionIntent(
                    method=method, endpoint="strength", direction="decrease",
                    cold_brew_temperature_c=4, cold_brew_hours=14, current_grind="coarse",
                    feasible=("grind",),
                ))
                self.assertIsNone(result["first_trial"])

    def test_espresso_and_moka_do_not_inherit_filter_or_immersion_effects(self):
        for method in ("espresso", "moka"):
            with self.subTest(method=method):
                result = select_intervention(SelectionIntent(
                    method=method, endpoint="bitterness", direction="decrease",
                    comparator_method="cold_immersion", preserve_flavor="cocoa",
                    feasible=("serving_strength", "grind", "brew_temperature", "method"),
                ))
                self.assertIsNone(result["first_trial"])
                self.assertTrue(all(not row["evidence"] for row in result["comparisons"]))
                self.assertIn("cocoa taste", result["diagnostic"]["observations"])

    def test_heo_is_a_whole_method_comparison_and_reports_study_means(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="bitterness", direction="decrease",
            comparator_method="cold_immersion", feasible=("method",),
        ))
        trial = result["first_trial"]
        self.assertEqual(trial["scope"], "whole_preparation")
        method = result["comparisons"][0]["evidence"][0]
        self.assertEqual(method["study_id"], "paper:heo-2020")
        self.assertEqual(method["endpoint"], "bitterness_intensity")
        self.assertEqual(len(method["pairs"]), 4)
        self.assertIn("coffee-maker", method["comparator"])

    def test_hot_drip_temperature_at_matched_tds_pe_does_not_supply_a_direction(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="bitterness", direction="decrease",
            feasible=("brew_temperature",),
        ))
        self.assertIsNone(result["first_trial"])
        self.assertEqual(result["comparisons"][0]["status"], "no_direction")
        self.assertEqual(result["comparisons"][0]["evidence"][0]["study_id"],
                         "batali-2020-hot-drip-temperature")

    def test_two_unsupported_changes_keep_separate_observations_without_a_recipe_change(self):
        result = select_intervention(SelectionIntent(
            method="pour_over", endpoint="citrus", direction="increase",
            additional_targets=("floral",), additional_guardrails=("sourness",),
            feasible=("serving_strength",),
        ))
        self.assertIsNone(result["first_trial"])
        self.assertEqual(result["diagnostic"]["observations"], ["citrus", "floral", "sourness"])
        self.assertEqual(result["diagnostic"]["protected_flavors"], ["sourness"])
        self.assertIn("your usual brew", result["diagnostic"]["procedure"])

    def test_home_reference_keeps_two_flavors_and_holds_preparation(self):
        result = select_intervention(SelectionIntent(
            method="automatic_drip", endpoint="toffee", direction="increase",
            preserve_flavor="cocoa", reference_kind="coffee", feasible=("grind",),
        ))
        self.assertIsNone(result["first_trial"])
        diagnostic = result["diagnostic"]
        self.assertEqual(diagnostic["observations"], ["toffee", "cocoa aroma", "cocoa taste"])
        self.assertIn("same brewer, recipe and serving temperature", diagnostic["procedure"])
        self.assertIn("weakens a protected note", diagnostic["next_step"])
