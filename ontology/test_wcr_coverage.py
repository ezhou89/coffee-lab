"""Coverage tests for the WCR catalog and sample provenance."""

import json
import subprocess
import sys
import unittest

from coverage import (
    HERE, INVENTORY, ROSTER, cultivar_links, find_cultivar, graph_index, paired_samples, read,
    reconciliation, research_sources,
)


class CoverageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = graph_index()
        cls.roster = read(ROSTER)
        cls.inventory = read(INVENTORY)

    def test_published_counts_and_observed_profile_urls(self):
        report = reconciliation(self.index, self.roster)
        self.assertEqual(report["reported_catalog_totals"], {"arabica": 55, "robusta": 47})
        self.assertEqual(report["reported_catalog_total"], 102)
        self.assertEqual(report["listing_counts"], {"arabica": 70, "robusta": 47})
        self.assertEqual(report["species_after_profile_correction"], {"arabica": 69, "robusta": 48})
        self.assertEqual(report["unique_profile_urls"], len({row["url"] for row in report["links"].values()}))
        self.assertEqual(report["status_counts"], {"identified": 69, "indexed": 46, "ambiguous": 2})

    def test_new_robusta_has_independent_identity_and_catalog_url(self):
        result = find_cultivar(self.index, self.roster, "BP 936")
        row, = result["matches"]
        self.assertEqual(result["status"], "identified")
        self.assertEqual(row["cultivar"]["taxon"], "Coffea canephora")
        self.assertEqual(row["url"], "https://varieties.worldcoffeeresearch.org/varieties/bp-936")
        self.assertEqual(row["cultivar"]["source"], "paper:iccri-robusta-2024")
        nemaya, = find_cultivar(self.index, self.roster, "Nemaya")["matches"]
        self.assertEqual(nemaya["listing"], "arabica")
        self.assertEqual(nemaya["cultivar"]["taxon"], "Coffea canephora")

    def test_family_alias_and_url_heading_conflict_stay_ambiguous(self):
        for term, expected in [
            ("Roubi 4", {"roubi-3", "roubi-4"}),
            ("Catimor", {"catimor-129", "costa-rica-95", "lempira", "t8667"}),
        ]:
            result = find_cultivar(self.index, self.roster, term)
            self.assertEqual(result["status"], "ambiguous")
            self.assertEqual({row["slug"] for row in result["matches"]}, expected)
        url = "https://varieties.worldcoffeeresearch.org/varieties/roubi-4"
        row, = find_cultivar(self.index, self.roster, url)["matches"]
        self.assertEqual(row["aliases"], ["Roubi 5"])
        self.assertNotIn("cultivar", row)

    def test_link_only_and_conflicting_profiles_cannot_silently_become_identified(self):
        result = find_cultivar(self.index, self.roster, "Anacafe 14")
        self.assertEqual(result["status"], "indexed")
        link, = result["matches"]
        self.assertEqual(link["issue"], "independent_identity_unverified")
        self.assertNotIn("cultivar", link)
        cultivar = self.index["records"]["cultivar:bp-936"]
        illicit = {**cultivar, "external_mappings": [{
            **cultivar["external_mappings"][0],
            "url": "https://varieties.worldcoffeeresearch.org/varieties/roubi-4",
        }]}
        candidate = {**self.index, "records": {**self.index["records"], "fixture:conflict": illicit}}
        with self.assertRaisesRegex(ValueError, "alias conflict is unresolved"):
            cultivar_links(candidate, self.roster)

    def test_all_sources_classified_and_links_never_count_as_measurements(self):
        rows = {row["id"]: row for row in research_sources(self.index, self.inventory)}
        self.assertEqual(set(rows), set(self.inventory["sources"]))
        self.assertEqual(sum(row["baseline"] for row in rows.values()), 92)
        self.assertEqual(len(rows), 108)
        self.assertEqual(rows["aroma:dryad-b8993h"]["publisher_group"], "independent")
        self.assertEqual(rows["aroma:dryad-b8993h"]["numeric_observation_count"], 0)
        self.assertEqual(rows["paper:mdp-2026-supplement"]["asset_status"], "machine_readable_linked")
        self.assertEqual(rows["paper:mdp-2026-supplement"]["numeric_observation_count"], 0)
        self.assertEqual(sum(row["numeric_observation_count"] for row in rows.values()), 571)
        self.assertEqual(sum(row["numeric_observation_count"] for row in rows.values()
                             if row["publisher_group"] in {"wcr", "wcr_partnership"}), 0)

    def test_pairs_share_sample_and_cocoa_query_preserves_missing_endpoint(self):
        rows = paired_samples(self.index)
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(row["match_level"] == "preparation_protocol"
                            and row["physical_cup_identity"] == "unverified" for row in rows))
        self.assertTrue(all(row["sample"]["id"].startswith("heo2020:sample:") for row in rows))
        self.assertIn("paper:heo-2019", {source for row in rows for source in row["sensory_sources"]})
        self.assertEqual(paired_samples(self.index, "descriptor:cocoa"), [])
        output = subprocess.check_output([
            sys.executable, "-B", str(HERE / "coverage.py"), "cocoa", "heo2020:sample:kenyacb"
        ], text=True)
        query = json.loads(output)
        self.assertEqual(query["sensory_status"], "not_measured")
        self.assertFalse(query["paired_cocoa_intensity_and_chemistry"])
        self.assertEqual(len(query["sample_chemistry"]), 39)
        self.assertTrue(all("compound_label" in row for row in query["sample_chemistry"]))


if __name__ == "__main__":
    unittest.main()
