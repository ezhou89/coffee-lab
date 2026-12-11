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
  Each visitor needs their own bucket. Keying on an address every
  visitor shares (Railway's edge hop, or the 100.64 peer) lets one
  client use up the limit and the concurrency cap for everyone else.

  1. X-Real-IP, when the header is present and every value is one
     valid IPv4 or IPv6 address and those values all agree. Railway's
     public-networking docs name this header as the client IP, and
     Railway staff say the edge replaces an incoming X-Real-IP, so a
     caller on the public path does not choose it. This code does not
     assume the live service always sends the header: that has not
     been observed here. A list, a port, junk, or two header lines
     that name different addresses is invalid, and the guard moves on
     to step 2. Whitespace is stripped. Bracketed IPv6 is accepted.
     An IPv4-mapped IPv6 address (::ffff:a.b.c.d) is stored as IPv4 so
     both spellings share a bucket. A zone id (any "%") or a value
     longer than 64 characters is invalid: a real address never needs
     either, and a zone id would otherwise mint a new key per spelling.

  2. The FIRST X-Forwarded-For entry, only when step 1 does not yield
     an address, and only when that first entry is one valid IP.
     Later entries are never the key. A Railway engineer described
     the edge chain as the visitor first and Railway's own hop
     second, and said the edge replaces an incoming X-Forwarded-For,
     which is why the leftmost entry is the visitor rather than a
     value the caller prepended. Railway does not document or
     guarantee that chain, so this step is only the fallback.
     Repeated X-Forwarded-For lines are joined in the order they
     arrived; they are not collapsed to the last line. A blank or
     invalid first entry is not skipped in favor of a later one.

  3. The direct TCP peer, only when it is a globally reachable
     address. Private, loopback, link-local, and CGNAT (100.64.0.0/10)
     peers are not keys. On Railway the peer is a shared 100.64
     address, and keying on it would put every visitor in one bucket.
     Python's ipaddress marks that range as not globally reachable;
     the CGNAT check is explicit so it does not depend on that.

  4. Otherwise one shared "unknown" bucket. The request is not
     rejected merely for a missing address, and it is not counted in
     a real visitor's bucket. That bucket has the same rate limit and
     concurrency cap as any other key, so unidentified clients share
     those limits with each other only. Each time a request lands
     there, the guard logs unknown_client at most once a minute, with
     no address and no header text.

  Private network, checked before any header. Railway private
  networking uses fd12::/16. Newer environments also have internal
  IPv4; the ranges that are not the public edge are the RFC1918
  blocks 10.0.0.0/8, 172.16.0.0/12, and 192.168.0.0/16. When the TCP
  peer is in one of those ranges, that peer is the key and X-Real-IP
  and X-Forwarded-For are not read. A caller on that path cannot
  pick or rotate its key by setting either header. Two different
  private peers stay two keys.

  The public path is not in those ranges. The app sees Railway's
  edge as a shared 100.64.0.0/10 address, which is CGNAT, and the
  steps above still apply. Ignoring the headers for every
  non-global peer would put those visitors in one bucket. CGNAT,
  loopback, and link-local peers are still not keys.

  MCP_XFF_TRUSTED_HOPS is ignored. A startup log line warns when the
  environment variable is set. It does not change which address is
  the key.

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
  MCP_XFF_TRUSTED_HOPS       ignored. Startup warns when it is set.
  MCP_STATE_TTL_SECONDS      idle per-IP state lifetime (default 3600)
  MCP_MAX_TRACKED_IPS        per-IP state table cap (default 10000)
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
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


# One bucket for requests that carry no usable client address.
# Not an IP, so it cannot collide with a visitor key.
UNKNOWN_CLIENT = "unknown"

# Railway's edge connects from this shared range. is_global is false
# for it on current CPython; the membership test does not rely on that.
# It is not a private-network peer: public requests keep the header key.
_CGNAT_V4 = ipaddress.ip_network("100.64.0.0/10")

# Railway private networking. fd12::/16 is the IPv6 range. Internal
# IPv4 on newer environments is RFC1918, which does not include the
# CGNAT edge range above. Only the ASGI client address is classified.
_RAILWAY_PRIVATE_V6 = ipaddress.ip_network("fd12::/16")
_RFC1918 = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)

