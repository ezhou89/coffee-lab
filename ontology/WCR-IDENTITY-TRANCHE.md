# WCR cultivar corroboration and Quality Trials

Checked 2026-12-11 against the public sources cited below.

## Cultivar results

Reviewed all 42 previously unresolved profiles and the two existing Roubi URL conflicts. Thirteen formerly unresolved cultivars now have source-backed catalog identities. The 117-profile graph has 86 corroborated identities, 29 unresolved profiles and two existing Roubi conflicts. `wcr-tranche-review.json` gives the exact profile, authority or closest search result, evidence locator, decision and next check for all 44 reviewed profiles. A not-found decision is scoped to the checked routes.

| Corroborated in this tranche | Evidence used |
| --- | --- |
| Evaluna and Nayarita | Original CIRAD field paper, Arabica trial identity H18 and H19 in the Nicaragua breeding program. [Field trial](https://doi.org/10.1007/s10681-020-02608-8) |
| H3 and Milenio | Parentage in the propagation study matches the WCR profiles, plus the Costa Rica national coffee seed list. [Propagation trial](https://www.mdpi.com/2673-7655/6/4/63) · [National seed certification](https://nuevo.ofinase.go.cr/certificacion-de-semillas/certificacion-de-semilla-de-cafe/) |
| T5296 and T8667 | Individual CATIE lines and matching crosses in the primary plant study. [Table 1](https://doi.org/10.3390/metabo10100383) |
| IHCAFE 90 and Pacas | Experimental specimens, pedigree and country context in a primary genotype trial. Composite PacasTekisic and individual plant identifiers remain distinct. [Arabica cultivar trial](https://doi.org/10.3390/agronomy15010230) |
| Maragogipe and Obatã (Red) | IAC Maragogipe work documents its Arabica origin in Bahia. The IAC characterization identifies red-fruiting Obatã IAC 1669-20, distinct from IAC 4739. [Maragogipe study](https://doi.org/10.1590/S0006-87051942000600003) · [Obatã characterization](https://www.scielo.br/j/brag/a/Zvd9WTQHFxhMyV97MV7Rg3n/?lang=pt) |
| Frontón and Limani | The Adjuntas breeder report ties each 1994 release to an accession and distinct pedigree. [Breeder report](https://nimss.org/seas/52156) |
| Venecia | Costa Rica's certified seed list corroborates the named domestic selection in WCR. [National seed certification](https://nuevo.ofinase.go.cr/certificacion-de-semillas/certificacion-de-semilla-de-cafe/) |

The TOSCI reference is for KP423-2. Exact equivalence with KP423 remains unverified. The genotype study's Jackson entry lacks the 2/1257 suffix. The Roubi URL and heading offsets remain unresolved. [TOSCI KP423-2](https://www.tosci.go.tz/seed-varieties/kp423-2-arabica) · [Genotyping paper](https://doi.org/10.3389/fpls.2026.1955056) · [WCR Roubi heading](https://varieties.worldcoffeeresearch.org/varieties/roubi-3)

## Cohorts and standards

The ledger distinguishes the WCR 145-sample laboratory screening, 2021–2023 IMLVT G×E cupping, 2019–2022 precommercial F1 finalist evaluation, and wild-arabica Core Collection evaluation. It additionally indexes the detailed Core Collection release, 2020 program kickoff, Final Four link and first Innovea industry cupping. The Core Collection release references a historical SCAA protocol and reports 23 accessions with 13 cuppers from 10 companies. The program overview gives a different company denominator. The 2026 Innovea report says its form adapts SCA Coffee Value Assessment. Neither statement establishes protocol or cohort equivalence. [Quality Trials](https://worldcoffeeresearch.org/es/programs/quality-trials) · [Core Collection release](https://worldcoffeeresearch.org/news/2022/core-collection-cupping) · [Innovea release](https://worldcoffeeresearch.org/news/first-member-cupping-innovea-arabica)

The historical SCAA protocol link and current SCA standards 102, 103, 104 and 105 are separately indexed. The older SCAA PDF and the SCA 105 linked file were inaccessible during this pass. The three verified 2024 PDFs cover preparation, descriptive assessment and affective assessment, respectively. No standards text, cup scores, sensory rows or chemistry rows were imported. Public reusable paired sample data were unverified. [SCA standards index](https://sca.coffee/research/coffee-standards)

## Replay

```sh
python3 -B -m unittest discover -s ontology -p 'test_*.py'
python3 -B ontology/source_registry.py resolve 'Obata Red' --kind cultivar
python3 -B ontology/source_registry.py resolve 'Roubi 4' --kind cultivar
python3 -B ontology/source_registry.py summary
```
