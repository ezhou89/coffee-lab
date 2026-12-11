"""Smoke test for the standalone coffee-mcp server.

Run: uv run python tests/smoke_test.py
(COFFEE_MATRIX_PATH may be set to override the bundled matrix.)
"""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Peet's lists Big Bang as a medium roast. The baseline is a test input.
PUBLIC_BAG_ARGS = {
    "brewer": "Moccamaster KBGV Select drip",
    "roast": "medium",
    "baseline": "too strong",
}
PUBLIC_BAG_SOURCE = "https://www.peets.com/products/big-bang"
CHOCOLATE_TOOL = "coffee_chocolate_brew"
RECOMMENDATION_TOOL = "coffee_brew_recommendation"

PARAMS = StdioServerParameters(
    command=sys.executable, args=["-m", "coffee_mcp.server"],
    env={key: value for key, value in os.environ.items() if key != "MCP_TRANSPORT"},
)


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
            listed = {tool.name: tool for tool in tools.tools}
            names = sorted(listed)
            print("tools:", names)
            check("all Coffee Lab tools", names == sorted([
                "coffee_matrix", "coffee_roast_ladder", "coffee_extraction_ladder",
                "coffee_species_contrast", "coffee_mocha_pairing", CHOCOLATE_TOOL,
                RECOMMENDATION_TOOL, "coffee_brew_experiment",
            ]))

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

            schema = listed[CHOCOLATE_TOOL].output_schema
            check("chocolate exposes structured output", schema is not None and set(
                schema["required"]
            ) == {"status", "summary", "steps", "evidence", "limitations", "missing"})

            method_schema = listed[CHOCOLATE_TOOL].input_schema["properties"]["brew_method"]
            method_options = next(option["enum"] for option in method_schema["anyOf"] if "enum" in option)
            check("canonical brew method enum", set(method_options) == {
                "automatic_drip", "full_immersion", "espresso", "other",
            })

            result = await session.call_tool(CHOCOLATE_TOOL, PUBLIC_BAG_ARGS)
            advice = result.structured_content
            check("Big Bang Moccamaster drip suggestion", not result.is_error and
                  advice["status"] == "suggestion", PUBLIC_BAG_SOURCE)
            check("actionable comparison", len(advice["steps"]) == 3 and
                  "60 mL" in advice["steps"][0] and "5 mL" in advice["steps"][1])
            check("both drip studies and limits",
                  {record["url"] for record in advice["evidence"]} == {
                      "https://doi.org/10.1111/1750-3841.15326",
                      "https://doi.org/10.25338/B8993H",
                  } and "no difference" in advice["limitations"][-1])
            check("notice, intensity and preference stay separate",
                  "whether you notice" in advice["steps"][-1] and
                  "how strong it seems" in advice["steps"][-1] and
                  "prefer" in advice["steps"][-1])

            result = await session.call_tool(CHOCOLATE_TOOL, {
                "brewer": "drip coffee (Moccamaster KBGV Select)",
                "roast": "medium roast",
            })
            advice = result.structured_content
            check("medium roast and parenthesized drip label", not result.is_error and
                  advice["status"] == "suggestion" and bool(advice["steps"]))

            result = await session.call_tool(CHOCOLATE_TOOL, {
                **PUBLIC_BAG_ARGS, "brewer": "Moccamaster KBGV Select drip / espresso",
            })
            advice = result.structured_content
            check("mixed brewer description declines recipe", not result.is_error and
                  advice["status"] == "unsupported" and not advice["steps"])

            result = await session.call_tool(CHOCOLATE_TOOL, {
                "brew_method": "automatic_drip", "roast": "medium roast",
            })
            advice = result.structured_content
            check("canonical method with no model", not result.is_error and
                  advice["status"] == "suggestion" and bool(advice["steps"]))

            result = await session.call_tool(CHOCOLATE_TOOL, {
                **PUBLIC_BAG_ARGS, "brewer": "espresso",
            })
            advice = result.structured_content
            check("espresso mismatch declines recipe", not result.is_error and
                  advice["status"] == "unsupported" and not advice["steps"] and
                  not advice["evidence"])

            result = await session.call_tool(CHOCOLATE_TOOL, {
                **PUBLIC_BAG_ARGS, "brewer": "French press",
            })
            advice = result.structured_content
            check("immersion mismatch declines recipe", not result.is_error and
                  advice["status"] == "unsupported" and not advice["steps"] and
                  advice["evidence"][0]["url"] == "https://doi.org/10.1038/s41598-024-69867-6")

            result = await session.call_tool(CHOCOLATE_TOOL, {})
            advice = result.structured_content
            check("unknown setup asks for brewer and roast", not result.is_error and
                  advice["status"] == "needs_input" and advice["missing"] == ["brewer", "roast"]
                  and not advice["steps"])
    print("\nALL COFFEE SMOKE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
