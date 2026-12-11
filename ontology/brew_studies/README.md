# Brew-study evidence

The release adapter can use [recommendation-studies.json](recommendation-studies.json) as a source lookup. The new evidence ledger imports 27 immersion treatments, with 189 published mean values across seven endpoints and 18 F statistics from six sensory endpoints. Table 1 contains no individual tasting or chemistry replicates. Table 3 F statistics are significance tests, without intensity units or an estimate of effect size. Case-specific taste data are not implied by a treatment's chemistry.

| Source family | Structured coverage | Important gaps |
|---|---|---|
| Batali et al. 2022 | All 27 treatments in Table 1 and six selected sensory outcomes in Table 3. Common treatment definitions and chemistry and tasting from different portions of a pooled brew. CC BY 4.0. | Original panel and assay rows are available on author request. Figure 4 contributes direction only. Table 1 prints the El Salvador, light, 92°C extraction yield SD as `01`. The import preserves that source text and marks the SD unresolved. |
| Liang et al. 2024 | Study scope and three findings linked to publisher table and figure. Thirty treatment conditions with triplicate assays and panel evaluations. | The cited Dryad DOI timed out or returned unavailable on public routes. No replicate-level pairing, dataset rights, or molecular concentrations verified. |
| Batali et al. 2020 | Restricted hot-drip temperature contrast, linked separately. | A different brew method and control design, without any paired records in the 2022 or 2024 cohorts. |
| Independent Dryad 10.25338/B8993H | Prior graph has panel detection and liking and preparation-level chemistry. | Unique endpoint definitions. Its dark chocolate checkbox cannot measure intensity. |
| Bumbaugh et al. 2026 | Linked methodological lead. Figure 4 reports electrochemical response for four roast-batch samples with a roaster accept/reject decision. | The roaster used its own cupping evaluation. Same tested batch identity does not establish a same-preparation or same-cup chemistry and taste join. Raw sensory scores and a causal relationship between charge and particular tastes were not verified. |

## Change in advice

**Working development case.** “How do I get a more floral French press from my same light roast?”

**Previous capability.** A non-chocolate request received a generic two-serving-temperature comparison for one brew, with no supporting study. That comparison probes how the drink changes when it cools.

**New evidence-backed experiment.** Split the same ground coffee and water between your usual hot immersion and a refrigerated immersion brew, using the same grind and filtration. The paired recipes require different brew times. Taste them blind at the same cold temperature. Match beverage strength by measured TDS if possible. Score floral intensity and bitterness separately. Mark strength unmatched if you can only approximate it. In the published immersion trial, cold brew scored higher on floral intensity, while hot brew scored higher on bitterness. In the narrow hot-drip trial, temperature changed little at matched strength and extraction. The tested methods and controls explain why the two results support different kitchen experiments.

**Chemistry and preference guardrail.** El Salvador light-roast treatment means show higher diluted pH at 4°C than 92°C (4.97 vs. 4.88) and also higher titratable acidity (11.03 vs. 10.03 mL 0.1 M NaOH per 50 mL). This example does not turn an aggregate sourness result into a general claim about all measures of acidity. The 2024 trial found higher cocoa intensity and bitterness intensity for a darker roast of the studied blend. No conclusion about cocoa detection or liking follows from the two scores.

## Replay

Run from this directory. The adapter verifies the study DOI, source license, expected headings and complete factorial coverage. The output records the source SHA-256 so the pinned snapshot is auditable.

```sh
proof=$(mktemp -d)
python -B build_immersion_evidence.py --output "$proof/measurements.json"
cmp batali-2022-immersion-measurements.json "$proof/measurements.json"
python -B query_evidence.py --study batali-2022-immersion-equilibrium
python -B query_evidence.py --condition batali-2022:el-salvador:light:4c batali-2022:el-salvador:light:92c
```

[Batali 2022 article](https://doi.org/10.3390/foods11162440) · [Batali 2020 article](https://doi.org/10.1038/s41598-020-73341-4) · [Liang 2024 article](https://doi.org/10.1038/s41598-024-69867-6) · [Liang Dryad DOI](https://doi.org/10.5061/dryad.v15dv423h) · [Consumer Dryad dataset](https://doi.org/10.25338/B8993H) · [Bumbaugh 2026 article](https://doi.org/10.1038/s41467-026-71526-5)
