"""Build and query the local, versioned Coffee Lab evidence index."""

import argparse
from collections import Counter
import fcntl
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
QUESTIONS = {"sensory-vocabulary", "bean-identity", "lineage", "measured-compounds", "tasting"}
REUSE = {"metadata_only", "license_blocked", "awaiting_verification", "factual_identifiers", "cc_by", "original"}
VERIFIED_REUSE = {"factual_identifiers", "cc_by", "original"}
SOURCE_KEYS = {"title", "credit", "url", "version", "coverage", "questions", "reuse", "rights"}
RECORD_FIELDS = {
    "descriptor": ({"label", "definition"}, {"external_mappings"}),
    "cultivar": ({"label", "taxon"}, {"external_mappings"}),
    "sample": ({"label", "frame", "material"}, {"cultivar", "recipe"}),
    "sample_group": ({"label", "frame", "material", "aggregation"}, {"cultivar", "recipe"}),
    "recipe": ({"label", "method", "parameters"}, set()),
    "reference_standard": ({"label", "descriptor", "material"}, {"recipe"}),
    "compound": ({"label", "cid"}, set()),
    "chemical_group": ({"label"}, set()),
    "claim": ({"statement", "subjects", "evidence_kind"}, set()),
    "concentration": ({"sample", "status", "method", "unit", "quantification"},
                      {"compound", "chemical_group", "value", "sd", "reported_spread", "replicates"}),
    "sensory_observation": ({"sample", "descriptor", "status", "method", "metric"},
                            {"value", "sd", "scale", "reference", "replicates"}),
}
SENSORY = {"measured", "not_measured", "license_blocked", "not_verified"}
CHEMISTRY = SENSORY | {"not_detected", "below_quantification_limit", "reported_zero"}
SAMPLE_TYPES = {"sample", "sample_group"}
ID = re.compile(r"[a-z0-9][a-z0-9._:-]*\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def web_url(value):
    return isinstance(value, str) and urlparse(value).scheme == "https" and bool(urlparse(value).hostname)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_source(key, source):
    require(ID.fullmatch(key) and isinstance(source, dict) and set(source) == SOURCE_KEYS, f"Invalid source: {key}")
    for field in SOURCE_KEYS - {"questions"}:
        require(nonempty(source[field]), f"{key}: source {field} is required")
    local = source["reuse"] == "original" and source["url"] == "./evidence.json"
    require((web_url(source["url"]) or local) and source["reuse"] in REUSE, f"{key}: invalid URL or reuse")
    topics = source["questions"]
    require(isinstance(topics, list) and all(q in QUESTIONS for q in topics), f"{key}: invalid questions")


def validate_record(key, record, sources, records):
    kind = record.get("type")
    require(ID.fullmatch(key) and kind in RECORD_FIELDS, f"Invalid record: {key}")
    required, optional = RECORD_FIELDS[kind]
    required = required | {"type", "source", "locator"}
    require(required <= record.keys() <= required | optional, f"{key}: invalid fields for {kind}")
    source = sources.get(record["source"])
    require(source is not None and nonempty(record["locator"]), f"{key}: missing source or locator")
    reuse = source["reuse"]
    require(reuse in VERIFIED_REUSE, f"{key}: source is {reuse}")
    require(reuse != "factual_identifiers" or kind in {"descriptor", "compound", "cultivar", "claim"},
            f"{key}: factual-identifier sources cannot supply {kind}")

    def target(field, *expected, optional=False):
        if field not in record and optional:
            return
        linked = records.get(record.get(field))
        require(linked and linked["type"] in expected, f"{key}: {field} must point to {' or '.join(expected)}")

    for field in {"label", "definition", "taxon", "material", "method", "unit", "statement", "aggregation"} & record.keys():
        require(nonempty(record[field]), f"{key}: invalid {field}")

    if "external_mappings" in record:
        mappings = record["external_mappings"]
        require(isinstance(mappings, list) and mappings, f"{key}: invalid mappings")
        for mapping in mappings:
            require(isinstance(mapping, dict) and set(mapping) == {"source", "url", "locator"}
                    and mapping["source"] in sources and web_url(mapping["url"]) and nonempty(mapping["locator"]),
                    f"{key}: invalid external mapping")
    if kind == "compound":
        cid = record["cid"]
        require(type(cid) is int and cid > 0 and key == f"pubchem:{cid}", f"{key}: invalid PubChem identity")
    if kind in SAMPLE_TYPES:
        require(record["frame"] in {"bean", "cup"}, f"{key}: invalid sample frame")
        target("recipe", "recipe", optional=True)
        target("cultivar", "cultivar", optional=True)
    if kind == "reference_standard":
        target("descriptor", "descriptor")
        target("recipe", "recipe", optional=True)
    if kind == "recipe":
        require(isinstance(record["parameters"], dict), f"{key}: parameters must be an object")
    if kind == "claim":
        require(record["evidence_kind"] in {"reported_association", "reported_lineage", "review"},
                f"{key}: invalid claim evidence kind")
        require(isinstance(record["subjects"], list) and record["subjects"]
                and all(subject in records and records[subject]["type"] != "claim" for subject in record["subjects"]),
                f"{key}: claim requires indexed subjects")
    if kind in {"concentration", "sensory_observation"}:
        target("sample", "sample", "sample_group")
        status = record["status"]
        allowed = CHEMISTRY if kind == "concentration" else SENSORY
        require(status in allowed, f"{key}: invalid observation status")
        if kind == "concentration":
            analytes = {"compound", "chemical_group"} & record.keys()
            require(len(analytes) == 1, f"{key}: concentration requires exactly one analyte")
            field = next(iter(analytes))
            target(field, field)
            require(record["quantification"] in {"quantified", "semi_quantified"},
                    f"{key}: invalid quantification")
        else:
            target("descriptor", "descriptor")
            require(record["metric"] == "intensity", f"{key}: unsupported sensory metric")
            target("reference", "reference_standard", optional=True)
            if "reference" in record:
                require(records[record["reference"]]["descriptor"] == record["descriptor"],
                        f"{key}: reference calibrates another descriptor")
        if status in {"measured", "reported_zero"}:
            require(number(record.get("value")), f"{key}: measured observation requires a finite value")
            if kind == "concentration":
                require(record["value"] >= 0, f"{key}: negative concentration")
                if status == "reported_zero":
                    require(record["value"] == 0, f"{key}: reported zero requires a zero value")
            else:
                scale = record.get("scale")
                require(isinstance(scale, list) and len(scale) == 2 and all(map(number, scale))
                        and scale[0] < scale[1] and scale[0] <= record["value"] <= scale[1],
                        f"{key}: invalid sensory scale or value")
            if "sd" in record:
                require(number(record["sd"]) and record["sd"] >= 0, f"{key}: invalid standard deviation")
            if "reported_spread" in record:
                require("sd" not in record and number(record["reported_spread"]) and record["reported_spread"] >= 0,
                        f"{key}: invalid reported spread")
            if "replicates" in record:
                require(type(record["replicates"]) is int and record["replicates"] > 0,
                        f"{key}: invalid replicate count")
        else:
            require(not {"value", "sd", "reported_spread", "replicates", "scale"} & record.keys(), f"{key}: {status} cannot have a value")


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(f"Invalid JSON number: {value}")


def load(paths):
    index = {"schema_version": 1, "sources": {}, "records": {}}
    for path in paths:
        batch = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys,
                           parse_constant=reject_constant)
        require(isinstance(batch, dict) and batch.keys() == index.keys() and batch["schema_version"] == 1,
                f"Unsupported evidence batch: {path}")
        for collection in ("sources", "records"):
            require(isinstance(batch[collection], dict), f"{path}: {collection} must be an object")
            for key, item in batch[collection].items():
                previous = index[collection].setdefault(key, item)
                require(previous == item, f"Conflicting {collection} ID {key} in {path}")
    for key, source in index["sources"].items():
        validate_source(key, source)
    for key, record in index["records"].items():
        require(isinstance(record, dict) and "type" in record, f"{key}: record type is required")
    for key, record in index["records"].items():
        validate_record(key, record, index["sources"], index["records"])
    return index


