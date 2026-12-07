# Recipe-Percentage Pilot — weighted profiles & reverse-engineering (2026-12-06)

Eugene's call (voice, 2026-12-06): percentages must work in the food graph
too, for recipes. His example: a curry at 1:1000 ratio to rice loses its
flavor — ratios decide which notes come through. He wants reverse-engineering
back and forth with existing recipes: what should be accented, and which
flavor notes a recipe actually brings out.

This pilot mirrors the coffee "Blend model" (coffee-project-scope-2026-12-06.md),
adapted from blends to recipes. One key difference, stated up front: a blend
is a closed system (percentages sum to 100% and stay put); a recipe is an open
system (water evaporates, fat renders out, heat destroys and creates
molecules). Recipe weights are therefore **starting ratios, not conserved
quantities** — the model predicts the pot at assembly, and cooking moves it
from there. The heat layer (design doc §8) is what models the move.

**Status: SHARE-ONLY.** FlavorDB has no concentration/OAV data, so every
number below is a relative contribution, NOT a perceived-intensity claim.
Where OAV exists (pandan 2-AP), it is reported alongside as the contrast
case. Quantities come only from real recipes; unit→gram conversions use
standard culinary averages and are FLAGGED. Nothing is invented.

Reproduce: `python3 system/scripts/recipe_percentage_pilot.py`
(plus `uv run flavor-system regression` for the gate).

## The model (one paragraph)

Each ingredient contributes its molecule set scaled by its mass fraction in
the recipe. Voice(i) = mass_fraction(i) × |molecules(i)|. A molecule's weight
= the sum of the mass fractions of the ingredients containing it. Two reads
are reported side by side: **total weight** (ranks ubiquity — molecules in
many ingredients) and **unique voice** (ranks distinctiveness — molecules
only one ingredient brings). Punch-above-mass = voice% ÷ mass%: >1 means the
ingredient's chemistry outweighs its bulk. Accent classes: **dominant**
(high voice share), **accent** (low mass, high unique voice), **buried**
(molecules exist but mass fraction crushes them), **silent** (in the recipe
but 0 unique molecules — pure reinforcement). Reverse-engineer mode: parse an
existing recipe's quantities → weighted profile → highlight what dominates,
what is buried, and what the graph cannot see (gaps) — the gaps are reported
with the highlights, never omitted.

## Pilot A — Hainan master stock (weighted pot)

Recipe record: 3L water, whole chicken ~3–3.5 lb, 60g ginger, 4–5 scallions,
4 garlic cloves, 3–4 pandan leaves, 2 tbsp salt, 1 tsp white pepper, 1 tsp
sugar (main-chat recipe, 2026-12-06; hainan-chicken-2026-12-06.md). Rice is
**excluded from the pot weights**: no rice quantity is in the recipe record,
and rice is a carrier (cooked in the finished stock), not a pot ingredient.
Its role is read via the pairing counts (Chicken∩Rice 49), not the weights.

| ingredient | mass | mass% | molecules | voice | voice% | unique | unique-voice% | mass note |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Water | 3000 g | 64.34% | 4 | 2.574 | 5.25% | 0 | 0.00% | given: 3 L |
| Chicken | 1474 g | 31.61% | 131 | 41.412 | 84.50% | 89 | 57.41% | given: 3–3.5 lb, midpoint |
| Ginger | 60 g | 1.29% | 251 | 3.230 | 6.59% | 122 | 3.20% | given: 60 g |
| Welsh onion (scallion) | 67.5 g | 1.45% | 94 | 1.361 | 2.78% | 0 | 0.00% | CONVERTED: 4–5 × 15 g |
| Salt | 36 g | 0.77% | 4 | 0.031 | 0.06% | 0 | 0.00% | CONVERTED: 2 tbsp × 18 g |
| Garlic | 12 g | 0.26% | 143 | 0.368 | 0.75% | 34 | 0.18% | CONVERTED: 4 cloves × 3 g |
| Pandan | 7 g | 0.15% | 13 | 0.020 | 0.04% | 8 | 0.02% | CONVERTED: 3–4 leaves × 2 g |
| Sugar | 4 g | 0.09% | 5 | 0.004 | 0.01% | 0 | 0.00% | CONVERTED: 1 tsp × 4 g |
| White Pepper | 2.3 g | 0.05% | 18 | 0.009 | 0.02% | 9 | 0.01% | CONVERTED: 1 tsp × 2.3 g |
| **Pot total** | **4662.8 g** | | **399 union** | **49.007** | | | | |

