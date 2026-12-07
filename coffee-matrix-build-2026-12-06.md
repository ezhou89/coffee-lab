# Coffee Lab — Matrix Build (2026-12-06)

Build: bean × roast × extraction flavor matrix. Local-first, deterministic.
Regression gate (coffee baseline, native-only): **PASS** — Coffee 269 molecules,
∩Tea 132, ∩Cocoa 125 (re-verified by DB query, exact match to scope doc).

## Database

`coffee.sqlite` — separate coffee namespace (entities 20, molecules 301, links 537).
Sources: FlavorDB native (Coffee 46, Arabica coffee 419) + 3 papers, all source-tagged,
all frame-tagged (bean vs cup, never merged).

## Matrix — 48 cells (2 species × 4 roasts × 6 methods)

Coverage: {'derived': 24, 'gap': 24}. **No cell is 'measured'** — no paper measures a species × roast ×
method combination directly. 'Derived' cells join bean-frame roast data (Arabica Catimor)
with cup-frame extraction data across frames; 'gap' cells lack one or both dimensions.
All 24 Robusta cells are gaps (no Robusta roast/extraction data sourced).

## First tests

### 1. Roast ladder (same bean, different roast — Arabica Catimor, bean frame)
Per level (aroma-active detected / mean odor intensity / intensity-3 count):
- **RL85 (very light)**: 18 detected, mean intensity 1.67, 1 at intensity 3
- **RL75 (light)**: 16 detected, mean intensity 2.06, 4 at intensity 3
- **RL55 (medium)**: 20 detected, mean intensity 1.9, 4 at intensity 3
- **RL25 (extremely dark)**: 20 detected, mean intensity 2.3, 9 at intensity 3

Appears only at one level: {"RL85": [], "RL75": [], "RL55": ["2,3-Pentanedione"], "RL25": ["Undetermined (MW 46)", "4-Methylthiazole", "Furfuryl formate", "2-Acetyl-5-methylfuran"]}
Peaks at medium (RL55, intensity 3, <3 at light): ['1-(Acetyloxy)-2-propanone', '2,4-Dihydroxy-2,5-dimethyl-3(2H)-furan-3-one', '2-Ethenyl-6-methylpyrazine']
Medium roast is the pleasant peak; dark roast (RL25) adds the penalty box —
undetermined MW 46 (rotten potato), 4-methylthiazole, furfuryl formate appear only at RL25.
Furaneol (caramel-like) is intensity 3 at ALL four levels — the only constant max-intensity odorant.

### 2. Extraction ladder (same roast, different extraction — cup frame)
Angeloni 2019, total CGA (computed sums of 15 published rows, mg/mL):
- **espresso - Caffe Firenze (ECF)**: CGA 4.43 mg/mL, TDS 3.32%, pH 5.16
- **espresso - specialty (ECS)**: CGA 13.2 mg/mL, TDS 8.44%, pH 5.3
- **espresso - classic (EC)**: CGA 12.46 mg/mL, TDS 5.2%, pH 5.17
- **V60 pour-over**: CGA 2.08 mg/mL, TDS 1.55%, pH 5.15
- **cold brew (cold drip)**: CGA 3.6 mg/mL, TDS 1.54%, pH 5.12
- **AeroPress**: CGA 1.91 mg/mL, TDS 1.52%, pH 5.16
- **French press**: CGA 1.43 mg/mL, TDS 1.35%, pH 5.16
- **Moka pot**: CGA 3.04 mg/mL, TDS 3.4%, pH 5.1

Foods 2023 volatile ranking: espresso > cold brew > AeroPress > French press.
Espresso is ~8–9× more concentrated than French press per mL (caffeine 4.10 vs 0.52 mg/mL;
CGA 12.46 vs 1.43 mg/mL) — but per cup, cold brew carries the most CGA (433 mg) because of volume.
Foods 2023 and Angeloni CGA assays are NOT comparable — do not mix the two series.

### 3. Species contrast (same roast, different bean — bean frame)
- Arabica markers: 14; Robusta markers: 10; origin-only: 4
- Strongest green separators: n-hexanol + 2-heptanol (rule classifies 32/33).
- Strongest roasted separators: 2-methyl-3-buten-2-ol (~8× Arabica-higher), acetone (33/33).
- **Separation does NOT survive roasting as a single set** — marker sets are almost disjoint,
  and isobutanal, diacetyl, acetone REVERSE direction green → roasted. Key markers by frame.

### 4. Mocha pairing (native, verified)
- Coffee ∩ Cocoa: **125** shared molecules — the mocha, already visible in the graph.
- Coffee ∩ Tea: 132; ∩ Peanut: 105; ∩ Tomato: 95.

## Blend model

Percentage-weighted profiles, share-only (relative contribution, NOT perceived intensity).
OAV-weighted variant uses roast odor intensities (1–3) as the intensity proxy where available.
**Honest blocker:** Arabica native has 11 molecules, Robusta has no native entity — percentage
blends are arithmetic without meaning until paper-sourced bean profiles land. The example in
`coffee_matrix.json` shows the math, not a real blend.

## Gaps
- FooDB still unreachable from this VM (retried 2026-12-06: connection timeout, HTTP 000) — standing gap; bulk JSON dump is the retry path.
- Robusta has NO native FlavorDB entity and NO roast-level or extraction data in sourced papers — all 24 Robusta cells are gaps.
- Roast data is a single origin (Arabica Catimor, Ecuador) at max 195 C — volatiles needing >230 C undetected; do not generalize to all Arabica.
- Full 74-compound roast list is NOT published anywhere (paper tables only the 25 aroma-active + 7 large-peak non-aroma); 42 compounds exist only as a count.
- Foods 2023 per-compound volatile values live only in a supplementary zip / Figure 3 — not extracted; all 88 marker values null with qualitative rankings.
- Angeloni has no sensory data; Foods 2023 has no TDS/pH.
- Varietals (Gesha, Bourbon, Typica, SL28): no verified dataset — literature sweep still open.
- Liberica: no species entity, no roast/extraction data sourced.
- Origins: papers classify origin from volatiles but no origin molecule sets built yet.

## Files
- `coffee.sqlite` — the matrix DB (separate namespace)
- `coffee_matrix.json` — machine-readable matrix + tests
- `paper-data/` — the three sourced papers as structured JSON + summaries
- `build_matrix.py` — this build (re-runnable)