def source_catalog(index, question=None):
    records = index["records"].values()
    counts = Counter(record["source"] for record in records)
    mappings = Counter(mapping["source"] for record in records for mapping in record.get("external_mappings", []))
    return [
        {"id": key, **source, "record_count": counts[key], "mapping_count": mappings[key],
         "status": "ingested" if counts[key] else
         ("awaiting_verification" if source["reuse"] == "awaiting_verification" else "indexed")}
        for key, source in sorted(index["sources"].items()) if question is None or question in source["questions"]
    ]


def describe(index, key):
    item = index["records"][key]
    source = index["sources"][item["source"]]
    return {"id": key, **item,
            "attribution": {field: source[field] for field in ("credit", "url", "version", "rights")}}


def related_claims(index, key):
    return [describe(index, claim_id) for claim_id, item in sorted(index["records"].items())
            if item["type"] == "claim" and key in item["subjects"]]


def flavor(index, label, sample_id=None):
    records, sources = index["records"], index["sources"]
    descriptors = [
        key for key, item in sorted(records.items())
        if item["type"] == "descriptor" and (key == label or item["label"].casefold() == label.casefold())
    ]
    require(len(descriptors) == 1, f"Expected one sensory descriptor for {label!r}")
    descriptor = describe(index, descriptors[0])
    if sample_id is not None:
        require(records.get(sample_id, {}).get("type") in SAMPLE_TYPES, f"Unknown sample: {sample_id}")
    mappings = [
        {**mapping, "attribution": sources[mapping["source"]]["credit"]}
        for mapping in descriptor.get("external_mappings", [])
    ]
    observations = [describe(index, key) for key, item in sorted(records.items())
                    if item["type"] == "sensory_observation" and item["descriptor"] == descriptor["id"]
                    and (sample_id is None or item["sample"] == sample_id)]
    chemistry = [describe(index, key) for key, item in sorted(records.items())
                 if sample_id is not None and item["type"] == "concentration" and item["sample"] == sample_id]
    for measurement in chemistry:
        if "compound" in measurement:
            compound = records[measurement["compound"]]
            measurement["compound_label"] = compound["label"]
            measurement["pubchem_url"] = f"https://pubchem.ncbi.nlm.nih.gov/compound/{compound['cid']}"
        else:
            measurement["chemical_group_label"] = records[measurement["chemical_group"]]["label"]
    return {
        "descriptor": descriptor,
        "source_mappings": mappings,
        "sample": describe(index, sample_id) if sample_id else None,
        "reported_sensory_observations": observations,
        "sensory_status": (
            "see_observations" if any(row["status"] == "measured" for row in observations) else
            observations[0]["status"] if len(observations) == 1 else
            "see_observations" if observations else "no_measurement_in_index"
        ),
        "sample_chemistry": chemistry,
        "chemistry_status": "select_sample" if sample_id is None else
        ("see_observations" if chemistry else "no_measurement_in_index"),
        "literature_claims": related_claims(index, descriptor["id"]),
        "interpretation": (
            "Chemistry and sensory observations are matched only by the exact study sample ID. "
            "Co-occurrence, a shared recipe, or a similar coffee name cannot establish which "
            "compound caused a perceived note. Literature claims are attributed background."
        ),
    }


