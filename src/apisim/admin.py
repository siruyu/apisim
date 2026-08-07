"""TBRLS admin API client (architecture §2.4/§2.6) — seeder + playbook.

Admin calls (create/patch/refill/reset/rotate) are made directly against
TBRLS with the ``X-Admin-Key`` header. Only the gateway's check path avoids
auth; these tools are for the operator, not the hot path.
"""

from __future__ import annotations

from typing import Any

import httpx

from apisim.config import RELAY_TIMEOUT, TBRLS_ADMIN_KEY, TBRLS_URL


class AdminClient:
    """Blocking client for TBRLS admin operations."""

    def __init__(
        self, base_url: str = TBRLS_URL, admin_key: str = TBRLS_ADMIN_KEY
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"X-Admin-Key": admin_key}

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        return httpx.request(
            method,
            f"{self.base_url}{path}",
            headers=self.headers,
            timeout=RELAY_TIMEOUT,
            **kwargs,
        )

    def create_client(
        self,
        client_key: str,
        algorithm: str,
        budget: dict[str, float | int],
    ) -> httpx.Response:
        """Create (or error if exists) a client idempotently."""
        body: dict[str, Any] = {"client_key": client_key, "algorithm": algorithm}
        body.update(budget)
        return self._request("POST", "/admin/clients", json=body)

    def patch_client(
        self, client_key: str, updates: dict[str, Any]
    ) -> httpx.Response:
        """PATCH a client (partial update) — live config change."""
        return self._request("PATCH", f"/admin/clients/{client_key}", json=updates)

    def refill_bucket(self, client_key: str) -> httpx.Response:
        return self._request("POST", f"/admin/clients/{client_key}/bucket/refill")

    def reset_bucket(self, client_key: str) -> httpx.Response:
        return self._request("POST", f"/admin/clients/{client_key}/bucket/reset")

    def list_clients(self) -> httpx.Response:
        return self._request("GET", "/admin/clients")

    def stats(self, client_key: str) -> httpx.Response:
        return self._request("GET", f"/admin/clients/{client_key}/stats")

    def get_client(self, client_key: str) -> httpx.Response:
        return self._request("GET", f"/admin/clients/{client_key}")

    def rotate_key(self) -> httpx.Response:
        return self._request("POST", "/admin/keys/rotate")
