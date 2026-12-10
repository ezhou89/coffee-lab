"""Abuse guard for the hosted (HTTP) coffee-mcp endpoint.

Pure-ASGI middleware implementing the abuse policy approved 2026-12-09:

  - Per-IP rate limiting: RATE_LIMIT requests per RATE_WINDOW seconds
    (defaults: 60 requests / 60 s per IP).
  - Escalating temporary blocks on rate-limit violation ("strikes"):
    strike 1 -> 60 s, strike 2 -> 300 s, strike 3 -> 900 s AND the IP
    is permanently blocked (the third strike never lifts).
  - Request body size cap (default 64 KiB) -> 413.
  - Global concurrency cap (default 32 in-flight requests) -> 503.
  - Every strike / block / oversize event is logged as one JSON line
    (IP, ISO timestamp, strike count — nothing else personal).

State is in-memory per process: blocks reset on redeploy, which is an
accepted v1 trade-off for a read-only public data endpoint.

Client IP: the first hop of X-Forwarded-For when present (Railway's
edge sets it), otherwise the direct peer from the ASGI scope.

Configuration (environment, read by server.py):
  MCP_RATE_LIMIT           requests per window per IP (default 60)
  MCP_RATE_WINDOW_SECONDS  window length in seconds (default 60)
  MCP_MAX_BODY_BYTES       max request body bytes (default 65536)
  MCP_MAX_CONCURRENCY      max simultaneous in-flight requests (default 32)
"""
from __future__ import annotations

import json
import logging
import time
from collections import deque
from datetime import datetime, timezone

logger = logging.getLogger("coffee_mcp.abuse_guard")

BLOCK_DURATIONS = (60.0, 300.0, 900.0)  # strike 1, 2, 3 (seconds)
PERMANENT_STRIKE = 3


class _IpState:
    __slots__ = ("hits", "strikes", "blocked_until", "permanent")

    def __init__(self) -> None:
        self.hits: deque[float] = deque()
        self.strikes = 0
        self.blocked_until = 0.0
        self.permanent = False


def _client_ip(scope) -> str:
    headers = dict(scope.get("headers") or [])
    xff = headers.get(b"x-forwarded-for")
    if xff:
        return xff.decode("latin-1").split(",")[0].strip() or "unknown"
    client = scope.get("client")
    return client[0] if client else "unknown"


async def _send_json(send, status: int, payload: dict,
                     extra_headers: list | None = None) -> None:
    body = json.dumps(payload).encode()
    headers = [(b"content-type", b"application/json"),
               (b"content-length", str(len(body)).encode())]
    if extra_headers:
        headers.extend(extra_headers)
    await send({"type": "http.response.start", "status": status,
                "headers": headers})
    await send({"type": "http.response.body", "body": body})


class AbuseGuardMiddleware:
    """ASGI middleware: rate limit + escalating blocks + caps."""

    def __init__(self, app, *, rate_limit: int = 60,
                 rate_window: float = 60.0,
                 block_durations=BLOCK_DURATIONS,
                 permanent_strike: int = PERMANENT_STRIKE,
                 max_body_bytes: int = 65536,
                 max_concurrency: int = 32,
                 clock=time.monotonic):
        self.app = app
        self.rate_limit = rate_limit
        self.rate_window = rate_window
        self.block_durations = tuple(block_durations)
        self.permanent_strike = permanent_strike
        self.max_body_bytes = max_body_bytes
        self.max_concurrency = max_concurrency
        self.clock = clock
        self._ips: dict[str, _IpState] = {}
        self._in_flight = 0

    # -- logging ------------------------------------------------------
    def _log(self, event: str, ip: str, state: _IpState | None,
             **extra) -> None:
        record = {
            "event": event,
            "ip": ip,
            "ts": datetime.now(timezone.utc).isoformat(),
            "strikes": state.strikes if state is not None else 0,
        }
        record.update(extra)
        logger.warning(json.dumps(record))

    # -- main entry ---------------------------------------------------
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        ip = _client_ip(scope)
        now = self.clock()
        state = self._ips.setdefault(ip, _IpState())

        # Blocked? (permanent, or temporary block still running)
        if state.permanent or now < state.blocked_until:
            retry_after = None
            if not state.permanent:
                retry_after = max(1, int(state.blocked_until - now) + 1)
            self._log("blocked_request", ip, state,
                      permanent=state.permanent)
            headers = []
            if retry_after is not None:
                headers.append((b"retry-after", str(retry_after).encode()))
            await _send_json(
                send, 429,
                {"error": "blocked",
                 "detail": "This IP is blocked for repeated rate-limit "
                           "violations."},
                headers)
            return

        # Body size cap: trust Content-Length up front; the streaming
        # check below covers chunked / lying clients.
        headers = dict(scope.get("headers") or [])
        length = headers.get(b"content-length")
        if length is not None:
            try:
                declared = int(length)
            except ValueError:
                declared = 0
            if declared > self.max_body_bytes:
                self._log("oversized_body", ip, state,
                          content_length=declared,
                          cap=self.max_body_bytes)
                await _send_json(
                    send, 413,
                    {"error": "payload_too_large",
                     "detail": f"Request body exceeds "
                               f"{self.max_body_bytes} bytes."})
                return

        # Global concurrency cap.
        if self._in_flight >= self.max_concurrency:
            self._log("concurrency_cap", ip, state,
                      in_flight=self._in_flight)
            await _send_json(
                send, 503,
                {"error": "server_busy",
                 "detail": "Too many simultaneous requests; retry shortly."},
                [(b"retry-after", b"1")])
            return

        # Rate accounting (sliding window per IP).
        hits = state.hits
        cutoff = now - self.rate_window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        hits.append(now)
        if len(hits) > self.rate_limit:
            state.strikes += 1
            if state.strikes >= self.permanent_strike:
                state.permanent = True
                idx = min(state.strikes, len(self.block_durations)) - 1
                state.blocked_until = now + self.block_durations[idx]
            else:
                state.blocked_until = (
                    now + self.block_durations[state.strikes - 1])
            hits.clear()
            self._log("strike", ip, state,
                      permanent=state.permanent,
                      block_seconds=(None if state.permanent else
                                     int(state.blocked_until - now)))
            headers = []
            if not state.permanent:
                headers.append(
                    (b"retry-after",
                     str(int(state.blocked_until - now) + 1).encode()))
            await _send_json(
                send, 429,
                {"error": "rate_limited",
                 "detail": "Rate limit exceeded; this IP is temporarily "
                           "blocked."},
                headers)
            return

        # Pass through, counting the body as it streams.
        counted = {"n": 0, "rejected": False}

        async def counting_receive():
            message = await receive()
            if message["type"] == "http.request":
                counted["n"] += len(message.get("body") or b"")
                if counted["n"] > self.max_body_bytes:
                    counted["rejected"] = True
            return message

        async def guarded_send(message):
            # If the streamed body crossed the cap before the response
            # started, replace the response with a 413.
            if (counted["rejected"]
                    and message["type"] == "http.response.start"):
                self._log("oversized_body", ip, state,
                          streamed_bytes=counted["n"],
                          cap=self.max_body_bytes)
                await _send_json(
                    send, 413,
                    {"error": "payload_too_large",
                     "detail": f"Request body exceeds "
                               f"{self.max_body_bytes} bytes."})
                raise _OversizedAbort
            await send(message)

        self._in_flight += 1
        try:
            await self.app(scope, counting_receive, guarded_send)
        except _OversizedAbort:
            pass
        finally:
            self._in_flight -= 1


class _OversizedAbort(Exception):
    """Internal: response already replaced with 413; stop the app."""
