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

Plus the 2026-12-10 hardening:
  - a spoofed first X-Forwarded-For entry does not change the
    client identity (the proxy-appended last entry is used)
  - trusted_hops=0 ignores XFF entirely (direct peer is the key)
  - idle per-IP state expires after the TTL (strikes forgotten)
  - the state table is capped, LRU-evicted, and never evicts a
    permanent block
  - the per-IP concurrency cap rejects one client's excess (503)
    while another client still gets through

Run: uv run python tests/abuse_guard_test.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coffee_mcp.abuse_guard import AbuseGuardMiddleware  # noqa: E402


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


async def call(app, ip="203.0.113.7", body=b"{}", headers_extra=(),
               chunked=False, xff=None):
    headers = [(b"host", b"example.test"),
               (b"content-type", b"application/json")]
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    elif ip is not None:
        headers.append((b"x-forwarded-for", ip.encode()))
    if not chunked:
        headers.append((b"content-length", str(len(body)).encode()))
    headers.extend(headers_extra)
    scope = {"type": "http", "http_version": "1.1", "method": "POST",
             "path": "/mcp", "query_string": b"", "headers": headers,
             "client": ("10.0.0.1", 43210), "server": ("example.test", 80),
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

    # 3. A different IP is unaffected.
    check("other IP unaffected", await call(guard, ip="198.51.100.9") == 200)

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

    # 10. Spoofed XFF: the first entry is attacker-controlled. Varying
    #     it must not mint a fresh identity — the guard keys on the
    #     proxy-appended LAST entry.
    clock3 = FakeClock()
    guard3 = make_guard(clock3)
    victim = "203.0.113.7"
    statuses = []
    for i in range(5):
        statuses.append(await call(
            guard3, xff=f"10.9.9.{i}, {victim}"))
    check("spoofed-prefix requests under limit pass",
          all(s == 200 for s in statuses), str(statuses))
    check("spoofed prefix does not dodge the limit",
          await call(guard3, xff=f"8.8.8.8, {victim}") == 429)
    check("different last entry is a different client",
          await call(guard3, xff="1.2.3.4, 198.51.100.9") == 200)
    check("single-entry XFF equals the same client",
          await call(guard3, ip=victim) == 429)

    # 11. trusted_hops=0: XFF ignored, the direct peer (10.0.0.1 in
    #     this harness) is the only identity.
    clock4 = FakeClock()
    guard4 = make_guard(clock4, trusted_hops=0)
    for i in range(5):
        await call(guard4, xff=f"203.0.113.{i}")
    check("trusted_hops=0 keys everything on the peer",
          await call(guard4, xff="198.51.100.9") == 429)
    check("trusted_hops=0 tracks only the peer",
          set(guard4._ips) == {"10.0.0.1"}, str(set(guard4._ips)))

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

    # 14. Per-IP concurrency cap: one client's excess is 503 while
    #     another client still gets through (global cap is higher).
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
    release7.set()
    check("first same-IP request completes 200", await first7 == 200)
    check("other-IP request completes 200", await other7 == 200)

    print("\nALL ABUSE GUARD TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
