"""Select one bounded home experiment from scoped Coffee Lab evidence."""

from dataclasses import dataclass
from importlib.resources import files
import json

from coffee_mcp.advisor_reference import heo_method_comparison, load_reference
from coffee_mcp.brew_evidence import drip_transfer_study, immersion_transfer_study


@dataclass(frozen=True, kw_only=True)
class SelectionIntent:
    method: str
    endpoint: str
    direction: str
    preserve_flavor: str | None = None
    feasible: tuple[str, ...] = ()
    comparator_method: str | None = None
    reference_difference: str | None = None
    current_grind: str | None = None
    cold_brew_hours: int | None = None
    cold_brew_temperature_c: int | None = None
    additional_targets: tuple[str, ...] = ()
    target_directions: tuple[tuple[str, str], ...] = ()
    additional_guardrails: tuple[str, ...] = ()
    reference_kind: str | None = None


_CONTROLS = ("serving_strength", "grind", "brew_temperature", "method")
_METHOD_ALIASES = {
    "pour_over": "manual_filter",
    "full_immersion": "hot_immersion",
    "cold_brew": "cold_immersion",
}
_CAFE_GAPS = {
    "weaker": ("strength", "decrease"),
    "stronger": ("strength", "increase"),
    "less_bitter": ("bitterness", "decrease"),
    "more_bitter": ("bitterness", "increase"),
}
_DRIP_TARGETS = {"bitterness": "bitterness", "body": "body and mouthfeel", "strength": "bitterness", "sourness": "acidity or brightness"}
_IMMERSION_TARGETS = {
    "bitterness": ("bitterness", "bitterness_intensity"),
    "sourness": ("acidity or brightness", "sourness_intensity"),
    "floral": ("the floral note", "floral_intensity"),
}


def _load_studies() -> dict:
    graph = load_reference()
    try:
        raw = files(__package__).joinpath("experiment_reference.json").read_text(encoding="utf-8")
        graph["cordoba"] = json.loads(raw)
    except (OSError, ValueError):
        pass
    return graph


def _observations(labels: tuple[str, ...]) -> list[str]:
    expanded = (
        observation
        for label in labels if label
        for observation in (("cocoa aroma", "cocoa taste") if label == "cocoa" else (label,))
    )
    return list(dict.fromkeys(expanded))


def _candidate(control: str, status: str, reason: str, *evidence: dict) -> dict:
    return {"control": control, "status": status, "reason": reason, "evidence": list(evidence)}


def _study_row(evidence: dict, scope: dict, *, comparator: str, endpoint: str, **extra) -> dict:
    return {
        "study_id": scope["study_id"], "source": evidence["source"], "source_url": evidence["url"],
        "comparator": comparator, "endpoint": endpoint, "conditions": evidence["applicability"],
        "finding": evidence["finding"], "limits": evidence["limitations"], **extra,
    }


def _drip_candidate(method: str, endpoint: str, direction: str, control: str) -> dict:
    lookup_target = _DRIP_TARGETS.get(endpoint, "bitterness")
    result = drip_transfer_study(
        "automatic_drip" if method == "automatic_drip" else "other",
        "pour over" if method == "manual_filter" else "",
        lookup_target,
    )
    if result is None:
        return _candidate(control, "unsupported", "No applicable hot paper-filter evidence for this brewer.")
    evidence, scope = result
    if control == "brew_temperature":
        row = _study_row(
            evidence, scope, comparator="87, 90 and 93 °C brews at matched TDS and extraction",
            endpoint="descriptive sensory profile", fit=scope["transfer"],
            direction_for_comparison="no_appreciable_overall_effect",
        )
        return _candidate(control, "no_direction",
                          "This narrow hot-drip contrast does not supply a directional temperature setting.", row)
    if endpoint not in _DRIP_TARGETS or direction != "decrease":
        return _candidate(control, "unsupported",
                          "A split-cup dilution fits a lower-strength target or its supported sensory endpoints.")
    row = _study_row(
        evidence, scope, comparator="lower versus higher brewed TDS in hot drip",
        endpoint="total_dissolved_solids" if endpoint == "strength" else scope["panel_outcome"],
        fit="physical_relation" if endpoint == "strength" else "post_brew_transfer",
        method_fit=scope["transfer"], direction_for_comparison="lower",
        limits_of_transfer=(
            "Water lowers the concentration in a finished split. The study varied brewed TDS, "
            "and the sensory response to post-brew dilution remains a hypothesis. "
            "Viscous intensity represents only one component of body."
        ),
    )
    return _candidate(control, "supported", "A split preserves extraction and can be reversed by retaining the control cup.", row)


