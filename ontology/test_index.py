"""Regression tests for typed claims and local intake."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from index import HERE, build_snapshot, flavor, load, related_claims, source_catalog


SOURCES = HERE / "sources.json"
EVIDENCE = HERE / "evidence.json"


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load([SOURCES, EVIDENCE])

    def test_cocoa_cli_returns_attribution_chemistry_and_no_intensity(self):
        args = ["flavor", "cocoa", "--sample", "heo2020:sample:kenyacb"]
        output = subprocess.check_output([sys.executable, "-B", str(HERE / "index.py"), *args], text=True)
        result = json.loads(output)
        self.assertEqual(result["descriptor"]["type"], "descriptor")
        self.assertEqual(result["source_mappings"][0]["attribution"], "World Coffee Research")
        self.assertEqual(result["sensory_status"], "not_measured")
        self.assertTrue(all("value" not in row for row in result["reported_sensory_observations"]))
        self.assertTrue(all(row["compound_label"].casefold() != "cocoa" for row in result["sample_chemistry"]))
        self.assertEqual(len(result["sample_chemistry"]), 39)
        by_compound = {measurement["compound"]: measurement for measurement in result["sample_chemistry"]}
        self.assertEqual(by_compound["pubchem:2519"]["value"], 0.75)
        self.assertEqual(by_compound["pubchem:2519"]["unit"], "mg/mL")
        self.assertEqual(by_compound["pubchem:7976"]["value"], 72)
        self.assertEqual(by_compound["pubchem:7976"]["quantification"], "semi_quantified")
        self.assertEqual({claim["id"] for claim in result["literature_claims"]},
                         {"claim:heo2019-cata-cocoa", "claim:jecfa-methylpyrazine"})
        self.assertNotIn("cultivar", result["sample"])
        bitter = flavor(self.index, "bitter", "heo2020:sample:kenyacb")
        self.assertEqual(bitter["reported_sensory_observations"][0]["value"], 4.36)
        other_cup = flavor(self.index, "cocoa", "heo2020:sample:folgerscm")
        self.assertEqual(other_cup["sensory_status"], "no_measurement_in_index")
        self.assertEqual(flavor(self.index, "cocoa")["sample_chemistry"], [])

    def test_shared_recipe_does_not_transfer_observations_or_cultivar_identity(self):
        kenya = flavor(self.index, "cocoa", "heo2020:sample:kenyacb")
        colombia = flavor(self.index, "cocoa", "heo2020:sample:colombiacb")
        self.assertEqual(kenya["sample"]["recipe"], colombia["sample"]["recipe"])
        self.assertNotIn("cultivar", kenya["sample"])
        self.assertNotIn("cultivar", colombia["sample"])
        self.assertFalse(colombia["reported_sensory_observations"])
        self.assertTrue(all(row["sample"] == kenya["sample"]["id"] for row in kenya["sample_chemistry"]))
        self.assertTrue(all(row["sample"] == colombia["sample"]["id"] for row in colombia["sample_chemistry"]))
        with self.assertRaisesRegex(ValueError, "Unknown sample"):
            flavor(self.index, "cocoa", "cultivar:caturra")

    def test_bean_aggregates_and_total_are_separate_from_cup_compounds(self):
        beans = flavor(self.index, "cocoa", "tadeu2024:group:brs-2299")
        self.assertEqual(beans["sample"]["type"], "sample_group")
        self.assertEqual(beans["sample"]["frame"], "bean")
        self.assertEqual(beans["sample"]["cultivar"], "cultivar:brs-2299")
        group, = [x for x in beans["sample_chemistry"] if x.get("chemical_group")]
        self.assertEqual(group["chemical_group_label"], "Total chlorogenic acids")
        self.assertEqual(group["value"], 5.11)
        self.assertNotIn("pubchem_url", group)
        caffeine, = [x for x in beans["sample_chemistry"] if x.get("compound") == "pubchem:2519"]
        self.assertEqual((caffeine["value"], caffeine["unit"]), (4.13, "g/100 g dry bean"))
        zeros = [record for record in self.index["records"].values() if record.get("status") == "reported_zero"]
        self.assertEqual(len(zeros), 13)
        self.assertTrue(all(item["value"] == 0 for item in zeros))

    def test_research_questions_expose_originals_and_rights(self):
        catalog = {item["id"]: item for item in source_catalog(self.index, "bean-identity")}
        self.assertEqual(catalog["wcr:coffee-varieties-catalog"]["status"], "indexed")
        self.assertGreaterEqual(catalog["wcr:coffee-varieties-catalog"]["mapping_count"], 30)
        self.assertEqual(catalog["wcr:robusta-roster"]["status"], "awaiting_verification")
        sources = {item["id"]: item for item in source_catalog(self.index, "measured-compounds")}
        self.assertEqual(sources["paper:cain-2021-supplement"]["reuse"], "license_blocked")
        self.assertEqual(sources["paper:cain-2021-supplement"]["record_count"], 0)
        caturra = self.index["records"]["cultivar:caturra"]
        self.assertEqual(caturra["taxon"], "Coffea arabica")
        self.assertEqual(caturra["external_mappings"][0]["url"],
                         "https://varieties.worldcoffeeresearch.org/varieties/caturra")
        self.assertEqual(related_claims(self.index, "cultivar:caturra")[0]["evidence_kind"], "reported_lineage")

    def test_intake_repeats_and_rejects_conflicts_without_writing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot = root / "evidence.json"
            batch = root / "extension.json"
            paths = [SOURCES, EVIDENCE]
            initial = build_snapshot(snapshot, paths)
            entry = dict(self.index["records"]["descriptor:cocoa"], label="Another descriptor")
            batch.write_text(json.dumps({
                "schema_version": 1, "sources": {}, "records": {"descriptor:extension": entry}
            }), encoding="utf-8")
            added = build_snapshot(snapshot, [*paths, batch])
            self.assertEqual(added["records"], initial["records"] + 1)
            original = snapshot.read_bytes()
            self.assertEqual(build_snapshot(snapshot, [*paths, batch, batch]), added)
            self.assertEqual(snapshot.read_bytes(), original)
            entry["label"] = "Conflicting descriptor"
            batch.write_text(json.dumps({
                "schema_version": 1, "sources": {}, "records": {"descriptor:extension": entry}
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Conflicting records ID"):
                build_snapshot(snapshot, [*paths, batch])
            self.assertEqual(snapshot.read_bytes(), original)

    def test_protected_content_and_descriptor_compound_link_are_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for record, message in [
                (dict(self.index["records"]["descriptor:cocoa"], source="wcr:sensory-lexicon"),
                 "license_blocked"),
                (dict(self.index["records"]["heo2020:sample:kenyacb:7976"], compound="descriptor:cocoa"),
                 "compound must point to compound"),
                (dict(self.index["records"]["heo2020:sample:kenyacb:cocoa"], value=0),
                 "cannot have a value"),
            ]:
                with self.subTest(message=message):
                    path.write_text(json.dumps({
                        "schema_version": 1, "sources": {}, "records": {"fixture:blocked": record}
                    }), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message):
                        load([SOURCES, EVIDENCE, path])


if __name__ == "__main__":
    unittest.main()