Punch-above-mass (voice% ÷ mass%): ginger **5.11×**, garlic 2.88×,
chicken 2.67×, scallion 1.92×, white pepper 0.40×, pandan 0.27×,
sugar 0.11×, water 0.08×, salt 0.08×.

### Findings

1. **Chicken IS the pot.** 84.50% of total voice; 89 unique molecules carry
   57.41% of all voice. The stock is chicken, molecularly — everything else
   is seasoning on that base.
2. **Ginger is the accent engine.** 1.29% of mass, 6.59% of voice, 122 unique
   molecules — the only ingredient besides chicken with >3% unique voice.
   Confirms the Dec 6 Hainan read (ginger is the first lever if a batch
   tastes flat) with weights behind it.
3. **Water is the carrier.** 64.34% of mass, 5.25% of voice, 0 unique
   molecules. Mass ≠ voice — the model's central lesson, visible in one row.
4. **Scallion contributes nothing unique.** 0 unique molecules (degenerate,
   as flagged Dec 6). Its 2.78% voice is entirely shared-core molecules: in
   weighted terms scallion reinforces the common core, it does not add a
   note. Its culinary role (fresh allium top note at serving) is not in the
   graph — the model cannot see it, and says so.
5. **Garlic is buried by mass.** 143 molecules but 0.26% mass → 0.75% voice;
   its 34 unique molecules carry only 0.18% of total voice. Garlic reads in
   the stock through its shared molecules (104 with ginger), not its uniques.
   Doubling the garlic would roughly double a still-small voice.
6. **Pandan is the OAV contrast case — the pilot's sharpest result.**
   Share-only says pandan is invisible: 8 unique molecules (including
   2-acetyl-1-pyrroline) at 0.15% mass = 0.012 total unique voice, ~130×
   quieter than ginger's 1.570. But 2-AP's OAV is 718–1080 (Li et al. 2025,
   from the gap-closure pilot) — by OAV, pandan is plausibly the loudest
   single aroma in the pot. Share-only and OAV give opposite answers for the
   same ingredient. The share-only model is a floor, not the answer; the OAV
   chase is what converts it. Any intensity claim about pandan from
   share-only alone would be wrong in the important direction.
7. **The common core is fragile to thin ingredients.** No molecule is in all
   9 pot ingredients (0). The top two by weight, CID 644104 and thiamine at
   0.998, are in 7 of 9 (absent only from pandan and white pepper). The
   12-molecule all-five core from the Dec 6 Hainan doc still holds for the
   five main ingredients; adding thin ingredients shrinks the common core to
   zero. Common-core size is a property of the ingredient set, not of the
   dish — report it with the set, never as a standalone number.
8. **White pepper and sugar are silent at these ratios.** White pepper's 9
   unique molecules carry 0.01% of voice; sugar has 0 unique molecules. At 1
   tsp in 4.6 kg, both are below the model's resolution — which matches their
   culinary role here (background seasoning, not accent).

### Eugene's 1:1000 illustration (formula, not data)

At a 1:1000 ratio (0.1% mass), a 250-molecule ingredient's voice is 0.25
against a 199-molecule rice at 99.9% mass (voice 198.8) — a voice share of
≈0.13%. Even the most molecule-rich ingredient disappears at 1:1000. This is
arithmetic on the model's formula using his stated ratio, not a measured
claim — but it is why the model exists: ratios, not presence, decide what
comes through.

## Pilot B — Heinz ketchup (US), reverse-engineered

Published label, in order (Kraft Heinz Salsify export + retailer listings;
phase2-ingredient-lists-sourced-2026-12-04.md). FDA label order = descending
weight — ordinal only, no amounts published, so no mass weights are computed
here; the reverse-engineering is union/uniqueness + label-order reasoning.

Label: Tomato Concentrate, Distilled Vinegar, High Fructose Corn Syrup, Corn
Syrup, Salt, Spice, Onion Powder, Natural Flavoring.

Mapped (native FlavorDB): Tomato 271 molecules, Vinegar 49, Salt 4, Onion
180. Mapped union: **345 molecules**.

| ingredient | label rank (by weight) | molecules | unique | % of union | role in the accent profile |
|---|---:|---:|---:|---:|---|
| Tomato (via Tomato Concentrate) | #1 | 271 | 137 | 39.7% unique | body + base accent |
| Onion (via Onion Powder) | #7 | 180 | 60 | 17.4% unique | savory accent engine |
| Vinegar (Distilled Vinegar) | #2 | 49 | 12 | 3.5% unique | bright top note |
| Salt | #5 | 4 | 0 | 0.0% | taste only, no aroma voice |

