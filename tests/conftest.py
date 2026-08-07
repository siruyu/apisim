"""Shared pytest fixtures for APISIM."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

import gateway


class FakeTBRLS:
    """In-memory stand-in for the TBRLS relay used by gateway unit tests."""

    def __init__(self) -> None:
        self.checks: list[tuple[str, int]] = []
        self._response = httpx.Response(
            200, json={"decision": "ALLOW", "remaining": 9, "reset_at": 0}
        )
        self._stats_response = httpx.Response(
            200,
            json={"client_key": "user_alice", "current_tokens": 9, "requests_1h": 0},
        )
        self._ready = httpx.Response(200, json={"status": "ok", "checks": {"database": "ok"}})
        self._history = httpx.Response(200, json=[{"hour": "10:00", "allow": 5, "deny": 1}])
        self._events = httpx.Response(200, json=[{"ts": "now", "decision": "ALLOW"}])
        self._metrics = httpx.Response(200, text="# HELP tb_check_total Total\n")
        self.fail = False

    async def check(self, client_key: str, cost: int = 1) -> httpx.Response:
        self.checks.append((client_key, cost))
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._response

    async def stats(self, client_key: str) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._stats_response

    async def ready(self) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._ready

    async def history(self, client_key: str) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._history

    async def events(self, limit: int = 100) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._events

    async def metrics(self) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return self._metrics

    async def patch_client(self, client_key: str, updates: dict[str, object]) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return httpx.Response(200, json={"client_key": client_key, **updates})

    async def refill_bucket(self, client_key: str) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return httpx.Response(200, json={"client_key": client_key, "state": {"tokens": 5}})

    async def reset_bucket(self, client_key: str) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return httpx.Response(200, json={"client_key": client_key, "state": {"requests": []}})

    async def create_client(
        self,
        client_key: str,
        algorithm: str,
        rate: float,
        burst: int,
        window_seconds: int = 60,
        max_requests: int = 100,
    ) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return httpx.Response(201, json={"client_key": client_key, "algorithm": algorithm})

    async def rotate_key(self) -> httpx.Response:
        if self.fail:
            from apisim.relay import TBRLSUnavailable

            raise TBRLSUnavailable("down")
        return httpx.Response(200, json={"key": "new-secret-key", "key_prefix": "new"})

    def set_response(
        self,
        status: int = 200,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        body = json_body or {"decision": "ALLOW", "remaining": 9, "reset_at": 0}
        self._response = httpx.Response(status, json=body, headers=headers or {})


@pytest.fixture
def fake_tbrls() -> FakeTBRLS:
    return FakeTBRLS()


@pytest.fixture
def client(fake_tbrls: FakeTBRLS) -> httpx.AsyncClient:
    gateway.app.state.relay = fake_tbrls  # type: ignore[attr-defined]
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=gateway.app),
        base_url="http://test",
    )
