"""APISIM Gateway — FastAPI app wrapping TBRLS (architecture §2.1).

Relays every product request to TBRLS ``/api/v1/check`` as a pure,
stateless consumer and forwards the decision + rate-limit headers verbatim.
TBRLS unreachable → 503 + ``Retry-After: 1`` (never a silent ALLOW).

Also exposes a browser-consumable surface (CORS + catalog + admin proxies + a
served frontend) so APISIM can be tested from an interactive web UI without
duplicating any rate-limiting logic.
"""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from apisim.config import APISIM_CORS_ORIGINS, TBRLS_ADMIN_KEY
from apisim.registry import REGISTRY, lookup, register_overlay_tenant
from apisim.relay import TBRLSRelay, TBRLSUnavailable, forward_headers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    app.state.relay = TBRLSRelay(admin_key=TBRLS_ADMIN_KEY)
    yield
    await app.state.relay.close()


app = FastAPI(
    title="APISIM — Tiered API Business Simulator",
    description=(
        "Stateless gateway in front of TBRLS. Every rate-limit decision comes "
        "from TBRLS; nothing here is reimplemented."
    ),
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=APISIM_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1)
    message: str = Field(default="")


class UploadRequest(BaseModel):
    user_id: str = Field(min_length=1)
    filename: str = Field(default="")
    size_mb: int = Field(ge=1, description="Weighted cost — one big upload burns the whole budget")


class ExportRequest(BaseModel):
    user_id: str = Field(min_length=1)
    format: str = Field(default="csv")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _relay_check(relay: TBRLSRelay, client_key: str, cost: int) -> Response:
    """Run one TBRLS check and build a verbatim-forwarded HTTP response."""
    try:
        upstream = await relay.check(client_key, cost=cost)
    except TBRLSUnavailable:
        return Response(
            content='{"detail":"rate limiter unavailable"}',
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="application/json",
            headers={"Retry-After": "1"},
        )
    if upstream.status_code == 404:
        # Unknown client_key (should not happen for a known user_id).
        raise HTTPException(status_code=404, detail="unknown client_key")
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
        headers=forward_headers(upstream),
    )


# ---------------------------------------------------------------------------
# Product endpoints
# ---------------------------------------------------------------------------