# Longest normal spelling is an expanded IPv4-mapped address in
# brackets, under 50 characters. 64 leaves room for surrounding
# whitespace and rejects a multi-kilobyte zone id or other junk.
_MAX_IP_TEXT = 64

# How often to report that a request had no usable client address.
_UNKNOWN_LOG_INTERVAL = 60.0


def _parse_single_ip(raw: str) -> str | None:
    """Canonical address, or None when raw is not exactly one IP.

    Strips whitespace and one pair of brackets (IPv6). A list, a port,
    a zone id ("%"), a value longer than 64 characters, or any other
    extra text is rejected. IPv4-mapped IPv6 is folded to IPv4 so both
    spellings share a bucket.
    """
    if len(raw) > _MAX_IP_TEXT or "%" in raw:
        return None
    text = raw.strip()
    if not text or "," in text or any(ch.isspace() for ch in text):
        return None
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
        if (not text or "," in text or any(ch.isspace() for ch in text)
                or "[" in text or "]" in text):
            return None
    elif "[" in text or "]" in text:
        # "[2001:db8::1]:443" and other port or junk forms.
        return None
    # Dotted IPv4 with a port. A bare IPv6 address has more than one colon.
    if text.count(":") == 1 and "." in text:
        return None
    try:
        parsed = ipaddress.ip_address(text)
    except ValueError:
        return None
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    return str(parsed)


def _header_values(scope, name: bytes) -> list[str]:
    """Every value of one header, in arrival order.

    Repeated ASGI header lines are all kept. A dict built from the
    header list would keep only the last line.
    """
    wanted = name.lower()
    values: list[str] = []
    for key, value in scope.get("headers") or []:
        if key.lower() == wanted:
            values.append(value.decode("latin-1"))
    return values


def _from_x_real_ip(scope) -> str | None:
    """The X-Real-IP address, or None when the header is absent or unusable.

    None covers both cases on purpose: a missing header and an invalid
    one take the same next step. Conflicting repeated values are
    unusable even when each value is itself a valid address.
    """
    values = _header_values(scope, b"x-real-ip")
    if not values:
        return None
    parsed: list[str] = []
    for value in values:
        ip = _parse_single_ip(value)
        if ip is None:
            return None
        parsed.append(ip)
    if len(set(parsed)) != 1:
        return None
    return parsed[0]


def _from_x_forwarded_for(scope) -> str | None:
    """The first X-Forwarded-For entry, when that entry is one valid IP.

    Used only after X-Real-IP did not yield an address. Repeated header
    lines are joined in order so the leftmost entry stays first.
    """
    values = _header_values(scope, b"x-forwarded-for")
    if not values:
        return None
    first = ",".join(values).split(",", 1)[0]
    return _parse_single_ip(first)


def _peer_text(scope) -> str | None:
    """Canonical TCP peer, or None when the client address is unusable."""
    client = scope.get("client")
    if not client:
        return None
    host = client[0]
    if not isinstance(host, str):
        return None
    return _parse_single_ip(host)


def _is_railway_private_peer(ip_text: str) -> bool:
    """True for a Railway private-network peer, false for the CGNAT edge.

    fd12::/16 and RFC1918 are the private network. 100.64.0.0/10 is
    the address the app sees for public requests, so it is not included.
    """
    addr = ipaddress.ip_address(ip_text)
    if isinstance(addr, ipaddress.IPv6Address):
        return addr in _RAILWAY_PRIVATE_V6
    if isinstance(addr, ipaddress.IPv4Address):
        return any(addr in net for net in _RFC1918)
    return False


