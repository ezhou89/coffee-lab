"""Parse black-coffee experiment intent without retaining the original request."""

import re
import unicodedata
from typing import Literal, NotRequired, TypedDict

from coffee_mcp.source_registry import load_registry, resolve


Format = Literal["k_cup", "brewed", "whole_bean", "ground", "instant", "vertuo",
                 "nespresso_original", "pod"]
Method = Literal["automatic_drip", "pour_over", "full_immersion", "cold_brew",
                 "moka", "espresso", "pod"]
Modality = Literal["aroma", "flavor", "finish", "mouthfeel", "unspecified"]
Direction = Literal["increase", "decrease", "preserve", "observe"]
ConstraintPolarity = Literal["avoid_increase", "avoid_decrease", "maintain"]
Relation = Literal["improve", "compare", "match"]


class ProductMention(TypedDict):
    name: str
    format: Format | None
    brew_method: Method | None
    publisher: str | None
    unverified_venue: NotRequired[bool]


class SensoryTarget(TypedDict):
    descriptor: str
    wording: str
    modality: Modality
    direction: Direction
    constraint_polarity: NotRequired[ConstraintPolarity]


class ExperimentConstraint(TypedDict):
    kind: str
    wording: str


class ExperimentIntent(TypedDict):
    status: Literal["ready", "needs_clarification", "out_of_scope"]
    relation: Relation
    subject: ProductMention | None
    reference: ProductMention | None
    targets: list[SensoryTarget]
    constraints: list[ExperimentConstraint]
    reason: str | None


