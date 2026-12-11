# Molecules and tasting in four matched roast treatments

[Alstrup et al.](https://doi.org/10.3390/beverages6040070) tested four roast-development times while targeting the same Agtron roast colour. Their French press recipe used 75 g ground coffee to 1,350 g water at 95°C, pressed at four minutes and tasted at 55°C. Preparation links are at the shared treatment level. The NMR, headspace and tasting methods establish the same recipe for each profile. The publication does not provide a shared physical vessel or aliquot identifier.

The local JSON imports all 36 panel scores from Table 1, 48 NMR concentration values from Table 2, and 155 numeric headspace signals from Table 3. The four chemical profiles have no component-level taste claims. The GC–MS peak areas are relative instrumental responses, and one printed `xx` is explicitly unresolved. Caffeine is mapped to [PubChem CID 2519](https://pubchem.ncbi.nlm.nih.gov/compound/2519). Other analytes retain source labels, and the nonspecific Fatty acid row is typed as a compound class. No exact chemical identities were invented where the source provided only an ambiguous label. The Appendix A reference materials were excluded.

| Fast versus baked | Fast | Baked |
|---|---:|---:|
| Caffeine, mmol/L | 3.35 | 3.34 |
| Panel bitterness score, 15-point scale | 5.7 | 8.6 |
| Panel Nutty+Chocolate score, 15-point scale | 6.0 | 8.4 |
| Panel Fruit+Berry score, 15-point scale | 7.3 | 4.4 |

## Change in advice

A recommendation to infer bitterness from caffeine alone loses the actual sensory differences within this experiment. For two similar-looking roasts, compare bitterness and fruit or nut-chocolate notes separately while holding recipe and serving temperature steady. The paired evidence compares roast treatments and cannot tell you the caffeine concentration of your own cup. It also cannot isolate cocoa from the composite nutty/chocolate score or tell you which cup a consumer would prefer. This is a source-level comparison, separate from the MCP holdout.

## Reproduce

The published XML is CC BY 4.0. The builder validates its DOI, license, headers and expected endpoint counts. The publisher returned the XML to curl and returned 403 to the default Python HTTP client, so the build uses a downloaded XML file.

```sh
proof=$(mktemp -d)
curl -fLsS 'https://mdpi-res.com/d_attachment/beverages/beverages-06-00070/article_deploy/beverages-06-00070.xml' -o "$proof/source.xml"
python -B build_roast_evidence.py --xml "$proof/source.xml" --output "$proof/roast.json"
cmp alstrup-2020-roast-development.json "$proof/roast.json"
```

Reference routes identified for review also include [Córdoba et al. 2019](https://doi.org/10.1038/s41598-019-44886-w), whose panel and physicochemical comparisons vary grind and time in cold brew; [Stanek et al. 2021](https://doi.org/10.1038/s41598-021-01001-2), whose comparison includes a commercial percolating cold device, cold immersion and hot preparation; and [Barrera López and Hernández Carrión 2025](https://doi.org/10.1177/10820132231205625), whose accessible abstract reports caffeine and sensory differences for grind and method but does not resolve preparation identifiers or rights to reuse tables.
