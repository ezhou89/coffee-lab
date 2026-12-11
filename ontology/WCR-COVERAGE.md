# WCR catalog reconciliation and graph coverage

Snapshot date **2026-12-11**. This addendum extends the [WCR evidence index](README.md) and runs independently of the coffee matrix and the first-bag release.

## Use the graph

```sh
python3 ontology/coverage.py roster
python3 ontology/coverage.py cultivar "BP 936"
python3 ontology/coverage.py cultivar "Roubi 4"
python3 ontology/coverage.py sources --program genomics
python3 ontology/coverage.py sources --id aroma:dryad-b8993h
python3 ontology/coverage.py records paper:iccri-robusta-2024
python3 ontology/coverage.py paired
python3 ontology/coverage.py paired --descriptor descriptor:cocoa
python3 ontology/coverage.py cocoa heo2020:sample:kenyacb
python3 -B -m unittest discover -s ontology -p 'test_*.py'
```

The same identity additions are available from the incrementally built evidence graph, using `python3 ontology/index.py --batch ontology/catalog-evidence.json build /tmp/coffee-evidence.json`.

## Roster reconciliation

The [WCR summary](https://worldcoffeeresearch.org/resources/coffee-varieties-catalog) lists 102 profiles, 55 Arabica and 47 Robusta. The [2018 release](https://worldcoffeeresearch.org/news/2018/varieties-catalog-goes-global) advertised 53 Arabica entries at that time. The current [Arabica listing](https://varieties.worldcoffeeresearch.org/arabica/varieties) supplied 70 distinct card URLs and the [Robusta listing](https://varieties.worldcoffeeresearch.org/robusta/varieties) supplied 47. The two listing pages contained 117 distinct profile URLs. The published 102 counts varieties in the summary. The observed 117 counts distinct URLs in the two listings. The reason for the difference was not verified. The audit matched the URL from each official card with its visible heading, removed layout duplicates within a card, and checked for duplicate normalized headings. The link list is sorted by URL and contains no profile narratives, trait tables, photos, or full heading transcription.

- [Nemaya](https://varieties.worldcoffeeresearch.org/varieties/nemaya) sits in the Arabica navigation and is C. canephora. With that correction the observed listing-based breakdown is 69 Arabica and 48 Robusta. This is a profile count, with tentative species classifications where an independent match remains open.
- [The `roubi-3` URL](https://varieties.worldcoffeeresearch.org/varieties/roubi-3) displays Roubi 4, and [the `roubi-4` URL](https://varieties.worldcoffeeresearch.org/varieties/roubi-4) displays Roubi 5. No distinct Roubi 3 heading or working `roubi-5` URL was verified. The query returns both candidates for the ambiguous input Roubi 4. Family shorthand such as Catimor also returns multiple candidates.
- The graph contains **69 corroborated identities**, including **24 added in this delta**. BP 534, BP 936, and BP 939 come from an [independent clone study](https://ccrjournal.com/index.php/ccrj/article/view/607). The Arabica germplasm workbook contributed corroborated names and accession context. The remaining **46 URL entries** have only catalog links and unresolved identity crosswalks, and **two Roubi URL entries** are flagged as ambiguous. The source-stable URL is retained for each.

## Research programs and data

The inventory contains 108 source records, made up of the 92 baseline sources and 16 related artifacts such as papers, datasets and supplements. These totals include WCR, partner and independent material. It records the publication or dataset owner category, research program, data class, artifact availability, related records, and gaps. Fresh intake sources outside that snapshot are surfaced as unclassified. Record, mapping, numeric measurement and observation-status counts are computed from the graph. A genomic accession, citation, candidate identity, literature claim or missing-measurement status cannot inflate the numeric observation count.

Coverage includes the [WCR/CATIE accession dataset](https://www.genesys-pgr.org/datasets/4279150a-ed61-47bc-abdb-215c95d11259), [WCR KASP markers](https://worldcoffeeresearch.org/resources/arabica-ldp-snp-marker-panel), the [medium-density SNP paper and its supplemental workbook](https://doi.org/10.3389/fpls.2026.1955056), [NCBI sequence deposit](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1552268), distinct [Arabica genome terms](https://worldcoffeeresearch.org/resources/coffea-arabica-genome), seed identity and trial outputs, and the official [CafeClima model](https://worldcoffeeresearch.org/resources/cafeclima). The field-trial and genomic artifacts have different observation types and reuse terms. Sample-level sensory and compound-concentration evidence from WCR remains unverified for import. The IMLVT workbook contains field observations about rust, and the marker files contain genomic data.

## Paired evidence and the cocoa path

The pairing query finds **12 Heo preparations** with reported compound concentrations and at least one numeric consumer intensity rating. The 2020 methods cite the 2019 consumer data. Coffee Lab joins their published preparation codes at the preparation/protocol level. The papers do not establish one-to-one physical cup identity, per-taster compound measurements, or a causal compound-to-note link. The query matches exact study IDs and excludes cultivar names and inferred flavor from the join. Table 2 from Tadeu contains cultivar-level bean concentration groups. The graph contains no sample-matched taste rows for those groups. [Heo chemistry study](https://doi.org/10.3390/foods9121746) · [Heo consumer study](https://doi.org/10.3390/foods8080344) · [Tadeu bean study](https://doi.org/10.1590/1983-21252024v3712017rc)

For KenyaCB, the graph has 39 compound observations and returns the Cocoa descriptor with WCR attribution. The paired cocoa intensity query is empty. The companion paper included cocoa in check-all-that-apply, and its intensity scales covered other terms. The sample-specific cocoa intensity is explicitly `not_measured`.

The [UC Davis Dryad study](https://doi.org/10.25338/B8993H) independently links consumer tasting with bulk brew measurements such as pH and titratable acidity. The chocolate advisor's existing aggregate adapter exports `paper-data/dryad-chocolate.json` in its own patch. Its serving keys are scoped to that deposit. This delta registers the deposit and linked publications, with no new Dryad rows or compound IDs. Graph access to serving-level bulk chemistry and sensory data would require a typed import from that deposit. Compound pairing would additionally require a shared study identifier and a compound assay.
