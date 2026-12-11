"""Combine read-only product identity with one bounded tasting comparison."""

import math
import re
from typing import Literal, NotRequired, TypedDict

from coffee_mcp.advisor_reference import (
    cultivar_reference, heo_method_comparison, load_reference, mentions_cold_immersion,
)
from coffee_mcp.brew_evidence import (
    compare_recipe_variants, drip_transfer_study, immersion_transfer_study,
)
from coffee_mcp.chocolate import (
    BrewMethod, Evidence, _label, _method_from_brewer, drip_chocolate_studies, suggest_chocolate_brew,
)
from coffee_mcp.official_product import lookup_official_product, name_key


_CHOCOLATE_GOAL = re.compile(r"\b(?:chocolat(?:e|ey|y)|cocoa|cacao)\b", re.IGNORECASE)
_FLAVOR_GOALS = (
    (r"fruit(?:y|iness)?|berries|berry|blueberr(?:y|ies)|citrus", "the fruit note"),
    (r"bright(?:er|ness)?|acid(?:ity|ic)?|sour(?:ness)?", "acidity or brightness"),
    (r"sweet(?:er|ness)?", "sweetness"),
    (r"bitter(?:ness)?", "bitterness"),
    (r"floral|flower(?:s)?", "the floral note"),
    (r"nut(?:ty|s)?|almond|hazelnut", "the nutty note"),
    (r"caramel|toffee", "the caramel or toffee note"),
    (r"body|mouthfeel", "body and mouthfeel"),
)


class ProductIdentity(TypedDict):
    status: Literal["graph_match", "official_listing", "ambiguous", "unverified"]
    graph_lookup: str
    live_lookup: str
    candidates: list[dict]
    family_context: NotRequired[dict]


class Experiment(TypedDict):
    intervention: Literal["post_brew_dilution", "tasting_temperature", "recipe_baseline", "immersion_workflow", "brew_method_comparison"]
    steps: list[str]
    compare: list[str]


class Equipment(TypedDict):
    when_it_matters: str
    question: str | None


class BrewRecommendation(TypedDict):
    status: Literal["taste_comparison"]
    summary: str
    product: ProductIdentity
    studies: list[Evidence]
    study_limits: list[str]
    experiment: Experiment
    equipment: Equipment
    evidence_path: dict


def _recipe_variant(recipe: dict) -> dict:
    facts = recipe.get("facts", {})
    printed = facts.get("printed_ratio")
    mass_ratio = facts.get("mass_ratio_water_per_coffee")
    if not isinstance(printed, str) or type(mass_ratio) not in (int, float):
        return recipe
    match = re.fullmatch(r"1\s*:\s*(\d+(?:\.\d+)?)", printed)
    if match is None:
        return recipe
    discrepancy = not math.isclose(float(match[1]), mass_ratio, rel_tol=0, abs_tol=1e-9)
    return {**recipe, "facts": {**facts, "ratio_discrepancy": discrepancy}}


def _graph_lookup(name: str) -> tuple[str, list[dict], dict | None]:
    if not re.search(r"[a-z0-9]", name_key(name)):
        return "unknown", [], None
    try:
        from coffee_mcp.source_registry import load_registry, resolve
    except ModuleNotFoundError as exc:
        if exc.name != "coffee_mcp.source_registry":
            raise
        return "unavailable", [], None
    try:
        result = resolve(load_registry(), name)
    except (OSError, ValueError):
        return "unavailable", [], None
    candidates = [
        {
            **candidate,
            "provenance": [
                {**reference, "kind": "reviewed_graph"}
                for reference in candidate["references"]
            ],
            "recipe_variants": [
                _recipe_variant(recipe) for recipe in candidate.get("recipe_variants", [])
            ],
        }
        for candidate in result["candidates"] if candidate["kind"] in {"product", "brewed_menu_item"}
    ]
    if not candidates:
        return "unknown", [], None
    return "resolved" if len(candidates) == 1 else "ambiguous", candidates, result.get("family_context")


