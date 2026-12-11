"""Normalize Córdoba et al. (2019) study tables at the preparation-condition level."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = "https://pmc-oa-opendata.s3.amazonaws.com/PMC6560105.1/PMC6560105.1.xml"
DOI = "10.1038/s41598-019-44886-w"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
CHEMISTRY = {
    "TDS (%)": ("total_dissolved_solids", "physical_measurement", "mass_percent"),
    "EY (%)": ("extraction_yield", "calculated_metric", "mass_percent"),
    "pH": ("ph", "chemical_bulk_measurement", "pH"),
    "TPC (g/L gallic acid)": ("total_phenolic_content", "chemical_bulk_measurement", "g gallic acid equivalents/L"),
    "TA (mg/g chlorogenic acid)": ("total_titratable_acidity", "chemical_bulk_measurement", "mg chlorogenic acid equivalents/g"),
}
COLD_PREPARATION = re.compile(r"(coarse|coars|medium)-?(14|22)h-(huila|hui|narino|nar)")
EXPECTED_CONDITIONS = {"hot:narino", "hot:huila"} | {
    f"cold:{origin}:{grind}:{hours}h"
    for origin in ("huila", "narino")
    for grind in ("coarse", "medium")
    for hours in (14, 22)
}


def normalize(label):
    ascii_label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_label.lower()).strip("_")


def condition_key(label):
    text = normalize(label).replace("_", "-")
    if text.startswith("hot"):
        return "hot:huila" if text.endswith(("hui", "huila")) else "hot:narino"
    match = COLD_PREPARATION.fullmatch(text)
    if match is None:
        raise ValueError(f"Unexpected preparation label: {label}")
    grind, hours, origin = match.groups()
    return f"cold:{'huila' if origin.startswith('hui') else 'narino'}:{'coarse' if grind == 'coars' else grind}:{hours}h"


def rows(article, number):
    table = article.find(f".//table-wrap[@id='Tab{number}']")
    if table is None:
        raise ValueError(f"Missing Table {number}")
    return [[" ".join(" ".join(c.itertext()).split()) for c in row] for row in table.iter("tr")]


def estimate(cell):
    mean, suffix = cell.split(" ± ")
    interval, group = suffix.split(maxsplit=1)
    return {
        "mean": float(mean),
        "reported_95_percent_confidence_half_width": float(interval),
        "reported_comparison_group": group,
    }


def validate_coverage(keys):
    if len(keys) != len(EXPECTED_CONDITIONS) or set(keys) != EXPECTED_CONDITIONS:
        raise ValueError(f"Unexpected treatment coverage: {keys}")


def per_condition(article, number):
    header, *table = rows(article, number)
    if len(table) != len(EXPECTED_CONDITIONS):
        raise ValueError(f"Unexpected row count in Table {number}")
    keys = [condition_key(row[-len(header) + 1]) for row in table]
    validate_coverage(keys)
    results = {}
    for offset, label in enumerate(header[2:], start=2):
        if number == 1:
            name, kind, unit = CHEMISTRY[label]
        else:
            name = f"global_{normalize(label)}"
            kind, unit = "trained_panel_quality_score", "0-5"
        results[name] = {
            "kind": kind,
            "unit": unit,
            "source_locator": f"Table {number}, {label}",
            "values": {key: estimate(row[-len(header) + offset]) for key, row in zip(keys, table, strict=True)},
        }
    return results


def specific_sensory(article):
    header, *table = rows(article, 3)
    keys = [condition_key(label) for label in header[2:]]
    validate_coverage(keys)
    observations = {}
    category = None
    for row in table:
        if len(row) == len(keys) + 2:
            category, *row = row
        label, *cells = row
        key = f"{normalize(category)}_{normalize(label)}"
        observations[key] = {
            "kind": "trained_panel_intensity",
            "unit": "0-5",
            "source_locator": f"Table 3, {category}: {label}",
            "values": dict(zip(keys, map(estimate, cells), strict=True)),
        }
    if len(observations) != 26:
        raise ValueError("Unexpected panel attribute coverage")
    return observations


def build(xml_data):
    article = ET.fromstring(xml_data)
    if DOI not in {node.text for node in article.findall(".//article-id")}:
        raise ValueError("Unexpected article DOI")
    if LICENSE not in "".join(article.find(".//license").itertext()):
        raise ValueError("Unexpected article license")
    return {
        "id": "cordoba-2019-cold-brew-grind-time",
        "schema_version": 1,
        "source": "Córdoba et al. (2019), Scientific Reports 9, 8440",
        "url": f"https://doi.org/{DOI}",
        "license_url": LICENSE,
        "replay_source": {"url": SOURCE, "sha256": hashlib.sha256(xml_data).hexdigest()},
        "adaptation": "All published numbers in Tables 1–3 normalized. Figure 3 is linked by study DOI and excluded from the numeric adaptation.",
        "join_scope": "same_preparation_condition",
        "join_evidence": "Published treatment names occur in each table; different abbreviations and one Coars14h label are normalized. There is no shared assay, vessel or tasting-cup record ID.",
        "conditions": {
            "cold": {"method": "room_temperature_immersion", "brew_temperature_c": 20, "serving_temperature_c": 19, "coffee_g": 60, "water_g": 700},
            "hot": {"method": "french_press", "brew_water": "boiling", "serving_temperature_c": 70, "coffee_g": 42.5, "water_g": 500},
            "shared_origin_labels": ["huila", "narino"],
            "cold_grinds": ["coarse", "medium"],
            "cold_hours": [14, 22],
            "sensory_session_control": "separate hot and cold sessions; randomized within session and block",
        },
        "physicochemical": per_condition(article, 1),
        "global_panel_scores": per_condition(article, 2),
        "attribute_panel_intensities": specific_sensory(article),
        "availability": {
            "consumer_liking": "not_measured",
            "binary_cocoa_detection": "not_measured",
            "matched_tasting_temperature": "not_controlled",
            "molecular_concentration": "not_imported; Figure 3 reports relative headspace signals for two selected cold treatments only",
            "matched_whole_panel_to_compound_assay_sensitivity": "not_verified",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, help="Use a local copy of the source XML")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.xml:
        xml_data = args.xml.read_bytes()
    else:
        with urllib.request.urlopen(SOURCE, timeout=25) as response:
            xml_data = response.read()
    args.output.write_text(json.dumps(build(xml_data), indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
