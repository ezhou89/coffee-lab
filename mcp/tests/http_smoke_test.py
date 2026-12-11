"""Smoke test for the coffee-mcp Streamable HTTP transport.

Starts the server in HTTP mode on a local port, connects with a real
MCP client, and checks:
  - initialize + tools/list return the Coffee Lab tools
  - every tool's HTTP output is byte-identical to its stdio output
  - DNS-rebinding protection rejects a bogus Host header (421)
  - a disallowed Origin header is rejected (403)

Run: uv run python tests/http_smoke_test.py
(COFFEE_MATRIX_PATH may be set; otherwise the bundled matrix is used.)
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from smoke_test import CHOCOLATE_TOOL, PUBLIC_BAG_ARGS, RECOMMENDATION_TOOL

PORT = 8765
URL = f"http://127.0.0.1:{PORT}/mcp"
CALLS = {
    "coffee_matrix": {}, "coffee_roast_ladder": {}, "coffee_extraction_ladder": {},
    "coffee_species_contrast": {}, "coffee_mocha_pairing": {},
    CHOCOLATE_TOOL: PUBLIC_BAG_ARGS,
    RECOMMENDATION_TOOL: {"bag_name": "", "flavor_goal": "more cocoa"},
    "coffee_brew_experiment": {
        "request": "I already brewed black coffee. Can I make it more nutty and keep the sweetness?",
    },
}

ENV = {key: value for key, value in os.environ.items() if key != "MCP_TRANSPORT"}


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


async def collect_stdio() -> dict:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "coffee_mcp.server"], env=ENV)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            out = {}
            for name, args in CALLS.items():
                res = await session.call_tool(name, args)
                check(f"{name} stdio call succeeded", not res.is_error)
                out[name] = (res.content, res.structured_content)
            return out


async def collect_http() -> dict:
    async with streamable_http_client(URL) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            check("all Coffee Lab tools over HTTP", names == sorted(CALLS), str(names))
            out = {}
            for name, args in CALLS.items():
                res = await session.call_tool(name, args)
                check(f"{name} HTTP call succeeded", not res.is_error)
                out[name] = (res.content, res.structured_content)
            return out


def raw_post(headers: dict) -> int:
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "probe", "version": "0"}},
    }).encode()
    req = urllib.request.Request(
        URL, data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream", **headers})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code


def wait_for_port(proc, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"server exited early: rc={proc.returncode}")
        try:
            raw_post({})
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("server did not come up")


async def main():
    stdio_out = await collect_stdio()
    print("stdio outputs collected")

    proc = subprocess.Popen(
        [sys.executable, "-m", "coffee_mcp.server"],
        env={**ENV, "MCP_TRANSPORT": "http", "PORT": str(PORT)},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        wait_for_port(proc)
        http_out = await collect_http()
        for name in CALLS:
            check(f"{name} identical stdio vs HTTP", http_out[name] == stdio_out[name])
        check("bogus Host rejected", raw_post({"Host": "evil.example.com"}) == 421)
        check("bad Origin rejected",
              raw_post({"Origin": "https://evil.example.com"}) == 403)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    print("\nALL COFFEE HTTP SMOKE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
