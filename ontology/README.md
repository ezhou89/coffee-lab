# World Coffee Research evidence index

Coffee Lab credits [World Coffee Research](https://worldcoffeeresearch.org/), a nonprofit coffee research organization. Use the linked originals for the [Sensory Lexicon](https://worldcoffeeresearch.org/resources/sensory-lexicon), [Coffee Varieties Catalog](https://varieties.worldcoffeeresearch.org/), and [International Multilocation Variety Trial](https://worldcoffeeresearch.org/programs/international-multilocation-variety-trial). Coffee Lab's definitions, normalizations and research summaries are independent adaptations or additions as described in the source records.

## Query the index locally

Requires Python 3.9+ on Linux or macOS. Run from the repository root.

```sh
python3 ontology/index.py sources --question sensory-vocabulary
python3 ontology/index.py sources --question bean-identity
python3 ontology/index.py sources --question lineage
python3 ontology/index.py sources --question measured-compounds
python3 ontology/index.py sources --question tasting
python3 ontology/index.py record cultivar:caturra
python3 ontology/index.py flavor cocoa --sample heo2020:sample:kenyacb
```

The last command returns Coffee Lab's Cocoa descriptor with a link to the corresponding World Coffee Research term. Its selected sample is KenyaCB, a cold-brew preparation in Heo et al. The instrument assays report caffeine at 0.75 mg/mL and 2-methylpyrazine at an estimated 72 ng/mL, among 39 analyte observations. The JECFA specification describes the odor of near-pure 2-methylpyrazine in a separate attributed claim. The companion tasting paper included Cocoa in a check-all-that-apply survey. Its numerical intensity ratings covered other attributes, so the query records cocoa intensity as `not_measured`. KenyaCB is a study sample code, with no verified cultivar attribution.

The seed contains 547 chemistry observations and 24 numerical tasting
observations from the related primary studies below, plus one record marking
cocoa intensity as unmeasured. The WCR sources contribute terminology,
catalog links and research context. Study observations follow the exact sample
identifier. A shared recipe or a similar name gives no evidence that a
compound caused a tasted descriptor or that two samples share a cultivar.

The [expanded coverage report](WCR-COVERAGE.md) reconciles catalog URLs,
identities, and source artifacts and documents the preparation-level query.

## Coverage through 2026-12-11

- The [English WCR Resources directory](https://worldcoffeeresearch.org/resources) contributes title and link metadata for the 57 resource tiles visible in the retrieved directory. Relevant releases from WCR News, the IMLVT program, SCA and external journals extend that snapshot. This is a bounded survey of public resources and directly connected papers. Localized resources, past snapshots, conference archives and the wider WCR publication history received selective coverage.
- The catalog reports 55 Arabica and 47 Robusta profiles. The intake contains independently confirmed cultivar names, species and original WCR profile links for a subset of 45, including all ten BRS cultivars in the Amazonian study. Verification sources include independent breeders and empirical studies, including the WCR-partner IMLVT paper where it supplies independent trial evidence for the catalog identity. The [PDF builder](https://varieties.worldcoffeeresearch.org/build-your-own) invites distribution of catalogs. Machine-readable catalog reuse and profile images, descriptive text and tables still require artifact-specific terms. Only names, species and links with corroborating evidence are in the batch.
- WCR's English Sensory Lexicon 2.0 contains 110 attributes. Its landing page permits personal-use copies. The Coffee Lab mappings link to selected entries using original local wording. The full attribute list, translations, definitions, recipes and intensities remain with the originals. The [SCA wheel listing](https://sca.coffee/store/digital-download) identifies CC BY-NC-ND 4.0. The wheel, its hierarchy, and the separate Perception in Coffee posters are indexed by original link.
- The WCR IMLVT and Innovea tasting reports give study context. Publicly reusable sample-level data were unverified. The [2016 Echeverria et al. abstract](https://worldcoffeeresearch.org/es/news/2016/quiet-heroes-of-coffee-science-gather-in-china-to-share-latest-research) confirms WCR-published research that used both the lexicon and instrumental chemistry. The abstract describes aggregate results. Paired sample rows, units and data reuse terms were unverified. The 2026 multilocation paper covers yield and rust.
- The [WCR potato taste defect review](https://worldcoffeeresearch.org/resources/potato-taste-defect) leads to primary chemistry papers. Cain et al. published sample-level IPMP measurements in a [separate deposit](https://acs.figshare.com/articles/journal_contribution/Analytical_Determination_of_the_Severity_of_Potato_Taste_Defect_in_Roasted_East_African_Arabica_Coffee/13874463) under CC BY-NC 4.0. The batch includes an attributed paraphrase of the study finding and links to the original paper and data. Reusable WCR-authored concentration rows were unverified in this survey.
- [Heo et al. 2020](https://doi.org/10.3390/foods9121746) and [Heo et al. 2019](https://doi.org/10.3390/foods8080344) supply independent CC BY 4.0 sample chemistry and consumer observations. Table 3 chemistry is complete for all 13 preparations. All 36 Table 4 volatile analytes have individually verified compound IDs and 13 semi-quantified values each. The octadienone mapping preserves unspecified stereochemistry. The assay's reported zeros are retained as printed with a separate status. The tasting subset uses one entry per preparation and attribute, excluding both duplicated Barista presentations. Starbucks bitterness uses the companion paper's rounded mean due to malformed publisher HTML in the 2020 table. The measurement gap describes the scoped intensity endpoint rather than the CATA survey.

- [Tadeu et al. 2024](https://doi.org/10.1590/1983-21252024v3712017rc) adds the complete Table 2 under CC BY 4.0. The four analyte results for each of ten named Robusta cultivars are means across green-bean field replicates. The plus-or-minus figures are retained as reported spreads because the table does not identify their statistic. Table 2 is the source of the numbers, including BRS 3213's 5.44 g/100 g dry bean total chlorogenic acids, which is higher than the maximum in the paper abstract. The total chlorogenic acids series has its own chemical group identity.

## Intake and evidence rules

`sources.json` is the source manifest and `evidence.json` is the verified seed. Both are schema-versioned JSON batches. Each source records the publisher or authors, original URL, version or observation date, question tags, artifact-specific reuse basis, and coverage. Each evidence record requires a stable ID, source and a specific locator. Source listings display separate record and external-mapping counts. `indexed` identifies sources cited by original link, `ingested` identifies sources with structured records, and `awaiting_verification` calls out unresolved data or rights questions.

```sh
python3 ontology/index.py build /tmp/coffee-evidence.json
python3 ontology/index.py --batch /path/to/verified-batch.json build /tmp/coffee-evidence.json
python3 ontology/index.py --batch /tmp/coffee-evidence.json sources --question measured-compounds
python3 -B -m unittest discover -s ontology -p 'test_*.py'
```

Add verified records in the seed batch format. Stable IDs make identical batches repeatable. Conflicting IDs fail before replacement. To replace a prior dataset version, build a fresh snapshot with an explicitly reviewed collection of batches. The lock file next to a snapshot serializes local writers. A batch can refer to any source or record in the combined snapshot.

Concentrations reference a compound or a reported chemical group and a study sample or sample group. Records carry the bean or cup frame, original units, method, and quantification basis. Sample groups hold aggregated observations such as means across field replicates. Sensory intensity observations reference a descriptor and sample, with a method and scale. References may calibrate a descriptor and link to a recipe. Samples may separately reference a recipe and a corroborated cultivar. Claims record a cited statement and its typed subjects. A vocabulary mapping, a standard, an analytical detection and a reported association carry different evidence.

`not_measured`, `not_detected`, `below_quantification_limit`, `not_verified`, and `license_blocked` have no numeric value. `reported_zero` preserves the printed zero with its reported spread and provides no claim about a detection limit. `no_measurement_in_index` means no scoped observation was imported. Bulk or third-party records need the source artifact and reuse basis checked before intake. This index runs from its own CLI and files, outside the existing matrix build and first-bag runtime.