def _paired_values(study: dict, arms) -> list[dict]:
    pairs = []
    for coffee, comparison, baseline in arms:
        measures = {}
        for name, measurement in study["measurements"].items():
            actual = measurement["values"][comparison]
            control = measurement["values"][baseline]
            delta = actual["mean"] - control["mean"]
            shared = set(actual["reported_comparison_group"].split(",")) & set(
                control["reported_comparison_group"].split(",")
            )
            measures[name] = {
                "comparison": actual, "baseline": control, "unit": measurement["unit"],
                "locator": measurement["source_locator"],
                "direction": "higher" if delta > 0 else "lower" if delta < 0 else "equal",
                "shared_comparison_group": bool(shared),
            }
        pairs.append({"study_coffee": coffee, "comparison": comparison, "baseline": baseline,
                      "measures": measures})
    return pairs


def _cordoba_row(study: dict, *, endpoint: str, comparator: str, fit: str, pairs: list,
                 limits: str) -> dict:
    return {
        "study_id": study["id"], "source": study["source"], "source_url": study["url"],
        "license_url": study["license_url"], "endpoint": endpoint, "comparator": comparator,
        "fit": fit, "join_scope": study["join_scope"], "pairs": pairs, "limits": limits,
    }


def _grind_candidate(intent: SelectionIntent, study: dict, method: str,
                     endpoint: str, direction: str) -> dict:
    control = "grind"
    if not study or method != "cold_immersion" or endpoint != "strength":
        return _candidate(control, "unsupported", "No scoped grind comparison supplies a direction for this endpoint and method.")
    conditions = study["conditions"]
    grinds = {"coarse": "medium", "medium": "coarse"}
    comparison_grind = grinds.get(intent.current_grind)
    if (comparison_grind is None or intent.cold_brew_hours not in conditions["cold_hours"]
            or intent.cold_brew_temperature_c != conditions["cold"]["brew_temperature_c"]):
        return _candidate(control, "no_direction",
                          "Córdoba's grind evidence needs a coarse/medium baseline at 20 °C and 14 or 22 hours.")
    hours = intent.cold_brew_hours
    pairs = _paired_values(study, (
        (coffee, f"cold:{coffee}:{comparison_grind}:{hours}h", f"cold:{coffee}:{intent.current_grind}:{hours}h")
        for coffee in conditions["shared_origin_labels"]
    ))
    row = _cordoba_row(
        study, endpoint="total_dissolved_solids",
        comparator=f"{comparison_grind} versus {intent.current_grind} at {hours} hours and 20 °C",
        fit="matching_protocol_partial_transfer", pairs=pairs,
        limits="These two 20 °C study coffees provide a TDS direction. Sensory strength, cocoa aroma and cocoa taste remain separate.",
    )
    observed = {"increase": "higher", "decrease": "lower"}.get(direction)
    if observed and all(p["measures"]["total_dissolved_solids"]["direction"] == observed for p in pairs):
        return _candidate(control, "supported", "The same-time conditions support the requested TDS direction.", row)
    return _candidate(control, "no_direction", "The available grind change does not support the requested strength direction.", row)


