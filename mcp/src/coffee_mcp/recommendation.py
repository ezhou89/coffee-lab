"""Combine read-only product identity with one bounded tasting comparison."""

import math
import re
from typing import Literal, NotRequired, TypedDict

from coffee_mcp.chocolate import BrewMethod, Evidence, drip_chocolate_studies, suggest_chocolate_brew
from coffee_mcp.official_product import lookup_official_product, name_key


_CHOCOLATE_GOAL = re.compile(r"\b(?:chocolat(?:e|ey|y)|cocoa|cacao)\b", re.IGNORECASE)
_FLAVOR_GOALS = (
    (r"fruit(?:y)?|berries|berry", "the fruit note"),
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
    intervention: Literal["post_brew_dilution", "tasting_temperature"]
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
    baseline: str = "", brew_method: BrewMethod | None = None,
) -> BrewRecommendation:
    """Resolve the bag if possible and offer one experiment the user can run."""
    product = _identify(bag_name)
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
    is_cafe_cup = product["status"] == "graph_match" and product["candidates"][0]["kind"] == "brewed_menu_item"
    post_brew_cup = chocolate_goal and family and (is_cafe_cup or not has_method)
    equipment = Equipment(
        when_it_matters=(
            "Your brewer matters for any change to grind, dose, water, flow or shot timing, "
            "and for choosing a published recipe. The tasting comparison works with your usual brew."
        ),
        question=("What brewer do you use for this bag?"
                  if chocolate_goal and not family and not has_method
                  and selected_roast.casefold() in {"medium", "medium roast"} else None),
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
        limits.append("No study in this advisor establishes how to change the requested flavor in this cup.")

    summary = identity_summaries[product["status"]]
    if post_brew_cup:
        summary = family["shared_label_context"] + " " + family["format_note_context"]
        if product["status"] == "ambiguous":
            summary += " The exact format is unspecified. Try this with one already-brewed black cup."
        else:
            summary += " Try this with one already-brewed black cup."
    if product["status"] == "graph_match":
        variants = product["candidates"][0]["recipe_variants"]
        if len(variants) > 1:
            summary += " The roaster publishes separate guides for this bag."
        if any(recipe.get("facts", {}).get("ratio_discrepancy") for recipe in variants):
            summary += " A printed ratio differs from the ratio calculated from the listed weights."

    return BrewRecommendation(
        status="taste_comparison", summary=summary,
        product=product, studies=studies, study_limits=limits, experiment=experiment, equipment=equipment,
    )
