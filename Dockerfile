# Coffee Lab MCP server — hosted deployment (Streamable HTTP).
# Railway builds this from the repo root; the server package is in mcp/.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY mcp/ ./mcp/
COPY coffee_matrix.json ./coffee_matrix.json

WORKDIR /app/mcp
RUN uv sync --no-dev

ENV MCP_TRANSPORT=http \
    COFFEE_MATRIX_PATH=/app/coffee_matrix.json \
    PYTHONUNBUFFERED=1

# Railway injects PORT; server.py binds 0.0.0.0:$PORT and serves /mcp.
CMD ["uv", "run", "--no-sync", "coffee-mcp"]
