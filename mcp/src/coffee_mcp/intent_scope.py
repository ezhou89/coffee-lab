"""Vocabulary for mapping a coffee request to the evidence it can use."""
import re
from typing import Literal, TypedDict

Operation = Literal["brew", "finished_cup", "method_comparison", "replace", "blend", "clarify"]
Measurement = Literal["sensory", "ph", "titratable_acidity", "chemical_acidity"]


class IntentScope(TypedDict):
    operation: Operation
    measurement: Measurement
    sensory_goal: Literal["intensity", "detection"]
    comparator: str
    method_pair: tuple[str, str] | None
    preserve_body: bool
    cup_strength: Literal["thin", "strong", "unspecified"]
    water_allowed: bool
    brew_dose_allowed: bool


def scope_request(request: str) -> IntentScope:
    text = request.casefold().replace("’", "'")
    def has(pattern: str) -> bool:
        return bool(re.search(pattern, text))
    measurement: Measurement = "sensory"
    if has(r"\btitratable acidity\b") and not has(r"\b(?:not|don't mean)\s+titratable acidity\b"):
        measurement = "titratable_acidity"
    elif has(r"\bph\b") and not has(r"\b(?:not|don't mean)\s+(?:the |measured )?ph\b"):
        measurement = "ph"
    elif has(r"\b(?:measured|chemical|actual) acidity\b"):
        measurement = "chemical_acidity"

    hot_immersion = re.search(r"\bhot (?:full )?(?:immersion|french press)\b", text)
    hot_drip = re.search(r"\b(?:hot (?:automatic )?(?:paper.filter )?(?:drip|filter)|drip machine|coffee maker)\b", text)
    cold = re.search(r"\bcold[ -]+(?:brew|(?:full )?immersion)\b", text)
    shorthand = re.search(r"\b(hot|cold)\s+(?:or|vs\.?|versus|and)\s+(hot|cold)\s+(?:full )?immersion\b", text)
    pair = None
    if shorthand and not hot_drip and shorthand[1] != shorthand[2]:
        pair = (f"{shorthand[1]}_immersion", f"{shorthand[2]}_immersion")
    elif cold and (hot_drip or hot_immersion):
        other = hot_drip or hot_immersion
        other_method = "automatic_drip" if hot_drip else "hot_immersion"
        pair = ((other_method, "cold_immersion") if other.start() < cold.start()
                else ("cold_immersion", other_method))
    next_brew = has(r"\b(?:next (?:brew|batch)|during brewing|when (?:i |you )?brew|brew (?:it|this|my|another)|how (?:do i|should i) brew)\b")
    explicit_finished = has(r"\b(?:already brewed|already made|as served|finished cup|cup in front of me|after brewing|only (?:one|this) (?:cup|brew))\b")
    water = has(r"\b(?:dilut\w+|add(?:ing)? (?:some |more )?water)\b") and not has(r"\b(?:no|without|don't)\s+(?:any |adding |add )?(?:water|dilut\w+)\b")
    # A rejected action is not the requested action. Remove only the matched
    # mention, so an independent positive request can still be recognized.
    replacement_product = r"(?:another|different|new|alternative|other) (?:bag|coffee|beans?|roast)"
    replacement_text = re.sub(
        r"\b(?:rather than|instead of|without|don't(?: want to)?|do not(?: want to)?|not)\s+"
        r"(?:(?:buy(?:ing)?|get(?:ting)?|order(?:ing)?|pick(?:ing)?|find(?:ing)?)\s+)?(?:an?\s+)?"
        + replacement_product + r"\b",
        "", text,
    )
    if has(r"\b(?:blend|mix) (?:this|it|my |the |with|[a-z]+).*?\bwith\b|\bwhat can i blend with\b|\b(?:suggest|make|build) (?:me )?a blend\b"):
        operation, comparator = "blend", "current_coffee"
    elif re.search(r"\b" + replacement_product + r"\b|\b(?:replace|instead of)\s+(?:this|my|the)\b",
                   replacement_text):
        operation, comparator = "replace", "current_coffee"
    elif not next_brew and has(r"\b(?:something|one) (?:a bit |much )?(?:more|less)\b"):
        operation, comparator = "clarify", "current_coffee"
    elif pair and not has(r"\b(?:different coffees|other coffee|two coffees)\b"):
        operation, comparator = "method_comparison", "same_coffee_alternate_preparation"
    elif not next_brew and (explicit_finished or water):
        operation, comparator = "finished_cup", "same_prepared_cup"
    else:
        operation, comparator = "brew", "same_coffee_usual_recipe"
    thin = has(r"\b(?:thin|watery|weak)\b")
    preserve_body = thin or has(r"\b(?:thinner|water(?:ed|ing) (?:it )?down|losing (?:the |its )?body|keep (?:the |its )?body)\b")
    detection = has(r"\b(?:easier to (?:notice|pick (?:it )?out|detect)|more noticeable|unmask|hard to pick out)\b")
    return IntentScope(
        operation=operation, measurement=measurement, comparator=comparator,
        method_pair=pair if operation == "method_comparison" else None,
        sensory_goal="detection" if detection else "intensity",
        preserve_body=preserve_body,
        cup_strength="thin" if thin else "strong" if has(r"\bstrong\b") else "unspecified",
        water_allowed=water, brew_dose_allowed=not has(
            r"\b(?:cannot|can't|don't|no)\s+(?:want to |ability to )?(?:change|adjust) (?:the |my )?(?:dose|ratio|recipe)\b"
            r"|\b(?:fixed|same|keep the) (?:dose|ratio|recipe)\b"
        ),
    )
