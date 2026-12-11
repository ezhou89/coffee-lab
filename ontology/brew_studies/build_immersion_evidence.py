"""Build a treatment-level adaptation of Batali et al. (2022), Tables 1 and 3."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import re
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = "https://pmc-oa-opendata.s3.amazonaws.com/PMC9407127.1/PMC9407127.1.xml"
DOI = "10.3390/foods11162440"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
ORIGINS = {"ELS": "el-salvador", "ETH": "ethiopia", "SUM": "sumatra"}
ROASTS = ("light", "medium", "dark")
TEMPERATURES = (4, 22, 92)
METRICS = (
    ("equilibrium_tds", "physical_measurement", "mass_percent"),
    ("equilibrium_extraction_yield", "calculated_metric", "mass_percent"),
    ("undiluted_brew_mass", "physical_measurement", "g"),
    ("diluted_tds", "physical_measurement", "mass_percent"),
    ("diluted_brew_mass", "physical_measurement", "g"),
    ("diluted_ph", "chemical_bulk_measurement", "pH"),
    ("diluted_titratable_acidity", "chemical_bulk_measurement", "mL 0.1 M NaOH per 50 mL coffee"),
)
ENDPOINTS = {
    "Floral": "floral_intensity",
    "Bitter": "bitterness_intensity",
    "Sour": "sourness_intensity",
    "Rubber": "rubber_intensity",
    "Dark Chocolate": "dark_chocolate_intensity",
    "Sweet": "sweetness_intensity",
}


def content(element):
    return " ".join(" ".join(element.itertext()).split())


def table_rows(article, number):
    table = article.find(f".//table-wrap[@id='foods-11-02440-t00{number}']")
    if table is None:
        raise ValueError(f"Missing Table {number}")
    return list(table.iter("tr"))


def parse_conditions(article):
    rows = table_rows(article, 1)
    expected_header = [
        "Origin", "Roast", "Brew Temperature", "Equilibrium TDS (%)",
        "Equilibrium PE (%)", "Undiluted Brew Mass (g)", "Diluted TDS (%)",
        "Diluted Brew Mass (g)", "Diluted pH", "Diluted Titratable Acidity (mL NaOH)",
    ]
    if list(map(content, rows[0])) != expected_header:
        raise ValueError("Unexpected Table 1 headers")

    origin = roast = None
    conditions = []
    for row_number, row in enumerate(rows[1:], start=1):
        cells = list(map(content, row))
        if cells[0] in ORIGINS:
            origin = ORIGINS[cells.pop(0)]
        if cells[0].lower() in ROASTS:
            roast = cells.pop(0).lower()
        temperature = int(cells.pop(0).split()[0])
        metrics = {}
        for (name, kind, unit), cell in zip(METRICS, cells, strict=True):
            mean, sd = cell.split(" ± ")
            measure = {"kind": kind, "unit": unit, "mean": float(mean)}
            if re.fullmatch(r"[0-9]+\.[0-9]+", sd):
                measure["sd"] = float(sd)
            else:
                measure.update(sd=None, sd_status="unresolved_source_format", sd_source_text=sd)
            metrics[name] = measure
        conditions.append({
            "id": f"batali-2022:{origin}:{roast}:{temperature}c",
            "source_locator": f"Table 1, data row {row_number}",
            "origin": origin,
            "roast": roast,
            "brew_temperature_c": temperature,
            "method": "full_immersion",
            "join_scope": "same_preparation",
            "prepared_unit": "three-vessel pool; chemistry and tasting used different portions",
            "aggregation": "treatment_mean_reported_by_authors",
            "measurements": metrics,
        })
    expected = set(itertools.product(ORIGINS.values(), ROASTS, TEMPERATURES))
    actual = {(row["origin"], row["roast"], row["brew_temperature_c"]) for row in conditions}
    if len(conditions) != len(expected) or expected != actual:
        raise ValueError("Unexpected Table 1 factorial coverage")
    return conditions


def parse_endpoints(article):
    rows = table_rows(article, 3)
    if list(map(content, rows[0])) != ["", "Origin", "Roast", "Temperature"]:
        raise ValueError("Unexpected Table 3 headers")
    endpoints = {}
    for row in rows[1:]:
        label = content(row[0])
        if label in ENDPOINTS:
            endpoints[ENDPOINTS[label]] = {
                "kind": "trained_panel_intensity",
                "statistic": "F",
                "source_locator": f"Table 3, {label} row",
                "factor_tests": {
                    factor: {"f_value": float(content(cell)), "source_marked_significant": cell.find("bold") is not None}
                    for factor, cell in zip(("origin", "roast", "temperature"), row[1:], strict=True)
                },
            }
    if set(endpoints) != set(ENDPOINTS.values()):
        raise ValueError(f"Incomplete Table 3 endpoint coverage: {list(endpoints)}")
    return endpoints


def build(xml_data):
    article = ET.fromstring(xml_data)
    if DOI not in {content(node) for node in article.findall(".//article-id")}:
        raise ValueError("Unexpected article DOI")
    if LICENSE not in content(article.find(".//license")):
        raise ValueError("Unexpected license")
    return {
        "schema_version": 1,
        "source": "Batali et al. (2022), Foods 11(16), 2440",
        "url": f"https://doi.org/{DOI}",
        "license": LICENSE,
        "adaptation": "Selected published tables normalized as typed data and treatment IDs.",
        "replay_source": {"url": SOURCE, "sha256": hashlib.sha256(xml_data).hexdigest()},
        "conditions": parse_conditions(article),
        "sensory_factor_tests": parse_endpoints(article),
        "availability": {
            "pH_and_titratable_acidity": "published_treatment_means",
            "sensory_intensity_per_treatment": "not_imported; temperature trends and factor-level tests are published",
            "raw_assays_and_panel_records": "corresponding_author_request_required",
            "cocoa_detection": "not_measured",
            "liking": "not_measured",
            "individual_compound_concentration": "not_measured",
            "same_tasting_cup_chemistry": "not_measured",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, help="Use a local source XML instead of fetching the archived article")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.xml:
        xml_data = args.xml.read_bytes()
    else:
        with urllib.request.urlopen(SOURCE, timeout=25) as response:
            xml_data = response.read()
    result = build(xml_data)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
