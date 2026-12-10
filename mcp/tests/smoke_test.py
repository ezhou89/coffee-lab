"""Smoke test for the standalone coffee-mcp server.

Run: uv run python tests/smoke_test.py
(COFFEE_MATRIX_PATH may be set to override the repo-root matrix.)
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PARAMS = StdioServerParameters(
    command=sys.executable, args=["-m", "coffee_mcp.server"],
    env={**os.environ,
         "COFFEE_MATRIX_PATH": os.environ.get(
             "COFFEE_MATRIX_PATH",
             str(__import__("pathlib").Path(__file__).resolve().parents[2] /
                 "coffee_matrix.json"))})


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


async def call(session, name, args):
    res = await session.call_tool(name, args)
    text = "".join(c.text for c in res.content if c.type == "text")
    return json.loads(text)


async def main():
    async with stdio_client(PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            print("tools:", names)
            check("5 tools", len(names) == 5, str(names))

            m = await call(session, "coffee_matrix", {})
            check("48 cells", m["matrix"]["cells_total"] == 48)
            r = await call(session, "coffee_roast_ladder", {})
            check("RL55 peak", r["per_level"]["RL55"]["aroma_active_detected"] == 20)
            e = await call(session, "coffee_extraction_ladder", {})
            check("extraction has data", len(e) > 0)
            c = await call(session, "coffee_species_contrast", {})
            check("species contrast present", bool(c))
            mo = await call(session, "coffee_mocha_pairing", {})
            check("mocha 125", mo["coffee_cocoa_shared"] == 125, str(mo))
    print("\nALL COFFEE SMOKE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
