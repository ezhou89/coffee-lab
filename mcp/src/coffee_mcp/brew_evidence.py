"""Project scope-checked study findings and recipe variants into tasting trials."""

import re

from coffee_mcp.chocolate import BrewMethod, Evidence


_DRIP_TEMPERATURE: Evidence = {
    "source": "Batali, Ristenpart & Guinard, Scientific Reports 10, 16450 (2020)",
    "url": "https://doi.org/10.1038/s41598-020-73341-4",
    "applicability": "Controlled hot paper-filter drip, one study coffee, 87–93 °C brew water, common serving temperature.",
    "finding": (
        "Bitter and viscous ratings varied with strength. Sour, berry and citrus "
        "ratings varied with both strength and extraction. Within the tested range, "
        "brew-water temperature had little overall effect when those were held fixed."
    ),
    "limitations": (
        "A trained panel rated intensity. Strength (TDS) and extraction were measured for the "
        "study conditions; individual aroma compounds and consumer liking were outside this comparison. "
        "Your split-cup dilution changes strength after extraction, a transfer from the tested design."
    ),
}

_DRIP_TEMPERATURE_OUTCOMES = {
    "acidity or brightness": "sour intensity",
    "the fruit note": "berry or citrus intensity",
    "bitterness": "bitter intensity",
    "body and mouthfeel": "viscous intensity (one part of mouthfeel)",
}


def is_manual_filter(brewer: str) -> bool:
    return bool(re.search(
        r"\b(?:kalita(?: wave)?|v60|chemex|pourover|pour over|origami)\b",
        brewer.casefold().replace("-", " "),
    ))


def drip_transfer_study(
    method: BrewMethod, brewer: str, target: str,
) -> tuple[Evidence, dict] | None:
    if target not in _DRIP_TEMPERATURE_OUTCOMES:
        return None
    if method != "automatic_drip" and not (method == "other" and is_manual_filter(brewer)):
        return None
    scope = {
        "study_id": "batali-2020-hot-drip-temperature",
        "source_url": _DRIP_TEMPERATURE["url"],
        "join_scope": "same_preparation_condition",
        "strength_measured": True,
        "extraction_measured": True,
        "compound_measurements": "not_measured",
        "panel_outcome": _DRIP_TEMPERATURE_OUTCOMES[target],
        "liking": "not_measured",
        "transfer": "matching_brew_family" if method == "automatic_drip" else "adjacent_brew_family",
    }
    return _DRIP_TEMPERATURE, scope


_IMMERSION_TEMPERATURE: Evidence = {
    "source": "Batali et al., Foods 11, 2440 (2022)",
    "url": "https://doi.org/10.3390/foods11162440",
    "applicability": "Full immersion at 4, 22 and 92 °C, three origins and three roasts, served at 4 °C and matched 2% TDS.",
    "finding": (
        "Trained-panel floral intensity was higher in cold brews, while bitterness "
        "and sourness intensities were higher in hot brews across the tested origins and roast levels."
    ),
    "limitations": (
        "The study used equilibrium extraction and adjusted each brew to matching strength. "
        "A kitchen hot-versus-cold comparison also varies steep time and may vary strength and "
        "extraction. It can choose a workflow for your coffee, without isolating brew temperature. "
        "The study did not establish individual molecular concentrations or consumer liking."
    ),
}

_IMMERSION_TEMPERATURE_OUTCOMES = {
    "the floral note": "floral intensity",
    "acidity or brightness": "sour intensity",
    "bitterness": "bitter intensity",
}


def immersion_transfer_study(method: BrewMethod, target: str) -> tuple[Evidence, dict] | None:
    if method != "full_immersion" or target not in _IMMERSION_TEMPERATURE_OUTCOMES:
        return None
    return _IMMERSION_TEMPERATURE, {
        "study_id": "batali-2022-immersion-equilibrium",
        "source_url": _IMMERSION_TEMPERATURE["url"],
        "join_scope": "same_preparation_condition",
        "strength_measured": True,
        "acid_measurements": ["pH", "titratable_acidity"],
        "compound_measurements": "not_measured",
        "panel_outcome": _IMMERSION_TEMPERATURE_OUTCOMES[target],
        "liking": "not_measured",
        "transfer": "matching_brew_family",
    }


def compare_recipe_variants(variants: list[dict], brewer: str) -> list[dict]:
    if not re.search(r"\bkalita(?: wave)?\b", brewer, re.IGNORECASE):
        return []
    return [
        {
            "id": row["id"],
            "scope": row["recipe_scope"],
            "references": row["references"],
            "dose_g": row["facts"]["dose_g"],
            "water_g": row["facts"]["water_g"],
            "brew_water_f": row["facts"]["temp_f"],
            "mass_ratio": row["facts"]["mass_ratio_water_per_coffee"],
            "printed_ratio": row["facts"]["printed_ratio"],
            "ratio_discrepancy": row["facts"].get("ratio_discrepancy", False),
        }
        for row in variants
        if row.get("method_id") == "method:kalita-wave"
        and {"dose_g", "water_g", "temp_f", "mass_ratio_water_per_coffee", "printed_ratio"}
        <= row["facts"].keys()
    ]
