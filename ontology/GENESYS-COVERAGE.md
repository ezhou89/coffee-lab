# Genesys coffee crop intake

The December 11, 2026 checkpoint extends the private Coffee Lab source inventory to the Genesys Coffee crop landing page. The snapshot records factual source metadata and links. It contains zero imported passport, plant trait, cultivar, brew chemistry, or tasting rows.

| Declared scope | Available and tracked | Reuse disposition |
| --- | --- | --- |
| Coffee crop landing page | One crop index, 9,722 crop-tagged accessions | Source metadata imported; underlying passport data linked |
| Holding-institute facets | Four facets with all 9,722 records assigned: CNRA CIV063 7,830; CATIE CRI001 1,890; UGA528 1; ZMB048 1 | Four linked source records; no accession identities imported |
| Highlighted characterization datasets | Two publishers and distinct cohorts: CATIE 34 accessions, CNRA 2,029 accessions; seven listed traits apiece | Two linked datasets; trait counts describe listed variables |
| Highlighted descriptor lists | One CATIE plant-characterization list | Linked |
| Highlighted subsets and diversity trees | Zero shown for either list | Outside the crop landing page, not enumerated |
| Files advertised by the two highlighted datasets | Two observation workbooks, two metadata workbooks, two generated MCPD passport workbooks | Six linked file records; workbook cells not read |

The crop index, four holding-institute facets, two datasets, one descriptor list, and six workbooks make 14 records. The institute facets are counts for the crop tag. Total institute holdings and total genus holdings may differ. CATIE's verified institute page, for example, separately reports 1,990 Coffea records and 1,890 coffee crop-tagged records. [Genesys Coffee crop index](https://www.genesys-pgr.org/c/coffee) · [CATIE institute summary](https://www.genesys-pgr.org/wiews/CRI001/)

The CATIE dataset describes plant measurements from October through December 2017. Its public accession-reference pager reports 34 items on one page at a size of 50. The WCR Core Collection program page refers to larger selection and sequencing cohorts. The publishers' figures describe different units and stages. Without accession-level identifiers for the corresponding WCR tasting cohort, Coffee Lab cannot align this dataset with cup measurements. [CATIE characterization dataset](https://www.genesys-pgr.org/datasets/4279150a-ed61-47bc-abdb-215c95d11259) · [CATIE plant descriptor list](https://www.genesys-pgr.org/descriptorlists/dd0ee454-a4e3-4627-a78d-883c3ee9a518) · [World Coffee Research Core Collection](https://worldcoffeeresearch.org/resources/wcr-catie-core-collection)

CNRA reports plant characterization on at least one listed trait per accession. Its public reference pager reports 41 pages for 2,029 accessions, and its dataset lists caffeine content alongside plant dimensions and an accession identifier. No prepared-cup protocol or sensory observation is identified in the listed variables. Dividing or multiplying accession counts by trait counts would not compute available measurements. [CNRA characterization dataset](https://www.genesys-pgr.org/datasets/0cf17564-3962-4f8b-b9ac-f67223c0a0b7)

Genesys instructs readers to retrieve data from the original. The CNRA dataset declares CC BY-NC 4.0, and the listed repository file entries supply no independent file license. CATIE's dataset supplies no explicit dataset grant. The snapshot records the CNRA declaration and retains links under the present reuse terms. Before any row import, seek a separately reusable copy and verify its artifact-level terms. [Genesys Terms of Use](https://docs.genesys-pgr.org/docs/manual/legal/terms-and-conditions/) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)

## Before and after

Question: Can the national coffee collection tell me the caffeine concentration in my cup?

Before: The prior registry build already linked the CATIE characterization page and contained no CNRA dataset record. It offered no national collection evidence for the requested cup concentration.

After: The replayed intake identifies the CNRA dataset, its plant caffeine trait, and the cohort of 2,029 accessions. The record supports locating that accession study. To estimate caffeine from evidence, Coffee Lab still needs a study or measurement reporting prepared-cup concentration under comparable conditions. This is a source-intake demonstration, separate from the blinded MCP evaluation.

## Replay

Run these from the patched repository root:

~~~sh
python ontology/genesys_catalog.py refresh > /tmp/genesys-coffee-refresh.json
python ontology/genesys_catalog.py diff ontology/genesys-coffee.json /tmp/genesys-coffee-refresh.json
python ontology/genesys_catalog.py show ontology/genesys-coffee.json \
  genesys:0cf17564-3962-4f8b-b9ac-f67223c0a0b7
~~~

The two initial network refreshes produced identical snapshots. The diff reports stable IDs added, removed, or changed, and names the changed fields. A dataset revision outside the reviewed versions loses its evidence classification pending review. The collector reads public page metadata, uses no authenticated API, retains no raw page payloads, and retrieves no workbook cells. The intake fails if its metadata selectors or reconciled denominators change.

The declared coverage ends at the crop page and the workbook lists for its highlighted datasets. Sponsor catalog pages, the entire Genesys search index, other crops, paginated accession rows, repository files, and unlinked local-language collections are outside this snapshot. USDA GRIN's search timed out in this environment and remains an independent discovery lead. The manifest cannot establish whether undiscovered records exist. [USDA GRIN search](https://npgsweb.ars-grin.gov/gringlobal/search?q=Coffea+arabica)