Core pairs: Tomato∩Onion **118**, Tomato∩Vinegar 35, Vinegar∩Onion 21.

### Highlights — what should be accented

- **Onion powder is the lever.** 60 unique molecules — the second-largest
  unique contribution — from the #7 ingredient by weight. A small increase
  in onion powder moves more unique molecules than any change except tomato
  itself. If a ketchup tastes flat, onion is where the graph points, not
  more tomato.
- **Vinegar is the brightness lever.** 12 unique molecules; Tomato∩Vinegar
  35 is a real pair, but vinegar's voice is small next to tomato/onion —
  the sharp top note sits on a savory base.
- **Tomato is the base, not the accent.** 137 unique molecules (39.7% of the
  union) — it defines the product; accenting it further is diminishing
  returns.

### The gap, reported with the highlights (not omitted)

- **Native view: 4 of 8 label positions are unmapped** — HFCS (#3 by
  weight), Corn Syrup (#4), Spice (#6), Natural Flavoring (#8). The #3 and
  #4 ingredients by weight contribute zero measured molecules.
- **With the supplemental layer (Dec 6 closure):** HFCS-55
  (fructose+glucose) and corn syrup (glucose+maltose) are now visible —
  union 345 → **347**, adding exactly 3 unique molecules (D-glucose,
  D-fructose, maltose). Closure converted a hole into a thin-but-present
  record.
- **The remaining gap is a dimension gap, not an entity gap.** Sugars and
  syrups are thin by nature (like salt); sweetness is a taste dimension,
  and the graph has no sweetness-intensity measure. The model still cannot
  quantify the sweet–sour balance that defines ketchup. Any accent
  recommendation from the graph alone would over-accent tomato/onion and
  miss sweetness entirely — the recommendation and the gap travel together.
- **Form-variant flags (queue candidates):** Tomato Concentrate vs fresh
  Tomato entity (concentration not modeled); Onion Powder vs Onion
  (dehydration loses volatiles, not modeled). Both are the same
  form-variant handling as the layers pilot's resolutions.

## Non-linearities (design constraints, same list as the coffee model)

1. **Cooking moves the weights.** Poaching leaches water-soluble volatiles
   into the stock and fat-soluble compounds into the rendered fat; heat
   destroys some volatiles and creates Maillard compounds the raw sets do
   not contain. The weighted profile is the pot at assembly; the heat layer
   (§8) models the move.
2. **Masking.** A dominant ingredient can suppress perception of a minor one
   out of proportion to mass (dark roast in coffee; chicken fat here).
3. **Perception is logarithmic**, not linear in mass fraction.
4. **Thin entities cap everything they touch** (salt 4, sugar 5, water 4
   molecules) — their voice is near-zero by construction, which is correct
   for aroma but says nothing about their taste role.
5. **Unit→gram conversions are estimates** (±10–20% on the small items).
   They do not change any dominance ranking in Pilot A — the gaps between
   ranks are 5–100×, far larger than conversion error — but they are flagged
   on every row they touch.

## Calibration & content

- **His palate is ground truth** (same loop as coffee): he cooks/tastes,
  rates richness per note, verdict feeds the curation layer — the model
  learns his richness, not just chemistry.
- **Content angle — "the ratio dial":** same recipe, different ratios,
  taste the shift. Hainan with ginger doubled; ketchup with onion powder
  stepped up. Each ratio step is a card, and each card is a test of the
  model.
- **Next build (open):** an engine command (`recipe accent`) that takes
  quantities, runs this computation, and prints the accent profile; OAV
  integration when OAV data lands per molecule; Recipe1M quantities as a
  second signal for typical ratios.

## Verification performed

- `flavor-system regression` — PASS (165 / 37 / 19 / 53) after this work;
  this pilot touches no DB (read-only).
- Pilot script reproduces the gate numbers independently (165/37/19/53)
  from the same IDs as regression.py.
- Pandan overlaps re-verified against the gap-closure pilot: Chicken∩Pandan
  1, Ginger∩Pandan 4, Rice∩Pandan 3 — all match.
- Heinz numbers recomputed from the live DB (native union 345; with
  supplemental HFCS/corn syrup 347); label order from the sourced Phase 2
  file, not recalled.

## Files

- `system/scripts/recipe_percentage_pilot.py` — the computation (re-runnable)
- `flavor-research/recipe-percentage-pilot-2026-12-06.md` — this file
- `flavor-research/layer-clustering-2026-12-06.md` §10 — the model in the design doc