def save(path, index):
    content = json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def build_snapshot(path, paths):
    # Lock beside the snapshot so concurrent writers read the latest committed batch.
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        index = load(([path] if path.exists() else []) + paths)
        save(path, index)
    return {name: len(index[name]) for name in ("sources", "records")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", action="append", type=Path, default=[], help="add a verified local batch")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="validate and atomically merge into a local snapshot")
    build.add_argument("output", type=Path)
    catalog = commands.add_parser("sources", help="list attributed originals by research question")
    catalog.add_argument("--question", choices=sorted(QUESTIONS))
    query = commands.add_parser("flavor", help="look up a descriptor and optionally a study sample")
    query.add_argument("descriptor")
    query.add_argument("--sample")
    lookup = commands.add_parser("record", help="look up a typed record by stable ID")
    lookup.add_argument("id")
    args = parser.parse_args()
    paths = [HERE / "sources.json", HERE / "evidence.json", *args.batch]
    try:
        if args.command == "build":
            result = build_snapshot(args.output, paths)
        else:
            index = load(paths)
            if args.command == "sources":
                result = source_catalog(index, args.question)
            elif args.command == "flavor":
                result = flavor(index, args.descriptor, args.sample)
            else:
                require(args.id in index["records"], f"Unknown record: {args.id}")
                result = describe(index, args.id)
                result["literature_claims"] = related_claims(index, args.id)
    except (ValueError, OSError, TypeError, AttributeError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