def _from_public_peer(scope) -> str | None:
    """The TCP peer when it is globally reachable, else None.

    Private, loopback, link-local, and CGNAT peers return None so they
    cannot become a shared bucket. A Railway private-network peer is
    handled earlier and does not reach this function.
    """
    ip_text = _peer_text(scope)
    if ip_text is None:
        return None
    addr = ipaddress.ip_address(ip_text)
    if isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT_V4:
        return None
    if not addr.is_global:
        return None
    return ip_text


def _client_ip(scope) -> str:
    """Client key. See the module docstring for the order and why.

    A Railway private-network peer is returned before any header is
    read, so that caller cannot select the key.
    """
    peer = _peer_text(scope)
    if peer is not None and _is_railway_private_peer(peer):
        return peer
    real = _from_x_real_ip(scope)
    if real is not None:
        return real
    forwarded = _from_x_forwarded_for(scope)
    if forwarded is not None:
        return forwarded
    peer = _from_public_peer(scope)
    if peer is not None:
        return peer
    return UNKNOWN_CLIENT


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
        self.state_ttl = state_ttl
        self.max_tracked_ips = max_tracked_ips
        self.clock = clock
        self._ips: dict[str, _IpState] = {}
        self._in_flight = 0
        self._last_purge = 0.0
        self._last_unknown_log = float("-inf")

    # -- logging ------------------------------------------------------
    def _note_unknown_client(self, now: float) -> None:
        """Report an unkeyed request, at most once per minute.

        The line has no address and no header text. It exists so an
        operator can see that visitors are landing in the shared
        unknown bucket.
        """
        if now - self._last_unknown_log < _UNKNOWN_LOG_INTERVAL:
            return
        self._last_unknown_log = now
        logger.warning(json.dumps({
            "event": "unknown_client",
            "ts": datetime.now(timezone.utc).isoformat(),
        }))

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

        ip = _client_ip(scope)
        now = self.clock()
        if ip == UNKNOWN_CLIENT:
            self._note_unknown_client(now)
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


def _fmt_num(value: float | int) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def xff_trusted_hops_configured(environ: dict | None = None) -> bool:
    """True when MCP_XFF_TRUSTED_HOPS is set to a non-empty value.

    An empty value is treated as unset. The value itself is never
    applied and is not included in the startup log.
    """
    env = os.environ if environ is None else environ
    raw = env.get("MCP_XFF_TRUSTED_HOPS")
    return raw is not None and str(raw).strip() != ""


def log_startup_policy(guard: AbuseGuardMiddleware, *,
                       xff_trusted_hops_set: bool) -> None:
    """Log the client-IP policy and the effective limits, once.

    One line, no addresses, no network call, and no effect on whether
    the process keeps starting. When MCP_XFF_TRUSTED_HOPS is set the
    line is a warning and says the variable is ignored.
    """
    message = (
        "abuse-guard client key: a private-network peer (IPv6 fd12 or "
        "an RFC1918 address) is the key and forwarding headers are "
        "ignored; otherwise X-Real-IP when that header is one valid "
        "address; if it is absent or invalid, the first "
        "X-Forwarded-For entry is used; the last X-Forwarded-For entry "
        "is never used; otherwise a globally reachable TCP peer is "
        "the key; loopback, link-local, and CGNAT peers are not keys; "
        "requests with no usable address share one unknown bucket and "
        "are still served; "
        f"rate_limit={_fmt_num(guard.rate_limit)} per "
        f"{_fmt_num(guard.rate_window)}s; "
        f"max_body_bytes={_fmt_num(guard.max_body_bytes)}; "
        f"max_concurrency={_fmt_num(guard.max_concurrency)}; "
        f"max_concurrency_per_ip={_fmt_num(guard.max_concurrency_per_ip)}; "
        f"state_ttl={_fmt_num(guard.state_ttl)}s; "
        f"max_tracked_ips={_fmt_num(guard.max_tracked_ips)}"
    )
    if xff_trusted_hops_set:
        message += "; MCP_XFF_TRUSTED_HOPS is set and ignored"
        logger.warning(message)
    else:
        logger.info(message)