_PRODUCT_KINDS = {"product", "brewed_menu_item"}
_FORMATS = (
    ("k_cup", r"\bk[\s-]*cups?\b"),
    ("vertuo", r"\bvertuo\b"),
    ("nespresso_original", r"\bnespresso\s+original\b|\boriginal\s+line\b"),
    ("whole_bean", r"\bwhole[ -]+beans?\b"),
    ("ground", r"\bpre[ -]?ground\b|\bground coffee\b|\bground(?=[.?!,;]?$)"),
    ("instant", r"\binstant\b"),
    ("pod", r"\b(?:pods?|capsules?|nespresso)\b"),
    ("brewed", r"\bcaf[eé](?:['’]s)?\s+(?:drip\s+)?(?:cup|brew|coffee)\b"
                r"|\b(?:ready[ -]brewed|brewed coffee|prepared cup|served cup)\b"),
)
_METHODS = (
    ("automatic_drip", r"\b(?:auto(?:matic)?[ -]+drip|drip machine|coffee maker|moccamaster)\b"),
    ("pour_over", r"\b(?:v60|kalita(?: wave)?|chemex|pour[ -]?over)\b"),
    ("full_immersion", r"\b(?:french press|full immersion|aeropress)\b"),
    ("cold_brew", r"\bcold[ -]+brew\b"),
    ("moka", r"\bmoka(?: pot)?\b"),
    ("espresso", r"\bespresso\b"),
    ("pod", r"\b(?:keurig|k[\s-]*cups?|pod machine|nespresso|vertuo)\b"),
)
_TARGETS = (
    ("citrus", r"orange[ -]peel|lemon[ -]zest|citrusy?|orange|lemony?|lime|grapefruit|bergamot"),
    ("floral", r"jasmine|orange[ -]blossom|blossoms?|honeysuckle|florals?|flowers?|rose"),
    ("cocoa", r"dark chocolate|milk chocolate|cocoa|cacao|chocolat(?:e|ey|y)"),
    ("bitterness", r"bitterness|bitter"),
    ("sourness", r"sourness|sour"),
    ("acidity", r"acidity|acidic|brightness"),
    ("astringency", r"drying|astringen(?:t|cy)"),
    ("sharpness", r"sharpness|sharp"),
    ("caramel", r"caramel"),
    ("toffee", r"toffee"),
    ("sweetness", r"brown sugar|sweetness|sweet"),
    ("fruit", r"stone fruit|blackcurrants?|blueberr(?:y|ies)|berr(?:y|ies)|fruity|fruit"),
    ("nutty", r"nutty|hazelnuts?|almonds?"),
    ("body", r"mouthfeel|body"),
)
_TARGET_PATTERN = re.compile(
    r"\b(?:" + "|".join(f"(?P<{label}>{pattern})" for label, pattern in (
        # Put the longer overlapping two-word floral label first.
        (_TARGETS[1], _TARGETS[0], *_TARGETS[2:])
    )) + r")\b", re.IGNORECASE,
)
_MODALITIES = (
    ("aroma", r"aromas?|fragrance|smell|nose|scent"),
    ("flavor", r"flavou?rs?|taste|palate"),
    ("finish", r"finish|aftertaste"),
    ("mouthfeel", r"mouthfeel|texture|body"),
)
_MODALITY_PATTERN = re.compile(
    r"\b(?:" + "|".join(f"(?P<{name}>{pattern})" for name, pattern in _MODALITIES) + r")\b",
    re.IGNORECASE,
)
# Recognize the signed restriction before its inner "more" or "less"
# can become a standalone change cue.
_NEGATION = (
    r"(?:without|avoid(?:ing)?|no|not|don['’]t|do not|won['’]t|will not)"
    r"(?:\s+want(?:\s+to)?)?"
)
_EFFECT = (
    r"(?:(?:mak(?:e|ing)|push(?:ing)?|caus(?:e|ing)|let(?:ting)?|"
    r"allow(?:ing)?)\s+(?:(?:it|the (?:cup|shot|brew|coffee))\s+)?)?"
    r"(?:(?:any|much|a bit)\s+)?"
)
_CUE_PATTERN = re.compile(
    rf"\b(?:(?P<balanced>{_NEGATION}\s+{_EFFECT}(?:more\s+or\s+less|less\s+or\s+more))"
    rf"|(?P<avoid_increase>{_NEGATION}\s+{_EFFECT}"
    r"(?:more|extra|increas(?:e|ing)|add(?:ing|ed)?|rais(?:e|ing)|boost(?:ing)?))"
    rf"|(?P<avoid_decrease>{_NEGATION}\s+{_EFFECT}"
    r"(?:less|lose|losing|mut(?:e|ing)|sacrific(?:e|ing)|reduc(?:e|ing)|"
    r"giv(?:e|ing) up|tak(?:e|ing) away|cut(?:ting)?|lower(?:ing)?))"
    r"|(?P<maintain>keep(?:ing)?|retain(?:ing)?|preserv(?:e|ing)|"
    r"without\s+(?:pushing|making|changing)|if it costs(?: the| its)?|at the expense of)"
    r"|(?P<decrease>less|lower|reduc(?:e|ing)|tame|cut|too much)"
    r"|(?P<increase>more|increas(?:e|ing)|bring out|emphasi[sz]e|highlight|boost|turn up))\b",
    re.IGNORECASE,
)
_GUARD_POLARITIES = {"avoid_increase", "avoid_decrease", "maintain"}
_COORDINATED_GUARD = re.compile(
    rf"\b(?:or|nor)\s+{_EFFECT}"
    r"(?:(?P<avoid_increase>more|adding|increasing|raising)|"
    r"(?P<avoid_decrease>less|losing|muting|reducing|sacrificing))\b",
    re.IGNORECASE,
)
_CLAUSE_BREAK = re.compile(
    r"[.!?;:]|\b(?:but|however|whereas|while)\b|,\s+(?=(?:I|we|it)\b)", re.IGNORECASE,
)
_CONSTRAINTS = (
    ("finished_brew_only", r"\b(?:already brewed|already (?:served|made)|finished brew|on the counter|already in (?:the|my) cup)\b"),
    ("one_brew_only", r"\b(?:one (?:brew|cup|pot)|single brew|split this (?:one )?(?:brew|cup))\b"),
    ("no_new_equipment", r"\b(?:no new (?:equipment|gear)|without buying (?:equipment|gear|anything)|use what I have)\b"),
    ("same_recipe", r"\b(?:same recipe|keep (?:the |my )?recipe|without changing (?:the |my )?recipe)\b"),
    ("keep_black", r"\b(?:black coffee|(?:keep|drink|have) it black|stay black|no (?:milk|cream|sugar)|without (?:milk|cream|sugar))\b"),
    ("one_variable", r"\b(?:one variable|one (?:change|thing) at a time)\b"),
    ("two_shots_available", r"\b(?:two (?:shots?|back-to-back)|2 shots?)\b"),
    ("scale_available", r"\b(?:have (?:a )?scale|and a scale|using (?:a )?scale)\b"),
)
_OTHER_DRINK = re.compile(
    r"\b(?:latte|cappuccino|flat white|macchiato|milk drink|(?:a|an iced) mocha)\b"
    r"|\b(?:with|add|adding)\s+(?:(?:oat|soy|almond|steamed)\s+)?(?:milk(?!\s+chocolate\b)|cream|syrup|sugar)\b",
    re.IGNORECASE,
)
_CAFE_CONTRAST = re.compile(
    r"(?P<reference>[^.!?;]{1,100}\bat (?:the|a) caf[eé]\b[^.!?;]{0,80})"
    r"\bthan\s+(?P<subject>[^.!?;]+)", re.IGNORECASE,
)
_OWN_BITTERNESS_DESCRIPTION = re.compile(
    r"^\s*(?:(?:my|our)\s+[^,.!?;]+?|this\s+(?:coffee|cup|brew|shot))"
    r"\s+(?:tastes?|tasted|is|was)\s+(?:a\s+(?:little|bit)\s+)?"
    r"(?P<degree>too|more|less|as)\s*$", re.IGNORECASE,
)
_QUALIFIED_BITTERNESS = re.compile(
    r"\b(?:if|unless|when|whether|might|may|would|sometimes|than|compared|"
    r"versus|against|reference|relative to|next to)\b", re.IGNORECASE,
)
_POSTPOSITIVE_GOAL = re.compile(
    r"\b(?:more obvious|stand out|come through)\b", re.IGNORECASE,
)
_ADVICE_REPORT = re.compile(
    r"\b(?:advice|tip|study|guide|article) says\b", re.IGNORECASE,
)
_REFERENCE_USE = re.compile(r"\busing\s+(.{1,100}?)\s+as (?:the|a|my) reference\b", re.IGNORECASE)
_REFERENCE_CAFE = re.compile(r"\b(?:the|a)\s+(caf[eé] cup)\s+be\s+(?:a\s+)?(?:good\s+)?reference\b", re.IGNORECASE)
_REFERENCE_LINK = re.compile(
    r"\b(?P<match>(?:taste|smell|drink|brew)\s+(?:more\s+)?like|closer to|match(?:ing)?)\b"
    r"|\b(?P<compare>compare(?:d)?\s+(?:to|with|against)|against|versus|vs\.?)\b",
    re.IGNORECASE,
)
_COMPARE = re.compile(
    r"\bcompare\s+(?!(?:to|with|against)\b)([^.!?;]+?)\s+(?:and|with|to|versus|vs\.?)\s+([^.!?;]+)",
    re.IGNORECASE,
)
_STOP_NAME = re.compile(
    r"[.!?,;:]|\b(?:and|but|in|on|with|using|from|only|without|because|to|tastes?|"
    r"smells?|reads?|has|for|can|should|a bit|more|less|whole beans?|"
    r"medium(?:[ -]dark)? roast|dark roast|light roast)\b", re.IGNORECASE,
)
_NAME_START = re.compile(
    r"\b(?:from|brew of|cup of|v60 of|i have|i['’]ve got|i (?:just )?bought|"
    r"(?:i['’]m|i am) (?:brewing|pulling|making)|my|this|brew|adjust|make)\s+",
    re.IGNORECASE,
)


