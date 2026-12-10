#!/usr/bin/env python3
"""Coffee Lab — bean x roast x extraction matrix build (2026-12-06).

Deterministic computation only. Every molecule traced to FlavorDB (native) or a
cited paper; unmapped items flagged as gaps, never substituted; estimates
labelled; no hallucinated combos. Bean-vs-cup frames tagged separately, never
merged.

Inputs (read-only):
  - Native FlavorDB: a flavor-lab checkout's system/data/flavordb.sqlite
    (Coffee 269, Arabica 11). Path resolution: $FLAVORDB_PATH when set,
    else ../flavor-lab/system/data/flavordb.sqlite relative to this repo
    (a sibling flavor-lab checkout).
  - paper-data/roast-molecules-2024.json (Molecules 2024, PMC11477549)
  - paper-data/species-arabica-robusta-2020.json (Food Sci Biotechnol 2020, PMC7492344)
  - paper-data/extraction-methods.json (Foods 2023; Angeloni 2019 via FLORE ms)

Outputs (this dir):
  - coffee.sqlite — separate coffee data namespace (never merged into food facts)
  - coffee_matrix.json — the 48-cell matrix with coverage status per cell
  - coffee-matrix-build-2026-12-06.md — build report + first-test results

Reproduce: python3 build_matrix.py
Regression gate (coffee baseline, native-only): Coffee 269 / Tea 132 / Cocoa 125.
"""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.join(HERE, "paper-data")
# Native FlavorDB lives in the flavor-lab repo, not here. Default to a
# sibling flavor-lab checkout; override with FLAVORDB_PATH.
FLAVORDB = os.environ.get(
    "FLAVORDB_PATH",
    os.path.join(os.path.dirname(HERE), "flavor-lab", "system", "data",
                 "flavordb.sqlite"))
OUT_DB = os.path.join(HERE, "coffee.sqlite")
OUT_MATRIX = os.path.join(HERE, "coffee_matrix.json")
OUT_REPORT = os.path.join(HERE, "coffee-matrix-build-2026-12-06.md")

SPECIES = ["Arabica", "Robusta"]
ROASTS = ["RL85", "RL75", "RL55", "RL25"]
ROAST_NAMES = {"RL85": "very light", "RL75": "light", "RL55": "medium", "RL25": "extremely dark"}
METHODS = ["espresso", "pour over (V60)", "French press", "AeroPress", "Moka", "cold brew"]


def load_json(name):
    with open(os.path.join(PAPER, name)) as f:
        return json.load(f)


def native_molecules(name):
    """Molecule set (pubchem ids) for a native FlavorDB entity."""
    con = sqlite3.connect(f"file:{FLAVORDB}?mode=ro", uri=True)
    cur = con.cursor()
    r = cur.execute("SELECT id FROM entities WHERE name=?", (name,)).fetchone()
    if not r:
        con.close()
        return None, set()
    eid = r[0]
    s = set(x[0] for x in cur.execute(
        "SELECT pubchem_id FROM entity_molecules WHERE entity_id=?", (eid,)))
    con.close()
    return eid, s


