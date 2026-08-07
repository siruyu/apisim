"""TBRLS relay client (architecture §2.3).

One shared ``httpx.AsyncClient`` pointed at ``TBRLS_URL``. APISIM is a pure
consumer: it forwards TBRLS decisions and headers verbatim and never
reimplements rate limiting. On connection failure it raises so callers can
fall closed (503) rather than silently allowing.
"""

from __future__ import annotations

from typing import Any, Final

import httpx

from apisim.config import RELAY_TIMEOUT, TBRLS_URL

PASSTHROUGH_HEADERS: Final[tuple[str, ...]] = (
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-ratelimit-limit-reset",
    "retry-after",
)


class TBRLSUnavailable(RuntimeError):
    """Raised when TBRLS cannot be reached or does not respond."""


class TBRLSRelay:
    """Async client for TBRLS check + admin endpoints."""

    def __init__(self, base_url: str = TBRLS_URL, admin_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._admin_headers = {"X-Admin-Key": admin_key} if admin_key else {}
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=RELAY_TIMEOUT,
        )

    async def close(self) -> None:
        await self.client.aclose()

    # -- Public surface ---------------------------------------------------

    async def check(self, client_key: str, cost: int = 1) -> httpx.Response:
        """Relay a TBRLS ``POST /api/v1/check``.

        Returns the raw TBRLS response (status, body, headers) so the gateway
        can forward it verbatim. Raises :class:`TBRLSUnavailable` when TBRLS
        is unreachable.
        """
        try:
            return await self.client.post(
                "/api/v1/check",
                json={"client_key": client_key, "cost": cost},
            )
        except httpx.HTTPError as exc:  # connection error, timeout, etc.
            raise TBRLSUnavailable from exc

    async def stats(self, client_key: str) -> httpx.Response:
        """Relay a TBRLS ``GET /admin/clients/{key}/stats`` (admin-authed)."""
        try:
            return await self.client.get(
                f"/admin/clients/{client_key}/stats",
                headers=self._admin_headers,
            )
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc

    async def ready(self) -> httpx.Response:
        """Relay a TBRLS ``GET /health/ready`` (probe only, no admin key)."""
        try:
            return await self.client.get("/health/ready")
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc

    async def history(self, client_key: str) -> httpx.Response:
        """Relay ``GET /admin/clients/{key}/history`` (24h allow/deny series)."""
        try:
            return await self.client.get(
                f"/admin/clients/{client_key}/history",
                headers=self._admin_headers,
            )
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc

    async def events(self, limit: int = 100) -> httpx.Response:
        """Relay ``GET /admin/events`` — recent decisions across all clients."""
        try:
            return await self.client.get(
                "/admin/events",
                params={"limit": limit},
                headers=self._admin_headers,
            )
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc

    async def metrics(self) -> httpx.Response:
        """Relay TBRLS ``GET /metrics`` (Prometheus, no admin key)."""
        try:
            return await self.client.get("/metrics")
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc

    # -- Admin actions (APS frontend "Operate" panel) ----------------------

    async def patch_client(self, client_key: str, updates: dict[str, Any]) -> httpx.Response:
        return await self._admin_send(
            "PATCH", f"/admin/clients/{client_key}", json=updates
        )

    async def refill_bucket(self, client_key: str) -> httpx.Response:
        return await self._admin_send(
            "POST", f"/admin/clients/{client_key}/bucket/refill"
        )

    async def reset_bucket(self, client_key: str) -> httpx.Response:
        return await self._admin_send(
            "POST", f"/admin/clients/{client_key}/bucket/reset"
        )

    async def create_client(
        self,
        client_key: str,
        algorithm: str,
        rate: float,
        burst: int,
        window_seconds: int = 60,
        max_requests: int = 100,
    ) -> httpx.Response:
        body = {
            "client_key": client_key,
            "algorithm": algorithm,
            "rate": rate,
            "burst": burst,
            "window_seconds": window_seconds,
            "max_requests": max_requests,
        }
        return await self._admin_send("POST", "/admin/clients", json=body)

    async def rotate_key(self) -> httpx.Response:
        return await self._admin_send("POST", "/admin/keys/rotate")

    async def _admin_send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Send an admin request with the relay's admin headers."""
        try:
            return await self.client.request(
                method, path, headers=self._admin_headers, **kwargs
            )
        except httpx.HTTPError as exc:
            raise TBRLSUnavailable from exc


def forward_headers(response: httpx.Response) -> dict[str, str]:
    """Extract TBRLS rate-limit headers for verbatim passthrough."""
    return {
        name: response.headers[name]
        for name in PASSTHROUGH_HEADERS
        if name in response.headers
    }


def decision_body(response: httpx.Response) -> dict[str, Any]:
    """Parse the TBRLS decision JSON body (or ``{}`` if malformed)."""
    data = response.json()
    return data if isinstance(data, dict) else {}
