# Arabica vs Robusta volatile markers — Procida et al. 2020 (PMC7492344)

**Source:** Procida G, Lagazio C, Cateni F, Zacchigna M, Cichelli A. "Characterization of Arabica and Robusta volatile coffees composition by reverse carrier gas headspace gas chromatography–mass spectrometry based on a statistical approach." *Food Science and Biotechnology* 2020;29(10):1319–1330. DOI: 10.1007/s10068-020-00779-7 · PMCID: PMC7492344 · PMID: 32999739.
**Correction to the brief:** the journal is *Food Science and Biotechnology*, not *Food Science and Technology International* — same volume/pages/DOI, different journal.
**Data:** full text via PMC plus the supplementary DOCX (Tables S1–S4, per-sample values for all 68 green and 84 roasted compounds), fetched from Springer static-content. Per-sample means/medians/ranges in the JSON were computed from those supplementary tables except where a note says "main text only". Values not in the paper or supplement are null — nothing was interpolated or guessed.
**Structured data:** [species-arabica-robusta-2020.json](sandbox://workspace/flavor-research/coffee/paper-data/species-arabica-robusta-2020.json) — 28 compounds.

## Measurement frame — bean, not cup

Dynamic headspace (reverse carrier-gas flow) GC–MS of ground beans at 25 °C. Green beans and the same beans roasted at 220 °C for ~15 min. Values are internal-standard equivalents in µg/kg (response factor = 1 for all compounds; ethyl propionate IS for green, tetrahydrofuran IS for roasted). This is headspace above the bean — **not** brewed-cup concentrations, and not odor-activity values. Do not use these numbers as cup/flavor intensities without a brew-transfer step.

## Strongest species separators

**Green beans — 11 Mann–Whitney-significant compounds (adjusted p < 0.05), plus 3 classification-rule-only (furfural, dimethyl sulfone, and diacetyl's green lean):** Table 1 lists 12 compounds, but the text states furfural was *not* significantly different, so 11 were truly significant.
- Arabica-higher: **n-hexanol** (4.69–47.61 vs 1.75–14.13 µg/kg), **amyl formate** (mean 59.1 vs 21.4), **ethanal** (mean 2209.9 vs 1785.0), **hexanal** (mean inflated by two outliers — see caveats).
- Robusta-higher: **2-heptanol** (mean 5.2 vs 32.6), **2-heptanone** (4.9 vs 13.4), **ethylpyrazine** (6.3 vs 15.9), **4-methyl-2,3-dihydrofuran** (6.6 vs 19.9), **methyl acetate** (27.0 vs 78.2), **isobutanal** (857 vs 1728), **thiophene** (~3× higher in Robusta).
- Classification-rule-only (not significant): **furfural** and **dimethyl sulfone** (near-exclusive to Robusta).
- Best single rule (green): Robusta if 2-heptanol > 9.8 µg/kg **or** n-hexanol < 5.2 µg/kg — 32/33 samples correct (1 misclassification, 3% error). Three equivalent 2-variable rules exist (ethylpyrazine/dimethyl sulfone; 2-heptanone/n-hexanol; n-hexanol/furfural; amyl formate/diacetyl).

**Roasted beans — 8 Mann–Whitney-significant compounds, plus 4 classification-rule-only:**
- Arabica-higher: **acetone** (mean 17,483 vs 11,567 µg/kg), **diacetyl** (5,193 vs 3,247), **2-butanone** (8,973 vs 4,373), **2,3-pentanedione** (5,410 vs 2,560), **methyl formate** (6,417 vs 3,092), **isobutanal** (12,731 vs 9,038), **2-methyl-3-buten-2-ol** (421.8 vs 50.5 — ~8× gap, the widest roasted ratio).
- Robusta-higher: **methyl butyrate** (11.4 vs 33.8).
- Classification-rule-only (not significant): **propyl formate** and **pyridine** (Arabica-leaning), **3-hexanone** and **2,3-dimethylpyrazine** (Robusta-leaning).
- Four equivalent roasted rules classify all 33 samples perfectly (0% error), e.g. Arabica if 2-methyl-3-buten-2-ol > 179.09 µg/kg or acetone > 15,914 µg/kg.

## Does separation survive roasting? Mostly no — the marker sets are almost disjoint

Only **isobutanal** and **diacetyl** are significant in both frames, and **both reverse direction**: green they lean Robusta, roasted they lean Arabica. **Acetone** also reverses in the supplement data (green Robusta-higher, roasted Arabica-higher). The green separators (n-hexanol, 2-heptanol, 2-heptanone, ethylpyrazine, 4-methyl-2,3-dihydrofuran) are not detected as roasted markers at all, and the roasted separators (2-methyl-3-buten-2-ol, methyl formate, methyl butyrate, 2,3-pentanedione) are absent/not significant in green beans. **For the flavor matrix: species markers must be keyed by frame (green vs roasted) — a single species-direction per compound is wrong for isobutanal, diacetyl, and acetone.** The paper's classification rules are likewise frame-specific.

## Origin markers

- **Green:** 4-methyl-2,3-dihydrofuran (Robusta Africa if >14 µg/kg), n-hexanol (Robusta Asia if <4.3 µg/kg), limonene (Arabica Africa if >9.6 µg/kg), n-nonanal (Arabica: <8 Caribbean, 8–22 South America, >22 Central America). Green origin rule misclassifies 5/33 (15%).
- **Roasted:** 2-butanone (Robusta Africa if <4913 µg/kg), methyl butyrate (Robusta Asia if >26 µg/kg), methanol (Arabica South America if >3498 µg/kg), ethyl formate (Arabica: <167 Africa, >167 Central America). Roasted origin rule misclassifies 9/33 (27%) — markedly worse than green.
- Note the origin classes are coarse (Africa / Caribbean / Central America / South America for Arabica; Africa / Asia for Robusta), not country-level.

## Caveats — read before using these numbers

1. **n = 33, single harvest, no validation set.** The authors call it a preliminary study and state validation on a different sample set "would be advisable". Classification-tree error rates are in-sample (leave-one-out pruning only).
2. **Semi-quantitative values.** Response factor fixed at 1 for every compound, so µg/kg are internal-standard equivalents — comparable within this study, not absolute concentrations and not directly comparable to other papers' quantitation.
3. **Furfural discrepancy.** The abstract calls furfural Arabica-characterizing and a classification rule uses furfural ≥28 µg/kg → Arabica, but the paper says furfural was *not* significantly different, and supplement means are actually higher in Robusta (50.1 vs 37.7 µg/kg green). Do not use furfural as a standalone Arabica marker.
4. **Dimethyl sulfone discrepancy.** Main text says it is "only present in Robusta", but supplementary Table S1 shows it in 1 of 19 Arabica samples (0.89 µg/kg). Near-exclusive, not exclusive.
5. **Hexanal is outlier-driven.** The Arabica mean (11,646 µg/kg) is driven by Haiti (83,816) and Mexico (118,516); medians are 1008 vs 905 µg/kg — no practical separation for typical samples.
6. **Supplement gaps.** n-Hexanol does not appear in the supplementary tables at all (ranges are main-text only, no means); the thiophene row is missing from supplementary Table S2 (Robusta range is main-text only). 2-Butanone's roasted Arabica range includes a Puerto Rico outlier (50,711 vs next-highest 10,727).
7. **Roasted-origin rules are weak** (27% misclassified) — treat roasted origin markers as suggestive only.
8. **License:** article page states © The Korean Society of Food Science and Technology 2020; free full text via PMC. The specific Creative Commons license was not stated on the fetched article page — verify before redistributing beyond fair-use extraction.
9. **Limonene enantiomer unspecified** — PubChem CID 22311 (±-limonene) used; the paper does not resolve (R)- vs (S)-limonene.

## Counts (JSON)

28 records: **14 Arabica-marked, 10 Robusta-marked, 4 origin-only** (limonene, n-nonanal, methanol, ethyl formate). 4 additional compounds carry a dual species + origin role, recorded in the `origin_role` field (4-methyl-2,3-dihydrofuran, n-hexanol, 2-butanone, methyl butyrate). **28/28 mapped to PubChem CIDs (verified via PubChem PUG-REST) and 28/28 have CAS numbers.** Evidence split: 11 significant-green (10 green-only + isobutanal, significant in both frames), 8 significant-roasted (7 roasted-only + isobutanal), 6 classification-rule-only, 4 origin-rule-only. (Diacetyl is counted under significant-roasted; its green lean is classification-rule-only.)
