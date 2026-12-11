"""Assemble one read-only tasting experiment from intent, sources and a trial."""

import re
from typing import Literal, NotRequired, TypedDict

from coffee_mcp.experiment_identity import ComparativeIdentity, resolve_experiment_products
from coffee_mcp.experiment_intent import parse_experiment_intent
from coffee_mcp.intent_scope import IntentScope, scope_request
from coffee_mcp.chocolate import drip_chocolate_studies
from coffee_mcp.brew_evidence import drip_transfer_study
from coffee_mcp.experiment_selection import SelectionIntent, select_intervention
from coffee_mcp.recommendation import _recipe_variant


class Observation(TypedDict):
    descriptor: str
    direction: str
    modality: str
    constraint_polarity: NotRequired[Literal["avoid_increase", "avoid_decrease", "maintain"]]


class RecipeArm(TypedDict):
    label: str
    scope: str
    dose_g: float
    water_g: float
    brew_water_f: float
    grind_um: int
    pours_seconds_and_cumulative_g: list[list[int]]
    drain_s: int
    printed_ratio: str
    water_per_gram_coffee: float
    ratio_discrepancy: bool
    references: list[dict]


class Trial(TypedDict):
    variable: str
    control: str
    comparison: str
    fixed: list[str]
    procedure: str
    recipe_arms: NotRequired[list[RecipeArm]]


class Decision(TypedDict):
    condition: str
    next_action: str


class BrewExperiment(TypedDict):
    status: Literal["ready", "clarify", "out_of_scope", "insufficient_evidence"]
    identity: ComparativeIdentity
    intent_scope: NotRequired[IntentScope]
    trial: Trial | None
    observations: list[Observation]
    decisions: list[Decision]
    source_evidence: list[dict]
    limitations: list[str]
    question: str | None


_METHODS = {
    "automatic_drip": "automatic_drip",
    "pour_over": "manual_filter",
    "full_immersion": "hot_immersion",
    "cold_brew": "cold_immersion",
    "moka": "moka",
    "espresso": "espresso",
    "pod": "other",
}


def _brew_dose_trial() -> Trial:
    return Trial(
        variable="brew_dose", control="Brew A with your usual coffee dose.",
        comparison="For B, use about 5% less ground coffee with the same amount of brew water.",
        fixed=["Same bag, grind, brewer, water, and serving temperature."],
        procedure="Brew two small batches. Change only the dose setting, then taste them at the same temperature. "
                  "Score chocolate taste and bitterness separately. A lighter dose may also change extraction; "
                  "the comparison tests the recipe change, not the effect of strength alone.",
    )


def _chocolate_dose_evidence() -> list[dict]:
    studies = drip_chocolate_studies()
    if not studies:
        return []
    frost = next(row for row in studies if "15326" in row["url"])
    dryad = next(row for row in studies if row is not frost)
    return [{"control": "brew_dose", "status": "conditional",
             "reason": "A study of medium-roast drip coffee supports testing a lower-strength recipe, not a predicted dose response.",
             "evidence": [
                 {"source": frost["source"], "source_url": frost["url"], "conditions": frost["applicability"],
                  "endpoint": "dark chocolate flavor intensity", "finding": frost["finding"], "limits": frost["limitations"],
                  "fit": "recipe_transfer"},
                 {"source": dryad["source"], "source_url": dryad["url"], "conditions": dryad["applicability"],
                  "endpoint": "consumer dark chocolate detection", "finding": dryad["finding"], "limits": dryad["limitations"],
                  "fit": "different_sensory_endpoint"},
             ]}]


def _espresso_trial(has_scale: bool) -> Trial:
    return Trial(
        variable="shot_stop_point",
        control="Pull A and stop where you normally would.",
        comparison=("For B, stop at about 5% more beverage weight." if has_scale else
                    "For B, allow two seconds longer before stopping. Use the same timer start for both shots."),
        fixed=["Use the same coffee, grind, dose, water, temperature and machine settings.",
               "Compare equal sips when both samples reach the same drinking temperature."],
        procedure="Pull the usual shot first. Keep the machine settings fixed for B and change only when you stop it.",
    )


def _reference_trial(identity: ComparativeIdentity) -> Trial:
    subject = identity["subject"]["candidates"][0]["name"]
    reference = identity["reference"]["candidates"][0]["name"]
    return Trial(
        variable="coffee",
        control=f"A: Brew {subject} using your normal recipe.",
        comparison=f"B: Brew {reference} using the same recipe.",
        fixed=["Hold brewer, water, grind setting, dose, brew-water mass, pour schedule and tasting temperature fixed."],
        procedure="If both coffees are available, compare equal sips side by side first. Use B as a sensory reference before changing the recipe for A.",
    )


