"""Gateway unit tests (APS-501) — mocked relay, no live TBRLS."""

from __future__ import annotations

import httpx
import pytest

from tests.conftest import FakeTBRLS


@pytest.mark.asyncio
async def test_chat_maps_to_cost_1(client: httpx.AsyncClient, fake_tbrls: FakeTBRLS) -> None:
    resp = await client.post("/v1/chat", json={"user_id": "alice", "message": "hi"})
    assert resp.status_code == 200
    assert fake_tbrls.checks == [("user_alice", 1)]


@pytest.mark.asyncio
async def test_upload_maps_to_weighted_cost(
    client: httpx.AsyncClient, fake_tbrls: FakeTBRLS
) -> None:
    await client.post("/v1/upload", json={"user_id": "bob", "filename": "f.bin", "size_mb": 120})
    assert ("user_bob", 120) in fake_tbrls.checks


@pytest.mark.asyncio
async def test_export_maps_to_cost_5(client: httpx.AsyncClient, fake_tbrls: FakeTBRLS) -> None:
    await client.post("/v1/export", json={"user_id": "carol", "format": "csv"})
    assert ("user_carol", 5) in fake_tbrls.checks


@pytest.mark.asyncio
async def test_unknown_user_404(client: httpx.AsyncClient, fake_tbrls: FakeTBRLS) -> None:
    resp = await client.post("/v1/chat", json={"user_id": "nobody", "message": "hi"})
    assert resp.status_code == 404
    assert fake_tbrls.checks == []  # never fabricate a decision


@pytest.mark.asyncio
async def test_deny_returns_429_with_passthrough_headers(
    client: httpx.AsyncClient, fake_tbrls: FakeTBRLS
) -> None:
    fake_tbrls.set_response(
        status=429,
        json_body={"decision": "DENY", "remaining": 0, "reset_at": 1000, "retry_after": 6},
        headers={
            "X-RateLimit-Limit": "10",
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1000",
            "Retry-After": "6",
        },
    )
    resp = await client.post("/v1/chat", json={"user_id": "alice", "message": "boo"})
    assert resp.status_code == 429
    assert resp.headers["X-RateLimit-Limit"] == "10"
    assert resp.headers["X-RateLimit-Remaining"] == "0"
    assert resp.headers["X-RateLimit-Reset"] == "1000"
    assert resp.headers["Retry-After"] == "6"
    assert resp.json()["decision"] == "DENY"


@pytest.mark.asyncio
async def test_fail_closed_503(client: httpx.AsyncClient, fake_tbrls: FakeTBRLS) -> None:
    fake_tbrls.fail = True
    resp = await client.post("/v1/chat", json={"user_id": "alice", "message": "hi"})
    assert resp.status_code == 503
    assert resp.headers["Retry-After"] == "1"
    assert resp.json()["detail"] == "rate limiter unavailable"


@pytest.mark.asyncio
async def test_health_live(client: httpx.AsyncClient) -> None:
    resp = await client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_ready_green(client: httpx.AsyncClient) -> None:
    resp = await client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json()["checks"]["database"] == "ok"


@pytest.mark.asyncio
async def test_health_ready_red_when_tbrls_down(
    client: httpx.AsyncClient, fake_tbrls: FakeTBRLS
) -> None:
    fake_tbrls.fail = True
    resp = await client.get("/health/ready")
    assert resp.status_code == 503
    assert "unreachable" in resp.json()["detail"]
