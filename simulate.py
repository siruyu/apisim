"""Traffic Simulator (architecture §2.5 / APS-301..305).

Async worker pool issuing mixed gateway traffic from the 3 seeded users.
Per-user shapes: alice steady, bob bursty (5× spikes), carol abusive (always
at the edge). Endpoint mix: chat (cost 1) heavy, upload (weighted MB)
moderate, export (cost 5) rare.

Usage:
    uv run python simulate.py --rps 30 --duration 120
    uv run python simulate.py --rps 30 --duration 30 --users alice,bob
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
import time
from dataclasses import dataclass, field, replace

import httpx

from apisim.config import APISIM_PORT, TBRLS_URL

# ---------------------------------------------------------------------------
# Per-user traffic profiles (APS-302)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Profile:
    base_rps: float
    burst_mult: float = 1.0
    burst_prob: float = 0.0


PROFILES: dict[str, Profile] = {
    # healthy steady user — a gentle, regular stream
    "alice": Profile(base_rps=8.0),
    # bursty uploader — mostly quiet, occasionally 5× spike
    "bob": Profile(base_rps=2.0, burst_mult=5.0, burst_prob=0.05),
    # the "abuser" — always right at the edge of its tiny budget
    "carol": Profile(base_rps=2.5),
}

# endpoint → (relative weight, cost fn) ; APS-303
ENDPOINTS: list[tuple[str, int]] = [("chat", 80), ("upload", 18), ("export", 2)]


def pick_endpoint(rng: random.Random) -> tuple[str, int | None]:
    """Return (endpoint, size_mb) — size_mb only for upload."""
    roll = rng.uniform(0, 100)
    if roll < 80:
        return "/v1/chat", None
    if roll < 98:
        return "/v1/upload", rng.randint(1, 20)
    return "/v1/export", None


# ---------------------------------------------------------------------------
# Result tracking (APS-304)
# ---------------------------------------------------------------------------


@dataclass
class Stats:
    total: int = 0
    allowed: int = 0
    denied: int = 0
    errors: int = 0
    latencies_ms: list[float] = field(default_factory=list)

    def record(self, status: int, latency_ms: float) -> None:
        self.total += 1
        self.latencies_ms.append(latency_ms)
        if status == 200:
            self.allowed += 1
        elif status == 429:
            self.denied += 1
        else:
            self.errors += 1

    def percentile(self, pct: float) -> float:
        if not self.latencies_ms:
            return 0.0
        ordered = sorted(self.latencies_ms)
        idx = min(len(ordered) - 1, int(pct / 100 * len(ordered)))
        return ordered[idx]

    def summary(self) -> str:
        return (
            f"total={self.total} allow={self.allowed} deny={self.denied} "
            f"errors={self.errors} "
            f"p50={self.percentile(50):.1f}ms p95={self.percentile(95):.1f}ms "
            f"p99={self.percentile(99):.1f}ms"
        )


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------


async def issue(client: httpx.AsyncClient, user_id: str) -> tuple[int, float]:
    """Send one request to the gateway and return (status, latency_ms)."""
    rng = random.Random()
    endpoint, size_mb = pick_endpoint(rng)
    payload: dict[str, object] = {"user_id": user_id}
    if endpoint == "/v1/chat":
        payload["message"] = "hello simulator"
    elif endpoint == "/v1/upload":
        payload["filename"] = "sim.bin"
        assert size_mb is not None
        payload["size_mb"] = size_mb
    else:
        payload["format"] = "csv"

    start = time.perf_counter()
    try:
        resp = await client.post(f"http://127.0.0.1:{APISIM_PORT}{endpoint}", json=payload)
        status = resp.status_code
    except httpx.HTTPError:
        status = -1
    latency_ms = (time.perf_counter() - start) * 1000
    return status, latency_ms


async def user_worker(
    client: httpx.AsyncClient,
    user_id: str,
    profile: Profile,
    duration: float,
    live: bool,
) -> Stats:
    """Emit requests for one user at its profiled rate until time runs out."""
    rng = random.Random(user_id)
    stats = Stats()
    deadline = time.monotonic() + duration
    next_emit = time.monotonic()

    while time.monotonic() < deadline:
        if time.monotonic() < next_emit:
            await asyncio.sleep(0.01)
            continue

        rps = profile.base_rps
        if profile.burst_prob and rng.random() < profile.burst_prob:
            rps *= profile.burst_mult

        status, latency_ms = await issue(client, user_id)
        stats.record(status, latency_ms)
        if live:
            decision = (
                "ALLOW" if status == 200 else "DENY" if status == 429 else "ERR "
            )
            print(f"[{user_id:<6}] {decision} {status} {latency_ms:6.1f}ms", flush=True)
        next_emit = time.monotonic() + (1.0 / rps)
    return stats


async def run(rps: float, duration: float, users: list[str], live: bool) -> int:
    """Run the simulator: per-user workers at a share of the target RPS."""
    async with httpx.AsyncClient() as client:
        tasks = []
        for user_id in users:
            profile = PROFILES[user_id]
            # scale each user's rate so total ≈ target rps
            weight = profile.base_rps / sum(PROFILES[u].base_rps for u in users)
            scaled = replace(profile, base_rps=max(0.5, rps * weight))
            tasks.append(user_worker(client, user_id, scaled, duration, live))
        results = await asyncio.gather(*tasks)

    merged = Stats()
    for s in results:
        merged.total += s.total
        merged.allowed += s.allowed
        merged.denied += s.denied
        merged.errors += s.errors
        merged.latencies_ms.extend(s.latencies_ms)
    print(f"\n== summary (rps={rps}, duration={duration}s, users={users}) ==")
    print(merged.summary())
    return 0


# ---------------------------------------------------------------------------
# CLI (APS-305)
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="APISIM traffic simulator")
    parser.add_argument("--rps", type=float, default=30.0, help="target requests/sec")
    parser.add_argument("--duration", type=float, default=120.0, help="run time in seconds")
    parser.add_argument(
        "--users",
        default="alice,bob,carol",
        help="comma-separated user_ids to simulate",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="print per-request ALLOW/DENY lines",
    )
    args = parser.parse_args()

    users = [u.strip() for u in args.users.split(",") if u.strip()]
    unknown = [u for u in users if u not in PROFILES]
    if unknown:
        print(f"unknown user(s): {unknown}; known: {list(PROFILES)}", file=sys.stderr)
        return 1

    print(f"simulating {users} at ~{args.rps}/s for {args.duration}s (TBRLS: {TBRLS_URL})")
    return asyncio.run(run(args.rps, args.duration, users, args.live))


if __name__ == "__main__":
    raise SystemExit(main())