@app.post("/v1/chat")
async def chat(body: ChatRequest) -> Response:
    """Cost 1 — the steady workhorse endpoint."""
    customer = lookup(body.user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown user")
    return await _relay_check(app.state.relay, customer.client_key, cost=1)


@app.post("/v1/upload")
async def upload(body: UploadRequest) -> Response:
    """Weighted cost — consumes ``size_mb`` tokens from the budget."""
    customer = lookup(body.user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown user")
    return await _relay_check(app.state.relay, customer.client_key, cost=body.size_mb)


@app.post("/v1/export")
async def export(body: ExportRequest) -> Response:
    """Cost 5 — the expensive operation, used rarely."""
    customer = lookup(body.user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown user")
    return await _relay_check(app.state.relay, customer.client_key, cost=5)


@app.get("/v1/users/{user_id}/status")
async def user_status(user_id: str) -> Response:
    """Proxy TBRLS admin stats for a user's remaining budget."""
    customer = lookup(user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown user")
    try:
        upstream = await app.state.relay.stats(customer.client_key)
    except TBRLSUnavailable:
        return Response(
            content='{"detail":"rate limiter unavailable"}',
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="application/json",
            headers={"Retry-After": "1"},
        )
    if upstream.status_code == 401:
        raise HTTPException(status_code=500, detail="TBRLS admin key rejected")
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
    )


# ---------------------------------------------------------------------------
# Health (APS-109)
# ---------------------------------------------------------------------------


@app.get("/health/live")
async def health_live() -> dict[str, str]:
    """Liveness: the process is up (always 200)."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready() -> Response:
    """Readiness: green iff TBRLS is reachable and ready."""
    try:
        upstream = await app.state.relay.ready()
    except TBRLSUnavailable:
        return Response(
            content='{"status":"unavailable","detail":"rate limiter unreachable"}',
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            media_type="application/json",
        )
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
    )


# ---------------------------------------------------------------------------
# Catalog + observability (frontend)
# ---------------------------------------------------------------------------


@app.get("/v1/users")
async def list_users() -> list[dict[str, object]]:
    """Registry catalog: every customer + its live stats snapshot."""
    relay = app.state.relay
    results: list[dict[str, object]] = []
    for user_id in sorted(REGISTRY):
        customer = REGISTRY[user_id]
        stats_body: dict[str, object] = {}
        try:
            resp = await relay.stats(customer.client_key)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    stats_body = data
        except TBRLSUnavailable:
            pass
        results.append(
            {
                "user_id": customer.user_id,
                "client_key": customer.client_key,
                "algorithm": customer.algorithm,
                "budget": customer.budget,
                "personality": customer.personality,
                "stats": stats_body,
            }
        )
    return results


@app.get("/v1/users/{user_id}/history")
async def user_history(user_id: str) -> Response:
    """24h allow/deny series for one user (proxies TBRLS history)."""
    customer = lookup(user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="unknown user")
    try:
        upstream = await app.state.relay.history(customer.client_key)
    except TBRLSUnavailable:
        return _unavailable()
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
    )


@app.get("/v1/events")
async def events(limit: int = 100) -> Response:
    """Recent decisions across all clients (proxies TBRLS /admin/events)."""
    try:
        upstream = await app.state.relay.events(limit=limit)
    except TBRLSUnavailable:
        return _unavailable()
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
    )


@app.get("/v1/metrics")
async def metrics() -> Response:
    """Prometheus feed from TBRLS (no admin key needed)."""
    try:
        upstream = await app.state.relay.metrics()
    except TBRLSUnavailable:
        return _unavailable()
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
    )


# ---------------------------------------------------------------------------
# Admin proxies (frontend "Operate" panel) — gated by X-Admin-Key
# ---------------------------------------------------------------------------


def require_admin(
    x_admin_key: Annotated[str | None, Header(alias="X-Admin-Key")] = None,
) -> str:
    """Reject calls whose X-Admin-Key does not match TBRLS_ADMIN_KEY."""
    if not x_admin_key or not secrets.compare_digest(x_admin_key, TBRLS_ADMIN_KEY):
        raise HTTPException(status_code=401, detail="invalid or missing admin key")
    return x_admin_key


AdminDep = Annotated[str, Depends(require_admin)]


class TierPatch(BaseModel):
    algorithm: str | None = None
    rate: float | None = Field(default=None, ge=0)
    burst: int | None = Field(default=None, ge=1)
    window_seconds: int | None = Field(default=None, ge=1)
    max_requests: int | None = Field(default=None, ge=1)


class NewTenant(BaseModel):
    user_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9._-]+$")
    algorithm: str = "token_bucket"
    rate: int = Field(default=10, ge=0)
    burst: int = Field(default=20, ge=1)
    window_seconds: int = Field(default=60, ge=1)
    max_requests: int = Field(default=100, ge=1)


@app.patch("/v1/admin/clients/{client_key}")
async def admin_tier_bump(client_key: str, body: TierPatch, _: AdminDep) -> Response:
    """Live tier change without a restart."""
    updates = body.model_dump(exclude_none=True)
    try:
        upstream = await app.state.relay.patch_client(client_key, updates)
    except TBRLSUnavailable:
        return _unavailable()
    return _forward(upstream)


@app.post("/v1/admin/clients/{client_key}/bucket/refill")
async def admin_refill(client_key: str, _: AdminDep) -> Response:
    try:
        upstream = await app.state.relay.refill_bucket(client_key)
    except TBRLSUnavailable:
        return _unavailable()
    return _forward(upstream)


@app.post("/v1/admin/clients/{client_key}/bucket/reset")
async def admin_reset(client_key: str, _: AdminDep) -> Response:
    try:
        upstream = await app.state.relay.reset_bucket(client_key)
    except TBRLSUnavailable:
        return _unavailable()
    return _forward(upstream)


@app.post("/v1/admin/clients", status_code=status.HTTP_201_CREATED)
async def admin_new_tenant(body: NewTenant, _: AdminDep) -> Response:
    """Create a new tenant in TBRLS + register it in the gateway overlay."""
    try:
        upstream = await app.state.relay.create_client(
            body.user_id and f"user_{body.user_id}",
            body.algorithm,
            rate=body.rate,
            burst=body.burst,
            window_seconds=body.window_seconds,
            max_requests=body.max_requests,
        )
    except TBRLSUnavailable:
        return _unavailable()
    if upstream.status_code not in (200, 201):
        return _forward(upstream)
    register_overlay_tenant(
        user_id=body.user_id,
        client_key=f"user_{body.user_id}",
        algorithm=body.algorithm,
        budget={
            "rate": body.rate,
            "burst": body.burst,
            "window_seconds": body.window_seconds,
            "max_requests": body.max_requests,
        },
        personality="added from frontend",
    )
    return _forward(upstream)


@app.post("/v1/admin/keys/rotate")
async def admin_rotate(_: AdminDep) -> Response:
    """Rotate the TBRLS admin key (new key returned exactly once)."""
    try:
        upstream = await app.state.relay.rotate_key()
    except TBRLSUnavailable:
        return _unavailable()
    return _forward(upstream)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _unavailable() -> Response:
    return Response(
        content='{"detail":"rate limiter unavailable"}',
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        media_type="application/json",
        headers={"Retry-After": "1"},
    )


def _forward(upstream: httpx.Response, include_ratelimit: bool = False) -> Response:
    """Build a response from an upstream TBRLS response."""
    headers = forward_headers(upstream) if include_ratelimit else {}
    return Response(
        content=upstream.text,
        status_code=upstream.status_code,
        media_type="application/json",
        headers=headers,
    )


# ---------------------------------------------------------------------------
# Static frontend (built Vite app) — single origin at :9000
# ---------------------------------------------------------------------------

_FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"


if _FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    async def serve_index() -> Response:
        return FileResponse(_FRONTEND_DIST / "index.html")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa_fallback(path: str) -> Response:
        candidate = (_FRONTEND_DIST / path).resolve()
        if str(candidate).startswith(str(_FRONTEND_DIST.resolve())) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
