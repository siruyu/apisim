# Architecture Document

# APISIM — Tiered API Business Simulator

## 1. System Context

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              OPERATOR / DEMO HOST                            │
│   ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐          │
│   │ simulate.py│  │ playbook.py│  │ curl/PS    │  │ Dashboard  │          │
│   └─────┬──────┘  └─────┬──────┘  └─────┬──────┘  │ (browser) │          │
└─────────┼───────────────┼───────────────┼──────────┴─────┬──────┴──────────┘
          │               │               │                │
          ▼               ▼               ▼                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         APISIM GATEWAY  (:9000)                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │              HTTP Server (FastAPI + uvicorn, stateless)              │   │
│  │   ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐    │   │
│  │   │ /v1/chat   │  │ /v1/upload │  │ /v1/export │  │ /v1/users/ │    │   │
│  │   │            │  │            │  │            │  │ {id}/status│    │   │
│  │   └─────┬──────┘  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘    │   │
│  │         └───────────────┴───────────────┴───────────────┘            │   │
│  │                         │  TBRLS Relay Client (httpx)                │   │
│  │                         ▼  wraps /api/v1/check + admin/stats         │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────┼───────────────────────────────────────────┘
                                   │
                                   ▼  HTTP
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TBRLS  (:8080)  — source of truth                   │
│        /api/v1/check · /admin/clients · /admin/keys · /metrics · /health    │
└──────────────────────────────────┬───────────────────────────────────────────┘
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       POSTGRESQL 15+ (owned by TBRLS)                        │
│            clients · token_buckets · sliding_windows · admins                │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Design principle:** APISIM is a **pure consumer**. Every rate-limit decision, every header,
every Retry-After value comes from TBRLS. APISIM adds a product-shaped API surface, a
traffic generator, and a demo script — nothing else.

---

## 2. Component Design

### 2.1 Gateway HTTP Server


| Aspect    | Decision                                                                                  |
| --------- | ----------------------------------------------------------------------------------------- |
| Framework | Python: `fastapi` + `uvicorn`                                                             |
| Port      | `9000` (HTTP)                                                                             |
| Relays to | TBRLS `http://127.0.0.1:8080` (configurable via `TBRLS_URL`)                              |
| Stateless | No DB, no cache, no in-memory state beyond the static registry                            |
| Fail-safe | TBRLS unreachable → `503 + Retry-After: 1`, never a silent ALLOW                          |
| Health    | `GET /health/live` (200) and `GET /health/ready` (200 iff TBRLS `/health/ready` is green) |


### 2.2 Customer Registry

Static, declarative mapping loaded from a Python module or JSON file:


| user_id | client_key   | algorithm      | budget         | personality         |
| ------- | ------------ | -------------- | -------------- | ------------------- |
| `alice` | `user_alice` | token_bucket   | 10/s, burst 20 | healthy steady user |
| `bob`   | `user_bob`   | sliding_window | 5 req / 60s    | bursty uploader     |
| `carol` | `user_carol` | token_bucket   | 2/s, burst 5   | the "abuser"        |


Mapping `user_id → client_key` is explicit (`user_alice` etc.) so it is obvious in the
TBRLS dashboard which customer each key belongs to.

### 2.3 TBRLS Relay Client (httpx)

- One shared `httpx.AsyncClient` pointed at `TBRLS_URL`
- `check(client_key, cost)` → `POST /api/v1/check` → returns (status, body, headers)
- `stats(client_key)` → `GET /admin/clients/{key}/stats` with `X-Admin-Key` header
- Response header passthrough: forward `X-RateLimit-Limit`, `X-RateLimit-Remaining`,
`X-RateLimit-Reset`, `X-RateLimit-Limit-Reset`, `Retry-After` verbatim
- Short timeout + `Retry-After: 1` on connection errors (TBR-307-compatible semantics)

### 2.4 Seeder (`seed.py`)

- Reads the registry; for each customer calls TBRLS `POST /admin/clients`
(idempotent create-or-update via PATCH/POST semantics per the TBRLS admin API)
- Uses `TBRLS_ADMIN_KEY` (default `super-secret-admin-key` in dev)
- Prints the tier table before traffic starts

