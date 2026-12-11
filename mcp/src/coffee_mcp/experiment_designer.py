"""Assemble one read-only tasting experiment from intent, sources and a trial."""

import re
from typing import Literal, NotRequired, TypedDict

from coffee_mcp.experiment_identity import ComparativeIdentity, resolve_experiment_products
from coffee_mcp.experiment_intent import parse_experiment_intent
from coffee_mcp.experiment_selection import SelectionIntent, select_intervention
from coffee_mcp.recommendation import _recipe_variant, recommend_brew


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
    status: Literal["ready", "clarify", "out_of_scope"]
    identity: ComparativeIdentity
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


def _split_trial() -> Trial:
    return Trial(
        variable="serving_temperature",
        control="Pour a little of the same plain black brew into each of two matching cups. Taste A at your usual drinking temperature.",
        comparison="Taste B slightly cooler in the same short session.",
        fixed=["Same brew, cup type, sample volume and additives."],
        procedure="Split the coffee you have into two equal portions. Try A as served and B slightly cooler.",
    )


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


def _pike_place_trial(
    subject: dict, product: dict, method: str, finished: bool,
) -> tuple[Trial, list[dict], list[str]] | None:
    if not product["candidates"] or not all(
        row.get("id", "").startswith("product:starbucks:pike-place:")
        for row in product["candidates"]
    ):
        return None
    if method != "other" and not (method == "automatic_drip" and finished):
        return None
    if method == "other" and subject.get("brew_method"):
        return None
    advice = recommend_brew(
        subject["name"], "more cocoa", baseline="already brewed" if finished else "",
        brew_method="automatic_drip" if method == "automatic_drip" else None,
    )
    experiment = advice["experiment"]
    if experiment["intervention"] != "post_brew_dilution":
        return None
    steps = experiment["steps"]
    return (
        Trial(variable="serving_strength", control="A: Keep one 60 mL sample as served.",
              comparison=steps[1], fixed=["Same finished black brew, starting volume and tasting temperature."],
              procedure=" ".join(steps)),
        [{"control": "serving_strength", "status": "context_only",
          "reason": "The cited studies inform the comparison without establishing the effect of this split in Pike Place.",
          "evidence": advice["studies"]}],
        advice["study_limits"],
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

    if intent["status"] == "out_of_scope":
        return BrewExperiment(status="out_of_scope", identity=identity, trial=None, observations=[],
                              decisions=[], source_evidence=[], limitations=limits,
                              question="What sensory change would you like to compare in black coffee?")

    if (intent["relation"] in {"compare", "match"} and identity["same_product"] is False
            and identity["subject"]["status"] == identity["reference"]["status"] == "graph_match"
            and identity["subject"]["candidates"][0].get("format")
            and identity["reference"]["candidates"][0].get("format") == "brewed"):
        return _served_reference_experiment(identity, observations, limits)

    question = None
    reference_status = identity["reference"]["status"]
    if reference or intent["relation"] in {"compare", "match"}:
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
    trial = _split_trial() if observations else None
    if method == "espresso" and "two_shots_available" in constraints and not keep_recipe and not question:
        trial = _espresso_trial("scale_available" in constraints)

    recipe_trial = (
        _kalita_trial(identity["subject"]) if not keep_recipe and not reference and not question
        and any(label.startswith("kalita") for label in brewer_labels) and _GUIDE_COMPARISON.search(request)
        else None
    )
    reference_trial = bool(reference and not question and not single_brew
                           and identity["same_product"] is False)
    pike_trial = None
    if not reference and not question and len(observations) == 1 and directional and (
        directional[0]["descriptor"], directional[0]["direction"]
    ) == ("cocoa", "increase"):
        pike_trial = _pike_place_trial(subject, identity["subject"], method, "finished_brew_only" in constraints)
    if recipe_trial:
        trial = recipe_trial
        limits.append("This compares recipe bundles. The guides change multiple settings and provide no measured cocoa or bitterness outcome for this bag.")
    elif reference_trial:
        trial = _reference_trial(identity)
        limits.append(
            "With two different coffees, the comparison cannot isolate roast, lot, processing or composition. "
            "Use forms and equipment you can confirm at home."
        )
    elif pike_trial:
        trial, evidence, study_limits = pike_trial
        limits.extend(study_limits)
    elif directional and trial is not None and not question:
        primary = directional[0]
        feasible = ["serving_strength"]
        if not keep_recipe and {method, comparison_method} == {"hot_immersion", "cold_immersion"}:
            feasible.append("method")
        selection = select_intervention(SelectionIntent(
            method=method, endpoint=primary["descriptor"], direction=primary["direction"],
            preserve_flavor=protected[0] if protected else None,
            additional_targets=tuple(target["descriptor"] for target in directional[1:]),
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
        status=status, identity=identity, trial=trial, observations=observations,
        decisions=_decision_rules(observations, question, trial["variable"] if trial else None), source_evidence=evidence, limitations=limits,
        question=question or (None if observations else "Which flavor would you like to increase, decrease, or keep?"),
    )
