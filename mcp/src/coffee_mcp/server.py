"""Coffee MCP server (standalone; stdio + Streamable HTTP).

Exposes the Coffee Lab matrix query tools. Data comes from
coffee_matrix.json — the verified build output (48 cells,
roast/extraction/species tests, mocha pairing counts), bundled into
the package as package data (see _load_matrix for resolution order).
No flavor-graph bundle is needed for these tools; the mocha numbers
are the matrix file's own verified counts, labelled as such.

Run (stdio, default):  coffee-mcp           (after `uv sync` in mcp/)
       uvx --from "coffee-mcp @ git+https://github.com/ezhou89/coffee-lab#subdirectory=mcp" coffee-mcp

Run (HTTP, for hosting):  MCP_TRANSPORT=http PORT=8000 coffee-mcp
Serves the MCP endpoint at /mcp on 0.0.0.0:$PORT (Railway sets PORT).
Stateless JSON-response mode: every request is independent, which is
the right shape for a public, read-only endpoint behind a proxy.

HTTP-mode environment:
  MCP_TRANSPORT       "http" selects HTTP; anything else is stdio.
  PORT                listen port (default 8000).
  MCP_ALLOWED_HOSTS   comma-separated Host allowlist for the SDK's
                      DNS-rebinding protection. Default is localhost
                      only; set it to the public hostname when hosted
                      (a ":*" suffix allows any port for that host).
  MCP_ALLOWED_ORIGINS comma-separated Origin allowlist, same idea.
                      Requests without an Origin header (native and
                      server-to-server MCP clients) always pass.

Abuse guard (HTTP mode, see abuse_guard.py): per-IP rate limit with
escalating temporary blocks (1/5/15 min), permanent block at strike 3,
request body cap, per-IP concurrency cap, and a global concurrency
backstop. A Railway private-network TCP peer (IPv6 fd12, or an
RFC1918 address) is the key, and X-Real-IP and X-Forwarded-For are
ignored for that peer. Otherwise the client key is X-Real-IP when
that header is one valid address. If it is absent or invalid, the
first X-Forwarded-For entry is used when that entry is one valid
address. Otherwise a globally reachable TCP peer is the key. A
loopback, link-local, or CGNAT peer is not the key. If no usable
address is left, the request shares one unknown bucket and is still
served. Per-IP state expires instead of accumulating.
MCP_XFF_TRUSTED_HOPS is ignored when set; startup logs one line
naming the key, the peer rule, and the limits.
Tunables:
  MCP_RATE_LIMIT             requests per window per IP (default 60).
  MCP_RATE_WINDOW_SECONDS    rate window in seconds (default 60).
  MCP_MAX_BODY_BYTES         max request body bytes (default 65536).
  MCP_MAX_CONCURRENCY        global in-flight backstop (default 32).
  MCP_MAX_CONCURRENCY_PER_IP per-IP in-flight cap (default 8).
  MCP_XFF_TRUSTED_HOPS       ignored. Startup warns when it is set.
                             It does not select a client address.
  MCP_STATE_TTL_SECONDS      idle per-IP state lifetime (default 3600).
  MCP_MAX_TRACKED_IPS        per-IP state table cap (default 10000).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Annotated, TypedDict

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from coffee_mcp.abuse_guard import (
    AbuseGuardMiddleware,
    log_startup_policy,
    xff_trusted_hops_configured,
)
from coffee_mcp.chocolate import BrewMethod, ChocolateAdvice, suggest_chocolate_brew
from coffee_mcp.experiment_designer import BrewExperiment, design_experiment
from coffee_mcp.intent_scope import IntentScope
from coffee_mcp.recommendation import legacy_identity_context, ProductIdentity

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
    # Resolution order:
    #   1. COFFEE_MATRIX_PATH, when set (explicit override — e.g. Docker
    #      points it at the repo-root build output).
    #   2. The copy bundled inside this package (package data, shipped
    #      in the wheel) — this is what makes a clean `uvx` install work
    #      with no env vars and no checkout.
    #   3. A coffee_matrix.json in a parent directory (running from a
    #      coffee-lab checkout, where the root file is the build output).
    env = os.environ.get("COFFEE_MATRIX_PATH")
    if env and Path(env).exists():
        return json.loads(Path(env).read_text())
    bundled = Path(__file__).resolve().parent / "coffee_matrix.json"
    if bundled.exists():
        return json.loads(bundled.read_text())
    for parent in Path(__file__).resolve().parents:
        cand = parent / "coffee_matrix.json"
        if cand.exists():
            return json.loads(cand.read_text())
    raise FileNotFoundError(
        "coffee_matrix.json not found. The bundled copy is missing from "
        "the installed package; reinstall, run from a coffee-lab "
        "checkout, or set COFFEE_MATRIX_PATH.")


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


@mcp.tool(description=(
    "How to brew a bag to explore chocolate notes in black coffee. "
    "Map the user’s selected method to brew_method and pass the roast listed on the bag. "
    "Leave unknown labels empty. A bag name alone does not identify the roast or brewer. "
    "Pass a baseline only if the person has described their usual cup."
))
def coffee_chocolate_brew(
    brewer: Annotated[str, Field(description="Optional known model or legacy brewer label.")] = "",
    roast: Annotated[str, Field(description="Roast level stated on the bag.")] = "",
    baseline: Annotated[str, Field(description="User-reported taste, if known.")] = "",
    brew_method: Annotated[BrewMethod | None, Field(
        description="Selected brew method. Map a drip machine to automatic_drip, French press "
        "to full_immersion, espresso to espresso, and manual pour-over to other. "
        "Leave it unset if the method is unknown.",
    )] = None,
) -> ChocolateAdvice:
    return suggest_chocolate_brew(brewer, roast, baseline, brew_method=brew_method)


class ScopedRecommendation(TypedDict):
    status: str
    summary: str
    product: ProductIdentity
    studies: list[dict]
    study_limits: list[str]
    experiment: dict | None
    equipment: dict
    evidence_path: dict
    intent_scope: IntentScope | None


def _recommend_scoped(bag_name, flavor_goal, brewer, roast, baseline, brew_method, cultivar_label):
    methods = {"automatic_drip": "automatic drip", "full_immersion": "full immersion",
               "espresso": "espresso"}
    setup = " ".join(part for part in (methods.get(brew_method, ""), brewer, roast) if part)
    # The bag name is a separate identity argument. It is not used to infer flavor goals.
    request = ". ".join(part for part in (setup, baseline, flavor_goal) if part)
    design = design_experiment(request, subject_name=bag_name)
    product, path = legacy_identity_context(bag_name, cultivar_label)
    trial = design["trial"] if design["status"] == "ready" else None
    labels = {"serving_strength": "post_brew_dilution", "recipe_bundle": "recipe_baseline",
              "method": "brew_method_comparison"}
    comparison = [
        f"{o['descriptor']} ({o['modality']}): {o.get('constraint_polarity', o['direction'])}"
        for o in design["observations"]
    ]
    evidence = [row for candidate in design["source_evidence"] for row in candidate["evidence"]]
    path["target_observations"] = design["observations"]
    path["study_links"] = design["source_evidence"]
    if trial and "recipe_arms" in trial:
        path["recipe_options"] = trial["recipe_arms"]
    return ScopedRecommendation(
        status="taste_comparison" if trial else design["status"],
        summary=trial["control"] if trial else design["question"] or design["limitations"][-1],
        product=product, studies=evidence, study_limits=design["limitations"],
        experiment={"intervention": labels.get(trial["variable"], trial["variable"]),
                    "steps": [trial["control"], trial["comparison"], trial["procedure"]],
                    "compare": comparison} if trial else None,
        equipment={"when_it_matters": "Brewer and recipe controls determine which evidence applies.",
                   "question": design["question"]},
        evidence_path=path, intent_scope=design.get("intent_scope"),
    )


@mcp.tool(description=(
    "Find a named coffee bag in the reviewed graph or an official roaster catalog "
    "and suggest one black-coffee tasting comparison with its evidence and scope. "
    "Pass only the bag's public name, leaving personal context out of that field."
))
async def coffee_brew_recommendation(
    bag_name: Annotated[str, Field(description="Coffee name and roaster, as printed on the bag.")],
    flavor_goal: Annotated[str, Field(description="The flavor you want to notice or change, such as more floral or less bitter.")],
    brewer: Annotated[str, Field(description="Brewer or model, if known.")] = "",
    roast: Annotated[str, Field(description="Roast printed on the bag, if known.")] = "",
    baseline: Annotated[str, Field(description="How the usual black cup tastes, or whether it is already served, if known.")] = "",
    brew_method: Annotated[BrewMethod | None, Field(description="The method you actually use.")] = None,
    cultivar_label: Annotated[str, Field(description="If printed on the bag, an optional separate cultivar claim to check against the catalog.")] = "",
) -> ScopedRecommendation:
    return await asyncio.to_thread(_recommend_scoped, bag_name, flavor_goal, brewer, roast, baseline, brew_method, cultivar_label)


@mcp.tool(description=(
    "Design one controlled black-coffee experiment from a natural-language request. "
    "Use for multiple flavor goals, flavors to preserve, or a comparison with a reference coffee. "
    "Include the actual brewer and whether the coffee is already brewed when known. "
    "Use public product names and leave out personal details."
))
async def coffee_brew_experiment(
    request: Annotated[str, Field(min_length=1, max_length=1000,
        description="Describe the coffee, brew setup, and each flavor to change or preserve.")],
    subject_name: Annotated[str, Field(max_length=180,
        description="Optional exact public name from the subject coffee label.")] = "",
    reference_name: Annotated[str, Field(max_length=180,
        description="Optional exact public name from a separate reference coffee label.")] = "",
) -> BrewExperiment:
    return await asyncio.to_thread(
        design_experiment, request, subject_name=subject_name, reference_name=reference_name,
    )


def _csv_env(name: str) -> list[str]:
    return [v.strip() for v in os.environ.get(name, "").split(",") if v.strip()]


def _transport_security() -> TransportSecuritySettings:
    """DNS-rebinding / origin protection for the HTTP transport.

    Enabled unconditionally in HTTP mode. Hosts and origins come from
    the environment so the same build runs locally (localhost default)
    and hosted (public hostname) without code changes.
    """
    hosts = _csv_env("MCP_ALLOWED_HOSTS") or [
        "127.0.0.1:*", "localhost:*", "[::1]:*",
    ]
    origins = _csv_env("MCP_ALLOWED_ORIGINS") or [
        "http://127.0.0.1:*", "http://localhost:*",
    ]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _run_http() -> None:
    """Serve the Streamable HTTP app behind the abuse guard.

    Mirrors MCPServer.run_streamable_http_async, but wraps the
    Starlette app in AbuseGuardMiddleware before handing it to
    uvicorn, and passes our (much smaller than the SDK default 4 MiB)
    body cap down to the SDK transport as a second layer.
    """
    import anyio
    import uvicorn

    max_body = _int_env("MCP_MAX_BODY_BYTES", 65536)

    async def serve() -> None:
        app = mcp.streamable_http_app(
            streamable_http_path="/mcp",
            json_response=True,
            stateless_http=True,
            max_request_body_size=max_body,
            transport_security=_transport_security(),
            host="0.0.0.0",
        )
        guarded = AbuseGuardMiddleware(
            app,
            rate_limit=_int_env("MCP_RATE_LIMIT", 60),
            rate_window=float(_int_env("MCP_RATE_WINDOW_SECONDS", 60)),
            max_body_bytes=max_body,
            max_concurrency=_int_env("MCP_MAX_CONCURRENCY", 32),
            max_concurrency_per_ip=_int_env(
                "MCP_MAX_CONCURRENCY_PER_IP", 8),
            state_ttl=float(_int_env("MCP_STATE_TTL_SECONDS", 3600)),
            max_tracked_ips=_int_env("MCP_MAX_TRACKED_IPS", 10000),
        )
        # One operator line. Does not probe the network or refuse to start.
        log_startup_policy(
            guarded,
            xff_trusted_hops_set=xff_trusted_hops_configured(),
        )
        config = uvicorn.Config(
            guarded,
            host="0.0.0.0",
            port=int(os.environ.get("PORT", "8000")),
            log_level="info",
            access_log=False,
        )
        await uvicorn.Server(config).serve()

    anyio.run(serve)


def main() -> None:
    if os.environ.get("MCP_TRANSPORT", "stdio").lower() == "http":
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(name)s %(levelname)s %(message)s")
        # The SDK's transport-security logger includes raw Host and Origin values.
        logging.getLogger("mcp.server.transport_security").disabled = True
        _run_http()
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