### 2.5 Traffic Simulator (`simulate.py`)

- Async worker pool (`httpx.AsyncClient`) issuing gateway requests
- Per-user traffic profile: **steady** (alice), **bursty** (bob), **abusive** (carol)
- Endpoint mix: chat (cost 1) heavy, upload (weighted MB) moderate, export (cost 5) rare
- Live progress: per-request ALLOW/DENY + latency; aggregate counters at end

### 2.6 Operator Playbook (`playbook.py`)

- Sequence of scripted demo steps (see §7), each printing the exact command used
- Calls the gateway for traffic and the TBRLS admin API directly for ops
(live PATCH, refill, reset, new tenant, key rotation)

---

## 3. Data Flow

### 3.1 Chat Request Flow

```
Client → POST /v1/chat {user_id:"alice", message}
       → Gateway looks up user_alice
       → Relay: POST TBRLS /api/v1/check {client_key:"user_alice", cost:1}
       → TBRLS acquires advisory lock → evaluates token_bucket → persists → 200/429
       → Gateway forwards decision body + X-RateLimit-* + Retry-After verbatim
       → Return 200 (ALLOW) or 429 (DENY)
```

### 3.2 Weighted Upload Flow (cost = size_mb)

```
Client → POST /v1/upload {user_id:"bob", size_mb:120}
       → Relay: check(client_key:"user_bob", cost:120)
       → TBRLS sliding_window: len(pruned)+120 <= 5 ? NO → DENY
       → Gateway forwards 429 + Retry-After (single request exhausts bob's window)
```

### 3.3 Config Change Flow (live tier bump)

```
Playbook → PATCH TBRLS /admin/clients/user_alice {rate:100}
         → TBRLS UPDATE clients → invalidate cache → pg_notify('tbrls_config')
         → In-flight gateway checks pick up new config on next read (LISTEN/NOTIFY)
         → Next /v1/chat response shows X-RateLimit-Limit: 100 (no restart)
```

### 3.4 Status Flow

```
Client → GET /v1/users/bob/status
       → Gateway → GET TBRLS /admin/clients/user_bob/stats (X-Admin-Key)
       → Return remaining budget + 1h/24h usage summary
```

---

## 4. Concurrency Model

```
┌──────────────────────────────────────────────────────────────┐
│                       SIMULATOR (:9000 side)                 │
│   Async workers (10–50) → gateway → TBRLS (advisory-locked)  │
│   APISIM holds NO locks and NO shared mutable state          │
└──────────────────────────────────────────────────────────────┘
```

- **Gateway**: fully async; concurrency is bounded by the httpx pool and uvicorn
- **TBRLS**: already proven safe under 500+ RPS (advisory locks, atomic check-and-consume);
APISIM inherits that guarantee and cannot weaken it
- **Correctness claim**: because APISIM relays decisions 1:1, TBRLS's zero-double-spend
guarantee holds end-to-end; verified with `loadtest/local_load.py`

---

## 5. Observability


| Concern                          | Mechanism                                                           |
| -------------------------------- | ------------------------------------------------------------------- |
| Live decisions                   | TBRLS dashboard `/dashboard` (traffic, events, per-client stats)    |
| Bucket tokens / latency / denies | TBRLS `/metrics` (Prometheus)                                       |
| Gateway request logs             | Structured JSON (user_id, endpoint, status, latency_ms, decision)   |
| Failure visibility               | `503 + Retry-After` when TBRLS is down; health endpoints reflect it |
| Gateway health                   | `/health/live`, `/health/ready` (ready = TBRLS ready)               |


APISIM adds **no** metrics of its own by design — the TBRLS dashboard and Prometheus
endpoint are the observability surface, and APISIM's job is to feed them realistic traffic.

---

## 6. Deployment

### 6.1 Prerequisites

1. TBRLS running on `:8080` with PostgreSQL reachable
 (`uv run python -m uvicorn tbrls.main:app --host 0.0.0.0 --port 8080`)
2. The `default` admin active OR an active owner key for seeding
 (`UPDATE admins SET active = TRUE WHERE label = 'default';` + restart if needed)