_SETUP_WITH = re.compile(
    r"\b(?:on|in|using)\s+(?:(?:a|an|my|the)\s+)?(?:"
    + "|".join(pattern for _, pattern in _METHODS) + r")\s+with\s+",
    re.IGNORECASE,
)
_UNVERIFIED_CAFE = re.compile(
    r"\b(?:from|at)\s+(?:a|an|the|my|our)\s+"
    r"(?:(?:independent|local|unnamed|unknown|unlisted|other)\s+)+caf[eé]\b",
    re.IGNORECASE,
)
_CAFE_LOCATION = re.compile(
    r"\b(?:from|at)\s+(?:(?:the|a)\s+)?(?:[\w&'’.-]+\s+){0,4}caf[eé]\b",
    re.IGNORECASE,
)
_SERVED_CONTEXT = re.compile(
    r"\b(?:brewed|served|prepared|cup|tast(?:e|es|ed|ing))\b", re.IGNORECASE,
)


def _normalized(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in folded if not unicodedata.combining(char))


def _match_label(segment: str, labels: list[str]) -> str:
    key = re.sub(r"[^\w]+", " ", _normalized(segment)).strip()
    matches: list[tuple[int, int, str]] = []
    for label in labels:
        needle = re.sub(r"[^\w]+", " ", _normalized(label)).strip()
        if not needle:
            continue
        match = re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", key)
        if match:
            matches.append((match.start(), match.end(), label))
    # Longer aliases win when they overlap the same mention.
    if matches:
        return min(matches, key=lambda item: (item[0], item[0] - item[1]))[2]
    return ""


def _aliases(registry: dict) -> list[str]:
    identities = [
        label for row in registry["identities"].values() if row["kind"] in _PRODUCT_KINDS
        for label in (row["name"], *row.get("aliases", []))
    ]
    return list(dict.fromkeys(identities + [
        label for family in registry.get("product_families", {}).values()
        for label in family["aliases"]
    ]))


