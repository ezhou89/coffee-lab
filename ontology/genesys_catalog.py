"""Refresh the public Genesys coffee landing-page inventory without copying datasets."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from urllib.request import urlopen

ORIGIN = "https://www.genesys-pgr.org"
CROP = "/c/coffee"
TERMS = "https://docs.genesys-pgr.org/docs/manual/legal/terms-and-conditions/"
INSTITUTE_CODE = re.compile(r"[A-Z]{3}[0-9]{3,4}\Z")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")

# The reported kind was reviewed against these exact metadata revisions.
REVIEWED = {
    ("4279150a-ed61-47bc-abdb-215c95d11259", 12): "plant_morphology",
    ("0cf17564-3962-4f8b-b9ac-f67223c0a0b7", 20): "plant_morphology_and_caffeine_content",
}
FAMILIES = {
    "recentDatasets": ("dataset", "/datasets/"),
    "recentDescriptorLists": ("plant_descriptor_list", "/descriptorlists/"),
    "recentSubsets": ("subset", "/subsets/"),
    "diversityTrees": ("diversity_tree", "/diversity-trees/"),
}


def read_page(path):
    with urlopen(ORIGIN + path, timeout=25) as response:
        html = response.read(8_000_001).decode("utf-8")
    if len(html) > 8_000_000:
        raise ValueError(f"Unexpected response size for {path}")
    _, marker, state = html.partition("__PRELOADED_STATE__ = ")
    if not marker:
        raise ValueError(f"Publisher metadata unavailable at {path}")
    return json.JSONDecoder().raw_decode(state)[0], html


def record(key, path, kind, **fields):
    return {
        "id": f"genesys:{key}",
        "url": ORIGIN + path,
        "kind": kind,
        "disposition": "linked_only",
        "artifact_rows_imported": 0,
        **fields,
    }


def dataset_records(entry, read):
    identifier = entry["uuid"]
    path = "/datasets/" + identifier
    state, html = read(path)
    public = state["datasets"]["public"]
    dataset = public["dataset"]["data"]
    if dataset["uuid"] != identifier:
        raise ValueError(f"Unexpected dataset identity at {path}")
    refs = public["accessionRefs"]["data"]
    if dataset["accessionCount"] != refs["totalElements"]:
        raise ValueError(f"Dataset accession totals disagree at {path}")
    classification = REVIEWED.get((identifier, dataset["version"]), "awaiting_review")
    records = [
        record(
            identifier, path, "dataset",
            title=dataset["title"], provider=dataset["owner"]["shortName"],
            metadata_revision=dataset["version"], edition=dataset["versionTag"],
            current_version=dataset["currentVersion"], declared_license=dataset["rights"],
            accession_count=dataset["accessionCount"], trait_count=dataset["descriptorCount"],
            reference_pages=refs["totalPages"], reference_page_size=refs["size"],
            evaluation_start=dataset["startDate"], evaluation_end=dataset["endDate"],
            evidence_class=classification,
        )
    ]
    for file in dataset["repositoryFiles"]:
        file_id = file["uuid"]
        if not UUID.fullmatch(file_id):
            raise ValueError(f"Unexpected repository file ID at {path}")
        records.append(record(
            file_id, "/amphibian/" + file_id, "workbook",
            parent_id=records[0]["id"], title=file["originalFilename"],
            declared_license=file["license"], metadata_revision=file["version"],
        ))
    passport = f"MCPD - {identifier}.xlsx"
    if passport in html:
        records.append(record(
            f"{identifier}:mcpd", path, "generated_passport_workbook",
            parent_id=records[0]["id"], title=passport, declared_license=None,
        ))
    elif "MCPD passport data" in html:
        raise ValueError(f"Unrecognized passport download at {path}")
    return records


def collect(read=read_page):
    state, _ = read(CROP)
    crop = state["crop"]["public"]["details"]["data"]
    facet = crop["overview"]["institute.code"]
    records = []
    for item in facet["terms"]:
        code = item["term"]
        if not INSTITUTE_CODE.fullmatch(code):
            raise ValueError("Unrecognized holding-institute ID")
        records.append(record(code, "/wiews/" + code, "holding_institute_facet",
                              accession_count=item["count"]))
    records.append(record(
        "coffee", CROP, "crop_index", accession_count=crop["accessionCount"],
        holding_institute_facet_total=facet["total"],
        holding_institute_unlisted_count=facet["other"],
    ))
    publication_counts = {}
    datasets = []
    for section, (kind, prefix) in FAMILIES.items():
        entries = crop[section]
        publication_counts[section] = len(entries)
        for entry in entries:
            identifier = entry["uuid"]
            if not UUID.fullmatch(identifier):
                raise ValueError(f"Unrecognized identifier in {section}")
            if kind == "dataset":
                datasets.append(entry)
            else:
                records.append(record(
                    identifier, prefix + identifier, kind,
                    title=entry["title"], metadata_revision=entry.get("version"),
                    edition=entry.get("versionTag"),
                ))
    with ThreadPoolExecutor(max_workers=3) as executor:
        for group in executor.map(lambda entry: dataset_records(entry, read), datasets):
            records.extend(group)

    snapshot = {
        "schema_version": 1,
        "source_family": "genesys_coffee_crop_highlight",
        "coverage_scope": ("Coffee crop landing page institute facets, highlighted publication "
                           "lists, and workbooks advertised by highlighted datasets."),
        "rights_url": TERMS,
        "rights_reviewed_on": "2026-12-11",
        "publication_counts": publication_counts,
        "records": sorted(records, key=lambda item: item["id"]),
    }
    validate(snapshot)
    return snapshot


def validate(snapshot):
    records = snapshot["records"]
    by_id = {item["id"]: item for item in records}
    if len(records) != len(by_id):
        raise ValueError("Duplicate source identity")
    if any(row["disposition"] != "linked_only" or row["artifact_rows_imported"] != 0
           for row in records):
        raise ValueError("This adapter only indexes pointers and source metadata")
    for row in records:
        parent_id = row.get("parent_id")
        if parent_id and by_id.get(parent_id, {}).get("kind") != "dataset":
            raise ValueError(f"Missing dataset pointer for {row['id']}")
    crop = by_id["genesys:coffee"]
    enumerated = sum(row["accession_count"] for row in records
                     if row["kind"] == "holding_institute_facet")
    if enumerated + crop["holding_institute_unlisted_count"] != crop["holding_institute_facet_total"]:
        raise ValueError("Holding-institute facets do not reconcile")
    if crop["accession_count"] != crop["holding_institute_facet_total"]:
        raise ValueError("Crop and holding-institute denominators disagree")
    for name, (kind, _) in FAMILIES.items():
        count = sum(row["kind"] == kind for row in records)
        if count != snapshot["publication_counts"][name]:
            raise ValueError(f"Publication scope does not reconcile for {name}")


def changes(base, new):
    for state in (base, new):
        validate(state)
    if base["source_family"] != new["source_family"]:
        raise ValueError("Compare snapshots from the same source family")
    before = {item["id"]: item for item in base["records"]}
    after = {item["id"]: item for item in new["records"]}
    return {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": {
            key: sorted(field for field in before[key].keys() | after[key].keys()
                        if before[key].get(field) != after[key].get(field))
            for key in sorted(before.keys() & after.keys())
            if before[key] != after[key]
        },
    }


def read_snapshot(filename):
    snapshot = json.loads(filename.read_text(encoding="utf-8"))
    validate(snapshot)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("refresh")
    diff = commands.add_parser("diff")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    show = commands.add_parser("show")
    show.add_argument("snapshot", type=Path)
    show.add_argument("id")
    args = parser.parse_args()
    if args.command == "refresh":
        output = collect()
    elif args.command == "diff":
        output = changes(read_snapshot(args.before), read_snapshot(args.after))
    else:
        output = next((record for record in read_snapshot(args.snapshot)["records"]
                       if record["id"] == args.id), None)
        if output is None:
            parser.error(f"Unknown source ID {args.id}")
    print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
