"""Resolve each experiment participant independently from existing public sources."""

from copy import deepcopy
from typing import Literal, TypedDict

from coffee_mcp.experiment_intent import ExperimentIntent, Format, ProductMention
from coffee_mcp.official_product import lookup_official_product
from coffee_mcp.source_registry import load_registry, resolve


class ParticipantIdentity(TypedDict):
    status: Literal["graph_match", "official_listing", "ambiguous", "unverified", "not_requested"]
    candidates: list[dict]
    reason: str | None


class ComparativeIdentity(TypedDict):
    subject: ParticipantIdentity
    reference: ParticipantIdentity
    same_product: bool | None


def _matches_format(row: dict, fmt: Format) -> bool:
    if fmt == "pod":
        return row.get("format") in {"k_cup", "vertuo", "nespresso_original"}
    return row.get("format") == fmt


def _resolve_mention(mention: ProductMention | None, registry: dict) -> ParticipantIdentity:
    if mention is None:
        return ParticipantIdentity(status="not_requested", candidates=[], reason=None)
    if mention.get("unverified_venue"):
        return ParticipantIdentity(status="unverified", candidates=[], reason="served_venue_unverified")
    if not mention["name"]:
        return ParticipantIdentity(status="unverified", candidates=[], reason="product_name_missing")
    if len(mention["name"]) > 180:
        return ParticipantIdentity(status="unverified", candidates=[], reason="product_name_too_long")

    result = resolve(registry, mention["name"])
    products = [row for row in result["candidates"] if row["kind"] in {"product", "brewed_menu_item"}]
    fmt = mention["format"]
    publisher = mention["publisher"]
    if products:
        filtered = [row for row in products if not publisher or row["publisher"] == publisher]
        if not filtered:
            return ParticipantIdentity(status="unverified", candidates=[], reason="publisher_conflict")
        if fmt:
            matching = [row for row in filtered if _matches_format(row, fmt)]
            if not matching:
                unspecified = [row for row in filtered if not row.get("format")]
                if unspecified:
                    return ParticipantIdentity(
                        status="graph_match" if len(unspecified) == 1 else "ambiguous",
                        candidates=deepcopy(unspecified), reason="format_unverified",
                    )
                return ParticipantIdentity(status="unverified", candidates=[], reason="format_conflict")
            filtered = matching
        resolved = len(filtered) == 1
        return ParticipantIdentity(
            status="graph_match" if resolved else "ambiguous",
            candidates=deepcopy(filtered),
            reason=None if resolved else "multiple_listings" if fmt else "specify_product_format",
        )

    # The existing provider fetches only fixed public catalog URLs. It matches
    # the parsed public name locally and receives no surrounding request text.
    if fmt == "brewed":
        return ParticipantIdentity(status="unverified", candidates=[], reason="served_listing_not_reviewed")
    status, candidates = lookup_official_product(mention["name"])
    if status == "matched":
        return ParticipantIdentity(status="official_listing", candidates=candidates,
                                   reason="format_unverified" if fmt else None)
    if status == "ambiguous":
        return ParticipantIdentity(status="ambiguous", candidates=candidates, reason="multiple_listings")
    return ParticipantIdentity(status="unverified", candidates=[], reason=status)


def _same_product(subject: ParticipantIdentity, reference: ParticipantIdentity) -> bool | None:
    if subject["status"] == reference["status"] == "graph_match":
        a, b = subject["candidates"][0], reference["candidates"][0]
        equal = a["id"] == b["id"]
    elif subject["status"] == reference["status"] == "official_listing":
        a, b = subject["candidates"][0], reference["candidates"][0]
        equal = a["provenance"][0]["url"] == b["provenance"][0]["url"]
    else:
        return None
    if equal and "format_unverified" in (subject["reason"], reference["reason"]):
        return None
    return equal


def resolve_experiment_products(
    intent: ExperimentIntent, *, registry: dict | None = None,
) -> ComparativeIdentity:
    """Resolve both mentions without transferring facts between their results."""
    if registry is None:
        try:
            registry = load_registry()
        except (OSError, ValueError):
            registry = {"identities": {}}
    subject = _resolve_mention(intent["subject"], registry)
    reference = _resolve_mention(intent["reference"], registry)
    return ComparativeIdentity(subject=subject, reference=reference,
                               same_product=_same_product(subject, reference))
