# Coffee Lab

Separate mirror project of the Flavor Lab: coffee deserves its own graph, not
a corner of the food graph. Dimensions are **bean × roast × extraction**.

**Building in public:** this repo is public by choice (December 2026) — the
work is developed in the open. Data is research-first (papers cited;
FlavorDB CC BY-NC-SA 3.0); the MCP server code is MIT.

## MCP server — connect from any platform

`mcp/` exposes the matrix over MCP (stdio): matrix overview, roast ladder,
extraction ladder, species contrast, and mocha pairing. It also offers a
guided chocolate-note tasting comparison for medium-roast automatic drip
coffee. See `mcp/README.md`.

```bash
uvx --from "coffee-mcp @ git+https://github.com/ezhou89/coffee-lab#subdirectory=mcp" coffee-mcp
```

The command works as-is: the matrix data is bundled into the package,
so no checkout and no environment variables are needed.
(`COFFEE_MATRIX_PATH` exists as an optional override — see
`mcp/README.md`.)

Configs for Claude Desktop, Claude Code, Cursor, and VS Code are in
`mcp/clients/`. For flavor pairing, breakdowns, and live coffee-pairing
computation against the whole graph, use the full server in
[flavor-lab/mcp-server](https://github.com/ezhou89/flavor-lab/tree/main/mcp-server).

## Coffee evidence index

Query the local index for a descriptor, identified study sample, or named
cultivar. The index links to World Coffee Research originals and attributes
chemistry and tasting observations to the primary studies that reported them.

```sh
python3 ontology/index.py flavor cocoa --sample heo2020:sample:kenyacb
python3 ontology/index.py record cultivar:caturra
python3 ontology/index.py record cultivar:brs-2299
```

See [source coverage and reuse terms](ontology/README.md) and the expanded
[WCR catalog and preparation coverage report](ontology/WCR-COVERAGE.md).

## Product and source coverage

Use the [reviewed source registry](ontology/SOURCE-COVERAGE.md) to look up
specific products and recipe variants. The installed MCP also exposes
`coffee_brew_recommendation` for one tasting comparison grounded in the
available bag identity and evidence.

## Tasting prototypes

- [Onyx Monarch filter lookup](docs/coffee-reverse-lookup/README.md) shows the
  public home-brew recipe and its open measurements.
- [Blend Dial](coffee-cards/blend-dial.html) compares two blend ratios with
  the unblended coffee. Open the card in a browser and score cocoa intensity,
  liking, and bitterness separately.

## Scope

See `coffee-project-scope-2026-12-06.md` for the full scope.

- **Bean**: species (Arabica / Robusta) and regional varieties / processing
  styles. FlavorDB bean coverage is thin (Arabica: 11 molecules), so bean
  profiles come primarily from published GC-MS papers.
- **Roast**: four levels (light → dark), tracked from papers — roast does not
  exist as a FlavorDB dimension.
- **Extraction**: espresso, pour-over, French press, cold brew (and more) —
  papers measure the cup, bean papers measure grounds; the two frames are
  tagged `bean` vs `cup` and never silently merged.
- **Blend model**: percentage-weighted bean profiles × intensity (OAV) =
  predicted intensity per note. Your palate calibrates it. Inspired by
  Philz-style proprietary house blends: the model predicts how ratios
  amplify or mute each flavor note, not just which notes are present.
  The same percentage model is piloted on food recipes in the Flavor Lab
  (`recipe-percentage-pilot-2026-12-06.md`, included here as the shared
  reference).

## Status

**Matrix built (2026-12-06)** — see `coffee-matrix-build-2026-12-06.md`.
Regression gate PASS (Coffee 269 / ∩Tea 132 / ∩Cocoa 125, re-verified by DB query).
48 cells: 24 derived (Arabica, bean-frame roast + cup-frame extraction joined),
24 gap (all Robusta cells — no Robusta roast/extraction data sourced).
First tests: roast ladder (medium RL55 is the pleasant peak; dark RL25 adds the
penalty box), extraction ladder (espresso ~8–9× more concentrated per mL than
French press; cold brew carries most CGA per cup, 433 mg), species contrast
(14 Arabica / 10 Robusta markers; direction reverses green → roasted),
mocha pairing (Coffee ∩ Cocoa 125, verified).

## Rebuild

`coffee.sqlite` is NOT in this repo (binary; regenerable). Rebuild it with:

```
python3 build_matrix.py
```

It reads the native FlavorDB from a
[flavor-lab](https://github.com/ezhou89/flavor-lab) checkout
(`system/data/flavordb.sqlite` there, after `uv run flavor-system ingest`
in that repo) plus `paper-data/*.json` in this repo, and regenerates
`coffee.sqlite`, `coffee_matrix.json`, and the build report. The
FlavorDB path defaults to a sibling `../flavor-lab` checkout; set
`FLAVORDB_PATH` to point elsewhere.

## Related

- [Flavor Lab](https://github.com/ezhou89/flavor-lab) — the parent project:
  deterministic FlavorDB pairing engine, two-way deliciousness/nutrition
  scoring, chef-breakdown pipeline. Coffee Lab reuses its grounding rules:
  deterministic computation only, every molecule traced to a source, gaps
  flagged, estimates labelled, no hallucinated combos.