def _served_reference_experiment(
    identity: ComparativeIdentity, observations: list[Observation], limits: list[str],
) -> BrewExperiment:
    subject = identity["subject"]["candidates"][0]
    reference = identity["reference"]["candidates"][0]
    existing = {target["descriptor"] for target in observations}
    measures = observations + [
        Observation(descriptor=descriptor, direction="observe", modality="unspecified")
        for descriptor in ("cocoa", "bitterness", "perceived strength", "liking") if descriptor not in existing
    ]
    return BrewExperiment(
        status="ready", identity=identity,
        trial=Trial(
            variable="served_cups",
            control=f"When you have both black cups, use {subject['name']} as A.",
            comparison=f"Use the actual {reference['name']} you were served as B. Leave both unchanged for this comparison.",
            fixed=["Taste equal sips in matching cups at the same drinking temperature. Keep both black."],
            procedure=(
                "When you have both cups, taste them side by side at the same temperature. "
                "Score cocoa, bitterness and perceived strength separately. Record liking separately from intensity. "
                "If you only have A, record its scores and wait for B before testing a change."
            ),
        ),
        observations=measures,
        decisions=[
            Decision(
                condition="After comparing both cups, A tastes stronger than B and you want to close that strength gap.",
                next_action=(
                    "Try one strength-only split of A: keep one 60 mL sample as served and add "
                    "5 mL of warm plain water to a second 60 mL sample. Match drinking temperatures. "
                    "Keep the original if cocoa weakens, any other guardrail fails, or the diluted A is less like B."
                ),
            ),
            Decision(
                condition="B is unavailable, A is already as weak as B, or the strength gap is unclear.",
                next_action="Keep A unchanged. Record what you can taste and wait until a comparison supports a change.",
            ),
        ],
        source_evidence=[],
        limitations=limits + [
            "This compares the cups as served. Their identities do not establish the café's recipe, "
            "cup equivalence, or what caused a difference.",
            "A later split tests a change in A only. The taste-based strength check does not measure extraction.",
        ],
        question=None,
    )


_GUIDE_COMPARISON = re.compile(
    r"\b(?:two|both|different|competing)\b[^.!?;]{0,65}\b(?:guides?|recipes?)\b"
    r"|\b(?:guides?|recipes?)\b[^.!?;]{0,65}\b(?:side.by.side|versus)\b", re.IGNORECASE,
)
_RECIPE_FACTS = {
    "dose_g", "water_g", "temp_f", "grind_um", "pours_seconds_and_cumulative_g",
    "drain_s", "printed_ratio", "mass_ratio_water_per_coffee",
}


def _kalita_trial(product: dict) -> Trial | None:
    if product["status"] != "graph_match":
        return None
    variants = [
        _recipe_variant(row) for row in product["candidates"][0].get("recipe_variants", [])
        if row.get("method_id") == "method:kalita-wave" and _RECIPE_FACTS <= row["facts"].keys()
    ]
    if len(variants) != 2:
        return None
    arms = []
    for label, recipe in zip(("A", "B"), variants, strict=True):
        facts = recipe["facts"]
        arms.append(RecipeArm(
            label=f"{label}: {recipe['name']}", scope=recipe["recipe_scope"], dose_g=facts["dose_g"],
            water_g=facts["water_g"], brew_water_f=facts["temp_f"], grind_um=facts["grind_um"],
            pours_seconds_and_cumulative_g=facts["pours_seconds_and_cumulative_g"], drain_s=facts["drain_s"],
            printed_ratio=facts["printed_ratio"], water_per_gram_coffee=facts["mass_ratio_water_per_coffee"],
            ratio_discrepancy=facts["ratio_discrepancy"], references=recipe["references"],
        ))
    return Trial(
        variable="recipe_bundle",
        control=arms[0]["label"], comparison=arms[1]["label"], recipe_arms=arms,
        fixed=["Use the same bag and lot, water source, Kalita Wave and filter type.",
               "Serve equal samples in matching cups at the same drinking temperature."],
        procedure=(
            "Brew A and B with their own listed coffee and water masses, brew-water temperature, grind, "
            "cumulative pour schedule and target drain time. Use the listed masses when a printed ratio "
            "differs. Prepare both full recipes and taste equal servings. The grind sizes are guide "
            "targets; record the settings actually used."
        ),
    )


