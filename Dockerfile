# Coffee Lab MCP server — hosted deployment (Streamable HTTP).
# Railway builds this from the repo root; the server package is in mcp/.
#
# Multi-stage: the builder needs git (the mcp SDK dependency is pinned
# to a git tag) and installs exactly the committed lockfile with
# `uv sync --frozen`; the runtime image copies the finished tree, has
# no git, and runs as a non-root user.

# Base image pinned by digest (verified against GHCR 2026-12-10) so
# builds are reproducible; bump the digest deliberately, not by drift.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim@sha256:e5b65587bce7de595f299855d7385fe7fca39b8a74baa261ba1b7147afa78e58 AS builder

RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY mcp/ ./mcp/
COPY coffee_matrix.json ./coffee_matrix.json

WORKDIR /app/mcp
RUN uv sync --frozen --no-dev

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim@sha256:e5b65587bce7de595f299855d7385fe7fca39b8a74baa261ba1b7147afa78e58

WORKDIR /app
COPY --from=builder /app ./

RUN useradd --create-home --uid 10001 appuser \
 && chown -R appuser:appuser /app
USER appuser

WORKDIR /app/mcp

ENV MCP_TRANSPORT=http \
    COFFEE_MATRIX_PATH=/app/coffee_matrix.json \
    PYTHONUNBUFFERED=1

# Railway injects PORT; server.py binds 0.0.0.0:$PORT and serves /mcp.
CMD ["/app/mcp/.venv/bin/coffee-mcp"]
