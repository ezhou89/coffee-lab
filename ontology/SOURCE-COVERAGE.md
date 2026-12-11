# WCR and roaster source coverage

Checked **2026-12-11 UTC** against the public source families listed below.

## Counted coverage

The combined ledger has **2,152 distinct URL or URL-and-selector entries** across the listed families. States are 225 imported, 1,261 linked-only, 12 inaccessible, 558 duplicate references, 6 conflicting, and 90 unresolved. Counts concern source entries. They include profile links, access attempts, regional views and method selectors, and do not count as tasting or chemical measurements. Counts per family overlap when a source appears in more than one pathway.

| Declared family | Observed denominator and coverage |
| --- | --- |
| WCR public research sitemap | 928 enumerated entries in ten selected sections, including explicit locale alternates and 505 news entries. The resource section has 311 discoveries and 306 distinct URLs. Twenty generic pages were filtered out within the pages section. Six separately advertised sections were excluded as institutional, account/member or homepage navigation. All ten selected sitemap sections were retrieved. |
| WCR Varieties sitemap and profiles | 269 sitemap URLs and explicit alternates across all ten advertised sections. Among the 117 canonical profile URLs, 86 cultivar identities are corroborated, 29 wait for an exact match and two are conflicting. This includes 13 corroborations from the [additive WCR identity tranche](WCR-IDENTITY-TRANCHE.md). The live listings had 70 links in Arabica navigation and 47 in Robusta. Nemaya is recorded as Robusta even though presented under Arabica. |
| WCR direct scientific publications and assets | 17 links, 15 distinct URLs, from the 12 explicitly selected pages. These include IMLVT, separate Quality Trials, Innovea and Core Collection cupping sources, and WCR-linked protocol, publication and dataset leads. Four quality-trial releases await reusable row verification. The tested English Quality Trials URL was inaccessible, with the Spanish program page preserved. |
| WCR CC0 KASP cultivar reference | 1,420 deposited genotype reference rows across 24 labels. Sixteen exact labels map to graph cultivars, including new crosswalks for Anacafe 14, Catisic, Cuscatleco and Pache. Seven unresolved labels include a spelling discrepancy. The composite label PacasTekisic retains a conflict. Individual genotype calls are outside this import. |
| Onyx live Coffee collections | 35 US, 34 international and 35 EU listing entries. All three collections returned an empty terminal page. A second same-date observation recovered the US result after an unsuccessful request. International listings of the same US handle retain explicit alternate links. EU source identities remain separate. |
| Onyx Brew Guides and Help Me Brew | 175 US, 173 international and 175 EU filter/espresso tabs across the visible Brew Guides cards. Each regional Help Me Brew page shows 54 product-and-method selector entries. General method controls repeat across products and are marked as general. Only verified recipe facts are imported, and the source registry does not impute past lots, all historical recipes or in-café procedures. |
| Starbucks at Home US | Accounted for 10 visible product-card URLs and 10 recipe-card URLs, including inaccessible detail pages. The publisher advertises 180 recipes. The product Load more URL and the attempted recipe pages were inaccessible to this intake, so deeper pagination and full catalog counts remain open. The overview links and original recipe and method pages are retained. Other national catalogs were identified through the locale selector and excluded from this US scope. |
| Primary brew, chemistry, sensory and identity sources | All 32 public non-WCR-prefixed original graph references were mapped, including journal articles, independent sources and supplementary repositories. This is a bounded graph-linked family, without recursive bibliography expansion. Each scientific input retains its provenance and data-use scope. |

The sitemap inventory covers all discoverable entries **within the declared sitemap sections**, not all pages or historical revisions a publisher may hold. The one-hop scientific pass scopes relevant document, DOI and repository links from named official pages. Records are classified even where the body, full asset rights, or measurement rows remain unverified. Never interpret a WCR catalog cup-quality comparison as an absolute score or assume equivalence among WCR trial cohorts and SCA CVA protocols.

## Real query paths

