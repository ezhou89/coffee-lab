"""Read scoped cultivar citations and method comparisons from the packaged graph."""

from importlib.resources import files
import json
import re
import unicodedata

from coffee_mcp.chocolate import BrewMethod, Evidence


def load_reference() -> dict:
    try:
        raw = files(__package__).joinpath("advisor_reference.json").read_text(encoding="utf-8")
        graph = json.loads(raw)
    except (OSError, ValueError):
        return {}
    return graph if graph.get("schema_version") == 1 else {}


def cultivar_reference(graph: dict, claimed_label: str) -> dict:
    index = graph.get("cultivars", {})
    normalized = unicodedata.normalize("NFKD", claimed_label.casefold())
    key = re.sub(r"[^a-z0-9]", "", normalized)
    candidates = [index["rows"][slug] for slug in index.get("lookup", {}).get(key, [])]
    status = "ambiguous" if len(candidates) > 1 else candidates[0]["status"] if candidates else "unknown"
    return {
        "status": status,
        "candidates": candidates,
        "bag_link": "unverified",
        "scope": "These references describe catalog identities. The label alone does not establish the contents of the retail bag.",
    }


_COLD_IMMERSION = re.compile(
    r"\b(?:cold[ -]brew(?:ing)?|(?:cold|refrigerated)[ -]immersion)\b", re.IGNORECASE,
)
_FILTER_COMPARATOR = re.compile(
    r"\b(?:coffee[ -]maker|drip|paper[ -]filter|(?:auto(?:matic)?|electric|batch)[ -]filter)\b",
    re.IGNORECASE,
)
_COMPARISON = re.compile(r"\b(?:compare|compared|versus|vs|instead|or|switch)\b", re.IGNORECASE)


def mentions_cold_immersion(description: str) -> bool:
    return bool(_COLD_IMMERSION.search(description))


def heo_method_comparison(
    graph: dict, target: str, description: str, method: BrewMethod,
) -> tuple[Evidence, dict] | None:
    typed_comparator = method == "automatic_drip" and _COMPARISON.search(description)
    if (target != "bitterness" or not mentions_cold_immersion(description)
            or not (_FILTER_COMPARATOR.search(description) or typed_comparator)):
        return None
    pairs = graph.get("bitterness_pairs", [])
    if not pairs:
        return None
    lower = sum(row["cold-brew"]["mean"] < row["coffee-maker"]["mean"] for row in pairs)
    equal = sum(row["cold-brew"]["mean"] == row["coffee-maker"]["mean"] for row in pairs)
    source_url = "https://doi.org/10.3390/foods9121746"
    return Evidence(
        source="Heo et al., Foods 9(12), 1746 (2020)",
        url=source_url,
        applicability="Four study coffees prepared as refrigerated immersion and paper-filter coffee-maker brew.",
        finding=(
            f"The cold-immersion mean bitterness score was lower in {lower} of {len(pairs)} comparisons "
            f"and tied in {equal} on a nine-point scale. These are descriptive differences between study means."
        ),
        limitations=(
            "The methods also differ in brew time and filtration. The consumer sensory data and chemical assays "
            "are aligned by study preparation protocol. The study offers no measurement of your bag, cup or liking."
        ),
    ), {
        "study_id": "paper:heo-2020",
        "source_url": source_url,
        "join_scope": "preparation_protocol",
        "physical_cup_identity": "unverified",
        "panel_outcome": "bitterness_intensity",
        "paired_scores": pairs,
        "user_bag_equivalence": "unverified",
    }