def _decision_rules(
    observations: list[Observation], reference_question: str | None, trial_variable: str | None,
) -> list[Decision]:
    actions = [Decision(
        condition="B moves the requested flavors in the intended directions and every guardrail still holds.",
        next_action="Repeat the comparison once before adopting B.",
    ), Decision(
        condition="A guardrail fails, a requested flavor moves the wrong way, or the difference is unclear.",
        next_action="Keep A. If you try again, adjust just one factor and score all the same flavors.",
    )] if observations else []
    if trial_variable == "coffee":
        return [Decision(
            condition="The reference shows more of the target and retains the protected profile.",
            next_action="Use it as the tasting anchor. On the next trial, keep the subject coffee fixed and vary just one brewing factor.",
        ), Decision(
            condition="The reference fails a guardrail or the difference is unclear.",
            next_action="Keep your subject as the baseline and use a second, same-temperature tasting to check any small difference before changing the recipe.",
        )]
    if trial_variable == "recipe_bundle":
        return [Decision(
            condition="One guide gives more cocoa without increasing bitterness.",
            next_action="Repeat that recipe comparison once. Use the preferred complete recipe as your baseline if the difference holds.",
        ), Decision(
            condition="Cocoa and bitterness increase together, or the difference is unclear.",
            next_action="Keep your usual recipe. If you want to isolate a cause, use one guide as a baseline and vary only one setting at a time.",
        )]
    if reference_question:
        actions.insert(0, Decision(
            condition="You can verify both preparations and they are comparable.",
            next_action="Taste side by side at the same serving temperature to establish the direction of the sensory gap.",
        ))
    return actions


