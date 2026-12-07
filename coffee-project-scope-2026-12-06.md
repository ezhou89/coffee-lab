# Coffee Project — Scope & Plan (2026-12-06)

Source: Eugene's call (voice, 2026-12-06) — coffee is niche enough to deserve its own mirror project rather than being bundled inside food/flavor. Food is expansive; niches get dissected into separate projects. This doc mirrors the flavor-system scope doc (`flavor-system-scope-and-plan-2026-12-04.md`) in structure and rigor, adapted to coffee's own dimensions.

**Status: SCOPING ONLY (2026-12-06). Nothing built yet. Every claim below is verified against a named source (DB query, paper, or dataset); gaps are flagged, not filled.**

## What it is
A Flavonomics-style coffee system that works **forwards and backwards from one data product**, mirroring the flavor system:
- **Forward:** explore pairings (coffee × food, coffee × coffee), generate brew concepts, Flavonomics-style charts for any coffee.
- **Backward:** reverse-engineer a cup — a roaster or café posts a bean + roast + brew method, the system dissects it and highlights the flavor elements.
- **Mimicry / bridging:** combine roast + extraction to make one coffee taste like another profile (e.g. make a dark roast drink like a light roast's brightness, or a cheap blend drink like a single origin).
- **Learning:** deep coffee science throughout — roast chemistry, extraction kinetics, origin chemistry.
- Content is a first-class output, not an afterthought.

## Why separate (Eugene's reasoning)
Coffee's dimensions — bean × roast × extraction — multiply into dozens of combinations on their own, with their own literature, their own measurement frames (bean volatiles vs cup chemistry), and their own audience (specialty coffee). Bundling it inside food/flavor would flatten exactly the distinctions that make it interesting. Same engine, same rigor, separate data namespace, separate story.

## The combinatorial matrix (coffee's own layers)
Three composable layers, same idea as the food project's cuisine × context × technique:
- **Bean:** species (Arabica, Robusta, Liberica) × origin (Ethiopia, Colombia, Brazil, Kenya, …) × varietal (Gesha, Bourbon, Typica, SL28, …) × processing (washed, natural, honey).
- **Roast:** green → very light → light → medium → dark (SCA roast-level scale, RL85/RL75/RL55/RL25).
- **Extraction:** espresso, pour over (V60/Chemex), French press, AeroPress, Moka, Turkish, cold brew.
- Example: 2 species × 4 roasts × 6 extractions = **48 cells** before origins/varietals are even counted. Each cell is a data point; each empty cell is a gap; each bridge across cells is an insight.

## Success criteria
1. A **working prototype Eugene can brew with** in his own kitchen (he already drinks specialty coffee — Center Coffee is his pick — so dogfood is real, not aspirational).
2. Something **polished enough to share publicly** — the content play. Coffee content has a large, knowledgeable audience that rewards precision.

## Audience
- **Dogfood first (Rick Rubin rule):** built for Eugene's palate. "If I don't like it, no one else will." He has a genuine specialty-coffee palate and a go-to shop, so his verdict is meaningful ground truth here.
- No need to scale to a billion people. Goal: resonate with others interested in this the way he is.

## Depth & science
- **Go as deep as possible to start** — full chemistry: volatiles, non-volatiles (chlorogenic acids, caffeine, trigonelline), mechanisms (Maillard, caramelization, Strecker), extraction kinetics (TDS, yield, solubles distribution). Curate/cut later so the story doesn't lose the plot.
- Flavonomics-style charts for any coffee, backed by the underlying chemistry.
- No invented OAV numbers (standing rule from the Parmesan work). Where papers report odor intensity / OAV, use it; where they don't, say so.

## The core lens: "Why is this delicious?"
- Every breakdown — a roaster's single-origin pour over or a gas-station dark roast — answers **why is this delicious**, with the graph showing the answer.
- **Dual lens on every visual (mirroring the flavor system):**
  1. Objective: why it's delicious (science/pairing view).
  2. Subjective: "if you like X you might love this / if you hate XYZ you'll hate this" — taste is a subjective POV, and his voice is built in.

## Data storytelling standard
- The **so-what comes first**. In a single snapshot the viewer must understand why it matters / what he's telling them.
- No fantastical data visualizations without a so-what. No slop.
- Coffee gives a natural story engine the food project doesn't: **same bean, different roast** and **same roast, different extraction** are controlled experiments a viewer can taste at home.

## Output format
- **Polished visuals he'd post** — screen-first; the same visual doubles as his brew reference.
- Print version deferred (only if a real need shows up).

## Recipe generation mode (coffee version)
- **Target-flavor bridge:** pick a loved target profile (his example pattern: a coffee he loves), and the system suggests roast/extraction swaps to push a different bean toward it — science + his like/dislike filter visible.

## Blend model — percentage-weighted profiles (Eugene's call, 2026-12-06)
The Philz angle: proprietary blends are named, repeatable percentage recipes. The model treats a blend as a percentage-weighted combination of its component beans:
- **Profile:** each component contributes its molecule profile scaled by its percentage; the blend's predicted profile is the weighted sum. Dialing a bean up raises its signature molecules' share — percentages are the dials, not decoration.
- **Intensity:** percentage alone does not give intensity. Intensity comes from OAV — molecule concentration × percentage ÷ odor threshold. Where papers report concentrations/OAV, use them; where they don't, say so and label the prediction as share-only (relative contribution, not absolute intensity).
- **Richness (his framing):** what matters is bringing out each flavor's richness — modeled as breadth + balance of high-OAV molecules across notes, not just which flavors are present. A blend can contain a note and still bury it.
- **Honest non-linearities (design constraints, not footnotes):** (1) extraction is not linear — different roasts extract at different rates, so a 50/50 blend does not extract like the average of its singles; (2) roast masking — dark-roast compounds can dominate perception out of proportion to percentage; (3) perception is logarithmic, not linear in percentage; (4) per-bean molecule data is thin today (Arabica 11 molecules native) — paper-sourced bean profiles must land before percentages mean anything.
- **Calibration loop:** his palate is ground truth. He brews the blend, rates richness per note, and that verdict feeds back as curation signal (same keep/kill pattern as the flavor graph) — the model learns his richness, not just chemistry.
- **Content angle:** "the blend dial" — same beans, different percentages, taste the shift. Each percentage step is a card.
- Status: design only, part of scoping; builds on his "go".

## Data availability — verdicts per dimension (verified 2026-12-06)

### (a) Bean types — VERDICT: closable from papers; FlavorDB native data is thin
- **FlavorDB native (queried 2026-12-06):** `Coffee` (id 46) = 269 molecules; `Arabica coffee` (id 419) = 11 molecules; `Coffee mocha` = 2. **No Robusta entity, no Liberica entity, no origin entities, no varietal entities.**
- **Data quirk (verified):** Coffee ∩ Arabica coffee = only 10 shared molecules; 259 of Coffee's 269 molecules are NOT in Arabica coffee. FlavorDB's "Arabica coffee" is a thin, near-disjoint entry — it does not behave like a subset of "Coffee". Treat as a data gap, not as a species profile.
- **Papers (strong):**
  - Arabica vs Robusta volatiles, green + roasted, 19 Arabica + 14 Robusta samples, marker compounds for species AND origin — *Food Sci Technol Int* 2020, 29(10):1319–1330 (PMC7492344, open access, supplementary material exists).
  - Philippine Arabica vs Robusta metabolomics, 47 prominent compounds, PCA classification — PubMed 32517906.
  - Single-bean SPME-GC-MS, 25 batches from 13 countries, 50 volatiles, origin classification 99.5% (LDA) — Fisk et al., *Food Research* 2018, 108:628–640 (PMC5960070).
  - Stored Arabica vs Robusta, sensory + headspace-GC, 18 months — *Food Chemistry* 1992 (paywalled abstract only; usable for direction, not numbers).
- **Varietals (Gesha, Bourbon, Typica, SL28): THIN — not verified.** Literature is at species/origin level; single-varietal chemistry exists in scattered papers but no verified dataset was found in this scoping pass. Flagged as a literature-sweep task, not assumed.
- **Origins: closable.** Multiple papers classify origin from volatiles (see above); origin is a data dimension, not a gap.

### (b) Roast levels — VERDICT: closable from papers; FlavorDB has NO roast-level entities
- **FlavorDB native:** no green/light/medium/dark roast entities of any kind (queried 2026-12-06). Roast is entirely absent from the native graph.
- **Papers (strong, open access):**
  - Four SCA roast levels (RL85 very light, RL75 light, RL55 medium, RL25 extremely dark), 74 compounds by SPME-GC-MS/GC-O, 25 aroma-active, odor intensities per level — *Molecules* 2024, 29(19):4723 (CC BY, PMC11477549). **This is the anchor paper for the roast dimension.**
  - Commercial light/medium/dark Arabica, HS-SPME-GC-MS, 20 volatiles semi-quantified — *Food Sci Nutr* 2022, 10:2408–2425.
  - Liberica light/medium/dark, 130 volatiles, 59 significantly different by roast — *Food Research* 2024, 8(3):43–53.
- **Note:** roast is the heat layer in miniature — green bean → dark roast is a heat transformation with measured molecule changes. The coffee project is the natural pilot for the flavor project's cooked/heat layer.

### (c) Extraction techniques — VERDICT: closable from papers; FlavorDB has NO extraction entities
- **FlavorDB native:** no espresso / pour over / French press / cold brew entities (queried 2026-12-06). Extraction is entirely absent from the native graph.
- **Papers (strong):**
  - Four methods (cold brew, espresso, French press, AeroPress) on specialty coffees, HS-SPME/GC-MS aroma profiles + sensory (SCA protocol) — *Foods* 2023, 12(22):4125 (open access).
  - Five methods (espresso, V60, siphon, French press, traditional), volatiles + antioxidants + caffeine — *Food Sci Technol* Campinas 2022, 42:e47022 (open access). Espresso: fewest aromatic volatiles, most antioxidants/caffeine; French press: most volatiles.
  - Eight methods (3 espresso, Moka, French press, V60, cold brew, AeroPress), 15 chlorogenic acids quantified, TDS/pH/viscosity — Angeloni et al., *Food Research International* 2019 (DOI 10.1016/j.foodres.2018.10.022).
  - Roast × method interaction (Moka, Turkish, V60, Chemex, Clever, French press, AeroPress, Pure Brew), furanic compounds + acrylamide — Santanatoglia et al., *Food Research International* 2026, 242:119964 (CC BY).
- **Measurement-frame warning (design constraint):** bean/roast papers measure headspace volatiles of grounds; extraction papers measure cup chemistry (TDS, chlorogenic acids, caffeine, cup headspace). These are different frames — the graph must tag molecules by frame (bean vs cup) and never merge them silently. Extraction changes *which* molecules reach the cup and in what concentration; it does not create the bean's molecules.

### Data sources summary
| Dimension | FlavorDB native | Papers | FooDB |
|---|---|---|---|
| Bean (species/origin) | Thin (Coffee 269; Arabica 11; no Robusta) | Strong, closable | **Blocked from this VM** (foodb.ca connection failure, re-verified 2026-12-06; bulk JSON dump is the retry path) |
| Roast | Absent | Strong, closable (anchor: Molecules 2024) | Blocked (same) |
| Extraction | Absent | Strong, closable | Blocked (same) |

## Data sources & licenses
- Same as the flavor system: NC-licensed datasets (FlavorDB CC BY-NC-SA 3.0, FooDB CC BY-NC 4.0, Recipe1M research-only) — research-first; permission later only if commercializing (he doesn't expect to).
- Published GC-MS / GC-O papers (cited above; CC BY where noted, otherwise cite-and-extract-numbers — never reproduce full tables as images without checking license).
- Roaster/café published brew recipes (same rules as chef accounts: full recipe recoverable, credit + link back, no reproduction).

## Explicitly out of scope (for now)
- **No preference tracking / learning.** One-off creations each time; high volume for content and interest. Revisit only if he asks. (His keep/kill curation as a training signal, approved 2026-12-06 for the flavor graph, applies to the coffee graph the same way once it exists — curation decisions only.)
- Print/kitchen-sheet format (deferred, not killed).
- Green-coffee sourcing / buying advice (no commerce claims).

## Work already done (pre-scoping, verified 2026-12-06)
- Coffee baseline (native FlavorDB, verified by DB query): Coffee 269 molecules; top overlaps Tea 132, Cocoa 125, Beer 120, Potato 105, Peanut 105, Tomato 95. Coffee ∩ Cocoa 125 is the mocha — a real, famous pairing already visible in the graph.
- FooDB access re-verified BLOCKED from this VM (curl to foodb.ca: connection failure, HTTP 000, 15s timeout).

## Infrastructure (proposed, mirrors flavor system)
- **Build:** on Lloyd's VM in `~/workspace/flavor-research/coffee/` (new directory; flavor system stays untouched). Python (uv) for data/graph/scoring. Data as local files (SQLite) first — no server.
- **Architecture: mirror, not fork.** Share the engine code (pairing engine, chart generator, regression-gate pattern, source-tagging, supplemental-layer versioning) with the flavor system; keep a **separate coffee data namespace** (`coffee.sqlite` + coffee supplemental layer) so coffee facts never leak into food facts and vice versa. Engine fixes propagate; data stays separate.
- **Regression gate (coffee baseline, native-only):** Coffee 269 molecules / ∩Tea 132 / ∩Cocoa 125 — must reproduce exactly after every build, same pattern as the Parmesan gate.
- **Deploy, phased (same as flavor):** (1) No deploy — visuals generated locally, delivered in chat; NC data stays local/research-only. (2) Muse Space (phone-openable web page, screen-first) once the prototype earns it. (3) Railway API + Postgres (Downfor pattern) only if it needs to be always-on or multi-user.
- **Test:** Lloyd's loop = regression vs the coffee baseline + cross-checks against source papers. Eugene's loop = brewing it himself ("does the math hold?"); verdict feeds the visual's subjective layer, not a preference model.

## Determinism & anti-hallucination (mirrors flavor system)
- **Deterministic core:** all pairing claims come from database lookups + graph math computed by code — same inputs, same outputs, reproducible. The LLM narrates and curates; it never invents molecules, counts, or OAV values.
- **Traceability:** every molecule traces to a FlavorDB entity ID + PubChem CID, or to a named paper (table/figure) + PubChem CID; every chart carries source links.
- **Source-tagging (extends the gap-closure rule):** every coffee fact is tagged by source AND by measurement frame (bean vs cup) AND by dimension (bean/roast/extraction). A roast-level molecule set from Molecules 2024 is never presented as if it were FlavorDB native data.
- **Reverse-engineering a cup:** parse bean + roast + method → map each to a coffee entity (exact match, or explicitly flagged unmapped — never silently guessed) → compute overlaps from the graph. Unmapped dimensions are reported as gaps, not filled in.
- **Generation:** graph traversal with explicit, inspectable scoring rules, not free-form invention.
- **Validation:** coffee baseline as regression gate; counts cross-checked vs source papers; estimates labelled. Eugene's palate is the ground truth for taste claims.

## First test set (proposed — Eugene's picks pending)
Designed as controlled experiments, classics first, weird later:
- **Phase 1 — roast ladder (same bean, different roast):** Arabica, light vs medium vs dark — data exists verbatim in Molecules 2024 (RL75/RL55/RL25). Question: which molecules appear, which disappear, which peak at medium?
- **Phase 2 — extraction ladder (same roast, different extraction):** medium roast × espresso / pour over (V60) / French press / cold brew — data exists in Angeloni 2019 and Foods 2023. Question: what survives into the cup per method, and what does each method lose?
- **Phase 3 — species contrast (same roast, different bean):** Arabica vs Robusta, medium roast — data exists in PMC7492344. Question: which marker compounds separate them, and do the separations survive brewing?
- **Phase 4 — pairing (dogfood):** coffee × food pairings from the verified overlaps — Coffee ∩ Cocoa 125 (mocha, the classic), Coffee ∩ Peanut 105, Coffee ∩ Tomato 95 (the weird one, for later).

## Still open (not decided)
- Build approval (this doc is scoping only — build starts on his "go").
- Content format mix: chart carousels vs experiment series vs both; who brews/tests on camera.
- Varietal-level chemistry: literature sweep needed before varietals enter the matrix as data (currently origin/species only).
- GitHub repo: SEPARATE repo for Coffee Lab (Eugene's call 2026-12-06) once GitHub access is reconnected — same mirror logic as the data; flavor stays in its own repo.
- Cross-project bridges: coffee × food pairings live in BOTH graphs (Coffee ∩ Cocoa 125 is a food fact and a coffee fact) — decide which graph owns the bridge record, or duplicate with shared provenance.

## Candidate niche spin-outs (for Eugene to consider after coffee)
Same test as coffee: a niche earns its own project when it has (a) its own dimensions that multiply, (b) its own literature, (c) its own audience, and (d) a real dogfood angle for him.
1. **Tea** — richest native data in the graph (Tea 391 molecules, Black Tea 85, Green Tea 35); dimensions leaf × oxidation × water temperature × steep time; the mirror-image of coffee, and Coffee ∩ Tea is already the #1 overlap (132).
2. **Chocolate / Cacao** — Cocoa 294 molecules native, Coffee ∩ Cocoa 125 already verified; dimensions bean origin × fermentation × roast × conching; bean-to-bar is a specialty world the same shape as specialty coffee.
3. **Wine** — White Wine 225, Red Wine 167, Wine 155 native; dimensions grape × terroir × vinification × age; the deepest existing literature of any candidate, and the pairing canon (food × wine) is the original flavor-pairing problem.
4. **Cheese** — Cheddar 148, Cheese 117 native; dimensions milk × culture × aging × rind; affineur culture mirrors roaster culture, and cheese is the strongest pairing partner in the original Flavonomics work (Parmesan was the starting point).
5. **Bread / Baking** — Bread 129 native; dimensions grain × fermentation (sourdough cultures) × bake; fermentation chemistry overlaps the flavor graph's gaps (and the heat layer), and sourdough has the same obsessive home-practitioner audience as coffee.
- **Honorable mention — Beer** (263 molecules native, Coffee ∩ Beer 120): rich data and a natural coffee crossover (coffee stouts), but brewing is harder to dogfood at home than the five above.
- **Not recommended as a spin-out — Whiskey:** no FlavorDB entity found (queried 2026-12-06); the data would be almost entirely paper-sourced from zero, so it fails the "native foothold" test. Revisit only if a dataset appears.
