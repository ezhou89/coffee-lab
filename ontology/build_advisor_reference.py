"""Export strictly separate cultivar references and measured method pairs for MCP."""

from collections import defaultdict

from coverage import ROSTER, cultivar_links, graph_index, read, slug_key
from source_registry import KASP_EVIDENCE, TRANCHE_EVIDENCE, emit


def cultivar_reference(index, roster):
    by_key = defaultdict(set)
    rows = {}
    for slug, row in cultivar_links(index, roster).items():
        source_id = row.get("record_id")
        cultivar = index["records"].get(source_id, {})
        labels = [slug, f"cultivar:{slug}", row["url"], *row.get("aliases", [])]
        if cultivar:
            labels.append(cultivar["label"])
        for label in labels:
            by_key[slug_key(label)].add(slug)
        rows[slug] = {
            "profile_id": slug,
            "profile_url": row["url"],
            "status": row["status"],
            **({"evidence_gap": row["issue"]} if row.get("issue") else {}),
            **({
                "cultivar_id": source_id,
                "name": cultivar["label"],
                "taxon": cultivar["taxon"],
                "corroborating_source": index["sources"][cultivar["source"]]["url"],
                "locator": cultivar["locator"],
            } if cultivar else {}),
        }
    for alias, matches in roster["ambiguous_names"].items():
        by_key[alias].update(matches)
    return {"rows": rows, "lookup": {name: sorted(ids) for name, ids in by_key.items()}}


def method_pairs(index):
    samples = defaultdict(dict)
    for row in index["records"].values():
        if (row["type"] != "sensory_observation" or row["source"] != "paper:heo-2020"
                or row["descriptor"] != "descriptor:bitter" or row["status"] != "measured"):
            continue
        sample = index["records"][row["sample"]]
        recipe = sample.get("recipe")
        if recipe not in {"heo2020:recipe:cold-brew", "heo2020:recipe:coffee-maker"}:
            continue
        label = sample["label"][:-2]
        samples[label][recipe.rsplit(":", 1)[1]] = {
            "sample_id": row["sample"],
            "mean": row["value"],
            "scale": row["scale"],
            "locator": row["locator"],
        }
    return [
        {"study_coffee_label": label, **results}
        for label, results in sorted(samples.items()) if results.keys() == {"cold-brew", "coffee-maker"}
    ]


if __name__ == "__main__":
    index = graph_index([KASP_EVIDENCE, TRANCHE_EVIDENCE])
    print(emit({
        "schema_version": 1,
        "cultivars": cultivar_reference(index, read(ROSTER)),
        "bitterness_pairs": method_pairs(index),
    }))