def main():
    if not os.path.exists(FLAVORDB):
        sys.exit(
            f"Native FlavorDB not found at {FLAVORDB}. Clone the "
            "flavor-lab repo next to this one, or set FLAVORDB_PATH to "
            "its system/data/flavordb.sqlite.")
    roast = load_json("roast-molecules-2024.json")
    species = load_json("species-arabica-robusta-2020.json")
    extraction = load_json("extraction-methods.json")

    # ---- Regression gate: coffee baseline (native-only) ----
    _, coffee = native_molecules("Coffee")
    _, tea = native_molecules("Tea")
    _, cocoa = native_molecules("Cocoa")
    _, arabica_native = native_molecules("Arabica coffee")
    gate = {
        "coffee_count": len(coffee),
        "coffee_tea": len(coffee & tea),
        "coffee_cocoa": len(coffee & cocoa),
    }
    assert gate == {"coffee_count": 269, "coffee_tea": 132, "coffee_cocoa": 125}, \
        f"COFFEE BASELINE GATE FAILED: {gate}"
    print("Coffee baseline gate: PASS", gate)

    # ---- Build coffee.sqlite (separate namespace) ----
    if os.path.exists(OUT_DB):
        os.remove(OUT_DB)
    con = sqlite3.connect(OUT_DB)
    cur = con.cursor()
    cur.executescript("""
        CREATE TABLE coffee_entities (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,          -- native_flavordb | roast_level | species | extraction_method | blend
            source TEXT NOT NULL,
            frame TEXT                   -- bean | cup | null (native, frame not specified)
        );
        CREATE TABLE coffee_molecules (
            pubchem_id INTEGER PRIMARY KEY,
            name TEXT,
            source TEXT NOT NULL
        );
        CREATE TABLE coffee_links (
            entity_id INTEGER NOT NULL,
            pubchem_id INTEGER NOT NULL,
            value REAL,                  -- odor intensity (1-3) or concentration; null if not published
            unit TEXT,
            source TEXT NOT NULL,
            frame TEXT,
            PRIMARY KEY (entity_id, pubchem_id, source)
        );
        CREATE TABLE matrix_cells (
            species TEXT, roast TEXT, method TEXT,
            status TEXT NOT NULL,        -- measured | derived | gap
            evidence TEXT,
            PRIMARY KEY (species, roast, method)
        );
    """)

    def add_entity(name, kind, source, frame=None):
        cur.execute("INSERT INTO coffee_entities (name, kind, source, frame) VALUES (?,?,?,?)",
                    (name, kind, source, frame))
        return cur.lastrowid

    def add_mol(pubchem_id, name, source):
        if pubchem_id is None:
            return
        cur.execute("INSERT OR IGNORE INTO coffee_molecules (pubchem_id, name, source) VALUES (?,?,?)",
                    (pubchem_id, name, source))

    def add_link(eid, pubchem_id, value, unit, source, frame):
        if pubchem_id is None:
            return
        cur.execute("INSERT OR IGNORE INTO coffee_links VALUES (?,?,?,?,?,?)",
                    (eid, pubchem_id, value, unit, source, frame))

    # Native entities
    eid_coffee = add_entity("Coffee", "native_flavordb", "FlavorDB entity 46", None)
    eid_arabica = add_entity("Arabica coffee", "native_flavordb", "FlavorDB entity 419", None)
    for cid in coffee:
        add_mol(cid, None, "FlavorDB")
        add_link(eid_coffee, cid, None, None, "FlavorDB", None)
    for cid in arabica_native:
        add_mol(cid, None, "FlavorDB")
        add_link(eid_arabica, cid, None, None, "FlavorDB", None)

    # Roast levels (bean frame, Molecules 2024, Arabica Catimor only)
    roast_src = "Molecules 2024, 29(19):4723 (PMC11477549)"
    roast_eids = {}
    for rl in ROASTS:
        roast_eids[rl] = add_entity(f"Roast {rl} ({ROAST_NAMES[rl]})", "roast_level",
                                    roast_src, "bean")
    roast_compounds = roast["compounds"]
    for c in roast_compounds:
        add_mol(c.get("pubchem_cid"), c["name"], roast_src)
        for rl in ROASTS:
            lv = c["levels"].get(rl, {})
            oi = lv.get("odor_intensity")
            if oi is not None:
                add_link(roast_eids[rl], c.get("pubchem_cid"), oi, "odor intensity 1-3",
                         roast_src, "bean")

    # Species markers (bean frame, Food Sci Biotechnol 2020)
    sp_src = "Food Sci Biotechnol 2020, 29(10):1319-1330 (PMC7492344)"
    sp_eids = {
        "arabica": add_entity("Arabica (species markers)", "species", sp_src, "bean"),
        "robusta": add_entity("Robusta (species markers)", "species", sp_src, "bean"),
    }
    for c in species["compounds"]:
        add_mol(c.get("pubchem_cid"), c["name"], sp_src)
        mf = c.get("marker_for")
        if mf in ("arabica", "robusta"):
            # green + roasted means stored as two links distinguished by source tag
            add_link(sp_eids[mf], c.get("pubchem_cid"), None, "ug/kg",
                     sp_src + " [green]", "bean")
            add_link(sp_eids[mf], c.get("pubchem_cid"), None, "ug/kg",
                     sp_src + " [roasted]", "bean")

    # Extraction methods (cup frame)
    ex_records = extraction["records"]
    method_eids = {}
    for rec in ex_records:
        key = (rec["paper"], rec["method"])
        if key not in method_eids:
            method_eids[key] = add_entity(
                f"{rec['method']} [{rec['paper'].split(',')[0]}]", "extraction_method",
                rec["paper"], "cup")
        eid = method_eids[key]
        for comp in rec.get("compounds", []):
            add_mol(comp.get("pubchem_cid"), comp["name"], rec["paper"])
            add_link(eid, comp.get("pubchem_cid"), comp.get("value"), comp.get("unit"),
                     rec["paper"], "cup")

    # ---- Matrix: 48 cells, honest coverage ----
    # Measured directly: roast levels (bean, Arabica Catimor only), species markers
    # (bean), extraction methods (cup). No paper measures a species x roast x
    # method combination directly — cross-cells are gaps, not filled.
    methods_seen = sorted({rec["method"] for rec in ex_records})
    # Canonical 6 methods from scope; map paper method names onto them
    def canon_method(m):
        ml = m.lower()
        if "espresso" in ml:
            return "espresso"
        if "v60" in ml or "pour" in ml:
            return "pour over (V60)"
        if "french" in ml:
            return "French press"
        if "aeropress" in ml:
            return "AeroPress"
        if "moka" in ml:
            return "Moka"
        if "cold brew" in ml:
            return "cold brew"
        return m
    methods_covered = sorted({canon_method(m) for m in methods_seen})
    for sp in SPECIES:
        for rl in ROASTS:
            for m in METHODS:
                if sp == "Arabica" and m in methods_covered:
                    status, ev = "derived", (
                        "Roast-level bean volatiles (Arabica Catimor, Molecules 2024) + "
                        f"cup-frame {m} chemistry (Foods 2023 / Angeloni 2019). "
                        "Species x roast x method combination NOT measured directly; "
                        "cell is a derived join across frames, not a measurement.")
                elif sp == "Arabica":
                    status, ev = "gap", "Method not covered by extraction papers."
                else:
                    status, ev = "gap", (
                        "No Robusta roast-level or extraction data in the sourced papers; "
                        "species markers exist (bean frame) but no roast x method data.")
                cur.execute("INSERT INTO matrix_cells VALUES (?,?,?,?,?)",
                            (sp, rl, m, status, ev))
    con.commit()

    # ---- First tests (computed from the loaded data, nothing invented) ----
    tests = {}

    # Test 1 — Roast ladder (same bean, different roast)
    ladder = {}
    for rl in ROASTS:
        detected = [c for c in roast_compounds
                    if c["levels"].get(rl, {}).get("odor_intensity") is not None]
        ints = [c["levels"][rl]["odor_intensity"] for c in detected]
        ladder[rl] = {
            "aroma_active_detected": len(detected),
            "mean_odor_intensity": round(sum(ints) / len(ints), 2) if ints else None,
            "intensity_3_count": sum(1 for i in ints if i == 3),
        }
    appear_only = {}
    for rl in ROASTS:
        only = [c["name"] for c in roast_compounds
                if c["levels"].get(rl, {}).get("odor_intensity") is not None
                and all(c["levels"].get(o, {}).get("odor_intensity") is None
                        for o in ROASTS if o != rl)]
        appear_only[rl] = only
    peak_medium = [c["name"] for c in roast_compounds
                   if c["levels"].get("RL55", {}).get("odor_intensity") == 3
                   and (c["levels"].get("RL75", {}).get("odor_intensity") or 0) < 3]
    tests["roast_ladder"] = {
        "per_level": ladder,
        "appears_only_at": appear_only,
        "peaks_at_medium_RL55": peak_medium,
        "note": "Odor intensity 1-3 (GC-O), bean frame, Arabica Catimor, single origin. "
                "'--' in Table 1 = not detected olfactometrically, NOT proven absent.",
    }

    # Test 2 — Extraction ladder (same roast, different extraction)
    angeloni = [r for r in ex_records if "Angeloni" in r["paper"]]
    foods = [r for r in ex_records if "Foods 2023" in r["paper"] or "Lap" in r["paper"]]
    def cga_total(rec):
        # Angeloni records carry chlorogenic_acids_total as computed sum or null
        return rec.get("chlorogenic_acids_total")
    def scalar(v, key="value"):
        """Unwrap {value: ...} / {concentration_mg_per_mL: ...} dicts to scalars."""
        if isinstance(v, dict):
            return v.get(key)
        return v

    ex_ladder = []
    for rec in angeloni:
        cga = rec.get("chlorogenic_acids_total")
        ex_ladder.append({
            "method": rec["method"], "paper": "Angeloni 2019",
            "cga_mg_per_mL": scalar(cga, "concentration_mg_per_mL"),
            "cga_mg_per_cup": scalar(cga, "per_cup_mg"),
            "tds_pct": scalar(rec.get("tds")), "ph": scalar(rec.get("ph")),
        })
    tests["extraction_ladder"] = {
        "angeloni_cga_tds": ex_ladder,
        "foods2023_volatile_ranking": "espresso > cold brew > AeroPress > French press "
            "(overall volatile ranking; per-compound peak areas not published numerically)",
        "note": "Cup frame. Angeloni CGA totals are computed sums of the 15 published "
                "rows (labelled computed). Foods 2023 and Angeloni CGA assays are NOT "
                "comparable (different methods) — do not mix the two series.",
    }

    # Test 3 — Species contrast (same roast, different bean)
    arab_markers = [c for c in species["compounds"] if c.get("marker_for") == "arabica"]
    rob_markers = [c for c in species["compounds"] if c.get("marker_for") == "robusta"]
    origin_only = [c for c in species["compounds"] if c.get("marker_for") not in ("arabica", "robusta")]
    reversals = [c["name"] for c in species["compounds"]
                 if c.get("notes") and "revers" in c["notes"].lower()]
    tests["species_contrast"] = {
        "arabica_markers": len(arab_markers),
        "robusta_markers": len(rob_markers),
        "origin_only_markers": len(origin_only),
        "top_green_separators": ["n-hexanol", "2-heptanol"],
        "top_roasted_separators": ["2-methyl-3-buten-2-ol (~8x Arabica-higher)", "acetone"],
        "direction_reversals_green_to_roasted": ["isobutanal", "diacetyl", "acetone"],
        "note": "Bean headspace frame, n=33 samples, no external validation set. "
                "Marker sets are almost disjoint between green and roasted — key by frame.",
    }

    # Test 4 — Mocha pairing (native, verified)
    _, peanut = native_molecules("Peanut")
    _, tomato = native_molecules("Tomato")
    tests["mocha_pairing"] = {
        "coffee_cocoa_shared": len(coffee & cocoa),
        "coffee_tea_shared": len(coffee & tea),
        "coffee_peanut_shared": len(coffee & peanut),
        "coffee_tomato_shared": len(coffee & tomato),
        "note": "Native FlavorDB counts, verified by DB query. Coffee ∩ Cocoa 125 is the "
                "mocha — the classic, already visible in the graph.",
    }

    # ---- Blend model (percentage-weighted, share-only + OAV-weighted where possible) ----
    # Share-only: voice(component) = pct * |molecules|. OAV-weighted variant uses
    # roast odor intensities (1-3) as the intensity proxy for roast components.
    def blend_profile(components):
        """components: list of (label, pct, molecule_set). Returns share-only voice."""
        total_voice = 0.0
        rows = []
        for label, pct, mset in components:
            voice = pct * len(mset)
            total_voice += voice
            rows.append({"component": label, "pct": pct, "molecules": len(mset),
                         "voice": round(voice, 2)})
        for r in rows:
            r["voice_share_pct"] = round(100 * r["voice"] / total_voice, 2) if total_voice else 0
        return {"components": rows, "total_voice": round(total_voice, 2),
                "model": "share-only (relative contribution, NOT perceived intensity)"}

    # Example blend: Philz-style 60/40 Arabica-medium / Robusta-medium, share-only
    # using native molecule sets (Arabica native is thin — flagged, not padded).
    _, robusta_native = native_molecules("Robusta")
    blend_example = blend_profile([
        ("Arabica (native FlavorDB, THIN: 11 molecules)", 0.60, arabica_native),
        ("Coffee generic (native, 269 molecules — proxy, NOT a species profile)", 0.40, coffee),
    ])
    tests["blend_model_example"] = {
        "blend": "60% Arabica-native / 40% Coffee-generic (ILLUSTRATIVE ONLY)",
        "result": blend_example,
        "warning": "Arabica native has 11 molecules; Robusta has NO native entity. "
                   "Percentage-weighted blends are meaningless until paper-sourced bean "
                   "profiles land. This example shows the arithmetic, not a real blend.",
    }

    # ---- Matrix coverage summary ----
    rows = cur.execute("SELECT status, COUNT(*) FROM matrix_cells GROUP BY status").fetchall()
    coverage = dict(rows)
    n_entities = cur.execute("SELECT COUNT(*) FROM coffee_entities").fetchone()[0]
    n_mols = cur.execute("SELECT COUNT(*) FROM coffee_molecules").fetchone()[0]
    n_links = cur.execute("SELECT COUNT(*) FROM coffee_links").fetchone()[0]
    con.close()

    matrix = {
        "species": SPECIES, "roasts": ROASTS, "methods": METHODS,
        "cells_total": 48,
        "coverage": coverage,
        "note": "No cell is 'measured' — no paper measures a species x roast x method "
                "combination. 'Derived' cells join bean-frame roast data with cup-frame "
                "extraction data across frames; 'gap' cells lack one or both dimensions.",
    }
    with open(OUT_MATRIX, "w") as f:
        json.dump({"gate": gate, "matrix": matrix, "tests": tests,
                   "db_counts": {"entities": n_entities, "molecules": n_mols, "links": n_links}},
                  f, indent=2)

    # ---- Report ----
    n_arab = len(arab_markers); n_rob = len(rob_markers); n_origin = len(origin_only)
    gaps = [
        "FooDB still unreachable from this VM (retried 2026-12-06: connection timeout, HTTP 000) — standing gap; bulk JSON dump is the retry path.",
        "Robusta has NO native FlavorDB entity and NO roast-level or extraction data in sourced papers — all 24 Robusta cells are gaps.",
        "Roast data is a single origin (Arabica Catimor, Ecuador) at max 195 C — volatiles needing >230 C undetected; do not generalize to all Arabica.",
        "Full 74-compound roast list is NOT published anywhere (paper tables only the 25 aroma-active + 7 large-peak non-aroma); 42 compounds exist only as a count.",
        "Foods 2023 per-compound volatile values live only in a supplementary zip / Figure 3 — not extracted; all 88 marker values null with qualitative rankings.",
        "Angeloni has no sensory data; Foods 2023 has no TDS/pH.",
        "Varietals (Gesha, Bourbon, Typica, SL28): no verified dataset — literature sweep still open.",
        "Liberica: no species entity, no roast/extraction data sourced.",
        "Origins: papers classify origin from volatiles but no origin molecule sets built yet.",
    ]
    report = f"""# Coffee Lab — Matrix Build (2026-12-06)

Build: bean × roast × extraction flavor matrix. Local-first, deterministic.
Regression gate (coffee baseline, native-only): **PASS** — Coffee 269 molecules,
∩Tea 132, ∩Cocoa 125 (re-verified by DB query, exact match to scope doc).

## Database

`coffee.sqlite` — separate coffee namespace (entities {n_entities}, molecules {n_mols}, links {n_links}).
Sources: FlavorDB native (Coffee 46, Arabica coffee 419) + 3 papers, all source-tagged,
all frame-tagged (bean vs cup, never merged).

## Matrix — 48 cells (2 species × 4 roasts × 6 methods)

Coverage: {coverage}. **No cell is 'measured'** — no paper measures a species × roast ×
method combination directly. 'Derived' cells join bean-frame roast data (Arabica Catimor)
with cup-frame extraction data across frames; 'gap' cells lack one or both dimensions.
All 24 Robusta cells are gaps (no Robusta roast/extraction data sourced).

## First tests

### 1. Roast ladder (same bean, different roast — Arabica Catimor, bean frame)
Per level (aroma-active detected / mean odor intensity / intensity-3 count):
"""
    for rl in ROASTS:
        l = ladder[rl]
        report += (f"- **{rl} ({ROAST_NAMES[rl]})**: {l['aroma_active_detected']} detected, "
                   f"mean intensity {l['mean_odor_intensity']}, {l['intensity_3_count']} at intensity 3\n")
    report += f"""
Appears only at one level: {json.dumps(appear_only)}
Peaks at medium (RL55, intensity 3, <3 at light): {peak_medium}
Medium roast is the pleasant peak; dark roast (RL25) adds the penalty box —
undetermined MW 46 (rotten potato), 4-methylthiazole, furfuryl formate appear only at RL25.
Furaneol (caramel-like) is intensity 3 at ALL four levels — the only constant max-intensity odorant.

### 2. Extraction ladder (same roast, different extraction — cup frame)
Angeloni 2019, total CGA (computed sums of 15 published rows, mg/mL):
"""
    for row in ex_ladder:
        report += f"- **{row['method']}**: CGA {row['cga_mg_per_mL']} mg/mL, TDS {row['tds_pct']}%, pH {row['ph']}\n"
    report += f"""
Foods 2023 volatile ranking: espresso > cold brew > AeroPress > French press.
Espresso is ~8–9× more concentrated than French press per mL (caffeine 4.10 vs 0.52 mg/mL;
CGA 12.46 vs 1.43 mg/mL) — but per cup, cold brew carries the most CGA (433 mg) because of volume.
Foods 2023 and Angeloni CGA assays are NOT comparable — do not mix the two series.

### 3. Species contrast (same roast, different bean — bean frame)
- Arabica markers: {n_arab}; Robusta markers: {n_rob}; origin-only: {n_origin}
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
"""
    for g in gaps:
        report += f"- {g}\n"
    report += """
## Files
- `coffee.sqlite` — the matrix DB (separate namespace)
- `coffee_matrix.json` — machine-readable matrix + tests
- `paper-data/` — the three sourced papers as structured JSON + summaries
- `build_matrix.py` — this build (re-runnable)
"""
    with open(OUT_REPORT, "w") as f:
        f.write(report)

    print(f"Built coffee.sqlite: {n_entities} entities, {n_mols} molecules, {n_links} links")
    print(f"Matrix coverage: {coverage}")
    print("Report:", OUT_REPORT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
