"""Tests for the browser-consumable surface (Phase A frontend plumbing).

These use the mocked relay — no live TBRLS needed.
"""

from __future__ import annotations

import httpx
import pytest

from apisim.config import TBRLS_ADMIN_KEY


@pytest.mark.asyncio
async def test_cors_preflight_allowed(client: httpx.AsyncClient) -> None:
    resp = await client.options(
        "/v1/chat",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


@pytest.mark.asyncio
async def test_cors_header_on_response(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/v1/chat", json={"user_id": "alice"}, headers={"Origin": "http://localhost:5173"}
    )
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


@pytest.mark.asyncio
async def test_list_users_catalog(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/users")
    assert resp.status_code == 200
    body = resp.json()
    ids = [u["user_id"] for u in body]
    assert "alice" in ids and "bob" in ids and "carol" in ids
    alice = next(u for u in body if u["user_id"] == "alice")
    assert alice["client_key"] == "user_alice"
    assert alice["algorithm"] == "token_bucket"
    assert "stats" in alice


@pytest.mark.asyncio
async def test_user_history(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/users/alice/history")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_events(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/events?limit=50")
    assert resp.status_code == 200
    assert resp.json()[0]["decision"] == "ALLOW"


@pytest.mark.asyncio
async def test_metrics_plaintext(client: httpx.AsyncClient) -> None:
    resp = await client.get("/v1/metrics")
    assert resp.status_code == 200
    assert resp.text.startswith("# HELP")


@pytest.mark.asyncio
async def test_admin_requires_key(client: httpx.AsyncClient) -> None:
    resp = await client.post("/v1/admin/clients/user_alice/bucket/refill")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_rejects_wrong_key(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/v1/admin/clients/user_alice/bucket/refill", headers={"X-Admin-Key": "wrong"}
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "invalid or missing admin key"


@pytest.mark.asyncio
async def test_admin_refill_with_key(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/v1/admin/clients/user_carol/bucket/refill",
        headers={"X-Admin-Key": TBRLS_ADMIN_KEY},
    )
    assert resp.status_code == 200
    assert resp.json()["state"]["tokens"] == 5


@pytest.mark.asyncio
async def test_admin_tier_bump_with_key(client: httpx.AsyncClient) -> None:
    resp = await client.patch(
        "/v1/admin/clients/user_alice",
        json={"rate": 100},
        headers={"X-Admin-Key": TBRLS_ADMIN_KEY},
    )
    assert resp.status_code == 200
    assert resp.json()["rate"] == 100
