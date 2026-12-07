# Roast-level aroma-active compounds — Molecules 2024, 29(19):4723

**Source:** Obando, A.M. & Figueroa, J.G. "Effect of Roasting Level on the Development of Key Aroma-Active Compounds in Coffee." *Molecules* 2024, 29(19), 4723. DOI: 10.3390/molecules29194723 · PMCID: PMC11477549 · PMID: 39407651 · CC BY 4.0. Retrieved 2026-12-06.
**Structured data:** [roast-molecules-2024.json](sandbox:/workspace/flavor-research/coffee/paper-data/roast-molecules-2024.json)

## Measurement frame — read this first

**Bean frame, NOT cup.** Headspace volatiles of roasted *ground* beans: *Coffea arabica* L., Catimor variety, Ecuador (1200 m), 72 h fermentation. Four SCA roast levels — RL85 very light, RL75 light, RL55 medium, RL25 extremely dark — roasted per SCA protocol (160 °C preheat → 180 °C, then +1/2/3/4 min respectively; max 195 °C), ground espresso-fine (<500 µm), SPME headspace (3.30 g, 50/30 µm PDMS/CAR/DVB fiber, 70 °C, 40 min), identified by SPME-GC-MS (DB-5MS + DB-WAX, NIST 2020) and sniffed by GC-O (4 trained panelists, intensity scale 1 = low, 2 = medium, 3 = high).

**No numeric concentrations exist in this paper.** Table 1 reports GC-O odor intensity (1–3) only. Relative abundance appears solely as charts — Figure 1 (GC-FID analytical-signal bars) and Figure 4 (heat map of GC-O peak areas) — with no numbers attached. Every `value` in the JSON is therefore `null` by design, not by omission. Do not use this file as a concentration matrix; it is an odor-intensity × roast-level matrix plus qualitative trend notes quoted from the text.

**"—" in Table 1 = not detected by the nose at that level**, not proof the compound is chromatographically absent. The paper's own §4 claim that "22 were present across all four roasting levels" conflicts with Table 1's "—" entries and is best read as chromatographic presence, not olfactometric detection.

## What the paper found

- **74 compounds** identified by SPME-GC-MS; **25 aroma-active** by GC-O. The full 74-compound list is **not published** anywhere — not in the main text, not in the supplement (the supplement is only Figure S1, a chromatogram; verified by downloading `molecules-29-04723-s001.zip`). The JSON therefore holds **32 records: all 25 aroma-active + 7 named large-peak compounds that had no aroma** (Figure 2, peaks A–G).
- RL85 and RL75 have similar aromatic profiles. RL55 is the pleasant peak: sweet, toasted hazelnut, caramel. RL25 is dominated by burnt, putrid, sulfurous notes. PCA: PC1 58% + PC2 27% = 85% of variance; heat map splits light (RL85/RL75) vs. dark (RL55/RL25).
- One compound, **4-hydroxy-2,5-dimethyl-3(2H)-furanone (furaneol, caramel-like), sits at intensity 3 at all four levels** — the only constant max-intensity odorant.
- **2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one (strong blackcurrant)** is described for the first time in this study; it peaks at RL55 (intensity 3).

## Appear / disappear / peak at medium roast (RL55)

**Appear only at RL55 (olfactometrically):**
- 2,3-Pentanedione (sweet) — detected only at RL55.

**Peak at RL55 (intensity 3, or highest concentration per text):**
- 1-(Acetyloxy)-2-propanone (medicinal) — intensity 3 at RL55 and RL25.
- 2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one (strong blackcurrant) — intensity 3, highest concentration at RL55.
- 2-Ethenyl-6-methylpyrazine (hazelnut) — intensity 3 at RL55.
- 1-(2-Furanyl)ethanone / 2-acetylfuran (blackcurrant) — highest concentration at RL55 (intensity 2).
- PCA's RL55 cluster: ethenyl pyrazine, 2-ethyl-6-methylpyrazine, furaneol, 2,3-pentanedione — sweet, roasted hazelnut, toasted bread, caramel.

**Disappear before RL25 (not detected at RL25):**
- 2-Ethyl-6-methylpyrazine (roasted hazelnut), 2-ethyl-3-methylpyrazine (roasted nutty), 3-ethyl-2,5-dimethylpyrazine (hazelnut toast; only ever at RL85/RL75).
- 1-Furfuryl-2-methylpyrrole (crushed plant) is also absent at RL25 (and RL75).

**Appear only at RL25 (the dark-roast penalty box):**
- Undetermined (MW 46, rotten potato), 4-methylthiazole (stinky), furfuryl formate (blackcurrant) — detected only at RL25.
- 2-Acetyl-5-methylfuran (toasted) — sniffed only at RL25, though its concentration already rises at RL55.
- 2-(n-Propyl)pyrazine (rubber) — appears at RL55, strengthens at RL25; concentration rises with roast level.

**Rise monotonically with roast level (concentration, per text):** 4-methylthiazole, 2-methylpyridine (sulfurous), 1-(acetyloxy)-2-propanone, β-myrcene, linalool, maltol, 2-(n-propyl)pyrazine.

## Top 10 by odor intensity at each level

Intensity is a 1–3 scale, so ties are heavy; rankings below take intensity-3 compounds first, then intensity-2 in Table 1 peak order. Any cut inside a tie is arbitrary — the tier counts are the real signal.

