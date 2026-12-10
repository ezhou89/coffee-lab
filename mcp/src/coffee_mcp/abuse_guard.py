"""Abuse guard for the hosted (HTTP) coffee-mcp endpoint.

Pure-ASGI middleware implementing the abuse policy approved 2026-12-09,
hardened 2026-12-10:

  - Per-IP rate limiting: RATE_LIMIT requests per RATE_WINDOW seconds
    (defaults: 60 requests / 60 s per IP).
  - Escalating temporary blocks on rate-limit violation ("strikes"):
    strike 1 -> 60 s, strike 2 -> 300 s, strike 3 -> 900 s AND the IP
    is permanently blocked (the third strike never lifts).
  - Request body size cap (default 64 KiB) -> 413.
  - Per-IP concurrency cap (default 8 in-flight requests per IP)
    -> 503, plus a global concurrency backstop (default 32) -> 503.
  - Every strike / block / oversize / cap event is logged as one JSON
    line (IP, ISO timestamp, strike count — nothing else personal).

Client IP — read this before changing it:
  The FIRST X-Forwarded-For entry is attacker-controlled (any client
  can prepend whatever it likes) and is never trusted here. Proxies
  append the address they observed, so the entry written by the
  outermost trusted proxy sits near the END of the chain. With
  TRUSTED_PROXY_HOPS = 1 (the Railway deployment: one edge proxy in
  front of the app), the client IP is the LAST XFF entry. If more
  trusted proxies sit in front, raise the hop count: the IP is taken
  that many entries from the end. With 0, XFF is ignored entirely and
  the direct TCP peer is used. If the chain is shorter than the hop
  count, the header cannot be trusted to the required depth and the
  direct peer is used instead.

State lifecycle:
  Per-IP state is in-memory per process (blocks reset on redeploy —
  an accepted trade-off for a read-only public data endpoint), but it
  does NOT accumulate forever. An entry whose IP has been quiet for
  STATE_TTL seconds (default 3600), is not permanently blocked, and
  whose temporary block has expired is forgotten entirely (strikes
  included). The table is also capped at MAX_TRACKED_IPS entries
  (default 10000): beyond that, the least-recently-active forgettable
  entries are evicted first. Permanent blocks are never evicted —
  evicting one would silently lift it.

Configuration (environment, read by server.py):
  MCP_RATE_LIMIT             requests per window per IP (default 60)
  MCP_RATE_WINDOW_SECONDS    window length in seconds (default 60)
  MCP_MAX_BODY_BYTES         max request body bytes (default 65536)
  MCP_MAX_CONCURRENCY        global in-flight backstop (default 32)
  MCP_MAX_CONCURRENCY_PER_IP per-IP in-flight cap (default 8)
  MCP_XFF_TRUSTED_HOPS       trusted proxy hops for XFF (default 1)
  MCP_STATE_TTL_SECONDS      idle per-IP state lifetime (default 3600)
  MCP_MAX_TRACKED_IPS        per-IP state table cap (default 10000)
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
    __slots__ = ("hits", "strikes", "blocked_until", "permanent",
                 "last_seen", "in_flight")

    def __init__(self) -> None:
        self.hits: deque[float] = deque()
        self.strikes = 0
        self.blocked_until = 0.0
        self.permanent = False
        self.last_seen = 0.0
        self.in_flight = 0


def _client_ip(scope, trusted_hops: int = 1) -> str:
    """Resolve the client IP without trusting attacker-controlled data.

    See the module docstring: the first X-Forwarded-For entry is
    spoofable and never used. With trusted_hops >= 1 the address is
    taken that many entries from the END of the XFF chain (the part
    appended by trusted proxies); trusted_hops = 0 (or a chain shorter
    than the hop count) falls back to the direct TCP peer.
    """
    client = scope.get("client")
    peer = client[0] if client else "unknown"
    if trusted_hops <= 0:
        return peer
    headers = dict(scope.get("headers") or [])
    xff = headers.get(b"x-forwarded-for")
    if not xff:
        return peer
    entries = [e.strip() for e in xff.decode("latin-1").split(",")]
    entries = [e for e in entries if e]
    if len(entries) < trusted_hops:
        return peer
    return entries[-trusted_hops]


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
                 max_concurrency_per_ip: int = 8,
                 trusted_hops: int = 1,
                 state_ttl: float = 3600.0,
                 max_tracked_ips: int = 10000,
                 clock=time.monotonic):
        self.app = app
        self.rate_limit = rate_limit
        self.rate_window = rate_window
        self.block_durations = tuple(block_durations)
        self.permanent_strike = permanent_strike
        self.max_body_bytes = max_body_bytes
        self.max_concurrency = max_concurrency
        self.max_concurrency_per_ip = max_concurrency_per_ip
        self.trusted_hops = trusted_hops
        self.state_ttl = state_ttl
        self.max_tracked_ips = max_tracked_ips
        self.clock = clock
        self._ips: dict[str, _IpState] = {}
        self._in_flight = 0
        self._last_purge = 0.0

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

    # -- state lifecycle ----------------------------------------------
    def _forgettable(self, state: _IpState, now: float) -> bool:
        """True when an entry may be dropped without lifting a block."""
        return (not state.permanent
                and now >= state.blocked_until
                and state.in_flight == 0)

    def _maybe_purge(self, now: float) -> None:
        """Expire idle state (TTL) and cap the table size (LRU).

        Runs when the table is over capacity, or at most once a
        minute otherwise. Permanent blocks and active blocks are
        never dropped.
        """
        over_cap = len(self._ips) > self.max_tracked_ips
        if not over_cap and now - self._last_purge < 60.0:
            return
        self._last_purge = now
        expired = [ip for ip, st in self._ips.items()
                   if self._forgettable(st, now)
                   and now - st.last_seen > self.state_ttl]
        for ip in expired:
            del self._ips[ip]
        if len(self._ips) > self.max_tracked_ips:
            droppable = sorted(
                (st.last_seen, ip) for ip, st in self._ips.items()
                if self._forgettable(st, now))
            excess = len(self._ips) - self.max_tracked_ips
            for _, ip in droppable[:excess]:
                del self._ips[ip]

    # -- main entry ---------------------------------------------------
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        ip = _client_ip(scope, self.trusted_hops)
        now = self.clock()
        state = self._ips.setdefault(ip, _IpState())
        state.last_seen = now
        # Purge after registering this IP so the table size check
        # includes it; the current entry is the most recently active,
        # so LRU eviction reaches it last.
        self._maybe_purge(now)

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

        # Per-IP concurrency cap: one client must not hold every slot.
        if state.in_flight >= self.max_concurrency_per_ip:
            self._log("ip_concurrency_cap", ip, state,
                      in_flight=state.in_flight)
            await _send_json(
                send, 503,
                {"error": "server_busy",
                 "detail": "Too many simultaneous requests from this "
                           "IP; retry shortly."},
                [(b"retry-after", b"1")])
            return

        # Global concurrency backstop.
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
        state.in_flight += 1
        try:
            await self.app(scope, counting_receive, guarded_send)
        except _OversizedAbort:
            pass
        finally:
            self._in_flight -= 1
            state.in_flight -= 1


class _OversizedAbort(Exception):
    """Internal: response already replaced with 413; stop the app."""
