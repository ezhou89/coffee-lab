"""Build the public aggregate from the checksum-matched Dryad CSV.

Usage: python paper-data/build_dryad_chocolate.py PATH_TO_COTTER_DATASET_CSV
"""

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean


CSV_SHA256 = "931aff6185381d5079bf93c4727bbbe65ff58ecfb524d2d3b6046eead2009114"
TEMPERATURES = (87, 90, 93)
STRENGTHS = ("1.0", "1.25", "1.5")
EXTRACTIONS = (16, 20, 24)
CONDITIONS = tuple(product(TEMPERATURES, STRENGTHS, EXTRACTIONS))
CSV_CONDITIONS = {"-".join(map(str, condition)): condition for condition in CONDITIONS}
BATCH_MEASURES = {
    "tds_pct": "TDS__1",
    "extraction_pct": "Percent Extraction",
    "carafe_temp_c": "Brew Temperature",
    "pour_temp_c": "Pour Temp",
    "tasting_proxy_temp_c": "90Sec Temp",
}


def load_source(csv_path):
    payload = csv_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != CSV_SHA256:
        raise ValueError("CSV checksum differs from the deposited version")

    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    required = {"Judge", "Session Number", "Brew", "Dark.chocolate", "Liking"}
    required.update(BATCH_MEASURES.values())
    if len(reader.fieldnames) != 48 or not required.issubset(reader.fieldnames):
        raise ValueError("Unexpected source columns")

    tastings = defaultdict(dict)
    batches = defaultdict(dict)
    for row in reader:
        condition = CSV_CONDITIONS[row["Brew"]]
        judge = row["Judge"]
        chocolate, liking = int(row["Dark.chocolate"]), int(row["Liking"])
        if not judge or judge in tastings[condition] or chocolate not in (0, 1) or not 1 <= liking <= 9:
            raise ValueError("Unexpected repeated-consumer design or rating value")
        tastings[condition][judge] = (chocolate, liking)

        session = row["Session Number"]
        measures = {key: float(row[column]) for key, column in BATCH_MEASURES.items()}
        if batches[condition].setdefault(session, measures) != measures:
            raise ValueError("Physical measurements differ within a session and condition")

    consumers = set(tastings[CONDITIONS[0]])
    if len(consumers) != 118 or any(
        set(tastings[condition]) != consumers or len(batches[condition]) != 6
        for condition in CONDITIONS
    ):
        raise ValueError("Expected 118 consumers and six batches per condition")
    sessions = {session for condition_batches in batches.values() for session in condition_batches}
    if len(sessions) != 18:
        raise ValueError("Expected 18 tasting sessions")
    return tastings, batches


def summarize(tastings, batches):
    conditions = []
    for temperature, strength, extraction in CONDITIONS:
        condition = temperature, strength, extraction
        ratings = list(tastings[condition].values())
        conditions.append({
            "target_brew_temp_c": temperature,
            "target_tds_pct": float(strength),
            "target_extraction_pct": extraction,
            "tasters": len(ratings),
            "batches": len(batches[condition]),
            "batch_means": {
                key: round(mean(batch[key] for batch in batches[condition].values()), 3)
                for key in BATCH_MEASURES
            },
            "dark_chocolate_checked": sum(chocolate for chocolate, _ in ratings),
            "mean_liking_1_to_9": round(mean(liking for _, liking in ratings), 3),
        })

    contrasts = []
    for temperature, extraction in product(TEMPERATURES, EXTRACTIONS):
        low = tastings[temperature, STRENGTHS[0], extraction]
        high = tastings[temperature, STRENGTHS[-1], extraction]
        low_only = sum(low[judge][0] > high[judge][0] for judge in low)
        high_only = sum(high[judge][0] > low[judge][0] for judge in low)
        contrasts.append({
            "target_brew_temp_c": temperature,
            "target_extraction_pct": extraction,
            "paired_consumers": len(low),
            "dark_chocolate_low_only": low_only,
            "dark_chocolate_high_only": high_only,
            "dark_chocolate_low_minus_high_pp": round(100 * (low_only - high_only) / len(low), 3),
            "mean_liking_low_minus_high": round(mean(low[judge][1] - high[judge][1] for judge in low), 3),
        })
    return conditions, contrasts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path)
    tastings, batches = load_source(parser.parse_args().csv_path)
    conditions, contrasts = summarize(tastings, batches)
    result = {
        "source": {
            "citation": "Ristenpart, Cotter & Guinard (2023), Consumer preference data for black coffee",
            "doi": "10.25338/B8993H",
            "release_date": "2023-01-16",
            "license": "CC0-1.0",
            "license_url": "https://datadryad.org/help/guides/reuse",
            "mirror_url": "https://zenodo.org/records/7542610",
            "csv": "cotter_dataset.csv",
            "csv_sha256": CSV_SHA256,
        },
        "study": {
            "coffee": "One washed, medium-roast Honduran coffee, served black",
            "brewer": "Curtis ThermoPro Single 1 Gallon batch-drip brewer",
            "consumers": 118,
            "sessions": 18,
            "batches": 162,
            "conditions": 27,
            "data_rows": 3186,
            "columns": 48,
            "row_count_note": "The deposited CSV contains 3,186 data rows and verifies one row per consumer and condition. The repository description also gives 3,168.",
        },
        "method": {
            "dark_chocolate": "Binary check-all-that-apply response (1 checked, 0 unchecked) from the Dark.chocolate field. No chocolate intensity scale was collected for this endpoint.",
            "liking": "Overall liking from the separate 1–9 Liking scale.",
            "physical_measurements": "Unweighted means over the six session batches for each target condition. The extraction percentage is calculated from measured brew properties. The tasting proxy is the reference cup temperature after 90 seconds.",
            "paired_contrasts": "Pairs compare 1.0% against 1.5% target TDS for the same consumer at each fixed target extraction and brew temperature. Low-only and high-only are discordant checkbox counts. All nine contrasts reuse the same consumers.",
            "limits": "Descriptive comparisons for one coffee and one brewer. Actual batch measurements vary around the targets. These comparisons do not establish statistical significance, ideal brew settings, or an effect for other bags.",
        },
        "observed_batch_ranges": {
            key: [
                round(min(batch[key] for group in batches.values() for batch in group.values()), 3),
                round(max(batch[key] for group in batches.values() for batch in group.values()), 3),
            ]
            for key in BATCH_MEASURES
        },
        "conditions": conditions,
        "paired_low_vs_high_tds": contrasts,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
