"""Suggest a small, evidence-scoped tasting comparison for black coffee."""

import json
import re
from importlib.resources import files
from typing import Literal, TypedDict


_DRIP_BREWERS = {
    "auto drip",
    "automatic drip",
    "automatic drip coffee maker",
    "batch brew",
    "batch brewer",
    "drip",
    "drip brewer",
    "drip coffee",
    "drip coffee machine",
    "drip coffee maker",
    "drip machine",
    "electric drip",
    "filter coffee machine",
    "moccamaster kbgv select",
}
# Accept short labels for a known drip model in either order.
_MOCCAMASTER_LABELS = {"moccamaster", "moccamaster kbgv select"}
_DRIP_QUALIFIERS = {"drip", "automatic drip", "drip coffee", "drip coffee maker"}
_MOCCAMASTER_DRIP_BREWERS = {
    variant
    for model in _MOCCAMASTER_LABELS
    for method in _DRIP_QUALIFIERS
    for variant in (f"{model} {method}", f"{method} {model}")
}
_BREWER_PUNCTUATION = str.maketrans("-(),", "    ")
_MEDIUM_ROASTS = {"medium", "medium roast", "medium roasted"}
_IMMERSION_BREWERS = {"french press", "full immersion", "immersion"}
_TOO_STRONG = re.compile(
    r"(?:(?:(?:(?:my|the|this) )?(?:usual )?(?:coffee|cup|brew)|it) "
    r"(?:is|tastes|feels) |it's |tastes |feels )?"
    r"(?:(?:a bit|a little|way|much) )?too strong(?: for me| for my taste| and bitter)?"
)
_EVIDENCE_FIELDS = ("source", "url", "applicability", "finding", "limitations")
_FROST_URLS = {"https://doi.org/10.1111/1750-3841.15326",
               "https://pubmed.ncbi.nlm.nih.gov/32652586"}
_DRYAD_URLS = {"https://doi.org/10.25338/B8993H"}
_LIANG_URLS = {"https://doi.org/10.1038/s41598-024-69867-6"}


BrewMethod = Literal["automatic_drip", "full_immersion", "espresso", "other"]


class Evidence(TypedDict):
    source: str
    url: str
    applicability: str
    finding: str
    limitations: str


class ChocolateAdvice(TypedDict):
    status: Literal["needs_input", "unsupported", "taste_comparison", "suggestion"]
    summary: str
    steps: list[str]
    evidence: list[Evidence]
    limitations: list[str]
    missing: list[str]


def _study_evidence(urls: set[str]) -> list[Evidence]:
    try:
        resource = files(__package__).joinpath("chocolate_evidence.json")
        data = json.loads(resource.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []

    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, list):
        return []

    evidence: list[Evidence] = []
    for record in records:
        if not isinstance(record, dict) or not all(
            isinstance(record.get(field), str) and record[field].strip()
            for field in _EVIDENCE_FIELDS
        ):
            continue
        url = record["url"].strip().rstrip("/")
        if url in urls:
            evidence.append(Evidence(**{field: record[field] for field in _EVIDENCE_FIELDS}))
    return evidence


def drip_chocolate_studies() -> list[Evidence]:
    """Return both distinct drip evidence records when the packaged pair is available."""
    evidence = _study_evidence(_FROST_URLS | _DRYAD_URLS)
    urls = {record["url"].strip().rstrip("/") for record in evidence}
    return evidence if urls & _FROST_URLS and urls & _DRYAD_URLS else []


def _label(value: str) -> str:
    return " ".join(value.casefold().replace("-", " ").split())


def _method_from_brewer(brewer: str) -> BrewMethod:
    if brewer in _DRIP_BREWERS or brewer in _MOCCAMASTER_DRIP_BREWERS:
        return "automatic_drip"
    if brewer in _IMMERSION_BREWERS:
        return "full_immersion"
    if brewer == "espresso":
        return "espresso"
    return "other"


def suggest_chocolate_brew(
    brewer: str = "", roast: str = "", baseline: str = "", *, brew_method: BrewMethod | None = None
) -> ChocolateAdvice:
    """Return one comparison for the current bag, or explain what is needed."""
    brewer = _label(brewer.translate(_BREWER_PUNCTUATION))
    roast = _label(roast)
    baseline = " ".join(baseline.casefold().split()).rstrip(".!").replace("’", "'")
    result: ChocolateAdvice = {
        "status": "needs_input",
        "summary": "",
        "steps": [],
        "evidence": [],
        "limitations": [],
        "missing": [],
    }

    if not brew_method and not brewer:
        result["missing"].append("brewer")
    if not roast:
        result["missing"].append("roast")
    if result["missing"]:
        result["summary"] = "What brewer are you using, and what roast is listed on the bag?"
        if brew_method or brewer:
            result["summary"] = "What roast is listed on the bag?"
        elif roast:
            result["summary"] = "What brewer are you using?"
        return result

    label_method = _method_from_brewer(brewer)
    if brew_method and brewer and brew_method != label_method:
        result["status"] = "unsupported"
        result["summary"] = (
            "The brewer label does not match the selected brew method. "
            "Confirm the method you will use for this cup."
        )
        return result

    selected_method = brew_method or label_method
    if selected_method != "automatic_drip" or roast not in _MEDIUM_ROASTS:
        result["status"] = "unsupported"
        result["summary"] = (
            "The chocolate finding applies to the medium-roast drip coffee studied. "
            "There is no study-backed adjustment here for this brewer and roast."
        )
        if selected_method == "full_immersion":
            result["evidence"] = _study_evidence(_LIANG_URLS)
            result["limitations"] = [
                "The immersion study compared cocoa across roasts, temperatures and "
                "brew stages. It cannot tell you how changing strength alone will "
                "affect cocoa in your immersion brew.",
            ]
        return result

    if baseline and not _TOO_STRONG.fullmatch(baseline):
        result["status"] = "taste_comparison"
        result["summary"] = (
            "If you already have two black cups brewed differently from this bag, "
            "you can compare them at the same temperature for cocoa flavor, "
            "bitterness and body. Use what you taste to choose between those two cups."
        )
        return result

    evidence = drip_chocolate_studies()
    if not evidence:
        result["status"] = "unsupported"
        result["summary"] = "The study records are incomplete, so there is no sourced comparison here."
        return result

    result["status"] = "suggestion"
    result["summary"] = (
        "Compare two cups from the same brew, one slightly diluted. Frost’s trained panel "
        "rated dark-chocolate intensity lower at higher strength in its medium roast. "
        "In a separate drip study, consumers checked dark chocolate more often in the "
        "higher target-strength samples. Those studies measured different responses."
    )
    result["steps"] = [
        "Brew this bag black using your usual settings or the brewer's instructions. "
        "Pour 60 mL into each of two cups.",
        "Leave cup A as brewed. Stir 5 mL (1 teaspoon) of warm water into cup B "
        "after brewing.",
        "Taste both at the same temperature. For each cup, note whether you notice "
        "cocoa and how strong it seems. Then choose which cup you prefer.",
    ]
    result["evidence"] = evidence
    result["limitations"] = [
        "Adding water to the finished cup lowers its concentration. Both cups came "
        "from the same brew, so the amount extracted from the grounds was the same.",
        "The studies did not test this dilution or your bag. Either cup could make "
        "cocoa easier to notice or seem more intense, or you may find no difference. "
        "Your preferred cup may differ from the cup with the stronger cocoa note.",
    ]
    return result
