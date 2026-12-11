"""Resolve source-scoped coffee identities and build/diff the evidence ledger."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from urllib.parse import urlsplit

from coverage import HERE, ROSTER, find_cultivar, graph_index, read, slug_key
from index import require
from brew_studies.query_evidence import MEASUREMENT_STUDIES


DISCOVERY = HERE / "source-discovery.json"
EDITORIAL = HERE / "source-editorial.json"
KASP_EVIDENCE = HERE / "source-identity-evidence.json"
TRANCHE_EVIDENCE = HERE / "wcr-tranche-evidence.json"
TRANCHE_REVIEW = HERE / "wcr-tranche-review.json"
GENESYS = HERE / "genesys-coffee.json"
USDA_PVPO = HERE / "usda-pvpo-coffee.json"
BREW_STUDIES = HERE / "brew_studies" / "recommendation-studies.json"
HOLOGRAM = HERE / "roaster_disclosures" / "hologram-disclosure-inventory.json"
HOME_GUIDES = HERE / "roaster_disclosures" / "starbucks-at-home-guides.json"
STATES = {"imported", "linked_only", "inaccessible", "duplicate", "conflicting", "unresolved"}


def item_key(url, selector=None):
    return url if selector is None else f"{url}::{selector}"


def emit(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def load_registry(discovery_path=DISCOVERY):
    discovered = read(discovery_path)
    editorial = read(EDITORIAL)
    tranche = read(TRANCHE_REVIEW)
    index = graph_index([KASP_EVIDENCE, TRANCHE_EVIDENCE])
    items = {}
    families = {}
    identities = {}
    query_records = editorial["identities"]
    reviewed = editorial["reviewed"] + tranche["reviewed"]
    reviewed_urls = {entry["url"]: entry for entry in reviewed}
    graph_counts = Counter(row["source"] for row in index["records"].values())
    graph_mappings = Counter(link["source"] for row in index["records"].values()
                             for link in row.get("external_mappings", []))

    def track(family, raw, **defaults):
        url = raw["url"]
        require(urlsplit(url).scheme == "https", f"Non-HTTPS source: {url}")
        key = item_key(url, raw.get("selector"))
        if family not in families:
            families[family] = {"discovered": 0, "members": set(), "denominator_note": ""}
        count = families[family]
        count["discovered"] += 1
        count["members"].add(key)
        if key not in items:
            items[key] = {
                "url": url, "family_ids": [], "sources": [], "observed_on": editorial["checked"],
                "status": "linked_only", "rights": "Public link and bibliographic metadata only",
                "next_action": "Review individual artifact contents and reuse before importing data",
            }
        prior = items[key]
        row = {**defaults, **raw}
        for default in ("status", "rights", "next_action", "kind", "name", "selector", "publisher",
                        "locale", "alternate_of", "upstream_version", "identity_id", "locator", "recipe_scope"):
            if row.get(default) is not None and (default not in prior or default in
                                                 {"status", "rights", "next_action"}):
                prior[default] = row[default]
        if row.get("evidence") and row["evidence"] not in prior["sources"]:
            prior["sources"].append(row["evidence"])
        if family not in prior["family_ids"]:
            prior["family_ids"].append(family)

    genesys = read(GENESYS)
    family = genesys["source_family"]
    for record in genesys["records"]:
        track(family, {
            "url": record["url"],
            "selector": record["id"],
            "evidence": record["url"],
            "kind": record["kind"],
            "name": record.get("title"),
        }, status=record["disposition"],
            rights=(
                f'Publisher metadata states {record["declared_license"]}. '
                if record.get("declared_license") else ""
            ) + f'Artifact reuse is scoped by {genesys["rights_url"]}.',
            next_action="Review the source artifact and scope before importing any rows")
        items[item_key(record["url"], record["id"])]["artifact_rows_imported"] = record["artifact_rows_imported"]
    families[family]["denominator_note"] = genesys["coverage_scope"]

    usda = read(USDA_PVPO)
    family = usda["source_family"]
    track(family, {"url": usda["artifact_url"], "evidence": usda["source_url"]},
          publisher=usda["provider"], kind="registration_status_workbook",
          rights=usda["rights_url"], status="imported",
          next_action="Refresh the monthly workbook and compare the Coffea application IDs")
    for record in usda["records"]:
        track(family, {"url": record["url"], "selector": record["id"], "evidence": usda["artifact_url"],
                       "name": record["registered_name"], "kind": record["kind"]},
              publisher=usda["provider"], status=record["disposition"], rights=usda["rights_url"],
              next_action="Use as administrative registration evidence; verify a retail bag's lot independently")
    families[family]["denominator_note"] = usda["coverage_scope"]
    families[family]["applications_examined"] = usda["application_rows_examined"]
    families[family]["registration_rows_imported"] = usda["coffee_registration_rows_imported"]

    brew_family = "primary:brew_treatment_studies"
    for study in read(BREW_STUDIES)["studies"]:
        track(brew_family, {
            "url": study["url"], "name": study["source"], "evidence": study["url"],
            "kind": "controlled_brew_study", "identity_id": study["id"],
        }, status="imported" if study.get("measurements_file") else "linked_only",
            rights=study.get("license_url", "Bibliographic metadata and primary source link"),
            next_action=("Query the normalized treatment means and their source locators"
                         if study.get("measurements_file") else "Follow the publisher's controlled comparison"))
        items[study["url"]]["join_scope"] = study["join_scope"]
        if study.get("measurements_file"):
            items[study["url"]]["evidence_file"] = f'brew_studies/{study["measurements_file"]}'
    for relative_path in MEASUREMENT_STUDIES:
        study = read(BREW_STUDIES.parent / relative_path)
        track(brew_family, {
            "url": study["url"], "name": study["source"], "evidence": study["url"],
            "kind": "controlled_brew_study", "identity_id": study["id"],
        }, status="imported", rights=study["license_url"],
            next_action="Compare published treatment means and retain their preparation-level join")
        items[study["url"]]["join_scope"] = study["join_scope"]
        items[study["url"]]["evidence_file"] = f"brew_studies/{relative_path}"
    follow_on = read(BREW_STUDIES.parent / "follow-on-source-status.json")
    for source in follow_on["sources"]:
        track("primary:brew_study_gaps", {"url": source["url"], "evidence": source["url"],
                                        "kind": "brew_study_or_data_artifact", "identity_id": source["id"]},
              status=source["status"], rights=source["rights"], next_action=source["next_action"])

    families[brew_family]["denominator_note"] = "Five reviewed controlled articles for the scoped kitchen advice"
    families["primary:brew_study_gaps"]["denominator_note"] = follow_on["source_scope"]

    hologram = read(HOLOGRAM)
    family = "counter-culture:hologram_selector_audit"
    for record in hologram["records"]:
        loc = record["locator"]
        selector = f"blend-components/{loc['data_date']}"
        if record["selector_match"] != "unique_source_label":
            selector += f"/occurrence-{loc['same_label_occurrence']}"
        track(family, {
            "url": hologram["url"], "selector": selector, "evidence": hologram["url"],
            "kind": "composition_disclosure", "publisher": "Counter Culture Coffee",
        }, status="imported" if record.get("components") else "unresolved",
            rights="Factual source labels and blend proportions with source attribution",
            next_action="Find a year and verify the bag or release identity before assigning components")
        source_item = items[item_key(hologram["url"], selector)]
        if "id" in record:
            source_item["disclosure_record_id"] = record["id"]
        else:
            source_item["observed_disclosure_issues"] = record["reasons"]
            source_item["next_action"] = "Check the flagged source component before assigning a country or formula"
    families[family]["denominator_note"] = "All options and corresponding panels on the captured official product page"
    families[family]["selector_coverage"] = hologram["coverage"]

    for site in ("wcr", "varieties"):
        for section, group in sorted(discovered[site]["sections"].items()):
            family = f"{site}:{section}"
            for row in group["entries"]:
                track(family, row, publisher="World Coffee Research", kind="publisher_entry")
            if family in families:
                families[family]["denominator_note"] = "Advertised sitemap URLs and explicit locale alternates"
                families[family]["discovery_documents"] = sorted(group["documents"])
                families[family]["excluded_rows"] = group["excluded_rows"]
        for err_url, reason in discovered[site]["errors"].items():
            track(f"{site}:unavailable_sitemaps", {"url": err_url, "evidence": discovered[site]["root"]},
                  status="inaccessible", next_action=f"Retry the sitemap and enumerate descendants: {reason}")

    research = discovered.get("research_links", {})
    for seed, rows in research.get("pages", {}).items():
        for row in rows:
            track("wcr:direct_research_artifacts", row, kind="associated_publication_or_asset")
    for seed, error in research.get("errors", {}).items():
        track("wcr:direct_research_artifacts", {"url": seed, "evidence": seed},
              status="inaccessible", next_action=f"Retry the scientific seed page: {error}")
    if "wcr:direct_research_artifacts" in families:
        families["wcr:direct_research_artifacts"]["discovery_documents"] = sorted(
            set(research.get("pages", {})) | set(research.get("errors", {})))
        families["wcr:direct_research_artifacts"]["denominator_note"] = (
            "One-hop links to recognized publishers, repositories and WCR documents from explicit scientific pages"
        )

    for source_id, source in index["sources"].items():
        if not source["url"].startswith("https://"):
            continue
        family = "wcr:known_artifacts" if source_id.startswith("wcr:") else "primary:existing_graph"
        track(family, {"url": source["url"], "evidence": source["url"], "name": source["title"]},
              publisher=source["credit"], kind="indexed_reference")
        row = items[source["url"]]
        row.setdefault("graph_sources", []).append(source_id)
        row["rights"] = source["rights"]
        if graph_counts[source_id] or graph_mappings[source_id]:
            row["status"] = "imported"
            row["next_action"] = "Use the cited graph records or mappings; check coverage before adding more rows"
        elif source["reuse"] == "awaiting_verification":
            row["status"] = "unresolved"
            row["next_action"] = source["coverage"]
        elif source["reuse"] == "license_blocked":
            row["next_action"] = "Preserve original link and respect the artifact's documented rights"

    for slug, profile in read(ROSTER)["links"].items():
        url = f"https://varieties.worldcoffeeresearch.org/varieties/{slug}"
        identity_id = f"cultivar:{slug}"
        status = "imported" if identity_id in index["records"] else (
            "conflicting" if profile.get("issue") == "alias_conflict" else "unresolved"
        )
        reason = profile.get("note", ("Use the attributed cultivar graph record" if status == "imported"
                                      else "Verify an independent exact cultivar or accession crosswalk"))
        track("varieties:reconciled_profile_links", {"url": url, "evidence": url},
              kind="cultivar_profile", status=status, identity_id=identity_id, next_action=reason)

    for locale, group in sorted(discovered["onyx"].items()):
        product_family = f"onyx:{locale}:coffee_collection"
        for row in group["products"]["entries"]:
            track(product_family, row, publisher="Onyx Coffee Lab", kind="product_page",
                  status="imported", next_action="Inspect product-specific documentation for recipes or lot history")
            handle = urlsplit(row["url"]).path.rsplit("/", 1)[-1]
            market = "onyx-eu" if locale == "en-eu" else "onyx"
            pid = f"product:{market}:{handle}"
            identity = identities.setdefault(pid, {"id": pid, "kind": "product", "name": row["name"],
                                                    "publisher": "Onyx Coffee Lab", "references": [], "aliases": []})
            identity["references"].append({"source_id": item_key(row["url"]), "url": row["url"]})
        for url, reason in group["products"]["errors"].items():
            track(product_family, {"url": url, "evidence": url}, status="inaccessible",
                  next_action=f"Retry official collection page: {reason}")
        if product_family in families:
            families[product_family]["discovery_documents"] = group["products"]["pages"]
            families[product_family]["terminal_verified"] = group["products"]["terminal_verified"]
            families[product_family]["gaps"] = group["products"]["errors"]
        guide_family = f"onyx:{locale}:brew_guides"
        for row in group["guides"]:
            product = row.get("product", row["url"])
            handle = urlsplit(product).path.rsplit("/", 1)[-1]
            selector = f"{handle}/{row['selector']}" if row.get("selector") else urlsplit(product).path
            guide = {**row, "url": row["evidence"], "selector": selector}
            track(guide_family, guide, publisher="Onyx Coffee Lab", kind="recipe_reference")
        if guide_family in families:
            families[guide_family]["denominator_note"] = "Visible guide cards or tab records keyed by publisher selector"
        if "guide_error" in group:
            track(guide_family, {"url": "https://onyxcoffeelab.com/pages/brew-guides"},
                  status="inaccessible", next_action=group["guide_error"])
        help_family = f"onyx:{locale}:help_me_brew"
        for row in group.get("help_methods", []):
            track(help_family, row, publisher="Onyx Coffee Lab", kind="method_option",
                  next_action="Use the product-specific or general scope as labeled by the publisher")
        if help_family in families:
            families[help_family]["denominator_note"] = (
                "Distinct product chooser and method options, including repeated general templates"
            )
        if "help_error" in group:
            help_url = ("https://onyxcoffeelab.eu" if locale == "en-eu" else
                        "https://onyxcoffeelab.com/en-int" if locale == "en-int" else
                        "https://onyxcoffeelab.com") + "/pages/help-me-brew"
            track(help_family, {"url": help_url, "evidence": help_url},
                  status="inaccessible", next_action=group["help_error"])

    observed_kasp = discovered.get("kasp_variety_counts")
    if observed_kasp is not None:
        known_labels = {row["name"] for row in reviewed if row["family"] == "wcr:kasp_variety_codes"}
        for label in sorted(observed_kasp.keys() - known_labels):
            url = index["sources"]["wcr:kasp-cc0-reference-2023"]["url"]
            track("wcr:kasp_variety_codes", {"url": url, "selector": "Variety=" + label, "evidence": url},
                  status="unresolved", name=label, kind="identity_reference",
                  rights="CC0 1.0 (WCR waiver)", next_action="Verify an exact catalog or accession crosswalk",
                  locator=f"Variety column, {observed_kasp[label]} reference rows")
    for row in reviewed:
        row = dict(row)
        if row["family"] == "wcr:kasp_variety_codes" and observed_kasp is not None:
            if row["name"] not in observed_kasp:
                row["status"] = "unresolved"
                row["next_action"] = "Label absent from the refreshed snapshot. Review the prior identity mapping."
            else:
                row["locator"] = f"Variety column, {observed_kasp[row['name']]} reference rows"
        track(row["family"], row)
        stored = items[item_key(row["url"], row.get("selector"))]
        for field in ("status", "rights", "next_action", "locator", "kind"):
            if field in row:
                stored[field] = row[field]
    for identity in query_records:
        prior = identities.get(identity["id"], {})
        references = list({ref["source_id"]: ref for ref in
                           [*prior.get("references", []), *identity.get("references", [])]}.values())
        identities[identity["id"]] = {**prior, **identity, "references": references}

    home = read(HOME_GUIDES)
    family = "starbucks:reviewed_home_brew_methods"
    for guide in home["guides"]:
        track(family, {"url": guide["url"], "evidence": guide["url"], "locator": guide["locator"],
                       "kind": "generic_home_method_guide", "identity_id": guide["id"]},
              publisher="Starbucks At Home", status="imported",
              rights="Public links and basic preparation facts",
              next_action="Confirm the home format and brewer before applying these published generic proportions")
        product = identities.get(guide["product_id"])
        if product:
            product.setdefault("home_recipe_baselines", []).append(guide)
    families[family]["denominator_note"] = home["scope"]

    for url, row in items.items():
        alternate = row.get("alternate_of")
        if (alternate and alternate != row["url"] and alternate in items and not row.get("selector")
                and row.get("locale") in {"es", "es-ES", "en-int"} and row["url"] not in reviewed_urls):
            row["status"] = "duplicate"
            row["next_action"] = "Follow the declared alternate reference; retain this locale for lookup"
        require(row["status"] in STATES and row["sources"], f"{url}: missing status or evidence")
        row["family_ids"].sort()
        row["sources"].sort()
    for family, info in families.items():
        members = info.pop("members")
        info["unique"] = len(members)
        info["duplicate_discoveries"] = info["discovered"] - len(members)
        info["states"] = dict(Counter(items[key]["status"] for key in members))
        info.update(editorial["family_notes"].get(family, {}))
        info.update(tranche["family_notes"].get(family, {}))
    return {
        "schema_version": 1, "observed_on": editorial["checked"], "families": families, "items": items,
        "identities": identities,
        "product_families": editorial.get("product_families", {}),
        "excluded_sections": {site: discovered[site]["excluded_sections"] for site in ("wcr", "varieties")},
    }


def resolve(registry, query, kind=None, publisher=None, source_id=None):
    key = slug_key(query)
    require(bool(key), "Enter an identity name or stable ID")
    candidates = []
    variants = defaultdict(list)
    for row in registry["identities"].values():
        if "product_id" in row:
            variants[row["product_id"]].append(row)
        if kind and row["kind"] != kind:
            continue
        if publisher and slug_key(row["publisher"]) != slug_key(publisher):
            continue
        if source_id and source_id not in {item["source_id"] for item in row["references"]} and source_id != row["id"]:
            continue
        if any(slug_key(label) == key for label in [row["id"], row["name"], *row.get("aliases", [])]):
            candidates.append(row)
    result = {"query": query, "status": "unknown", "candidates": []}
    if candidates:
        result["status"] = "resolved" if len(candidates) == 1 else "ambiguous"
        result["candidates"] = [
            {**row, **({"recipe_variants": sorted(variants[row["id"]], key=lambda v: v["id"])}
                       if row["id"] in variants else {})}
            for row in sorted(candidates, key=lambda item: item["id"])
        ]
    if kind in (None, "cultivar", "cultivar_profile") and (
            not publisher or slug_key(publisher) == "worldcoffeeresearch"):
        cultivar = find_cultivar(graph_index([KASP_EVIDENCE, TRANCHE_EVIDENCE]), read(ROSTER), query)
        matches = [row for row in cultivar["matches"] if not source_id or source_id in {
            row.get("url"), row.get("record_id"), row.get("cultivar", {}).get("source")}]
        if matches:
            result["status"] = ("ambiguous" if result["candidates"] or len(matches) > 1 else
                                "resolved" if matches[0]["status"] == "identified" else matches[0]["status"])
            result["candidates"].extend(dict(row, kind="cultivar_profile") for row in matches)
    return result


def diff(old, new):
    changes = {}
    for group in ("items", "identities", "families", "product_families"):
        lhs, rhs = old.get(group, {}), new.get(group, {})
        changes[group] = {
            "added": sorted(rhs.keys() - lhs.keys()),
            "removed": sorted(lhs.keys() - rhs.keys()),
            "changed": sorted(key for key in lhs.keys() & rhs.keys() if lhs[key] != rhs[key]),
        }
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery", type=Path, default=DISCOVERY)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("summary")
    sub.add_parser("export-products", help="emit the verified portable product and recipe projection")
    resolved = sub.add_parser("resolve")
    resolved.add_argument("query")
    for option in ("kind", "publisher", "source-id"):
        resolved.add_argument(f"--{option}")
    difference = sub.add_parser("diff")
    difference.add_argument("before", type=Path)
    difference.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "diff":
            result = diff(read(args.before), read(args.after))
        else:
            graph = load_registry(args.discovery)
            if args.command == "resolve":
                result = resolve(graph, args.query, args.kind, args.publisher, args.source_id)
            elif args.command == "export-products":
                result = {"schema_version": 1, "identities": {
                    key: item for key, item in graph["identities"].items()
                    if item["kind"] in {"product", "recipe", "brewed_menu_item"}
                }, "product_families": graph["product_families"]}
            elif args.command == "summary":
                result = {"items": len(graph["items"]), "identities": len(graph["identities"]),
                          "statuses": dict(Counter(row["status"] for row in graph["items"].values())),
                          "families": graph["families"], "excluded_sections": graph["excluded_sections"]}
            else:
                result = graph
        print(emit(result))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
