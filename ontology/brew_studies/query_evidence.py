"""Inspect the study evidence exported alongside this script."""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEASUREMENT_STUDIES = (
    "paired_roast/alstrup-2020-roast-development.json",
    "cold_brew_grind_time/cordoba-2019-cold-brew-grind-time.json",
)


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    lookup = parser.add_mutually_exclusive_group(required=True)
    lookup.add_argument("--study")
    lookup.add_argument("--condition", nargs="+")
    args = parser.parse_args()
    if args.study:
        studies = {row["id"]: row for row in read("recommendation-studies.json")["studies"]}
        for source in MEASUREMENT_STUDIES:
            study = read(source)
            studies[study["id"]] = study
        if args.study not in studies:
            parser.error(f"Study not in this export: {args.study}")
        result = studies[args.study]
    else:
        ledger = read("batali-2022-immersion-measurements.json")
        conditions = {row["id"]: row for row in ledger["conditions"]}
        for address in args.condition:
            if address not in conditions:
                parser.error(f"Condition not in this export: {address}")
        result = {
            "source": ledger["source"],
            "url": ledger["url"],
            "conditions": [conditions[address] for address in args.condition],
            "availability": ledger["availability"],
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