### 6.2 Run APISIM

```bash
cd apisim
uv sync                                  # install fastapi, uvicorn, httpx
uv run python seed.py                    # create the 3 demo customers
uv run python -m uvicorn gateway:app --host 0.0.0.0 --port 9000
```

### 6.3 Run the demo

```bash
# terminal 1: TBRLS on :8080 (existing)
# terminal 2: APISIM gateway on :9000
# terminal 3:
uv run python simulate.py --rps 30 --duration 120     # live traffic
uv run python playbook.py                             # operator script
```

### 6.4 Environment variables


| Variable          | Default                  | Description                              |
| ----------------- | ------------------------ | ---------------------------------------- |
| `TBRLS_URL`       | `http://127.0.0.1:8080`  | Base URL of the TBRLS service            |
| `TBRLS_ADMIN_KEY` | `super-secret-admin-key` | Admin key used by seeder/status/playbook |
| `APISIM_PORT`     | `9000`                   | Gateway listen port                      |


---

## 7. Operator Playbook (Demo Script)

1. **Watch live**: start `simulate.py`; open `http://127.0.0.1:8080/dashboard`
 → see allow/deny ticking per customer in real time
2. **Live tier bump**: `PATCH /admin/clients/user_alice` rate 10→100 while traffic
 flows → next response shows `X-RateLimit-Limit: 100` instantly (LISTEN/NOTIFY)
3. **Bucket rescue**: `POST /admin/clients/user_carol/bucket/refill` mid-storm →
 carol's next request is ALLOW again
4. **Window reset**: `POST /admin/clients/user_bob/bucket/reset` → bob's window clears
5. **New tenant on the fly**: create `user_dave`, start traffic → throttled immediately
6. **Weighted cost**: one `/v1/upload` with `size_mb=120` from bob exhausts his whole window
7. **Key rotation**: `POST /admin/keys/rotate` → old key stops working instantly,
 new key returned once
8. **Metrics**: scrape `GET /metrics` → live bucket tokens, latency, deny counts
9. **Correctness under load**: `uv run python loadtest/local_load.py --rps 300`
 → `double_spend: False`
10. **Health**: `/health/live`, `/health/ready` stay green throughout

---

## 8. Testing Strategy


| Layer        | Tool                           | Coverage                                                                      |
| ------------ | ------------------------------ | ----------------------------------------------------------------------------- |
| Gateway unit | `pytest`                       | Endpoint→cost mapping, unknown user 404, header passthrough, 503 fallback     |
| Integration  | `pytest` + live TBRLS          | Full chat/upload/export flow against running TBRLS; DENY→Retry-After recovery |
| Seeder       | integration                    | Idempotent create of the 3 customers; correct budgets                         |
| Simulator    | soak                           | Sustained mixed traffic; socket exhaustion = test failure                     |
| Correctness  | TBRLS `loadtest/local_load.py` | `double_spend: False` under concurrent load                                   |


---

## 9. Security


| Concern              | Mitigation                                                                                |
| -------------------- | ----------------------------------------------------------------------------------------- |
| No secrets in APISIM | Admin key only in env var `TBRLS_ADMIN_KEY`; never hardcoded/logged                       |
| Admin key scope      | Used only for seeding + status + playbook; gateway check path needs no key                |
| Fail-closed          | TBRLS down → `503`, never ALLOW                                                           |
| No PII               | APISIM carries only `user_id`/`client_key`; no messages persisted or logged in full       |
| Key rotation         | `default` bootstrap key should be rotated/deactivated after onboarding, as TBRLS designed |


---

## 10. Future Extensions (Post-v1)


| Feature                                              | Effort | Value                          |
| ---------------------------------------------------- | ------ | ------------------------------ |
| Scenario presets (e.g. "flash sale", "DDOS attempt") | Medium | Prebuilt demo narratives       |
| Multi-region simulated traffic                       | Medium | Shows distributed enforcement  |
| Grafana dashboard for the demo                       | Low    | Prettier observability story   |
| Web UI for the simulator                             | Medium | Click-to-start traffic control |
| Compare-mode (both algorithms, identical budget)     | Low    | Side-by-side fairness chart    |


