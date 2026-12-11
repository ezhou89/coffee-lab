"""Query WCR catalog reconciliation and published evidence coverage."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import unicodedata

from index import HERE, describe, flavor, load, related_claims, require, source_catalog


ROSTER = HERE / "catalog-links.json"
INVENTORY = HERE / "research-coverage.json"
EXTENSION = HERE / "catalog-evidence.json"
OBSERVATIONS = {"concentration", "sensory_observation"}
SPECIES = {"arabica": "Coffea arabica", "robusta": "Coffea canephora"}
ORGANIZATIONS = {"wcr", "wcr_partnership", "independent", "coffee_lab"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def graph_index(batches=()):
    return load([HERE / "sources.json", HERE / "evidence.json", EXTENSION, *batches])


def slug_key(label):
    normalized = unicodedata.normalize("NFKD", label.casefold())
    return re.sub(r"[^a-z0-9]", "", normalized)


def cultivar_links(index, roster):
    links = roster["links"]
    result = {slug: {**row, "url": f"https://varieties.worldcoffeeresearch.org/varieties/{slug}"}
              for slug, row in sorted(links.items())}
    mapped = {}
    for record_id, record in index["records"].items():
        if record["type"] != "cultivar":
            continue
        for mapping in record.get("external_mappings", []):
            if mapping["source"] != "wcr:coffee-varieties-catalog":
                continue
            slug = mapping["url"].rstrip("/").rsplit("/", 1)[-1]
            require(slug in result and slug not in mapped, f"Invalid or duplicate mapping: {slug}")
            row = result[slug]
            require(row.get("issue") != "alias_conflict", f"{slug}: catalog alias conflict is unresolved")
            require(mapping["url"] == row["url"], f"{slug}: expected canonical catalog URL")
            require(record["taxon"] == SPECIES[row.get("species", row["listing"])],
                    f"{slug}: cultivar species and profile disagree")
            mapped[slug] = record_id
    for slug, row in result.items():
        require(row["listing"] in SPECIES, f"{slug}: invalid listing")
        if slug in mapped:
            row.update(status="identified", record_id=mapped[slug])
        elif row.get("issue") == "alias_conflict":
            row["status"] = "ambiguous"
        else:
            row["status"] = "indexed"
            if "issue" not in row:
                row["issue"] = "independent_identity_unverified"
    return result


def reconciliation(index, roster):
    links = cultivar_links(index, roster)
    lists = Counter(row["listing"] for row in links.values())
    profiles = Counter(row.get("species", row["listing"]) for row in links.values())
    return {
        "checked": roster["checked"],
        "reported_catalog_totals": roster["reported_catalog_totals"],
        "reported_catalog_total": sum(roster["reported_catalog_totals"].values()),
        "unique_profile_urls": len(links),
        "listing_counts": dict(lists),
        "species_after_profile_correction": dict(profiles),
        "status_counts": dict(Counter(row["status"] for row in links.values())),
        "profile_notes": {slug: row for slug, row in links.items() if "note" in row},
        "links": links,
    }


def find_cultivar(index, roster, name):
    links = cultivar_links(index, roster)
    key = slug_key(name)
    exact_url = [slug for slug, row in links.items() if row["url"] == name]
    candidates = set(exact_url or roster["ambiguous_names"].get(key, []))
    if not exact_url:
        for slug, row in links.items():
            labels = [slug, f"cultivar:{slug}", *row.get("aliases", [])]
            if row["status"] == "identified":
                labels.append(index["records"][row["record_id"]]["label"])
            if any(slug_key(label) == key for label in labels):
                candidates.add(slug)
    matches = []
    for slug in sorted(candidates):
        row = {"slug": slug, **links[slug]}
        if "record_id" in row:
            row["cultivar"] = describe(index, row["record_id"])
            row["lineage_claims"] = [claim for claim in related_claims(index, row["record_id"])
                                     if claim["evidence_kind"] == "reported_lineage"]
        matches.append(row)
    status = "ambiguous" if len(matches) > 1 else matches[0]["status"] if matches else "unknown"
    return {"query": name, "status": status, "matches": matches}


def research_sources(index, inventory):
    raw = inventory["sources"]
    sources = {entry["id"]: entry for entry in source_catalog(index)}
    require(raw.keys() <= sources.keys(), "Coverage contains a source missing from the graph")
    require(inventory["baseline_source_count"] == sum(row["baseline"] for row in raw.values()),
            "Coverage is missing baseline classifications")
    observations = defaultdict(Counter)
    for record in index["records"].values():
        if record["type"] in OBSERVATIONS:
            observations[record["source"]][record["status"]] += 1
    for key, source in sources.items():
        if key not in raw:
            yield {**source, "inventory_status": "unclassified_incremental_source",
                   "observation_counts": dict(observations[key])}
            continue
        info = raw[key]
        require(info["publisher_group"] in ORGANIZATIONS, f"{key}: invalid publisher group")
        require(set(info["related"]) <= sources.keys(), f"{key}: missing related source")
        paths = [f"python3 ontology/coverage.py sources --id {key}"]
        if "bean-identity" in source["questions"] and info["program"] == "variety_catalog":
            paths.append("python3 ontology/coverage.py roster")
        if source["record_count"]:
            paths.append(f"python3 ontology/coverage.py records {key}")
        if observations[key]:
            paths.append("python3 ontology/coverage.py paired")
        numeric = observations[key]["measured"] + observations[key]["reported_zero"]
        yield {**source, **info, "observation_counts": dict(observations[key]),
               "numeric_observation_count": numeric, "query_paths": paths}


def paired_samples(index, descriptor=None):
    by_sample = defaultdict(lambda: {"chemistry": [], "sensory": []})
    for record in index["records"].values():
        if record["type"] == "concentration" and record["status"] == "measured":
            by_sample[record["sample"]]["chemistry"].append(record)
        if (record["type"] == "sensory_observation" and record["status"] == "measured"
                and (descriptor is None or record["descriptor"] == descriptor)):
            by_sample[record["sample"]]["sensory"].append(record)
    rows = []
    for sample_id, evidence in sorted(by_sample.items()):
        if evidence["chemistry"] and evidence["sensory"]:
            sample = describe(index, sample_id)
            match_level = (
                "preparation_protocol"
                if sample["source"] == "paper:heo-2020"
                else "study_sample_identifier"
            )
            rows.append({
                "sample": sample,
                "match_level": match_level,
                "physical_cup_identity": "unverified",
                "chemistry_observations": len(evidence["chemistry"]),
                "sensory_observations": len(evidence["sensory"]),
                "chemistry_sources": sorted({item["source"] for item in evidence["chemistry"]}),
                "sensory_sources": sorted({item["source"] for item in evidence["sensory"]}),
                "measured_descriptors": sorted({item["descriptor"] for item in evidence["sensory"]}),
            })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", action="append", type=Path, default=[])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("roster")
    cultivar = sub.add_parser("cultivar")
    cultivar.add_argument("name")
    sources = sub.add_parser("sources")
    sources.add_argument("--id")
    sources.add_argument("--program")
    records = sub.add_parser("records")
    records.add_argument("source")
    paired = sub.add_parser("paired", help="find chemistry and tasting by shared study preparation ID")
    paired.add_argument("--descriptor", help="limit pairs to a measured descriptor ID")
    cocoa = sub.add_parser("cocoa")
    cocoa.add_argument("sample")
    args = parser.parse_args()
    try:
        index = graph_index(args.batch)
        if args.command == "roster":
            result = reconciliation(index, read(ROSTER))
        elif args.command == "cultivar":
            result = find_cultivar(index, read(ROSTER), args.name)
        elif args.command == "sources":
            result = [entry for entry in research_sources(index, read(INVENTORY))
                      if (args.id is None or entry["id"] == args.id)
                      and (args.program is None or entry.get("program") == args.program)]
        elif args.command == "records":
            require(args.source in index["sources"], f"Unknown source: {args.source}")
            result = [describe(index, key) for key, row in sorted(index["records"].items())
                      if row["source"] == args.source]
        elif args.command == "paired":
            if args.descriptor:
                require(index["records"].get(args.descriptor, {}).get("type") == "descriptor",
                        f"Unknown descriptor: {args.descriptor}")
            result = paired_samples(index, args.descriptor)
        else:
            result = flavor(index, "cocoa", args.sample)
            result["pairing_scope"] = (
                "Study preparations across reports. Physical cup identity and compound-to-descriptor "
                "causation are unverified."
            )
            result["paired_cocoa_intensity_and_chemistry"] = any(
                item["sample"]["id"] == args.sample
                for item in paired_samples(index, "descriptor:cocoa")
            )
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
