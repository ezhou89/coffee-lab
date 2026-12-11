"""Normalize the published treatment comparisons in Alstrup et al. (2020)."""

import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

SOURCE = "https://mdpi-res.com/d_attachment/beverages/beverages-06-00070/article_deploy/beverages-06-00070.xml"
DOI = "10.3390/beverages6040070"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
PROFILES = ("Fast", "Medium", "Slow", "Baked")
DEVELOPMENT_TIME_S = dict(zip(PROFILES, (90, 143, 266, 390), strict=True))
SENSORY_CHANNELS = {
    "Sweetness": "sweetness_intensity",
    "Acidity": "sensory_acidity_intensity",
    "Bitter": "bitterness_intensity",
    "Body": "body_intensity",
    "Astringency": "astringency_intensity",
    "Roasted": "roasted_intensity",
    "Nutty+Chocolate": "nutty_plus_chocolate_composite_intensity",
    "Fruit+Berry": "fruit_plus_berry_composite_intensity",
    "Clean cup": "clean_cup_panel_score",
}


def content(element):
    return " ".join(" ".join(element.itertext()).split())


def rows(article, number):
    table = article.find(f".//table-wrap[@id='beverages-06-00070-t00{number}']")
    if table is None:
        raise ValueError(f"Missing Table {number}")
    return [list(map(content, row)) for row in table.iter("tr")]


def estimate(cell):
    value, letter = cell.split()
    return {"mean": float(value), "tukey_group": letter}


def sensory(article):
    header, *table = rows(article, 1)
    if header[:5] != ["Sample", *PROFILES] or len(table) != 9:
        raise ValueError("Unexpected sensory table")
    observations = []
    for label, *cells, reported_p in table:
        observations.append({
            "endpoint_id": SENSORY_CHANNELS[label],
            "source_label": label,
            "source_locator": f"Table 1, {label}",
            "kind": "blinded_experienced_panel_score",
            "unit": "15-point_scale",
            "reported_anova_p": reported_p,
            "values": dict(zip(PROFILES, map(estimate, cells), strict=True)),
        })
    return observations


def chemistry(article):
    header, *table = rows(article, 2)
    if header != ["Compound", *PROFILES] or len(table) != 12:
        raise ValueError("Unexpected NMR table")
    observations = []
    for label, *cells in table:
        identifier = {}
        if label == "Caffeine":
            identifier = {"pubchem_cid": 2519, "identifier_source": "https://pubchem.ncbi.nlm.nih.gov/compound/2519"}
        observations.append({
            "source_label": label,
            "source_locator": f"Table 2, {label}",
            "kind": "analyte_class_concentration" if label == "Fatty acid" else "analyte_concentration",
            "identity_status": "mapped_identifier" if identifier else "source_label_only",
            **identifier,
            "method": "proton_nmr",
            "unit": "mmol/L",
            "source_reported_uncertainty": 0.02,
            "values": dict(zip(PROFILES, map(float, cells), strict=True)),
        })
    return observations


def headspace(article):
    _, header, *table = rows(article, 3)
    if header[4:8] != list(PROFILES):
        raise ValueError("Unexpected headspace table")
    observations = []
    for row_number, (label, measured_ri, authentic_ri, literature_ri, *cells, reported_p) in enumerate(table, start=1):
        if not measured_ri:
            continue
        values = {
            profile: estimate(cell) if cell != "xx" else {"mean": None, "status": "unresolved_source_marker", "source_text": cell}
            for profile, cell in zip(PROFILES, cells, strict=True)
        }
        observations.append({
            "source_label": label,
            "source_locator": f"Table 3, data row including class headers {row_number}",
            "kind": "headspace_relative_peak_area",
            "unit": "source_relative_peak_area",
            "method": "dynamic_headspace_gc_ms",
            "retention_indices": {
                "experimental": int(measured_ri),
                "authentic_reference": int(authentic_ri) if authentic_ri else None,
                "literature_reference": int(literature_ri) if literature_ri else None,
            },
            "reported_anova_p": reported_p,
            "values": values,
        })
    if len(observations) != 39:
        raise ValueError("Unexpected number of reported headspace signals")
    return observations


def build(xml_data):
    article = ET.fromstring(xml_data)
    if DOI not in {content(node) for node in article.findall(".//article-id")}:
        raise ValueError("Unexpected article DOI")
    if "creativecommons.org/licenses/by/4.0/" not in content(article.find(".//license")):
        raise ValueError("Unexpected article license")
    return {
        "id": "alstrup-2020-roast-development",
        "schema_version": 1,
        "source": "Alstrup, Petersen, Larsen and Münchow (2020), Beverages 6(4), 70",
        "url": f"https://doi.org/{DOI}",
        "license_url": LICENSE,
        "adaptation": "Tables 1–3 converted into separate typed aggregate measurements; Appendix A is excluded.",
        "replay_source": {"url": SOURCE, "sha256": hashlib.sha256(xml_data).hexdigest()},
        "join_scope": "same_preparation_condition",
        "join_keys": ["study_id", "roast_profile_id"],
        "join_evidence": "Sections 2.2.1, 2.3 and 2.4 identify the same recipe and roast profiles. No shared vessel, aliquot, or tasting cup ID is specified for the assays and tasting.",
        "conditions": {
            "coffee_cohort": "one washed Colombian Arabica",
            "full_immersion_brewer": "French press",
            "brew_water_c": 95,
            "coffee_g": 75,
            "water_g": 1350,
            "press_time_min": 4,
            "tasted_at_c": 55,
            "target_roast_colour_agtron": 76,
            "roast_colour_tolerance": 1,
            "profiles": [{"id": name, "development_time_seconds": DEVELOPMENT_TIME_S[name]} for name in PROFILES],
        },
        "sensory": sensory(article),
        "nmr": chemistry(article),
        "headspace_gc_ms": headspace(article),
        "availability": {
            "cocoa_detection": "not_measured",
            "standalone_cocoa_intensity": "not_measured",
            "consumer_liking": "not_measured",
            "same_tasting_cup_chemistry": "not_verified",
            "compound_to_taste_causality": "not_established",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, required=True, help="Downloaded publisher article XML")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    xml_data = args.xml.read_bytes()
    args.output.write_text(json.dumps(build(xml_data), sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