def _method_candidate(graph: dict, method: str, comparator: str | None, endpoint: str,
                      direction: str) -> dict:
    control = "method"
    cold = "cold_immersion"
    if method == "automatic_drip" and comparator == cold and endpoint == "bitterness":
        result = heo_method_comparison(graph, "bitterness", "compare cold brew and drip", "automatic_drip")
        if result:
            evidence, scope = result
            pairs = scope["paired_scores"]
            deltas = [p["cold-brew"]["mean"] - p["coffee-maker"]["mean"] for p in pairs]
            row = _study_row(
                evidence, scope, comparator="refrigerated immersion versus paper-filter coffee-maker",
                endpoint=scope["panel_outcome"], fit="matching_method_pair",
                pairs=pairs, join_scope=scope["join_scope"],
                direction_by_study_coffee={
                    pair["study_coffee_label"]: "lower" if delta < 0 else "higher" if delta > 0 else "equal"
                    for pair, delta in zip(pairs, deltas, strict=True)
                },
            )
            if direction == "decrease" and any(delta < 0 for delta in deltas) and all(delta <= 0 for delta in deltas):
                return _candidate(control, "supported", "The paired study supports testing the whole preparation.", row)
            return _candidate(control, "no_direction", "The paired study does not support this requested direction.", row)

    if {method, comparator} != {"hot_immersion", cold} or endpoint not in _IMMERSION_TARGETS:
        return _candidate(control, "unsupported", "The requested method pair and endpoint lack a scoped comparison.")
    lookup_target, study_endpoint = _IMMERSION_TARGETS[endpoint]
    evidence, scope = immersion_transfer_study("full_immersion", lookup_target)
    to_cold = comparator == cold
    increase = (endpoint == "floral") == to_cold
    row = _study_row(
        evidence, scope, comparator="refrigerated versus hot immersion" if to_cold else "hot versus refrigerated immersion",
        endpoint=study_endpoint, fit="matching_brew_family", direction_for_comparison="higher" if increase else "lower",
        limits_of_transfer="The home workflow uses different contact times. Without a TDS measurement, strength may differ too.",
    )
    rows = [row]
    source = graph.get("cordoba")
    if source and endpoint == "bitterness":
        pairs = _paired_values(source, (
            (coffee, cold_arm, hot_arm) if to_cold else (coffee, hot_arm, cold_arm)
            for coffee in source["conditions"]["shared_origin_labels"]
            for cold_arm, hot_arm in ((f"cold:{coffee}:coarse:14h", f"hot:{coffee}"),)
        ))
        rows.append(_cordoba_row(
            source, endpoint="taste_bitter",
            comparator="20 °C coarse 14-hour cold brew versus hot French press" if to_cold else
                       "hot French press versus 20 °C coarse 14-hour cold brew",
            fit="different_conditions", pairs=pairs,
            limits=(
                "Different prep, final strength, 19 °C versus 70 °C service and different tasting sessions. "
                "The Nariño bitterness means run counter to the controlled immersion result but share a comparison group. "
                "Read each endpoint by arm, with no pooled direction across studies."
            ),
        ))
    if direction != ("increase" if increase else "decrease"):
        return _candidate(control, "no_direction", "The controlled comparison does not support the requested direction.", *rows)
    if len(rows) > 1:
        return _candidate(control, "conditional",
                          "The controlled study supports testing the contrast. Different-condition observations limit transfer.", *rows)
    return _candidate(control, "supported", "The closest controlled study supports testing the whole workflow.", *rows)


def _trial(control: str, intent: SelectionIntent, endpoint: str, direction: str,
           comparator_method: str | None, observations: list[str], guardrails: list[str],
           cafe_match: bool) -> dict:
    scope = "whole_preparation"
    comparator = "Your usual preparation"
    variant = ""
    held = ["same coffee and water source", "same tasting temperature", "same add-ins"]
    if control == "serving_strength":
        scope = "isolated_serving_strength"
        procedure = (
            "Split your usual brew into equal portions. Keep one undiluted and add one part of "
            "the same water to nineteen parts of the other, such as 5 g to 95 g. Taste side by side "
            "at the same temperature."
        )
        comparator = "Undiluted portion of the same brew"
        variant = "One part water to nineteen parts of the same finished brew"
        held += ["same extracted brew and recipe"]
    elif control == "grind":
        scope = "single_brew_setting"
        alternate = "medium" if intent.current_grind == "coarse" else "coarse"
        variant = f"{alternate.capitalize()} grind"
        procedure = (
            f"Make two room-temperature immersion batches. Use your {intent.current_grind} grind for one "
            f"and {alternate} for the other. Keep your {intent.cold_brew_hours}-hour steep and current ratio."
        )
        held += ["same dose, water amount, contact time and filtration"]
    else:
        cold = comparator_method == "cold_immersion"
        variant = "Refrigerated immersion" if cold else "Hot immersion"
        comparator = {"automatic_drip": "Your usual hot drip", "hot_immersion": "Hot immersion",
                      "cold_immersion": "Refrigerated immersion"}.get(intent.method, comparator)
        preparation = variant.lower()
        procedure = (
            f"Compare your usual brew with a batch made by {preparation} using the same coffee and water. "
            "Taste both at the same cold temperature. Record steep time and filtration for each. "
            "Match served TDS if you can measure it. Otherwise record strength as unmatched."
        )
    if cafe_match:
        comparator += " and the actual café cup at the same serving temperature, if available"
    goal = (
        "If the trial comes closer to the café cup and the protected notes hold, repeat the same change once."
        if cafe_match else
        f"If {endpoint} moves toward the goal and protected notes hold, repeat the same change once."
    )
    return {
        "control": control, "scope": scope, "comparator": comparator, "variant": variant, "procedure": procedure,
        "held_constant": held, "endpoint": endpoint, "direction": direction,
        "observations": observations, "protected_flavors": guardrails,
        "next_steps": {
            "goal_improves": goal,
            "no_clear_change": "Keep the baseline and repeat this comparison once. If it is still unclear, keep the baseline.",
            "goal_worsens": "Return to the baseline. Use the recorded observations to identify a different target before changing another control.",
            **({"protected_flavor_weaker": "Return to the baseline if any protected note weakens, even if the target improves."}
               if guardrails else {}),
        },
    }