**RL85 (very light)** — one compound at 3, ten tied at 2:
1. 4-Hydroxy-2,5-dimethyl-3(2H)-furanone (furaneol, caramel-like) — 3
2. 2-Furanmethanol (unpleasant roasted) — 2
3. 1-(Acetyloxy)-2-propanone (medicinal) — 2
4. 2,5-Dimethylpyrazine (roasted coffee) — 2
5. 2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one (strong blackcurrant) — 2
6. 2-Ethyl-6-methylpyrazine (roasted hazelnut) — 2
7. 2-Ethyl-3-methylpyrazine (roasted nutty) — 2
8. 2-Ethenyl-6-methylpyrazine (hazelnut) — 2
9. Linalool (sweet) — 2
10. Maltol (caramel) — 2
*(Also at 2, just outside the cut: 2-furfuryl-5-methylfuran.)*

**RL75 (light)** — four at 3, nine tied at 2:
1. 2-Furanmethanol — 3
2. 2,5-Dimethylpyrazine — 3
3. 4-Hydroxy-2,5-dimethyl-3(2H)-furanone — 3
4. 3-Ethyl-2,5-dimethylpyrazine (hazelnut toast) — 3
5. 1-(Acetyloxy)-2-propanone — 2
6. Ethenyl pyrazine (toasted bread) — 2
7. 2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one — 2
8. β-Myrcene (blackcurrant) — 2
9. 2-Ethyl-3-methylpyrazine — 2
10. 2-Ethenyl-6-methylpyrazine — 2
*(Also at 2: linalool, maltol, 2-furfuryl-5-methylfuran.)*

**RL55 (medium)** — four at 3, ten tied at 2:
1. 1-(Acetyloxy)-2-propanone — 3
2. 2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one — 3
3. 2-Ethenyl-6-methylpyrazine — 3
4. 4-Hydroxy-2,5-dimethyl-3(2H)-furanone — 3
5. 2-Methylpyridine (sulfurous) — 2
6. 2-Furanmethanol — 2
7. 1-(2-Furanyl)ethanone — 2
8. 2,5-Dimethylpyrazine — 2
9. Ethenyl pyrazine — 2
10. β-Myrcene — 2
*(Also at 2: 2-ethyl-6-methylpyrazine, linalool, maltol, 2-furfuryl-5-methylfuran.)*

**RL25 (extremely dark)** — nine at 3, eight at 2:
1. Undetermined MW 46 (rotten potato) — 3
2. 4-Methylthiazole (stinky) — 3
3. 2-Methylpyridine (sulfurous) — 3
4. 1-(Acetyloxy)-2-propanone — 3
5. β-Myrcene — 3
6. 4-Hydroxy-2,5-dimethyl-3(2H)-furanone — 3
7. Linalool — 3
8. Maltol — 3
9. 2-Furfuryl-5-methylfuran (green plant leaves) — 3
10. 2,3-Butanedione (sweet burnt) — 2
*(Also at 2: 2-furanmethanol, 1-(2-furanyl)ethanone, 2,5-dimethylpyrazine, 2,4-dihydroxy-…, 2-(n-propyl)pyrazine, 2-ethenyl-6-methylpyrazine, 2-acetyl-5-methylfuran.)*

## Extraction caveats

1. **No concentrations.** The JSON's `value` fields are all null — the paper publishes no numeric abundance. Figure 1 / Figure 4 trends are described qualitatively in per-compound notes only where the text states them.
2. **The 74-compound list is unpublished.** Only 25 aroma-active + 7 named non-aroma large-peak compounds could be extracted. Do not claim 74 records.
3. **Class-count discrepancy.** §2.1 enumerates 8 furans + 7 pyrazines + 2 ketones + 1 thiazole + 1 ester + 1 hydrocarbon + 1 alcohol + 1 pyran + 1 pyrrole + 1 unidentified = 24 named + 1 unidentified, leaving 2-methylpyridine (a pyridine) unassigned. It is classified as "pyridine" in the JSON with a note.
4. **Single origin, single process.** One Catimor lot from one Ecuadorian farm, 72 h fermentation, one roast profile (max 195 °C — the authors note some volatiles needing >230 °C were therefore not detected). Do not generalize to all arabica or all roasters.
5. **Odor descriptions are panel-specific.** Four panelists; four compounds' descriptions disagree with prior literature (1-(acetyloxy)-2-propanone, β-myrcene, 4-methylthiazole, furfuryl formate), flagged in the paper itself.
6. **PubChem mapping.** CIDs/CAS were resolved by PubChem PUG-REST name lookup on 2026-12-06 (not given in the paper). Unmapped: Undetermined (MW 46) — no structure, unmappable; 1-furfuryl-2-methylpyrrole — CID 54074970 found, but **no CAS in PubChem**; Figure 2 peak B — printed label ambiguous ("1-(acetyloxy)-2-propanone, 1-hydroxy (B)"), identity not asserted, CID/CAS null. Three further CIDs (2,4-dihydroxy-2,5-dimethyl-3(2H)-furan-3-one 538757; 2-ethenyl-6-methylpyrazine 518838; 2-furfuryl-5-methylfuran 595524; 2-methyl-3(2H)-furanone 6429310) resolved by name only — verify structures before graph joins.
7. **Roast-temperature ceiling.** Max 195 °C; the authors state volatiles typically requiring >230 °C could not be identified — the RL25 profile is therefore truncated relative to commercial dark roasts.
