# USDA coffee variety registration intake

The USDA Agricultural Marketing Service publishes monthly U.S. Plant Variety Protection application status. The workbook served on December 11, 2026 carried an HTTP Last-Modified date of November 4, 2026. The intake examined 18,361 numbered applications on one worksheet. Exactly three listed taxonomic names in the genus Coffea. All three administrative records were imported. The manifest pins the workbook SHA-256 and preserves each original worksheet row.

| Application | Registered variety name | Experimental name | Issued |
| --- | --- | --- | --- |
| 202300026 | Jazan Light | KSA-38 | 2024-03-08 |
| 202300059 | JU2030 | KSA-52 | 2024-03-29 |
| 202400515 | San Isidro - 35 | Siren 1 | 2025-12-19 |

USDA lists each as Coffea arabica L. with certificate status issued. These names are local to the respective administrative records. Application number is the stable key. AMS permits copying and distribution of public information with appropriate credit. The extract retains specific coffee registration facts and source references. Applicant fields, addresses, the original workbook, and non-Coffea rows are absent from the deliverable. [USDA AMS status page](https://www.ams.usda.gov/services/plant-variety-protection/application-status) · [Official monthly workbook](https://www.ams.usda.gov/sites/default/files/media/USPVPApplicationStatusReport.xlsx) · [AMS public information policy](https://www.ams.usda.gov/about-ams/privacy)

The independent USDA GRIN genus search displays 500 rows and has a result limit. Its accession pages timed out or failed direct retrieval in this environment. The search table lists KSA-38 (PI 702607), KSA-52 (PI 702608), and San Isidro - 35 (PI 707889). The search table also labels historical PI 560986 ROBUSTA while reporting Coffea sp. as its taxonomy. The label alone cannot establish Coffea canephora. This source stays linked, with the full denominator unresolved and no accession rows copied into the registration snapshot. [GRIN Coffea search](https://npgsweb.ars-grin.gov/gringlobal/search?tg=28247)

Two primary studies offer related evidence for the same regional naming system. A CC BY 4.0 morphological study and a dry green bean chemistry study both discuss KSA-labelled accessions. The latter reports caffeine, trigonelline, and chlorogenic acids, with fuller data available by request. The registration intake does not establish an identity link between a study specimen and an application by the shared labels alone. None of the administrative records supplies a retail lot, recipe, prepared cup, or sensory observation. [Morphometric study](https://doi.org/10.15835/nbha52113452) · [Green bean chemistry study](https://doi.org/10.1016/j.jfca.2024.106089)

## Before and after

Question: Is KSA-38 a named variety or a research code, and what does that tell me about a bag marked Jazan?

Before: The previous Coffee Lab registry had no KSA-38 identifier, Jazan Light name, or USDA application 202300026.

After: The exact registration lookup returns KSA-38 as the experimental name for the Coffea arabica registration Jazan Light, issued under application 202300026. A bag marked Jazan still needs a variety statement or matching lot information before linking it to the registration. The registration supplies no adjustment to brewing. This test exercises the intake CLI, outside the blinded MCP evaluation.

## Replay

~~~sh
python ontology/usda_pvpo_catalog.py refresh > /tmp/usda-pvpo-coffee-refresh.json
python ontology/usda_pvpo_catalog.py diff ontology/usda-pvpo-coffee.json /tmp/usda-pvpo-coffee-refresh.json
python ontology/usda_pvpo_catalog.py show ontology/usda-pvpo-coffee.json KSA-38
~~~

Two live downloads produced byte-identical extracts and unchanged artifact hashes. Repeated intake reports changed registration fields by application ID and separately detects workbook changes that do not affect registration facts. The scope covers the supplied monthly U.S. applications workbook. It excludes foreign registrations, GRIN live-accession metadata, certificate texts, and roaster or retail catalogs.
