# Coffee MCP server (standalone)

The Coffee Lab matrix over MCP — coffee tools only, no flavor-graph
bundle needed. Data comes from `coffee_matrix.json` at the repo root
(the verified build output).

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

Client configs: `clients/` (Claude Desktop, Claude Code, Cursor,
VS Code — same shapes as flavor-lab's `mcp-server/clients/`).

From a checkout:

```bash
cd mcp
uv sync
uv run coffee-mcp
```

(`uv.lock` is not shipped — it exceeds the push transport limit;
`uv sync` regenerates it. The SDK pin lives in `pyproject.toml`.)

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