def _identify(name: str) -> ProductIdentity:
    if not name.strip() or len(name) > 180:
        return ProductIdentity(status="unverified", graph_lookup="not_requested",
                               live_lookup="not_requested", candidates=[])
    graph_status, candidates, family = _graph_lookup(name)
    if candidates:
        identity = ProductIdentity(
            status="graph_match" if len(candidates) == 1 and graph_status != "ambiguous"
            else "ambiguous",
            graph_lookup=graph_status, live_lookup="not_requested", candidates=candidates,
        )
        if family:
            identity["family_context"] = family
        return identity
    live_status, candidates = lookup_official_product(name)
    return ProductIdentity(
        status="official_listing" if live_status == "matched"
        else "ambiguous" if live_status == "ambiguous" else "unverified",
        graph_lookup=graph_status, live_lookup=live_status, candidates=candidates,
    )


def _listed_roast(identity: ProductIdentity) -> str:
    if identity["status"] != "graph_match":
        return ""
    product = identity["candidates"][0]
    facts = product.get("facts", {})
    roast = product.get("roast") or (facts.get("roast") if isinstance(facts, dict) else None)
    return roast if isinstance(roast, str) else ""


def recommend_brew(
    bag_name: str, flavor_goal: str, brewer: str = "", roast: str = "",
    baseline: str = "", brew_method: BrewMethod | None = None, cultivar_label: str = "",
) -> BrewRecommendation:
    """Resolve the bag if possible and offer one experiment the user can run."""
    product = _identify(bag_name)
    graph_reference = load_reference()
    reference = cultivar_reference(graph_reference, cultivar_label or bag_name)
    identity_summaries = {
        "graph_match": "The reviewed graph matched the bag name. Product descriptions are attributed to their sources.",
        "official_listing": "A roaster’s public catalog matched the bag name. Catalog flavor and roast tags are listing metadata, and may differ from the bag or product page.",
        "ambiguous": "Several listings fit the name. Use your bag label to confirm the roaster and product.",
        "unverified": "A credible product match was unavailable for this bag. The trial uses your usual brew.",
    }
    chocolate_goal = bool(_CHOCOLATE_GOAL.search(flavor_goal))
    target = "the cocoa or chocolate note" if chocolate_goal else next(
        (label for pattern, label in _FLAVOR_GOALS
         if re.search(rf"\b(?:{pattern})\b", flavor_goal, re.IGNORECASE)),
        "the flavor you want to change",
    )
    comparison = [
        "For each sample, note whether you notice " + target + " and how intense it seems.",
        "Which cup comes closer to the flavor you want? Note bitterness and body, then choose which you prefer.",
    ]

    family = product.get("family_context")
    selected_roast = roast.strip() or _listed_roast(product)
    has_method = bool(brewer.strip() or brew_method)
    cafe_product = product["status"] == "graph_match" and product["candidates"][0]["kind"] == "brewed_menu_item"
    cafe_input = bool(re.search(r"\b(?:caf[eé] cup|as served|already brewed|already made)\b",
                               f"{brewer} {baseline}", re.IGNORECASE))
    is_cafe_cup = cafe_product or cafe_input
    recipe_variants = (product["candidates"][0].get("recipe_variants", [])
                       if product["status"] == "graph_match" else [])
    recipe_choices = [] if is_cafe_cup else compare_recipe_variants(recipe_variants, brewer)
    if not cafe_product and not cafe_input and not has_method and not chocolate_goal:
        equipment_question = "Which brewer do you use? The comparison below only needs a cup of your usual black coffee."
    else:
        equipment_question = None
    evidence_path = {
        "product": product["status"],
        "lot": {"status": "unverified", "scope": "lot for this bag or served cup"},
        "prepared_cup": {"status": "unmeasured", "scope": "the user's cup"},
        "target_observations": (["cocoa_detection", "cocoa_intensity", "bitterness", "liking"]
                                if chocolate_goal else ["target_detection", "target_intensity", "bitterness", "liking"]),
        "recipe_options": recipe_choices,
        "study_links": [],
    }
    if cultivar_label or reference["candidates"]:
        evidence_path["cultivar_reference"] = reference
    if product["status"] == "graph_match":
        published_baselines = product["candidates"][0].get("home_recipe_baselines", [])
        applicable_baselines = [
            row for row in published_baselines
            if not has_method or row["method"] == (brew_method or _method_from_brewer(_label(brewer)))
        ]
        if applicable_baselines and not is_cafe_cup:
            evidence_path["home_recipe_baselines"] = applicable_baselines
    post_brew_cup = (
        chocolate_goal and family and family["id"] == "family:starbucks:pike-place"
        and (is_cafe_cup or not has_method)
    )
    equipment = Equipment(
        when_it_matters=(
            "Your brewer matters for any change to grind, dose, water, flow or shot timing, "
            "and for choosing a published recipe. The tasting comparison works with your usual brew."
        ),
        question=("What brewer do you use for this bag?"
                  if chocolate_goal and not family and not has_method
                  and selected_roast.casefold() in {"medium", "medium roast"} else equipment_question),
    )
    studies = []
    limits = ["This tasting trial cannot predict flavor in your bag or establish the best settings."]
    experiment = Experiment(
        intervention="tasting_temperature",
        steps=[
            "Make your usual black brew. Pour equal small samples into two cups.",
            "Taste cup A at your usual drinking temperature. Let cup B move a little "
            "toward room temperature, then taste it.",
            "Use matching cups and taste both samples during the same short session.",
        ],
        compare=comparison,
    )
    if post_brew_cup:
        studies = drip_chocolate_studies()
        experiment = Experiment(
            intervention="post_brew_dilution",
            steps=[
                "If you already have plain black Pike Place brewed, split it into two equal small cups, "
                "about 60 mL (¼ cup) each.",
                "Leave cup A as served. Add 5 mL (1 teaspoon) of warm plain water to cup B.",
                "Taste both at the same temperature. If B tastes thin or has less cocoa, keep A "
                "and see whether its cocoa is easier to notice as it cools slightly.",
            ],
            compare=comparison,
        )
        limits.extend([
            "This compares concentration after brewing. It does not change how much came out of the grounds.",
            "One study rated dark-chocolate intensity in medium-roast drip coffee. A separate study tracked "
            "whether consumers checked the dark-chocolate note. Overall liking was scored separately.",
            "Neither study tested Pike Place or this after-brewing dilution. Either cup may show more cocoa, "
            "or you may notice no difference. The brew method and exact Pike Place format need not be known "
            "to run this tasting trial.",
        ] if studies else [
            "The study records are unavailable. This is an exploratory tasting trial; either cup may show "
            "more cocoa, or you may notice no difference.",
        ])
    elif chocolate_goal:
        advice = suggest_chocolate_brew(brewer, selected_roast, baseline, brew_method=brew_method)
        studies = advice["evidence"]
        if advice["limitations"]:
            limits.extend(advice["limitations"])
        if advice["status"] == "suggestion":
            experiment = Experiment(
                intervention="post_brew_dilution", steps=advice["steps"], compare=comparison,
            )
        elif not studies:
            limits.append(
                "The medium-roast automatic-drip chocolate finding requires a known medium roast "
                "and matching brew method. This tasting trial makes no prediction from that study."
            )
    else:
        method = brew_method or _method_from_brewer(_label(brewer))
        method_context = f"{brewer} {baseline} {flavor_goal}"
        immersion_comparison = re.search(
            r"(?:french press|(?:hot )?full immersion)", method_context, re.IGNORECASE,
        ) and re.search(r"cold[ -](?:brew(?:ing)?|immersion)", method_context, re.IGNORECASE)
        if brew_method is None and method == "other" and immersion_comparison:
            method = "full_immersion"
        study_match = None if is_cafe_cup else drip_transfer_study(method, brewer, target)
        immersion_match = None if is_cafe_cup else immersion_transfer_study(method, target)
        method_comparison = None if is_cafe_cup else heo_method_comparison(
            graph_reference, target, method_context, method,
        )
        if method_comparison:
            study, conditions = method_comparison
            studies.append(study)
            evidence_path["study_links"].append(conditions)
            experiment = Experiment(
                intervention="brew_method_comparison",
                steps=[
                    "Use the same bag, grind and water at the same starting ratio, about 7 g coffee per 100 mL water.",
                    "Compare one batch brewed in your paper-filter coffee maker and one steeped covered in the "
                    "refrigerator for about 9 hours, then paper filtered. Chill the drip brew after brewing.",
                    "Taste equal amounts at the same temperature in matching cups. Score bitterness intensity "
                    "and liking separately, and record if either sample tastes stronger overall.",
                ],
                compare=comparison,
            )
            limits.append("Choose between the two full preparations. Their difference cannot isolate water temperature "
                          "or a particular compound as the cause of bitterness.")
            equipment["question"] = None
        elif immersion_match:
            study, conditions = immersion_match
            studies.append(study)
            evidence_path["study_links"].append(conditions)
            limits.append("The controlled result applies to a matched-strength cold serving. "
                          "The kitchen test compares two whole workflows and cannot identify a single cause.")
            experiment = Experiment(
                intervention="immersion_workflow",
                steps=[
                    "Use the same bag, grind, water and coffee-to-water ratio for two small batches.",
                    "Prepare A using your usual hot immersion recipe, then strain and chill it. "
                    "Prepare B using a covered refrigerated cold steep, then strain it.",
                    "Taste equal amounts side by side, at the same cool temperature. "
                    "Compare the flavor and overall strength before deciding which workflow to repeat.",
                ],
                compare=comparison,
            )
        elif study_match:
            study, conditions = study_match
            studies.append(study)
            evidence_path["study_links"].append(conditions)
            limits.append(
                "The drip results give a reason to test strength first. They do not predict "
                "which sample will show more of the target flavor in your coffee."
            )
            experiment = Experiment(
                intervention="post_brew_dilution",
                steps=[
                    "Keep your usual brew recipe. Pour 60 mL of the same black brew into each of two matching cups.",
                    "Leave A as brewed. Add 5 mL of plain water close to the coffee's temperature to B.",
                    "Compare at the same drinking temperature. If the weaker sample loses the note or tastes thin, "
                    "keep the original strength. Try this before changing brew-water temperature.",
                ],
                compare=comparison,
            )
        else:
            limits.append("No study in this advisor establishes how to change the requested flavor in this cup.")

    if is_cafe_cup and not post_brew_cup:
        experiment = Experiment(
            intervention="post_brew_dilution",
            steps=[
                "Use the black coffee already served. Split it equally into two small cups, about 60 mL each.",
                "Keep A as served. Add 5 mL of plain water close to the coffee's temperature to B.",
                "Taste both at the same temperature. If B is thin or less pleasant, keep A.",
            ],
            compare=comparison,
        )
        equipment["question"] = None
        limits.append("The café recipe and extraction are unknown. This split changes the drink's strength after brewing.")
    elif len(recipe_choices) > 1:
        product_guide = next((row for row in recipe_choices if row["scope"] == "product_filter_guide"), None)
        if product_guide:
            evidence_path["recipe_baseline_id"] = product_guide["id"]
            experiment = Experiment(
                intervention="recipe_baseline",
                steps=[
                    f"Use the product filter guide as a baseline with the same bag: "
                    f'{product_guide["dose_g"]} g coffee, {product_guide["water_g"]} g water and '
                    f'{product_guide["brew_water_f"]} °F. Follow its own grind and pour schedule in the cited guide.',
                    "Split that brew into equal 60 mL samples. Leave A alone and add 5 mL of plain water "
                    "near the coffee's temperature to B. Taste at a matched temperature.",
                    "If you want to compare the two published recipes, brew each as written with the same bag, "
                    "water and brewer. Use listed weights where the printed ratio differs, and taste equal "
                    "samples at the same temperature. This compares complete recipes; each changes several variables.",
                ],
                compare=comparison,
            )
            limits.append("The two guides establish published instructions and may produce different cups. Neither guide establishes which will taste closer to your target.")

    for study in studies:
        if not any(row["source_url"] == study["url"] for row in evidence_path["study_links"]):
            evidence_path["study_links"].append({
                "source_url": study["url"],
                "join_scope": "separate_study",
                "transfer": "context",
            })

    home_baselines = evidence_path.get("home_recipe_baselines", [])
    if len(home_baselines) == 1:
        guide, = home_baselines
        method_label = "drip brewer" if guide["method"] == "automatic_drip" else "coffee press"
        preparation = (
            f'If you are using a {method_label}, try the published Starbucks At Home starting point of '
            f'{guide["coffee_g"]} g of coffee and {guide["water_ml"]} mL of water.'
        )
        if "steep_minutes" in guide:
            preparation += f' Use coarse grounds and steep for about {guide["steep_minutes"]} minutes.'
        experiment["steps"] = [f'{experiment["steps"][0]} {preparation}', *experiment["steps"][1:]]
        limits.append("This is a published home-method starting point. The café recipe and actual served cup are unverified.")
    summary = identity_summaries[product["status"]]
    if product["status"] == "graph_match":
        scope = product["candidates"][0].get("identity_scope")
        if scope:
            summary += " " + scope
            evidence_path["lot"]["verification"] = (
                "Check the bag's lot or release identifier against a matching roaster release before carrying "
                "composition or tasting claims into this brew."
            )
    elif product["status"] == "unverified":
        evidence_path["lot"]["verification"] = (
            "Look for the roaster, product name and any lot code or roast date on the package. "
            "Those fields can help distinguish matching releases."
        )
    if reference["candidates"] and reference["status"] == "identified":
        name = reference["candidates"][0]["name"]
        summary += f" {name} matches a cited cultivar reference. This match leaves the bag's cultivar and lot unverified."
    elif reference["candidates"]:
        summary += " The cultivar label has unresolved or competing catalog evidence. The bag's cultivar remains unverified."
    if post_brew_cup:
        summary = family["shared_label_context"] + " " + family["format_note_context"]
        if product["status"] == "ambiguous":
            summary += " The exact format is unspecified. Try this with one already-brewed black cup."
        else:
            summary += " Try this with one already-brewed black cup."
    if product["status"] == "graph_match":
        variants = recipe_variants
        if len(variants) > 1:
            summary += " The roaster publishes separate guides for this bag."
        if any(recipe.get("facts", {}).get("ratio_discrepancy") for recipe in variants):
            summary += " A printed ratio differs from the ratio calculated from the listed weights."

    return BrewRecommendation(
        status="taste_comparison", summary=summary,
        product=product, studies=studies, study_limits=limits, experiment=experiment, equipment=equipment,
        evidence_path=evidence_path,
    )


def legacy_identity_context(bag_name: str, cultivar_label: str = "") -> tuple[ProductIdentity, dict]:
    """Return compatibility metadata without generating a second recommendation."""
    product = _identify(bag_name)
    path = {
        "product": product["status"],
        "lot": {"status": "unverified", "scope": "lot for this bag or served cup"},
        "prepared_cup": {"status": "unmeasured", "scope": "the user's cup"},
    }
    if cultivar_label:
        path["cultivar_reference"] = cultivar_reference(load_reference(), cultivar_label)
    return product, path
