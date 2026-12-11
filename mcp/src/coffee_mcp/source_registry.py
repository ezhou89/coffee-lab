"""Resolve reviewed product and recipe identities from the installed projection."""

from collections import defaultdict
from importlib.resources import files
import json
import re
import unicodedata


def load_registry() -> dict:
    data = json.loads(files(__package__).joinpath("source_registry.json").read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("identities"), dict):
        raise ValueError("Unsupported packaged source registry")
    return data


def _identity_key(label: str) -> str:
    normalized = unicodedata.normalize("NFKD", label.casefold())
    return re.sub(r"[^a-z0-9]", "", normalized)


def resolve(registry: dict, query: str, kind: str | None = None, publisher: str | None = None,
            source_id: str | None = None) -> dict:
    key = _identity_key(query)
    result = {"query": query, "status": "unknown", "candidates": []}
    if not key:
        return result

    families = registry.get("product_families", {}).values()
    matching_family = next((family for family in families
                            if any(_identity_key(alias) == key for alias in family["aliases"])), None)
    family_members = set(matching_family["member_ids"]) if matching_family else set()
    candidates = []
    variants = defaultdict(list)
    for row in registry["identities"].values():
        if "product_id" in row:
            variants[row["product_id"]].append(row)
        if kind and row["kind"] != kind:
            continue
        if publisher and _identity_key(row["publisher"]) != _identity_key(publisher):
            continue
        if source_id and source_id != row["id"] and not any(
            item["source_id"] == source_id for item in row["references"]
        ):
            continue
        if row["id"] in family_members or any(
            _identity_key(label) == key for label in (row["id"], row["name"], *row.get("aliases", []))
        ):
            candidates.append(row)
    if candidates:
        result["status"] = "resolved" if len(candidates) == 1 else "ambiguous"
        result["candidates"] = [
            {**row, **({"recipe_variants": sorted(variants[row["id"]], key=lambda variant: variant["id"])}
                       if row["id"] in variants else {})}
            for row in sorted(candidates, key=lambda item: item["id"])
        ]
    if candidates:
        family = next((family for family in registry.get("product_families", {}).values()
                       if all(row["id"] in family["member_ids"] for row in candidates)), None)
        if family:
            result["family_context"] = family
    return result