```sh
python3 -B ontology/source_registry.py resolve 'Pike Place'
python3 -B ontology/source_registry.py resolve 'Pike Place' --kind brewed_menu_item
python3 -B ontology/source_registry.py resolve 'Monarch Kalita' --kind recipe
python3 -B ontology/source_registry.py resolve 'Monarch Kalita' --source-id recipe:onyx:monarch:kalita-16-250
python3 -B ontology/source_registry.py resolve 'Roubi 4' --kind cultivar
python3 -B ontology/source_registry.py resolve 'Anacafe 14' --kind cultivar --source-id wcr:kasp-cc0-reference-2023
```

- Pike Place gives nine source-specific candidates across retail formats and the café menu. The Starbucks Shop whole-bean listing supplies its own medium-roast and cocoa/praline descriptors. [Starbucks Shop](https://www.shop.starbucks.com/products/starbucks-pike-place-roast) The family context cites the café menu and Shop whole-bean listing for cocoa and praline, and the At Home ground and whole-bean descriptions for cocoa and toasted nuts. All four sources describe a medium roast. This context keeps the specific notes tied to their formats. The home pour-over guide remains a separate general Starbucks method.
- Monarch exposes the product Filter method (25 g coffee, 400 g water, 200 °F) and the general Kalita method shown under the Monarch selection (16 g coffee, 250 g water, 207 °F). The latter prints 1:15. Its supplied masses yield 1:15.625. The separate EU listing carries no implied equivalence to the US brew guide.
- Roubi 4 retains the conflicting catalog URLs and headings. Anacafe 14 resolves from the published CC0 reference. Neither cultivar identity identifies a retail bag, lot, recipe or flavor observation.

## Installed product projection

The MCP uses only the reviewed product and recipe projection. Rebuild the
packaged projection from the repository ledger and compare it after changes.

```sh
python3 -B ontology/source_registry.py export-products > projected-products.json
cmp projected-products.json mcp/src/coffee_mcp/source_registry.json
```

## Replay and increment

```sh
python3 -B -m unittest discover -s ontology -p 'test_*.py'
python3 -B ontology/source_registry.py build > before.json
python3 -B ontology/source_registry.py build > replay.json
cmp before.json replay.json
python3 -B ontology/source_registry.py diff before.json replay.json
python3 -B ontology/source_discovery.py > refreshed-discovery.json
python3 -B ontology/source_registry.py --discovery refreshed-discovery.json build > refreshed.json
python3 -B ontology/source_registry.py diff before.json refreshed.json
```

The offline build consumes the versioned discovery and review inputs, with no network required. The live refresh reports failed discovery paths. Review discovery errors before accepting a removal as an upstream deletion; the diff compares snapshots and never edits the prior snapshot. The snapshot preserves the successful same-date collection read when a separate read failed. The two offline builds matched byte for byte. A test also verified an added source produces an added delta entry. The combined suite also checks the additive cultivar tranche.

Primary publisher links: [WCR sitemap](https://worldcoffeeresearch.org/sitemap.xml), [Varieties sitemap](https://varieties.worldcoffeeresearch.org/sitemap.xml), [WCR KASP CC0 terms](https://worldcoffeeresearch.org/resources/arabica-ldp-snp-marker-panel), [About the WCR Catalog](https://varieties.worldcoffeeresearch.org/about-the-catalog), [Quality Trials](https://worldcoffeeresearch.org/es/programs/quality-trials), [SCA Coffee Value Assessment](https://sca.coffee/value-assessment/), [Onyx US](https://onyxcoffeelab.com/collections/coffee), [Onyx international](https://onyxcoffeelab.com/en-int/collections/coffee), [Onyx EU](https://onyxcoffeelab.eu/collections/coffee), [Onyx Help Me Brew](https://onyxcoffeelab.com/pages/help-me-brew), [Starbucks product overview](https://athome.starbucks.com/product-overview), and [Starbucks recipe overview](https://athome.starbucks.com/recipe).
