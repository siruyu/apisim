# APISIM — Tiered API Business Simulator

A thin, stateless gateway service that sits in front of a running **Token Bucket Rate Limiter Service (TBRLS)** and demonstrates the platform working live in a realistic multi-tenant API business.

APISIM is a **pure consumer**: every rate-limit decision, header, and `Retry-After` value comes from TBRLS. It wraps TBRLS `/api/v1/check` directly and never reimplements rate limiting.

```
simulate.py ─┐                     ┌───────────────────────────┐
playbook.py ─┼──► APISIM Gateway ──► TBRLS (:8080) ──► PostgreSQL
curl / demo ─┘      (:9000)        └───────────────────────────┘
```

## Prerequisites

- **TBRLS running on `http://127.0.0.1:8080`** (with reachable PostgreSQL)
  - `uv run python -m uvicorn tbrls.main:app --host 0.0.0.0 --port 8080`
- The `default` admin active OR an active owner key for seeding:
  - `UPDATE admins SET active = TRUE WHERE label = 'default';` then restart TBRLS
- Python 3.11+ via `uv`

## Quickstart

```bash
cd apisim
uv sync                                   # install fastapi, uvicorn, httpx
uv run python seed.py                     # create the 3 demo customers
uv run python -m uvicorn gateway:app --host 0.0.0.0 --port 9000
```

Run the demo (three terminals):

```bash
# terminal 1: TBRLS on :8080 (existing)
# terminal 2: APISIM gateway on :9000
# terminal 3:
uv run python simulate.py --rps 30 --duration 120     # live traffic
uv run python playbook.py                             # operator script
open http://127.0.0.1:8080/dashboard                  # watch allow/deny live
```

## Web console (frontend)

APISIM ships a React + Vite + Tailwind console at the gateway origin. When
the frontend is built (`frontend/dist/`), the gateway serves it at
`http://127.0.0.1:9000/` — one origin for both the API and the UI.

```bash
cd frontend
npm install
npm run build        # or npm run dev for the Vite dev server on :5173
```

The console has four tabs:

| Tab | Purpose |
|-----|---------|
| **Overview** | Customer cards — algorithm, budget, current tokens, 24h allow/deny rate |
| **Playground** | Fire `/v1/chat`, `/v1/upload`, `/v1/export` and see the decision + rate-limit headers |
| **Operate** | Admin ops — live tier bump, bucket refill/reset, new tenant, key rotation (requires `X-Admin-Key`) |
| **Live** | Rolling event feed, per-user status/history, Prometheus scrape |

The admin key is entered in the console (Operate tab), kept in `sessionStorage`
only, and sent as the `X-Admin-Key` header. It never leaves the browser.

## The three demo customers

| user_id | TBRLS client_key | algorithm      | budget          | personality             |
|---------|------------------|----------------|-----------------|-------------------------|
| `alice` | `user_alice`     | token_bucket   | 10/s, burst 20  | healthy steady user     |
| `bob`   | `user_bob`       | sliding_window | 5 req / 60s     | bursty uploader         |
| `carol` | `user_carol`     | token_bucket   | 2/s, burst 5    | the "abuser"            |

## Gateway API (all proxied to TBRLS)

| Endpoint                    | TBRLS call                             | Behavior                          |
|-----------------------------|----------------------------------------|-----------------------------------|
| `POST /v1/chat`             | `check(client_key, cost=1)`            | ALLOW→200, DENY→429, unknown→404  |
| `POST /v1/upload`           | `check(client_key, cost=size_mb)`      | weighted cost (≥1 MB required)    |
| `POST /v1/export`           | `check(client_key, cost=5)`            | expensive op, used rarely         |
| `GET /v1/users`             | registry + per-client stats            | catalog for the web console       |
| `GET /v1/users/{id}/status` | `GET /admin/clients/{key}/stats`       | remaining budget + 1h/24h usage   |
| `GET /v1/users/{id}/history`| `GET /admin/clients/{key}/history`     | 24h allow/deny series             |
| `GET /v1/events`            | `GET /admin/events`                    | recent decisions feed             |
| `GET /v1/metrics`           | `GET /metrics`                         | Prometheus text feed              |
| `GET /health/live`          | —                                     | 200 (process up)                  |
| `GET /health/ready`         | `GET /health/ready`                    | 200 iff TBRLS ready               |

### Admin proxies (gated by `X-Admin-Key` matching `TBRLS_ADMIN_KEY`)

| Endpoint                                   | Action                |
|--------------------------------------------|-----------------------|
| `PATCH /v1/admin/clients/{client_key}`     | live tier bump        |
| `POST /v1/admin/clients/{key}/bucket/refill` | refill a bucket     |
| `POST /v1/admin/clients/{key}/bucket/reset`  | reset a window      |
| `POST /v1/admin/clients`                   | new tenant (TBRLS + overlay) |
| `POST /v1/admin/keys/rotate`               | rotate admin key (once) |

`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, `X-RateLimit-Limit-Reset`, and `Retry-After` are forwarded **verbatim** from TBRLS. If TBRLS is unreachable the gateway returns `503 + Retry-After: 1` — never a silent ALLOW. CORS allows the configured `APISIM_CORS_ORIGINS` (default: Vite dev server `:5173` + self-origin `:9000`).

### Examples

```bash
curl -X POST http://127.0.0.1:9000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alice","message":"hello"}'

curl -X POST http://127.0.0.1:9000/v1/upload \
  -H "Content-Type: application/json" \
  -d '{"user_id":"bob","filename":"big.mp4","size_mb":120}'

curl http://127.0.0.1:9000/v1/users/bob/status
```

## Tools

| Script            | Purpose                                                        |
|-------------------|----------------------------------------------------------------|
| `seed.py`         | Idempotent create-or-update of the 3 customers; prints tier table |
| `simulate.py`     | Async traffic generator — steady/bursty/abusive profiles, weighted endpoint mix |
| `playbook.py`     | Scripted operator demo (live tier bump, bucket ops, new tenant, key rotation, …) |
| `customers.json`  | Optional overlay: add tenants without a code change (read on mtime change) |

### simulate.py flags

```bash
uv run python simulate.py --rps 30 --duration 120 --users alice,bob,carol --live
```

### playbook.py

```bash
uv run python playbook.py --list      # show the 10 demo steps
uv run python playbook.py --step 3    # run one step
uv run python playbook.py             # full run
```

**Note:** playbook step 7 rotates the TBRLS admin key. After running it, set
`TBRLS_ADMIN_KEY` to the new value printed by the step before re-running the
seeder or playbook.

## Environment variables

| Variable            | Default                       | Description                              |
|---------------------|-------------------------------|------------------------------------------|
| `TBRLS_URL`         | `http://127.0.0.1:8080`       | Base URL of the TBRLS service            |
| `TBRLS_ADMIN_KEY`   | `super-secret-admin-key`      | Admin key used by seeder/status/playbook |
| `APISIM_PORT`       | `9000`                        | Gateway listen port                      |
| `APISIM_CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed browser origins  |

## Development

```bash
uv run pytest                      # unit + integration + soak tests
uv run ruff check .
uv run mypy gateway.py seed.py simulate.py playbook.py src/apisim/
```

Integration/soak tests skip automatically when TBRLS or the gateway is down.

## Docs

| Document | Description |
|----------|-------------|
| `prd.md` | Product requirements (PRD) |
| `architecture.md` | Technical architecture |
| `tickets.md` | Feature tickets + sprint plan |
| `DEMO.md` | Demo cheat sheet — what to click and say |
