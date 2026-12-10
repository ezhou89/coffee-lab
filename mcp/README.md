# Coffee MCP server (standalone)

The Coffee Lab matrix over MCP — coffee tools only, no flavor-graph
bundle needed. Data comes from `coffee_matrix.json` (the verified
build output), bundled into the package as package data — an install
carries its own copy, so no checkout and no environment variables
are needed.

## Tools

| Tool | What it returns |
|---|---|
| `coffee_matrix()` | 48-cell overview: derived vs gap |
| `coffee_roast_ladder()` | Odor intensity per roast level |
| `coffee_extraction_ladder()` | Concentration/TDS/pH per method |
| `coffee_species_contrast()` | Arabica vs Robusta markers |
| `coffee_mocha_pairing()` | Coffee∩Cocoa 125 + context pairs (from the matrix file) |

## Install

```bash
uvx --from "coffee-mcp @ git+https://github.com/ezhou89/coffee-lab#subdirectory=mcp" coffee-mcp
```

That command works as-is — no checkout, no environment variables.
The matrix data is bundled into the package (see above).

Client configs: `clients/` (Claude Desktop, Claude Code, Cursor,
VS Code — same shapes as flavor-lab's `mcp-server/clients/`).

From a checkout:

```bash
cd mcp
uv sync
uv run coffee-mcp
```

(`uv sync` installs exactly the committed `uv.lock`. The SDK pin
lives in `pyproject.toml`.)

### Data resolution (override only)

The server loads its matrix in this order:

1. `COFFEE_MATRIX_PATH`, when set — an explicit override, e.g. the
   Docker image points it at the repo-root build output.
2. The copy bundled inside the installed package (the normal case).
3. A `coffee_matrix.json` in a parent directory (running from a
   coffee-lab checkout).

You only need `COFFEE_MATRIX_PATH` if you deliberately want the
server to read a different matrix file than the one it shipped with.

## Full server

For flavor pairing, breakdowns, gaps, and live coffee-pairing
computation against the whole graph, use the full server in
[flavor-lab/mcp-server](https://github.com/ezhou89/flavor-lab/tree/main/mcp-server)
— it includes these same coffee tools plus the flavor graph.

## Honesty note

No matrix cell is directly measured — no paper measures a species ×
roast × method combination. "Derived" cells join bean-frame roast data
with cup-frame extraction data; all 24 Robusta cells are gaps. See
`coffee-matrix-build-2026-12-06.md`.

## Licenses

Code here: MIT (see `../LICENSE` — same terms as flavor-lab's
mcp-server). Data: papers cited in the matrix file retain their own
licenses; FlavorDB data is CC BY-NC-SA 3.0 (research use, not
commercial).
