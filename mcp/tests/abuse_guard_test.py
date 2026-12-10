"""Tests for coffee_mcp.abuse_guard.AbuseGuardMiddleware.

Drives the middleware directly as ASGI with a stub app and a fake
clock, proving the approved abuse policy (2026-12-09):
  - a normal client is unaffected
  - a hammering IP gets blocked (429)
  - blocks escalate 1 min -> 5 min -> 15 min
  - the third strike is permanent (never lifts)
  - an oversized body is rejected (413), via Content-Length and
    via streamed chunks with no header
  - a different IP is unaffected by another IP's block
  - the global concurrency backstop rejects excess requests (503)

Plus the 2026-12-10 hardening, with the client key corrected for
Railway's described header shape (X-Real-IP is the visitor,
X-Forwarded-For is "visitor, railway-hop", peer is 100.64.x.x):
  - distinct X-Real-IP values are distinct buckets even when the
    last X-Forwarded-For entry and the peer are shared
  - one visitor exhausting the limit does not 429 another
  - a spoofed X-Forwarded-For prefix does not change the key while
    X-Real-IP is present
  - when X-Real-IP is absent or invalid, the first X-Forwarded-For
    entry is the key and the last entry is not
  - repeated or comma-joined header values are handled without
    keeping only the last header line
  - a loopback, link-local, or CGNAT peer with no usable header shares
    one unknown bucket and does not block a real visitor
  - a Railway private-network peer (fd12 or RFC1918) is keyed on that
    peer, so a spoofed X-Real-IP or X-Forwarded-For cannot pick or
    rotate the key; a CGNAT peer still keys on X-Real-IP
  - MCP_XFF_TRUSTED_HOPS does not change the client key
  - idle per-IP state expires after the TTL (strikes forgotten)
  - the state table is capped, LRU-evicted, and never evicts a
    permanent block
  - the per-IP concurrency cap is per visitor
  - a zone id or an overlong header value is rejected and falls through
  - an unknown-bucket request logs unknown_client at most once a minute
  - startup logs one line and warns when MCP_XFF_TRUSTED_HOPS is set

Run: uv run python tests/abuse_guard_test.py
"""
import asyncio
import json
import logging
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coffee_mcp.abuse_guard import (  # noqa: E402
    AbuseGuardMiddleware,
    log_startup_policy,
    xff_trusted_hops_configured,
)


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name
          + (f" — {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


class FakeClock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class _GuardLogs:
    """Capture abuse-guard log records for one block of checks."""

    def __init__(self):
        self.records = []
        self._logger = logging.getLogger("coffee_mcp.abuse_guard")
        self._handler = logging.Handler()
        self._handler.setLevel(logging.DEBUG)
        self._handler.emit = self.records.append
        self._prev_level = logging.NOTSET
        self._prev_propagate = True

    def __enter__(self):
        self._prev_level = self._logger.level
        self._prev_propagate = self._logger.propagate
        self._logger.addHandler(self._handler)
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False
        return self

    def __exit__(self, exc_type, exc, tb):
        self._logger.removeHandler(self._handler)
        self._logger.setLevel(self._prev_level)
        self._logger.propagate = self._prev_propagate
        return False

    def clear(self):
        self.records.clear()


async def stub_app(scope, receive, send):
    # Drain the request body like a real app would.
    while True:
        message = await receive()
        if message["type"] == "http.request" and not message.get(
                "more_body", False):
            break
        if message["type"] == "http.disconnect":
            break
    body = b'{"ok":true}'
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


# Railway's described public-path shape: visitor first, edge hop second,
# TCP peer in the shared CGNAT range. Not observed on the live service.
RAILWAY_HOP = "100.64.0.8"
RAILWAY_PEER = ("100.64.1.5", 43210)
_IPV4 = re.compile(r"\d+\.\d+\.\d+\.\d+")


class _Unset:
    pass


_UNSET = _Unset()


def _append_header(headers, name, value):
    if value is None:
        return
    items = value if isinstance(value, (list, tuple)) else (value,)
    for item in items:
        headers.append((name, str(item).encode()))


async def call(app, ip="203.0.113.7", body=b"{}", headers_extra=(),
               chunked=False, real_ip=_UNSET, xff=_UNSET,
               peer=RAILWAY_PEER):
    """One request.

    With neither real_ip nor xff passed, the headers are Railway-shaped:
    X-Real-IP is `ip` and X-Forwarded-For is "`ip`, <railway hop>".
    Passing either header leaves the other unset unless it is passed too.
    None omits a header. A list sends repeated header lines.
    ip=None sends no X-Real-IP or X-Forwarded-For header.
    """
    if real_ip is _UNSET and xff is _UNSET:
        real_ip = ip
        xff = None if ip is None else f"{ip}, {RAILWAY_HOP}"
    else:
        if real_ip is _UNSET:
            real_ip = None
        if xff is _UNSET:
            xff = None
    headers = [(b"host", b"example.test"),
               (b"content-type", b"application/json")]
    _append_header(headers, b"x-real-ip", real_ip)
    _append_header(headers, b"x-forwarded-for", xff)
    if not chunked:
        headers.append((b"content-length", str(len(body)).encode()))
    headers.extend(headers_extra)
    scope = {"type": "http", "http_version": "1.1", "method": "POST",
             "path": "/mcp", "query_string": b"", "headers": headers,
             "client": peer, "server": ("example.test", 80),
             "scheme": "http"}
    sent = []
    if chunked:
        chunks = [body[i:i + 100] for i in range(0, len(body), 100)]
        messages = [{"type": "http.request", "body": c,
                     "more_body": i < len(chunks) - 1}
                    for i, c in enumerate(chunks)]
    else:
        messages = [{"type": "http.request", "body": body,
                     "more_body": False}]

    async def receive():
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    status = next(m["status"] for m in sent
                  if m["type"] == "http.response.start")
    return status


def make_guard(clock, **overrides):
    params = dict(rate_limit=5, rate_window=60.0,
                  block_durations=(60.0, 300.0, 900.0),
                  max_body_bytes=1024, max_concurrency=32, clock=clock)
    params.update(overrides)
    return AbuseGuardMiddleware(stub_app, **params)


async def hammer(guard, ip, n):
    statuses = []
    for _ in range(n):
        statuses.append(await call(guard, ip=ip))
    return statuses


async def main():
    clock = FakeClock()
    guard = make_guard(clock)
    ip = "203.0.113.7"

    # 1. Normal client unaffected: exactly the limit passes.
    statuses = await hammer(guard, ip, 5)
    check("normal client under limit passes", all(s == 200 for s in statuses),
          str(statuses))

    # 2. Hammering: the next request trips strike 1 -> 429, and the IP
    #    stays blocked.
    check("over-limit request is 429", await call(guard, ip=ip) == 429)
    check("blocked IP stays 429", await call(guard, ip=ip) == 429)

    # 3. A different visitor is unaffected. Both requests use Railway's
    #    shape, so they share the last XFF entry and the 100.64 peer.
    check("other IP unaffected", await call(guard, ip="198.51.100.9") == 200)
    check("visitors do not share the railway hop or the peer",
          ip in guard._ips and "198.51.100.9" in guard._ips
          and RAILWAY_HOP not in guard._ips
          and RAILWAY_PEER[0] not in guard._ips)

    # 4. Strike 1 lifts after 60 s (not before).
    clock.advance(59)
    check("strike 1 still active at 59s", await call(guard, ip=ip) == 429)
    clock.advance(2)
    check("strike 1 lifted after 60s", await call(guard, ip=ip) == 200)

    # 5. Strike 2 escalates to 300 s.
    await hammer(guard, ip, 5)  # refill the window (first was the probe above)
    check("second violation is 429", await call(guard, ip=ip) == 429)
    clock.advance(61)
    check("strike 2 still active at 61s", await call(guard, ip=ip) == 429)
    clock.advance(240)
    check("strike 2 lifted after 300s", await call(guard, ip=ip) == 200)

    # 6. Strike 3 is permanent: nominal 900 s pass, still blocked.
    await hammer(guard, ip, 5)
    check("third violation is 429", await call(guard, ip=ip) == 429)
    clock.advance(901)
    check("strike 3 still blocked after 900s (permanent)",
          await call(guard, ip=ip) == 429)
    clock.advance(10_000_000)
    check("strike 3 never lifts", await call(guard, ip=ip) == 429)

    # 7. Oversized body via Content-Length -> 413 (fresh IP).
    big = b"x" * 2048
    check("oversized Content-Length is 413",
          await call(guard, ip="192.0.2.55", body=big) == 413)

    # 8. Oversized body streamed in chunks, no Content-Length -> 413.
    check("oversized chunked body is 413",
          await call(guard, ip="192.0.2.56", body=big, chunked=True) == 413)

    # 9. Global concurrency backstop: one in-flight request total,
    #    a second (from a different IP) gets 503.
    clock2 = FakeClock()
    release = asyncio.Event()

    async def slow_app(scope, receive, send):
        await receive()
        await release.wait()
        body = b"{}"
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-length", b"2")]})
        await send({"type": "http.response.body", "body": body})

    guard2 = AbuseGuardMiddleware(
        slow_app, rate_limit=100, rate_window=60.0, max_body_bytes=1024,
        max_concurrency=1, clock=clock2)
    first = asyncio.create_task(call(guard2, ip="203.0.113.99"))
    await asyncio.sleep(0.05)
    check("excess concurrent request is 503",
          await call(guard2, ip="203.0.113.98") == 503)
    release.set()
    check("first request completes 200", await first == 200)

    # 10. X-Real-IP wins over a spoofed X-Forwarded-For prefix. The
    #     fallback to the first XFF entry applies only when X-Real-IP
    #     is absent or invalid.
    clock3 = FakeClock()
    guard3 = make_guard(clock3)
    victim = "203.0.113.7"
    statuses = []
    for i in range(5):
        statuses.append(await call(
            guard3, real_ip=victim,
            xff=f"10.9.9.{i}, {victim}, {RAILWAY_HOP}"))
    check("spoofed XFF prefix does not change the X-Real-IP key",
          all(s == 200 for s in statuses), str(statuses))
    check("spoofed XFF prefix does not dodge the limit",
          await call(guard3, real_ip=victim,
                     xff=f"8.8.8.8, {RAILWAY_HOP}") == 429)
    check("spoofed XFF prefix is not its own bucket",
          "10.9.9.0" not in guard3._ips and "8.8.8.8" not in guard3._ips
          and victim in guard3._ips and RAILWAY_HOP not in guard3._ips)
    check("different X-Real-IP is a different client",
          await call(guard3, ip="198.51.100.9") == 200)
    check("X-Real-IP alone matches the Railway-shaped client",
          await call(guard3, real_ip=victim, xff=None) == 429)

    # Two visitors, same last XFF entry, same 100.64 peer.
    clock_two = FakeClock()
    guard_two = make_guard(clock_two, rate_limit=3)
    visitor_a = "203.0.113.21"
    visitor_b = "203.0.113.22"
    statuses_a = [await call(guard_two, ip=visitor_a) for _ in range(3)]
    check("distinct X-Real-IP values get distinct buckets",
          statuses_a == [200, 200, 200]
          and await call(guard_two, ip=visitor_a) == 429
          and await call(guard_two, ip=visitor_b) == 200,
          str(statuses_a))
    check("one visitor over limit does not block the other",
          set(guard_two._ips) == {visitor_a, visitor_b})

    # 11. No usable header: loopback, link-local, and CGNAT peers share
    #     one unknown bucket. An RFC1918 peer is its own key (private
    #     network), with or without headers. A globally reachable peer
    #     is the key only when both headers are unusable.
    #     MCP_XFF_TRUSTED_HOPS does not change that key.
    clock4 = FakeClock()
    guard4 = make_guard(clock4, rate_limit=3)
    headerless = [
        ("100.64.1.5", 1111),
        ("100.64.8.8", 2222),
        ("127.0.0.1", 4444),
    ]
    headerless_statuses = [
        await call(guard4, ip=None, peer=peer) for peer in headerless]
    check("headerless CGNAT and loopback share the unknown bucket",
          headerless_statuses == [200, 200, 200],
          str(headerless_statuses))
    check("headerless RFC1918 peer is its own key",
          await call(guard4, ip=None, peer=("10.0.0.1", 3333)) == 200
          and set(guard4._ips) == {"unknown", "10.0.0.1"},
          str(set(guard4._ips)))
    check("link-local peer also uses the unknown bucket",
          await call(guard4, ip=None, peer=("169.254.1.1", 1)) == 429)
    check("unknown bucket does not block a real visitor",
          await call(guard4, ip="203.0.113.40") == 200)
    check("visitor bucket stays separate from unknown",
          set(guard4._ips) == {"unknown", "10.0.0.1", "203.0.113.40"})

    clock_pub = FakeClock()
    guard_pub = make_guard(clock_pub, rate_limit=2)
    await call(guard_pub, ip=None, peer=("1.2.3.4", 9))
    await call(guard_pub, ip=None, peer=("1.2.3.4", 9))
    check("public peer is the key when headers are absent",
          await call(guard_pub, ip=None, peer=("1.2.3.4", 9)) == 429)
    check("a different public peer is a different key",
          await call(guard_pub, ip=None, peer=("8.8.8.8", 9)) == 200
          and "unknown" not in guard_pub._ips
          and "1.2.3.4" in guard_pub._ips)

    clock_hops = FakeClock()
    guard_hops = make_guard(clock_hops, rate_limit=2)
    previous_hops = os.environ.get("MCP_XFF_TRUSTED_HOPS")
    os.environ["MCP_XFF_TRUSTED_HOPS"] = "2"
    try:
        check("MCP_XFF_TRUSTED_HOPS set in the environment is ignored",
              xff_trusted_hops_configured() is True)
        await call(guard_hops, ip=victim)
        await call(guard_hops, ip=victim)
        check("MCP_XFF_TRUSTED_HOPS does not select the shared XFF hop",
              await call(guard_hops, ip=victim) == 429
              and victim in guard_hops._ips
              and RAILWAY_HOP not in guard_hops._ips)
        check("MCP_XFF_TRUSTED_HOPS does not let one visitor block another",
              await call(guard_hops, ip="198.51.100.77") == 200)
    finally:
        if previous_hops is None:
            os.environ.pop("MCP_XFF_TRUSTED_HOPS", None)
        else:
            os.environ["MCP_XFF_TRUSTED_HOPS"] = previous_hops

    # 12. TTL expiry: an idle IP's state (and strikes) is forgotten.
    clock5 = FakeClock()
    guard5 = make_guard(clock5, state_ttl=600.0)
    ip5 = "203.0.113.50"
    await hammer(guard5, ip5, 5)
    check("ttl setup: violation is 429", await call(guard5, ip=ip5) == 429)
    clock5.advance(61)  # strike-1 block (60 s) has expired
    check("ttl setup: block lifted", await call(guard5, ip=ip5) == 200)
    clock5.advance(601)  # now idle longer than the TTL
    await call(guard5, ip="198.51.100.1")  # any request triggers purge
    check("idle state is purged after TTL", ip5 not in guard5._ips)
    # A fresh violation is strike 1 again (60 s), not strike 2 (300 s).
    await hammer(guard5, ip5, 5)
    check("post-TTL violation is 429", await call(guard5, ip=ip5) == 429)
    clock5.advance(61)
    check("post-TTL block is strike-1 length (60s)",
          await call(guard5, ip=ip5) == 200)

    # 13. Table cap: LRU eviction, permanent blocks never evicted.
    clock6 = FakeClock()
    guard6 = make_guard(clock6, max_tracked_ips=3, state_ttl=100000.0)
    bad = "203.0.113.66"
    for _ in range(3):  # three violation rounds -> permanent block
        await hammer(guard6, bad, 5)
        await call(guard6, ip=bad)
        clock6.advance(901)
    check("cap setup: third strike is permanent",
          guard6._ips[bad].permanent)
    for i in range(5):
        clock6.advance(1)
        await call(guard6, ip=f"198.51.100.{i}")
    check("state table stays within the cap",
          len(guard6._ips) <= 3, str(len(guard6._ips)))
    check("permanent block survives eviction",
          bad in guard6._ips and await call(guard6, ip=bad) == 429)

    # 14. Per-IP concurrency cap is per visitor. Both requests share
    #     the Railway hop and the 100.64 peer; only the X-Real-IP differs.
    #     One client's excess is 503 while another client still gets
    #     through (global cap is higher).
    clock7 = FakeClock()
    release7 = asyncio.Event()

    async def slow_app7(scope, receive, send):
        await receive()
        await release7.wait()
        body = b"{}"
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-length", b"2")]})
        await send({"type": "http.response.body", "body": body})

    guard7 = AbuseGuardMiddleware(
        slow_app7, rate_limit=100, rate_window=60.0, max_body_bytes=1024,
        max_concurrency=32, max_concurrency_per_ip=1, clock=clock7)
    first7 = asyncio.create_task(call(guard7, ip="203.0.113.77"))
    await asyncio.sleep(0.05)
    check("same-IP excess concurrent request is 503",
          await call(guard7, ip="203.0.113.77") == 503)
    other7 = asyncio.create_task(call(guard7, ip="203.0.113.78"))
    await asyncio.sleep(0.05)
    check("per-visitor concurrency keys are the visitors, not the hop",
          set(guard7._ips) == {"203.0.113.77", "203.0.113.78"})
    release7.set()
    check("first same-IP request completes 200", await first7 == 200)
    check("other-IP request completes 200", await other7 == 200)

    # 15. X-Real-IP absent: first XFF entry, never the last.
    clock_xff = FakeClock()
    guard_xff = make_guard(clock_xff, rate_limit=2)
    await call(guard_xff, real_ip=None, xff=f"{victim}, 198.51.100.50")
    await call(guard_xff, real_ip=None, xff=f"{victim}, 198.51.100.50")
    check("absent X-Real-IP keys on the first XFF entry",
          await call(guard_xff, real_ip=None,
                     xff=f"{victim}, 198.51.100.50") == 429
          and victim in guard_xff._ips
          and "198.51.100.50" not in guard_xff._ips)
    check("absent X-Real-IP does not key on the last XFF entry",
          await call(guard_xff, real_ip=None,
                     xff=f"198.51.100.9, {victim}") == 200)
    guard_blank = make_guard(FakeClock(), rate_limit=5)
    await call(guard_blank, real_ip=None, xff=f", {victim}")
    check("blank first XFF entry falls through to unknown, not a later IP",
          set(guard_blank._ips) == {"unknown"})

    # 16. Malformed X-Real-IP falls through to the first XFF entry.
    clock_bad = FakeClock()
    guard_bad = make_guard(clock_bad, rate_limit=3)
    bad_values = ["not-an-ip", f"{victim}:443", f"{victim}, {RAILWAY_HOP}",
                  "203.0.113.007", "", "   ", f"[{victim}]:80"]
    bad_statuses = [
        await call(guard_bad, real_ip=bad, xff=f"{victim}, {RAILWAY_HOP}")
        for bad in bad_values]
    check("malformed X-Real-IP falls through to the first XFF entry",
          bad_statuses[:3] == [200, 200, 200]
          and bad_statuses[3] == 429
          and victim in guard_bad._ips
          and RAILWAY_HOP not in guard_bad._ips,
          str(bad_statuses))
    check("later malformed X-Real-IP values stay on that same XFF key",
          all(status == 429 for status in bad_statuses[3:]))

    # 17. Repeated headers and comma-joined values.
    clock_dup = FakeClock()
    guard_dup = make_guard(clock_dup, rate_limit=5)
    await call(guard_dup,
               real_ip=["203.0.113.10", "198.51.100.9"],
               xff=f"203.0.113.50, {RAILWAY_HOP}")
    check("conflicting X-Real-IP lines fall through to the first XFF entry",
          set(guard_dup._ips) == {"203.0.113.50"})
    clock_mix = FakeClock()
    guard_mix = make_guard(clock_mix, rate_limit=5)
    await call(guard_mix, real_ip=["203.0.113.10", "not-an-ip"],
               xff=f"198.51.100.70, {RAILWAY_HOP}")
    check("one valid X-Real-IP line plus junk falls through",
          set(guard_mix._ips) == {"198.51.100.70"})

    clock_same = FakeClock()
    guard_same = make_guard(clock_same, rate_limit=2)
    await call(guard_same,
               real_ip=["203.0.113.10", "  203.0.113.10  "],
               xff=f"198.51.100.9, {RAILWAY_HOP}")
    await call(guard_same, real_ip="203.0.113.10",
               xff=f"8.8.8.8, {RAILWAY_HOP}")
    check("agreeing X-Real-IP lines win over X-Forwarded-For",
          await call(guard_same, real_ip="203.0.113.10",
                     xff=f"1.2.3.4, {RAILWAY_HOP}") == 429
          and set(guard_same._ips) == {"203.0.113.10"})

    clock_comma = FakeClock()
    guard_comma = make_guard(clock_comma, rate_limit=5)
    await call(guard_comma, real_ip="203.0.113.10, 203.0.113.10",
               xff=f"198.51.100.20, {RAILWAY_HOP}")
    check("comma-joined X-Real-IP is invalid and falls through",
          set(guard_comma._ips) == {"198.51.100.20"})

    clock_lines = FakeClock()
    guard_lines = make_guard(clock_lines, rate_limit=5)
    await call(guard_lines, real_ip=None,
               xff=[f"203.0.113.10, {RAILWAY_HOP}", "198.51.100.99"])
    check("repeated XFF lines keep the first entry, not the last line",
          set(guard_lines._ips) == {"203.0.113.10"})

    # 18. IPv6 forms, brackets, whitespace, and IPv4-mapped addresses.
    clock_v6 = FakeClock()
    guard_v6 = make_guard(clock_v6, rate_limit=4)
    v6_forms = ["2001:db8::1", "[2001:db8::1]", "  2001:db8::1  ",
                "2001:0db8:0000::1"]
    v6_statuses = [
        await call(guard_v6, real_ip=form,
                   xff=f"198.51.100.1, {RAILWAY_HOP}")
        for form in v6_forms]
    check("IPv6 spellings and brackets share one bucket",
          v6_statuses == [200, 200, 200, 200]
          and set(guard_v6._ips) == {"2001:db8::1"},
          str((v6_statuses, set(guard_v6._ips))))
    check("another IPv6 visitor is a different bucket",
          await call(guard_v6, real_ip="2001:db8::2",
                     xff=f"2001:db8::1, {RAILWAY_HOP}") == 200)

    clock_map = FakeClock()
    guard_map = make_guard(clock_map, rate_limit=2)
    await call(guard_map, real_ip="::ffff:203.0.113.7",
               xff=f"198.51.100.1, {RAILWAY_HOP}")
    await call(guard_map, real_ip="203.0.113.7",
               xff=f"8.8.8.8, {RAILWAY_HOP}")
    check("IPv4-mapped IPv6 shares the IPv4 visitor bucket",
          await call(guard_map, real_ip="203.0.113.7",
                     xff=f"1.1.1.1, {RAILWAY_HOP}") == 429
          and set(guard_map._ips) == {"203.0.113.7"})

    clock_ws = FakeClock()
    guard_ws = make_guard(clock_ws, rate_limit=2)
    await call(guard_ws, real_ip="  203.0.113.10  ",
               xff=f"198.51.100.1, {RAILWAY_HOP}")
    await call(guard_ws, real_ip="203.0.113.10",
               xff=f"198.51.100.2, {RAILWAY_HOP}")
    check("whitespace around X-Real-IP does not split the bucket",
          await call(guard_ws, real_ip="203.0.113.10") == 429
          and set(guard_ws._ips) == {"203.0.113.10"})

    # X-Real-IP still wins when the peer itself is a public address.
    clock_win = FakeClock()
    guard_win = make_guard(clock_win, rate_limit=2)
    await call(guard_win, real_ip="203.0.113.10",
               xff=f"1.2.3.4, {RAILWAY_HOP}", peer=("8.8.8.8", 1))
    await call(guard_win, real_ip="203.0.113.10",
               xff=None, peer=("8.8.8.8", 1))
    check("X-Real-IP wins over a public peer",
          await call(guard_win, real_ip="203.0.113.10",
                     peer=("8.8.8.8", 1)) == 429
          and "8.8.8.8" not in guard_win._ips
          and "203.0.113.10" in guard_win._ips)

    # 19. Zone ids are not keys. Spellings of one address fall through
    #     to the first X-Forwarded-For entry, including a multi-kilobyte
    #     zone id. The bare address is not kept by stripping the zone.
    clock_zone = FakeClock()
    guard_zone = make_guard(clock_zone, rate_limit=10)
    zone_fallback = "203.0.113.80"
    zone_forms = [
        "2001:db8::1%eth0",
        "2001:db8::1%25eth0",
        "2001:db8::1%a",
        "2001:db8::1%b",
        "[2001:db8::1%eth0]",
    ]
    for form in zone_forms:
        await call(guard_zone, real_ip=form,
                   xff=f"{zone_fallback}, {RAILWAY_HOP}")
    long_zone = "2001:db8::1%" + ("z" * 8000)
    check("zone-id spellings fall through to the first XFF entry",
          await call(guard_zone, real_ip=long_zone,
                     xff=f"{zone_fallback}, {RAILWAY_HOP}") == 200
          and set(guard_zone._ips) == {zone_fallback})
    check("a very long zone id is not stored as a key",
          long_zone not in guard_zone._ips
          and "2001:db8::1" not in guard_zone._ips
          and all(len(key) <= 64 for key in guard_zone._ips))
    guard_zone_xff = make_guard(FakeClock(), rate_limit=5)
    await call(guard_zone_xff, real_ip=None,
               xff=f"2001:db8::1%eth0, {zone_fallback}")
    check("a zone id in the first XFF entry falls through to unknown",
          set(guard_zone_xff._ips) == {"unknown"})

    # 20. unknown_client is logged at most once a minute, with no
    #     address and no header text.
    clock_unk = FakeClock()
    guard_unk = make_guard(clock_unk, rate_limit=100)
    with _GuardLogs() as logs:
        await call(guard_unk, ip=None)
        await call(guard_unk, ip=None)
        unk_events = [json.loads(r.getMessage()) for r in logs.records
                      if "unknown_client" in r.getMessage()]
        check("unknown bucket logs unknown_client once per burst",
              len(unk_events) == 1
              and unk_events[0].get("event") == "unknown_client")
        check("unknown_client log has no address or header",
              set(unk_events[0]) == {"event", "ts"}
              and _IPV4.search(logs.records[0].getMessage()) is None
              and "100.64" not in logs.records[0].getMessage()
              and "%" not in logs.records[0].getMessage())
        clock_unk.advance(59)
        await call(guard_unk, ip=None)
        unk_events = [r for r in logs.records
                      if "unknown_client" in r.getMessage()]
        check("unknown_client stays quiet inside the minute",
              len(unk_events) == 1)
        clock_unk.advance(1)
        await call(guard_unk, ip=None)
        unk_events = [r for r in logs.records
                      if "unknown_client" in r.getMessage()]
        check("unknown_client logs again after a minute",
              len(unk_events) == 2)
        await call(guard_unk, ip="203.0.113.81")
        unk_events = [r for r in logs.records
                      if "unknown_client" in r.getMessage()]
        check("a real visitor does not log unknown_client",
              len(unk_events) == 2
              and set(guard_unk._ips) == {"unknown", "203.0.113.81"})

    # 21. Startup self-check: one line, no addresses, warning only when
    #     the ignored env var is set. Does not contact the network.
    with _GuardLogs() as logs:
        sample = make_guard(
            FakeClock(), rate_limit=60, rate_window=60.0,
            max_body_bytes=65536, max_concurrency=32,
            max_concurrency_per_ip=8, state_ttl=3600.0,
            max_tracked_ips=10000)
        log_startup_policy(sample, xff_trusted_hops_set=False)
        check("startup self-check is one line", len(logs.records) == 1)
        line = logs.records[0].getMessage()
        check("startup line names the header, peer rule, and limits",
              "X-Real-IP" in line
              and "first X-Forwarded-For" in line
              and "TCP peer" in line
              and "link-local" in line
              and "unknown" in line
              and "CGNAT" in line
              and "private-network peer" in line
              and "forwarding headers are ignored" in line
              and "rate_limit=60 per 60s" in line
              and "max_body_bytes=65536" in line
              and "max_concurrency=32" in line
              and "max_concurrency_per_ip=8" in line
              and "state_ttl=3600s" in line
              and "max_tracked_ips=10000" in line)
        check("startup line contains no addresses",
              "100.64" not in line and _IPV4.search(line) is None
              and "::" not in line)
        check("startup without MCP_XFF_TRUSTED_HOPS is info",
              logs.records[0].levelno == logging.INFO)
        logs.clear()
        log_startup_policy(sample, xff_trusted_hops_set=True)
        warned = logs.records[0].getMessage()
        check("startup warns once when MCP_XFF_TRUSTED_HOPS is set",
              len(logs.records) == 1
              and logs.records[0].levelno == logging.WARNING
              and "MCP_XFF_TRUSTED_HOPS is set and ignored" in warned
              and "link-local" in warned
              and _IPV4.search(warned) is None)
        check("env helper ignores an empty MCP_XFF_TRUSTED_HOPS",
              xff_trusted_hops_configured({}) is False
              and xff_trusted_hops_configured(
                  {"MCP_XFF_TRUSTED_HOPS": ""}) is False
              and xff_trusted_hops_configured(
                  {"MCP_XFF_TRUSTED_HOPS": "  "}) is False
              and xff_trusted_hops_configured(
                  {"MCP_XFF_TRUSTED_HOPS": "1"}) is True)

    # 22. A private-network source cannot pick or rotate its key by
    #     setting X-Real-IP or X-Forwarded-For. The public edge peer
    #     (100.64) still keys on X-Real-IP, so visitors stay split.
    clock_priv = FakeClock()
    guard_priv = make_guard(clock_priv, rate_limit=5)
    v6_peer = ("fd12:aa0f:ce34:1::20", 9000)
    v6_key = "fd12:aa0f:ce34:1::20"
    spoofed = []
    for i in range(5):
        spoofed.append(await call(
            guard_priv,
            real_ip=f"203.0.113.{i + 1}",
            xff=f"198.51.100.{i + 1}, 203.0.113.{i + 1}",
            peer=v6_peer))
    sixth = await call(
        guard_priv,
        real_ip="198.51.100.50",
        xff="203.0.113.99, 198.51.100.50",
        peer=("fd12:aa0f:ce34:1:0:0:0:20", 9001))
    check("private IPv6 spoofed headers stay on one key",
          spoofed == [200, 200, 200, 200, 200] and sixth == 429,
          str(spoofed + [sixth]))
    check("private IPv6 key is the peer, not the spoofed headers",
          set(guard_priv._ips) == {v6_key}, str(set(guard_priv._ips)))

    clock_v4 = FakeClock()
    guard_v4 = make_guard(clock_v4, rate_limit=2)
    v4_peer = ("10.175.254.20", 4000)
    v4_statuses = [
        await call(guard_v4, real_ip=None, xff="1.2.3.4, 5.6.7.8",
                   peer=v4_peer),
        await call(guard_v4, real_ip=None, xff="9.9.9.9", peer=v4_peer),
        await call(guard_v4, real_ip="203.0.113.8", xff="203.0.113.8",
                   peer=v4_peer),
    ]
    check("private IPv4 spoof cannot rotate the key",
          v4_statuses == [200, 200, 429]
          and set(guard_v4._ips) == {"10.175.254.20"},
          str(v4_statuses) + " " + str(set(guard_v4._ips)))
    other_private = await call(
        guard_v4, real_ip="203.0.113.8", xff="203.0.113.8",
        peer=("192.168.1.9", 1))
    check("a different private peer is a different key",
          other_private == 200
          and "203.0.113.8" not in guard_v4._ips
          and "192.168.1.9" in guard_v4._ips,
          str(other_private) + " " + str(set(guard_v4._ips)))

    clock_172 = FakeClock()
    guard_172 = make_guard(clock_172, rate_limit=1)
    first_172 = await call(
        guard_172, real_ip="203.0.113.1", peer=("172.16.4.4", 1))
    second_172 = await call(
        guard_172, real_ip="198.51.100.1", peer=("172.16.4.4", 2))
    check("172.16 peer ignores a spoofed X-Real-IP",
          first_172 == 200 and second_172 == 429
          and set(guard_172._ips) == {"172.16.4.4"},
          str([first_172, second_172]) + " " + str(set(guard_172._ips)))

    clock_edge = FakeClock()
    guard_edge = make_guard(clock_edge, rate_limit=2)
    edge_a = [
        await call(guard_edge, real_ip="203.0.113.10",
                   xff="203.0.113.10, 100.64.0.8",
                   peer=("100.64.0.3", 111))
        for _ in range(2)]
    edge_b = await call(
        guard_edge, real_ip="203.0.113.11",
        xff="203.0.113.11, 100.64.0.8",
        peer=("100.64.0.4", 222))
    check("CGNAT edge peer still keys on X-Real-IP",
          edge_a == [200, 200] and edge_b == 200
          and set(guard_edge._ips) == {"203.0.113.10", "203.0.113.11"},
          str(edge_a) + " " + str(edge_b) + " "
          + str(set(guard_edge._ips)))

    print("\nALL ABUSE GUARD TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
