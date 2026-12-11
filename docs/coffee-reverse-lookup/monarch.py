"""Look up one public roaster cup and print a recipe card with trial choices."""

import argparse
import json


CARD = {
    "cup": "Onyx Coffee Lab — Monarch (filter)",
    "source": {
        "url": "https://onyxcoffeelab.com/pages/brew-guides",
        "section": "Monarch / Filter",
        "checked_on": "2026-12-11",
    },
    "roaster_description": (
        "Dark chocolate, molasses, wine-like fruit and dried berries, with a syrupy body."
    ),
    "posted_recipe": {
        "brewer_and_size": "Kalita Wave, 185",
        "dose_g": 25,
        "water_in_g": 400,
        "water_temperature_f": 200,
        "grind_um": 600,
        "pours": [
            {"at": "0:00", "listed_water_g": 50, "action": "Bloom"},
            {"at": "0:30", "listed_water_g": 160, "action": "Vigorous spiral"},
            {"at": "0:45", "listed_water_g": 220, "action": "Spiral"},
            {"at": "1:05", "listed_water_g": 280, "action": "Spiral"},
            {"at": "1:30", "listed_water_g": 340, "action": "Spiral"},
            {"at": "2:00", "listed_water_g": 400, "action": "Spiral"},
        ],
        "drain_at": "3:30",
    },
    "derived": {"coffee_to_input_water_by_mass": "1:16"},
    "assumptions": [
        "Treat the weights beside the pours as cumulative scale readings.",
        "Treat 3:30 as a reference for drawdown and record your actual finish time.",
    ],
    "unknowns": [
        "Reference roast date, blend proportions and exact lot used for the filter guide.",
        "The guide lists washed processing. The product page also describes a natural "
        "coffee in the blend without establishing the exact filter reference lot.",
        "Brew water composition, pour duration and grinder-specific setting.",
        "Finished beverage mass, brew strength, extraction yield and service temperature.",
    ],
    "product_source": "https://onyxcoffeelab.com/products/monarch",
    "candidate_trials": [
        {
            "condition": "Monarch beans available",
            "choice": "Use Monarch beans with the published filter recipe as a baseline.",
        },
        {
            "condition": "Monarch beans unavailable",
            "choice": (
                "Try a developed-roast blend whose roaster lists cocoa and dried-fruit "
                "notes. Start with the same recipe and log the bean substitution."
            ),
        },
    ],
    "tasting": (
        "Use the Kalita Wave 185 and matching paper for either trial. If your grinder "
        "has no micron reference, log a medium filter setting as a trial choice. "
        "If you repeat, change one grind step and hold coffee, water, temperature, "
        "and pour schedule steady. Record beverage mass, drawdown, and tasting notes. "
        "When a reference cup is available, taste blind side by side at similar "
        "serving temperatures."
    ),
    "science": {
        "url": "https://www.nature.com/articles/s41598-020-73341-4",
        "note": (
            "In controlled drip brews, measured strength and extraction yield "
            "affected sensory profiles. Record both if you can measure total dissolved "
            "solids (TDS). Estimate extraction yield percent as TDS percent times "
            "finished beverage mass divided by dry dose, with both masses in grams."
        ),
    },
    "sensory_status": "Untasted. Flavor similarity to the reference cup is unverified.",
    "reference_scope": "Onyx's public home-brew guide documents a starting recipe. "
    "Café bar settings and the composition of any particular served cup are unverified.",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cup", help='Try "Onyx Monarch Filter" or "monarch filter".')
    args = parser.parse_args()
    cup = " ".join(args.cup.casefold().split())
    if cup not in {"onyx monarch filter", "onyx coffee lab monarch filter", "monarch filter"}:
        parser.error("Only Onyx Monarch filter is supported. Try 'monarch filter'.")
    print(json.dumps(CARD, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