def design_experiment(
    request: str, *, subject_name: str = "", reference_name: str = "",
) -> BrewExperiment:
    """Plan a first trial without storing user inputs or estimating their cup."""
    scope = scope_request(request)
    intent = parse_experiment_intent(request, subject_name=subject_name, reference_name=reference_name)
    identity = resolve_experiment_products(intent)
    observations = [
        Observation(
            descriptor=target["descriptor"], direction=target["direction"], modality=target["modality"],
            **({"constraint_polarity": target["constraint_polarity"]} if "constraint_polarity" in target else {}),
        )
        for target in intent["targets"]
    ]
    constraints = {constraint["kind"] for constraint in intent["constraints"]}
    subject = intent["subject"] or {}
    reference = intent["reference"] or {}
    method = _METHODS.get(subject.get("brew_method"), "other")
    comparison_method = _METHODS.get(reference.get("brew_method"))
    limits = [
        "Product descriptions are attributed to their sources. A product listing does not measure this bag, lot, or prepared cup.",
        "The experiment is exploratory. It cannot predict which sample will taste better or have more of a requested note.",
    ]
    if method in {"espresso", "moka"}:
        limits.append("Filter-coffee or immersion results do not establish the effect of this change for your method.")

    def stop(status, reason, question=None, measures=None, evidence=None):
        return BrewExperiment(status=status, identity=identity, intent_scope=scope, trial=None,
                              observations=observations if measures is None else measures,
                              decisions=[], source_evidence=evidence or [], limitations=[*limits, reason],
                              question=question)

    if scope["measurement"] != "sensory":
        measurement = scope["measurement"]
        descriptor = {"ph": "pH", "titratable_acidity": "titratable_acidity",
                      "chemical_acidity": "chemical_acidity"}[measurement]
        question = ("By measured acidity, do you mean pH or titratable acidity?"
                    if measurement == "chemical_acidity" else None)
        return stop("clarify" if question else "insufficient_evidence",
                    "A tasting comparison cannot measure pH or titratable acidity. "
                    "No matched measurement for a recipe change in this setup was verified.",
                    question, [Observation(descriptor=descriptor, direction="observe", modality="measurement")])

    if scope["operation"] == "clarify":
        return stop("clarify", "The bag may be the coffee to improve or just the reference for another coffee.",
                    "Do you want to bring out the note in this bag, or find another bag with more of it?")
    if scope["operation"] == "replace":
        return stop("insufficient_evidence",
                    "Roaster descriptions can suggest candidates, but a stronger note relative to this bag needs comparable tasting evidence.")
    if scope["operation"] == "blend":
        return stop("clarify", "A blend outcome cannot be inferred from shared molecules or roaster notes.",
                    "What other coffee do you have in mind to blend with this bag?")
    if scope["preserve_body"] and not any(o["descriptor"] == "body" for o in observations):
        observations.append(Observation(descriptor="body", direction="preserve",
                                        modality="mouthfeel", constraint_polarity="avoid_decrease"))

    if intent["status"] == "out_of_scope":
        return BrewExperiment(status="out_of_scope", identity=identity, trial=None, observations=[],
                              decisions=[], source_evidence=[], limitations=limits,
                              question="What sensory change would you like to compare in black coffee?")

    if scope["method_pair"]:
        method, comparison_method = scope["method_pair"]
        reference = {}
    if (scope["operation"] != "method_comparison" and intent["relation"] in {"compare", "match"} and identity["same_product"] is False
            and identity["subject"]["status"] == identity["reference"]["status"] == "graph_match"
            and identity["subject"]["candidates"][0].get("format")
            and identity["reference"]["candidates"][0].get("format") == "brewed"):
        return {**_served_reference_experiment(identity, observations, limits), "intent_scope": scope}

    question = None
    reference_status = identity["reference"]["status"]
    if scope["operation"] != "method_comparison" and (reference or intent["relation"] in {"compare", "match"}):
        unresolved_format = any(
            identity[role]["reason"] == "format_unverified"
            and (mention.get("format") not in {"whole_bean", "ground"} or identity["same_product"] is not False)
            for role, mention in (("subject", subject), ("reference", reference))
        )
        served = subject.get("format") == "brewed" or reference.get("format") == "brewed" or any(
            item.get("kind") == "brewed_menu_item"
            for role in ("subject", "reference") if identity[role]["status"] == "graph_match"
            for item in identity[role]["candidates"]
        )
        if (served or unresolved_format
                or identity["subject"]["status"] in {"ambiguous", "unverified"}):
            question = "What format and brew method is each cup, and how do their requested flavors differ when tasted side by side?"
        elif reference_status in {"ambiguous", "unverified", "not_requested"} or (
            comparison_method and method != "other" and comparison_method != method
        ):
            question = "Can you confirm the reference coffee and how it was prepared? Treat any observed difference as a comparison of those cups."

    evidence: list[dict] = []
    directional = [target for target in observations if target["direction"] in {"increase", "decrease"}]
    protected = [
        target["descriptor"] for target in observations
        if target["direction"] == "preserve"
    ]
    single_brew = bool(constraints & {"finished_brew_only", "one_brew_only"})
    keep_recipe = single_brew or "same_recipe" in constraints
    brewer_labels = {item["wording"].casefold() for item in intent["constraints"] if item["kind"] == "brewer"}
    trial = None
    if method == "espresso" and "two_shots_available" in constraints and not keep_recipe and not question and re.search(r"\b(?:shot timing|shot length|stop point)\b", request, re.I):
        trial = _espresso_trial("scale_available" in constraints)

    recipe_trial = (
        _kalita_trial(identity["subject"]) if not keep_recipe and not reference and not question
        and any(label.startswith("kalita") for label in brewer_labels) and _GUIDE_COMPARISON.search(request)
        else None
    )
    reference_trial = bool(reference and not question and not single_brew
                           and identity["same_product"] is False)
    medium_roast = bool(re.search(r"\bmedium[ -]roast\b(?![ -]dark)", request.casefold()))
    candidates = identity["subject"]["candidates"]
    reviewed_roasts = {row.get("facts", {}).get("roast") for row in candidates
                       if row.get("format") in {"ground", "whole_bean"}}
    different_roast = bool(re.search(r"\b(?:light|dark|medium[ -]dark)[ -]roast\b", request.casefold()))
    medium_roast = not different_roast and (medium_roast or reviewed_roasts == {"medium"})
    cocoa_evidence = _chocolate_dose_evidence()
    cocoa_dose = (
        scope["sensory_goal"] == "intensity" and bool(cocoa_evidence) and
        scope["operation"] == "brew" and scope["brew_dose_allowed"] and not keep_recipe and not question
        and method == "automatic_drip" and medium_roast and not scope["preserve_body"]
        and len(directional) == 1 and directional[0]["descriptor"] == "cocoa"
        and directional[0]["direction"] == "increase"
        and directional[0]["modality"] in {"flavor", "unspecified"}
    )
    strong_sour_brew = (
        scope["operation"] == "brew" and scope["cup_strength"] == "strong"
        and not scope["preserve_body"] and scope["brew_dose_allowed"] and not keep_recipe and not question
        and method == "automatic_drip" and len(directional) == 1
        and (directional[0]["descriptor"], directional[0]["direction"]) == ("sourness", "decrease")
    )
    if recipe_trial:
        trial = recipe_trial
        limits.append("This compares recipe bundles. The guides change multiple settings and provide no measured cocoa or bitterness outcome for this bag.")
    elif reference_trial:
        trial = _reference_trial(identity)
        limits.append(
            "With two different coffees, the comparison cannot isolate roast, lot, processing or composition. "
            "Use forms and equipment you can confirm at home."
        )
    elif cocoa_dose:
        trial, evidence = _brew_dose_trial(), cocoa_evidence
        limits.append("This is a transfer from one medium-roast drip study, not a result for your bag. "
                      "Intensity and detection are different outcomes. Less bitterness alone is not proof of stronger cocoa.")
    elif strong_sour_brew and (drip := drip_transfer_study("automatic_drip", "", "acidity or brightness")):
        study, conditions = drip
        trial = _brew_dose_trial()
        trial["procedure"] = (
            "Use the same recipe except for dose, then compare at the same serving temperature. "
            "Score sourness and body separately. Dose can change both strength and extraction, so the exact direction is uncertain."
        )
        evidence = [{"control": "brew_dose", "status": "conditional",
                     "reason": "The cup was described as strong. This tests a lower-dose recipe, not strength in isolation.",
                     "evidence": [{**study, "source_url": study["url"], "endpoint": conditions["panel_outcome"]}]}]
        limits.append("The research links sourness to both strength and extraction. It did not test this dose change or this bag.")
    elif directional and trial is None and not question:
        primary = directional[0]
        feasible = []
        if scope["operation"] == "finished_cup" and scope["water_allowed"] and not scope["preserve_body"]:
            feasible.append("serving_strength")
        if not keep_recipe and scope["operation"] == "method_comparison":
            feasible.append("method")
        selection = select_intervention(SelectionIntent(
            method=method, endpoint=primary["descriptor"], direction=primary["direction"],
            preserve_flavor=protected[0] if protected else None,
            additional_targets=tuple(target["descriptor"] for target in directional[1:]),
            target_directions=tuple((t["descriptor"], t["direction"]) for t in directional[1:]),
            additional_guardrails=tuple(protected[1:]), feasible=tuple(feasible), comparator_method=comparison_method,
        ))
        evidence = selection["comparisons"]
        first_trial = selection["first_trial"]
        if first_trial is not None:
            trial = Trial(
                variable=first_trial["control"], control=first_trial["comparator"],
                comparison=first_trial["variant"], fixed=first_trial["held_constant"],
                procedure=first_trial["procedure"],
            )
        else:
            limits.append(selection["reason"])

    if trial is None:
        if not question and not observations:
            question = "Which flavor would you like to increase, decrease, or keep?"
        if not question and method == "other" and scope["operation"] == "brew" and not keep_recipe:
            question = "How do you brew this coffee?"
        primary_notes = {o["descriptor"] for o in directional}
        if "acidity" in primary_notes and "sourness" not in primary_notes and not question:
            question = "Do you want it to taste less sour, or do you mean a measured change such as pH?"
        if method in {"automatic_drip", "manual_filter"} and "sourness" in primary_notes:
            drip = drip_transfer_study("automatic_drip" if method == "automatic_drip" else "other",
                                       "pour over" if method == "manual_filter" else "",
                                       "acidity or brightness")
            if drip:
                study, _ = drip
                evidence.append({"control": "brew_recipe", "status": "no_direction", "evidence": [study],
                                 "reason": "Strength and extraction both matter; this does not select a recipe."})
            if scope["preserve_body"]:
                limits.append("Your cup is already thin or you need to keep its body. Don't dilute it first. "
                              "In the hot-drip study sourness could change with extraction even at comparable strength.")
            else:
                limits.append("Strength and extraction can both affect sourness. Changing a recipe is not the same as diluting the finished cup.")
        if scope["sensory_goal"] == "detection":
            limits.append("Being easier to notice is not the same as tasting stronger. Record whether you notice "
                          "the note, its intensity, and possible masking notes separately.")
        return stop("clarify" if question else "insufficient_evidence",
                    "No defensible first change was selected for all of the requested outcomes.", question, evidence=evidence)

    if observations and trial:
        if any(target.get("constraint_polarity") == "avoid_increase" for target in observations):
            limits.append("For any no-increase guardrail, reject B if that attribute is stronger than in A.")
        if any(target.get("constraint_polarity") == "avoid_decrease" for target in observations):
            limits.append("For any no-decrease guardrail, reject B if that attribute is weaker than in A.")
        limits.append(
            "Score each listed attribute separately in A and B on the same simple intensity scale, "
            "with liking recorded separately."
        )
    status = "clarify" if question or trial is None else "ready"
    return BrewExperiment(
        status=status, identity=identity, intent_scope=scope, trial=trial, observations=observations,
        decisions=_decision_rules(observations, question, trial["variable"] if trial else None), source_evidence=evidence, limitations=limits,
        question=question or (None if observations else "Which flavor would you like to increase, decrease, or keep?"),
    )
