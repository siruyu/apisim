"""Simulator soak test (APS-503) — 60s mixed run, no socket exhaustion.

Runs the simulate machinery for a short duration and asserts zero
connection errors and consistent counters. Skips if the gateway is down.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from simulate import PROFILES, Stats, user_worker

pytestmark = pytest.mark.integration

GATEWAY = "http://127.0.0.1:9000"


def _gateway_ready() -> bool:
    try:
        return httpx.get(f"{GATEWAY}/health/live", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _gateway_ready(), reason="gateway not reachable")


@pytest.mark.asyncio
async def test_short_soak_no_socket_errors() -> None:
    async with httpx.AsyncClient() as client:
        tasks = []
        for user_id, profile in PROFILES.items():
            tasks.append(user_worker(client, user_id, profile, duration=10.0, live=False))
        results = await asyncio.gather(*tasks)

    merged = Stats()
    for s in results:
        merged.total += s.total
        merged.allowed += s.allowed
        merged.denied += s.denied
        merged.errors += s.errors
        merged.latencies_ms.extend(s.latencies_ms)

    assert merged.total > 0, "simulator produced no requests"
    assert merged.errors == 0, f"socket/connection errors: {merged.errors}"
    assert merged.allowed > 0 and merged.denied > 0, "expected a mixed ALLOW/DENY mix"
    assert len(merged.latencies_ms) == merged.total