def _unknown_name(segment: str, direct: bool) -> str:
    starts = [match.end() for pattern in (_SETUP_WITH, _NAME_START)
              for match in pattern.finditer(segment)]
    if direct:
        starts.append(0)
    for start in starts:
        text = re.sub(r"^\s*(?:(?:the|a|an)\s+)?(?:(?:brewed|served|prepared)\s+)?",
                      "", segment[start:], flags=re.IGNORECASE)
        guess = _STOP_NAME.split(text, 1)[0].strip(" \t'\"“”()")
        if not re.fullmatch(r"[A-ZÀ-ÖØ-Þ0-9][\w&+\-'’ ]{1,79}", guess) or len(guess.split()) > 8:
            continue
        guess = re.sub(r"\s+again$", "", guess, flags=re.IGNORECASE)
        if _OTHER_DRINK.search(guess) or _MODALITY_PATTERN.fullmatch(guess) or any(
            re.match(pattern, guess, re.IGNORECASE) for _, pattern in _METHODS
        ):
            continue
        if re.search(r"\bcaf[eé](?:\s+(?:drip\s+)?(?:cup|brew|coffee))?$", guess, re.IGNORECASE):
            continue
        return guess
    return ""


def _mention(segment: str, labels: list[str], *, hint: str = "", direct: bool = False) -> ProductMention | None:
    name = hint.strip() or _match_label(segment, labels) or _unknown_name(segment, direct)
    relevant = f"{segment} {name}"
    fmt = next((key for key, pattern in _FORMATS if re.search(pattern, relevant, re.IGNORECASE)), None)
    if fmt is None and any(_CAFE_LOCATION.search(clause) and _SERVED_CONTEXT.search(clause)
                           for clause in _CLAUSE_BREAK.split(segment)):
        fmt = "brewed"
    methods = [(match.start(), key) for key, pattern in _METHODS
               if (match := re.search(pattern, segment, re.IGNORECASE))]
    def is_bare_espresso(item: tuple[int, str]) -> bool:
        start, method = item
        tail = segment[start:]
        return method == "espresso" and not re.match(
            r"espresso\s+(?:machine|shots?|setup|brew)", tail, re.IGNORECASE,
        )

    equipment = min(methods, key=lambda item: (is_bare_espresso(item), item[0]))[1] if methods else None
    # Pod/café format is a serving identity. Other brew methods must be stated.
    if fmt == "k_cup" and equipment is None:
        equipment = "pod"
    publisher = "Starbucks at Home" if re.search(r"\bstarbucks at home\b", relevant, re.IGNORECASE) else None
    if not (name or fmt or equipment):
        return None
    mention = ProductMention(name=name, format=fmt, brew_method=equipment, publisher=publisher)
    if fmt == "brewed" and _UNVERIFIED_CAFE.search(segment):
        mention["unverified_venue"] = True
    return mention


def _sides(text: str) -> tuple[Relation, str, str]:
    for pattern, direction in ((_REFERENCE_USE, "match"), (_REFERENCE_CAFE, "compare")):
        match = pattern.search(text)
        if match:
            return direction, text[:match.start()] + text[match.end():], match[1]
    match = _CAFE_CONTRAST.search(text)
    if match:
        return "match", match["subject"], match["reference"]
    match = _COMPARE.search(text)
    if match:
        return "compare", match[1], match[2]
    match = _REFERENCE_LINK.search(text)
    if match:
        reference = re.split(r"[.!?;]", text[match.end():], maxsplit=1)[0]
        return ("match" if match.lastgroup == "match" else "compare",
                text[:match.start()], reference)
    return "improve", text, ""


def _modalities(fragment: str) -> list[str]:
    return [match.lastgroup for match in _MODALITY_PATTERN.finditer(fragment)]


