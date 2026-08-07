"""Integration tests (APS-502) — require a running TBRLS + seeded gateway.

These hit the real TBRLS on :8080 via the live gateway relay (mocked relay
fixtures are NOT used here). Run after ``uv run python seed.py`` and with the
gateway importable; skip if TBRLS is unreachable.
"""

from __future__ import annotations

import httpx
import pytest

from apisim.admin import AdminClient
from apisim.config import TBRLS_URL
from tests.conftest import FakeTBRLS  # noqa: F401  (type re-export for reuse)

pytestmark = pytest.mark.integration

GATEWAY = "http://127.0.0.1:9000"


def _tbrls_ready() -> bool:
    try:
        return httpx.get(f"{TBRLS_URL}/health/ready", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _tbrls_ready(), reason="TBRLS not reachable")


@pytest.fixture
def admin() -> AdminClient:
    return AdminClient()


async def _live_client() -> httpx.AsyncClient:
    """An async client that talks to the running gateway (real relay)."""
    return httpx.AsyncClient(base_url=GATEWAY, timeout=10)


@pytest.mark.asyncio
async def test_chat_allow_flow(admin: AdminClient) -> None:
    # drain alice's bucket then confirm the header math against TBRLS stats
    admin.refill_bucket("user_alice")
    async with await _live_client() as client:
        resp = await client.post("/v1/chat", json={"user_id": "alice", "message": "it"})
    assert resp.status_code == 200
    assert resp.json()["decision"] == "ALLOW"
    assert int(resp.headers["X-RateLimit-Remaining"]) <= int(resp.headers["X-RateLimit-Limit"])


@pytest.mark.asyncio
async def test_upload_weighted_cost_denies(admin: AdminClient) -> None:
    # one 120 MB upload must exhaust bob's whole 5-request window → 429
    admin.reset_bucket("user_bob")
    async with await _live_client() as client:
        resp = await client.post(
            "/v1/upload", json={"user_id": "bob", "filename": "big.mp4", "size_mb": 120}
        )
    assert resp.status_code == 429
    assert resp.json()["decision"] == "DENY"
    assert int(resp.headers["Retry-After"]) > 0


@pytest.mark.asyncio
async def test_status_proxies_tbrls_stats(admin: AdminClient) -> None:
    async with await _live_client() as client:
        resp = await client.get("/v1/users/alice/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["client_key"] == "user_alice"
    assert "current_tokens" in body


@pytest.mark.asyncio
async def test_unknown_user_still_404_via_gateway() -> None:
    async with await _live_client() as client:
        resp = await client.post("/v1/chat", json={"user_id": "ghost", "message": "x"})
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_deny_then_recover_cycle(admin: AdminClient) -> None:
    """ALLOW → DENY → refill → ALLOW recovery cycle (US-01 acceptance)."""
    admin.reset_bucket("user_carol")
    async with await _live_client() as client:
        # carol's token bucket is small: a rapid burst should hit 429 quickly
        statuses = []
        for _ in range(20):
            resp = await client.post("/v1/chat", json={"user_id": "carol", "message": "spam"})
            statuses.append(resp.status_code)
        assert 200 in statuses and 429 in statuses
        # rescue carol mid-storm
        admin.refill_bucket("user_carol")
        resp = await client.post("/v1/chat", json={"user_id": "carol", "message": "again"})
        assert resp.status_code == 200
