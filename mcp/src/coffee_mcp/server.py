"""Coffee MCP server (standalone, stdio).

Exposes the Coffee Lab matrix query tools. Data comes from
coffee_matrix.json at the repo root — the verified build output
(48 cells, roast/extraction/species tests, mocha pairing counts).
No flavor-graph bundle is needed for these tools; the mocha numbers
are the matrix file's own verified counts, labelled as such.

Run:  coffee-mcp           (after `uv sync` in mcp/)
       uvx --from "coffee-mcp @ git+https://github.com/ezhou89/coffee-lab#subdirectory=mcp" coffee-mcp
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer

mcp = MCPServer(
    name="coffee-mcp",
    title="Coffee Lab MCP",
    description=(
        "Coffee Lab bean x roast x extraction matrix (48 cells). "
        "Research-first data (papers cited in the matrix file); "
        "no cell is directly measured — see the honesty note in "
        "coffee_matrix()."
    ),
    version="0.1.0",
)


def _load_matrix() -> dict:
    env = os.environ.get("COFFEE_MATRIX_PATH")
    if env and Path(env).exists():
        return json.loads(Path(env).read_text())
    for parent in Path(__file__).resolve().parents:
        cand = parent / "coffee_matrix.json"
        if cand.exists():
            return json.loads(cand.read_text())
        cand = parent / "mcp" / ".." / "coffee_matrix.json"
    raise FileNotFoundError(
        "coffee_matrix.json not found. Run from a coffee-lab checkout or "
        "set COFFEE_MATRIX_PATH.")


MATRIX = _load_matrix()


def _ok(payload) -> str:
    return json.dumps(payload, indent=2)


@mcp.tool(description="Coffee matrix overview: species x roasts x methods, coverage, and the honesty note.")
def coffee_matrix() -> str:
    """The Coffee Lab matrix: 48 cells, what is derived vs gap, and why."""
    return _ok({
        "matrix": MATRIX["matrix"],
        "db_counts": MATRIX["db_counts"],
        "gate": MATRIX["gate"],
    })


@mcp.tool(description="Roast ladder: how aroma changes across light -> dark.")
def coffee_roast_ladder() -> str:
    """Odor intensity per roast level (bean frame, Arabica Catimor, single origin)."""
    return _ok(MATRIX["tests"]["roast_ladder"])


@mcp.tool(description="Extraction ladder: concentration/TDS/pH per brewing method.")
def coffee_extraction_ladder() -> str:
    """Per-mL and per-cup numbers by method (cup frame)."""
    return _ok(MATRIX["tests"]["extraction_ladder"])


@mcp.tool(description="Arabica vs Robusta marker compounds, green and roasted.")
def coffee_species_contrast() -> str:
    """Species separators — and why they don't survive roasting as one set."""
    return _ok(MATRIX["tests"]["species_contrast"])


@mcp.tool(description="Coffee + cocoa (mocha) pairing, with context pairs.")
def coffee_mocha_pairing() -> str:
    """The classic mocha pair, from the matrix file's verified counts."""
    return _ok(MATRIX["tests"]["mocha_pairing"])


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