def _targets(text: str) -> list[SensoryTarget]:
    targets: list[SensoryTarget] = []
    matches = list(_TARGET_PATTERN.finditer(text))
    for index, match in enumerate(matches):
        prior_end = matches[index - 1].end() if index else 0
        next_start = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        left = _CLAUSE_BREAK.split(text[:match.start()])[-1]
        nearest_left = re.split(r"[.!?;,]", text[prior_end:match.start()])[-1]
        right = re.split(r"\b(?:without|from|but|with|using)\b|[.!?;,]",
                         text[match.end():next_start], maxsplit=1)[0]
        if re.match(r"\s+(?:trick|technique|study|advice)\b", right, re.IGNORECASE):
            continue
        cues = list(_CUE_PATTERN.finditer(left))
        cue = cues[-1].lastgroup if cues else "observe"
        guard = next((item for item in reversed(cues) if item.lastgroup in _GUARD_POLARITIES), None)
        if guard:
            continuation = list(_COORDINATED_GUARD.finditer(left, guard.end()))
            if continuation and continuation[-1].end() >= cues[-1].end():
                cue = continuation[-1].lastgroup
        if cue == "balanced":
            cue = "maintain"
        polarity = cue if cue in _GUARD_POLARITIES else None
        direction = "preserve" if polarity else cue
        if _ADVICE_REPORT.search(left):
            continue
        clause_tail = _CLAUSE_BREAK.split(text[match.end():], maxsplit=1)[0]
        if direction == "observe" and _POSTPOSITIVE_GOAL.search(clause_tail):
            direction = "increase"
        if match.lastgroup == "bitterness":
            description = _OWN_BITTERNESS_DESCRIPTION.fullmatch(left)
            if description:
                stated_excess = description["degree"].casefold() == "too"
                qualified = _QUALIFIED_BITTERNESS.search(left + " " + clause_tail)
                direction = "decrease" if stated_excess and not qualified else "observe"
        if re.match(r"['’]s expense\b", right, re.IGNORECASE):
            direction, polarity = "preserve", "avoid_decrease"
        modalities = list(dict.fromkeys(_modalities(right)))
        if not modalities:
            fallback = "mouthfeel" if match.lastgroup == "body" else "unspecified"
            modalities = [next(iter(reversed(_modalities(nearest_left))), fallback)]
        qualifier = re.search(r"\b(?:bright|fresh|dried|roasted)\s+$", nearest_left, re.IGNORECASE)
        wording = qualifier[0] + match[0] if qualifier else match[0]
        for modality in modalities:
            target = SensoryTarget(descriptor=match.lastgroup, wording=wording,
                                   modality=modality, direction=direction)
            if polarity:
                target["constraint_polarity"] = polarity
            targets.append(target)
    # Keep explicitly protected repeats in place of earlier baseline mentions.
    unique: dict[tuple[str, str, str], SensoryTarget] = {}
    for target in targets:
        key = (target["descriptor"], target["wording"].casefold(), target["modality"])
        previous = unique.get(key)
        if previous is None or previous["direction"] == "observe" or target["direction"] == "preserve":
            unique[key] = target
    protected = {(target["descriptor"], target["modality"])
                 for target in unique.values() if target["direction"] == "preserve"}
    return [target for target in unique.values()
            if target["direction"] == "preserve"
            or (target["descriptor"], target["modality"]) not in protected]


def _family_alias(registry: dict, name: str) -> str:
    result = resolve(registry, name)
    family = result.get("family_context")
    return min(family["aliases"], key=len) if family else ""


def parse_experiment_intent(
    request: str, *, registry: dict | None = None, subject_name: str = "", reference_name: str = "",
) -> ExperimentIntent:
    """Extract bounded request fields without logging or retaining the full request."""
    result = ExperimentIntent(status="needs_clarification", relation="improve", subject=None,
                              reference=None, targets=[], constraints=[], reason=None)
    if len(request) > 1500 or not request.strip():
        result["reason"] = "request_size_or_empty"
        return result
    text = " ".join(request.split())
    result["targets"] = _targets(text)
    result["constraints"] = [
        ExperimentConstraint(kind=kind, wording=match[0])
        for kind, pattern in (*_CONSTRAINTS, *(("brewer", pattern) for _, pattern in _METHODS))
        if (match := re.search(pattern, text, re.IGNORECASE))
    ]
    scope_check = re.sub(r"\b(?:no|without|instead of) (?:a )?\w+\b", "", text, flags=re.IGNORECASE)
    if _OTHER_DRINK.search(scope_check):
        result.update(status="out_of_scope", reason="black_coffee_only")
        return result

    if registry is None:
        try:
            registry = load_registry()
        except (OSError, ValueError):
            registry = {"identities": {}}
    labels = _aliases(registry)
    relation, subject_text, reference_text = _sides(text)
    if reference_name and relation == "improve":
        relation = "compare"
    subject = _mention(subject_text, labels, hint=subject_name, direct=True)
    reference = _mention(reference_text, labels, hint=reference_name, direct=True)
    if subject and reference:
        for mention, other in ((subject, reference), (reference, subject)):
            # Infer only a known family, not the other side's format or product.
            if not mention["name"] and mention["format"] and other["name"]:
                mention["name"] = _family_alias(registry, other["name"])
    result.update(relation=relation, subject=subject, reference=reference)
    if relation != "improve" and (not reference or not reference["name"]):
        result["reason"] = "reference_missing"
    elif not result["targets"] and relation == "improve":
        result["reason"] = "sensory_goal_missing"
    else:
        result["status"] = "ready"
    return result