def _diagnostic(intent: SelectionIntent, method: str, cafe_match: bool,
                observations: list[str], guardrails: list[str]) -> dict:
    if cafe_match:
        procedure = (
            "Taste your usual cup and the actual café cup side by side at the same temperature. "
            "Say whether the café cup is weaker or stronger, or more or less bitter. "
            "Track the requested notes separately so the next change can keep what you value."
        )
        follow_up = "Use a clear gap and the controls you actually have to choose the next comparison. Keep your usual brew if preserving a note matters more than matching the reference."
    elif intent.reference_kind == "coffee":
        procedure = (
            "When both coffees are available, compare them using the same brewer, recipe and serving temperature. "
            "Score each requested note independently."
        )
        follow_up = "Keep your current coffee and method if the reference improves the target but weakens a protected note."
    elif method == "espresso":
        procedure = "If you already plan two shots, pull them at your usual settings and compare the named notes at the same tasting temperature."
        follow_up = "If the two shots disagree, establish a repeatable baseline before choosing a setting. If they agree, use the separate scores to narrow the goal."
    else:
        procedure = (
            "Use your usual brew and record the named notes at your usual tasting temperature. "
            "If you naturally taste it again after cooling, record those observations separately."
        )
        follow_up = "Use the separate observations to identify which note needs to move. Keep the baseline if a protected note weakens."
    return {"procedure": procedure, "observations": observations, "protected_flavors": guardrails,
            "next_step": follow_up}


def select_intervention(intent: SelectionIntent, *, graph: dict | None = None) -> dict:
    """Return one evidence-scoped first trial or a neutral diagnostic."""
    graph = _load_studies() if graph is None else graph
    method = _METHOD_ALIASES.get(intent.method, intent.method)
    comparator = _METHOD_ALIASES.get(intent.comparator_method, intent.comparator_method)
    cafe_match = intent.endpoint == "cafe_match"
    endpoint, direction = (
        _CAFE_GAPS.get(intent.reference_difference, ("strength", "unknown"))
        if cafe_match else (intent.endpoint, intent.direction)
    )
    guardrails = _observations((intent.preserve_flavor, *intent.additional_guardrails))
    unresolved_cafe_gap = cafe_match and direction == "unknown"
    target_labels = ("strength", "bitterness") if unresolved_cafe_gap else (endpoint,)
    observations = _observations((*target_labels, *intent.additional_targets, *guardrails))
    comparisons = []
    for control in _CONTROLS:
        if control not in intent.feasible:
            continue
        if control in ("serving_strength", "brew_temperature"):
            candidate = _drip_candidate(method, endpoint, direction, control)
        elif control == "grind":
            candidate = _grind_candidate(intent, graph.get("cordoba", {}), method, endpoint, direction)
        else:
            candidate = _method_candidate(graph, method, comparator, endpoint, direction)
        if control == "method" and intent.additional_targets:
            other = [_method_candidate(graph, method, comparator, label, signed)
                     for label, signed in intent.target_directions]
            if len(other) == len(intent.additional_targets) and all(
                row["status"] in ("supported", "conditional") for row in [candidate, *other]
            ):
                status = "conditional" if any(row["status"] == "conditional"
                                              for row in [candidate, *other]) else "supported"
                candidate = _candidate(control, status, "Each requested outcome has evidence for this method pair.",
                                       *(e for row in [candidate, *other] for e in row["evidence"]))
            else:
                candidate = _candidate(control, "unsupported", "Not all requested outcomes support this comparison.",
                                       *(e for row in [candidate, *other] for e in row["evidence"]))
        comparisons.append(candidate)

    # Candidates are ordered by isolation. An explicitly supported direction takes
    # precedence over a direction qualified by a different-condition result.
    for status in ("supported", "conditional"):
        for candidate in comparisons:
            if candidate["status"] == status and (not intent.additional_targets or candidate["control"] == "method"):
                return {
                    "status": "trial", "reason": candidate["reason"], "comparisons": comparisons,
                    "first_trial": _trial(candidate["control"], intent, endpoint, direction,
                                          comparator, observations, guardrails, cafe_match),
                }
    return {
        "status": "abstain", "reason": (
            "Identify a signed difference against the actual café cup first."
            if unresolved_cafe_gap else
            "The available controls and evidence do not establish a direction for all requested targets."
        ),
        "comparisons": comparisons, "first_trial": None,
        "diagnostic": _diagnostic(intent, method, cafe_match, observations, guardrails),
    }
