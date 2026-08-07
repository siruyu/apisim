# Product Requirements Document (PRD)
# APISIM — Tiered API Business Simulator

## 1. Product Overview

### 1.1 Product Name
**APISIM (Tiered API Business Simulator)**

### 1.2 Product Vision
A thin, stateless gateway service that sits in front of a running **Token Bucket Rate Limiter Service (TBRLS)** and demonstrates the platform working live in a realistic multi-tenant API business. APISIM wraps TBRLS `/api/v1/check` **directly** — it never reimplements rate limiting. Its purpose is to make every TBRLS feature visible, exerciseable, and demonstrable in real time: a demo you can run, watch, and even present.

### 1.3 Problem Statement
- **Current State**: TBRLS is a fully built rate limiter, but there is no realistic consumer to prove it works. Raw `curl` calls to `/api/v1/check` are hard to read as a story and don't feel like a real product.
- **Pain Points**:
  - No ready-made, realistic traffic to watch on the dashboard
  - No multi-tenant story (several customers with different tiers) exercising both algorithms at once
  - No live "operator playbook" that shows config changes, bucket ops, and key rotation working instantly
  - No demonstration of weighted `cost` (big requests burning more budget)
- **Desired State**: A demo gateway with realistic endpoints and simulated customers, a continuous traffic generator, and a scripted operator playbook — so anyone can run APISIM and see TBRLS enforcing tiers in real time.

### 1.4 Target Users
- **Primary**: The TBRLS operator (you) who wants to see the platform working live
- **Secondary**: Anyone evaluating or presenting TBRLS (demos, onboarding, stakeholder walkthroughs)
- **Tertiary**: Load/QA engineers validating TBRLS behavior with realistic traffic

---

## 2. Functional Requirements

### 2.1 Gateway API (FR-01) — wraps TBRLS `/api/v1/check` directly
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-01.1 | Expose `POST /v1/chat` on port `9000`; relay every request as TBRLS `check(client_key, cost=1)` | P0 |
| FR-01.2 | Expose `POST /v1/upload`; relay as `check(client_key, cost=<MB>)` — weighted cost | P0 |
| FR-01.3 | Expose `POST /v1/export`; relay as `check(client_key, cost=5)` — expensive op | P0 |
| FR-01.4 | Expose `GET /v1/users/{user_id}/status`; proxy TBRLS `/admin/clients/{key}/stats` for remaining budget | P1 |
| FR-01.5 | ALLOW → return `200` with the TBRLS decision body + `X-RateLimit-*` headers forwarded verbatim | P0 |
| FR-01.6 | DENY → return `429` with TBRLS `Retry-After` + `X-RateLimit-*` headers forwarded verbatim | P0 |
| FR-01.7 | Unknown user → return `404` (never fabricate a decision) | P0 |
| FR-01.8 | TBRLS down/unreachable → return `503` + `Retry-After: 1`, matching TBRLS failure semantics (TBR-307) | P1 |
| FR-01.9 | Gateway adds no caching, no buffering, no retry — a pure transparent wrapper | P0 |

### 2.2 Customer Registry & Seeding (FR-02)
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-02.1 | Provide a declarative customer registry mapping `user_id → client_key, tier` | P0 |
| FR-02.2 | Seed exactly 3 demo customers via the TBRLS admin API (idempotent create-or-reset) | P0 |
| FR-02.3 | `acme`: token_bucket, `rate=10/s`, `burst=20` — healthy steady user | P0 |
| FR-02.4 | `globex`: sliding_window, `window_seconds=60`, `max_requests=5` — bursty uploader | P0 |
| FR-02.5 | `initech`: token_bucket, `rate=2/s`, `burst=5` — the "abuser", always at the edge | P0 |
| FR-02.6 | Seeder runs before traffic; prints the tier table to stdout for clarity | P1 |

### 2.3 Traffic Simulator (FR-03)
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-03.1 | `simulate.py` sends continuous mixed traffic from all 3 users | P0 |
| FR-03.2 | Traffic shapes: steady stream, occasional 5× burst spikes, intermittent idle | P0 |
| FR-03.3 | Mix hits `/v1/chat` (cost 1) heavily, `/v1/upload` (weighted) moderately, `/v1/export` (cost 5) rarely | P0 |
| FR-03.4 | Live console output: per-request ALLOW/DENY with status + latency | P1 |
| FR-03.5 | Configurable RPS, duration, and per-user intensity via CLI flags | P1 |
| FR-03.6 | Must not spawn more concurrency than the local socket pool allows | P1 |

### 2.4 Operator Playbook (FR-04) — the real-time demo
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-04.1 | `playbook.py` runs the full scripted demo with clear step-by-step narration | P0 |
| FR-04.2 | Live config change: `PATCH /admin/clients/acme` rate 10→100 while traffic flows; new headers appear instantly (LISTEN/NOTIFY) | P0 |
| FR-04.3 | Bucket ops: `refill` initech's bucket mid-storm; `reset` globex's window | P0 |
| FR-04.4 | New tenant on the fly: create a 4th customer and start traffic; watch throttling begin immediately | P0 |
| FR-04.5 | Weighted-cost demo: one big `/v1/upload` from globex exhausts their entire window at once | P0 |
| FR-04.6 | Admin key rotation: `POST /admin/keys/rotate` → old key stops working instantly | P1 |
| FR-04.7 | Print the exact `curl`/PowerShell commands for every step so it can be re-run manually | P1 |

### 2.5 Demo Correctness (FR-05)
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-05.1 | Both algorithms run simultaneously on live traffic (token_bucket + sliding_window side-by-side) | P0 |
| FR-05.2 | Header forwarding is byte-for-byte faithful to TBRLS | P0 |
| FR-05.3 | Correctness under load proven with `loadtest/local_load.py` (zero double-spend) while the demo runs | P1 |
| FR-05.4 | APISIM holds no rate-limit state of its own; restarting APISIM never alters enforcement | P0 |

---

## 3. Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-01 | Gateway overhead | < 5ms added latency per hop (local) |
| NFR-02 | Statelessness | Zero persistent state in APISIM; restart-safe, no migrations |
| NFR-03 | Transparency | No caching, no re-implementation, no buffering of decisions |
| NFR-04 | Fail behavior | TBRLS unreachable → `503` with `Retry-After` (no silent ALLOW) |
| NFR-05 | Concurrency | Simulator sustains target RPS without socket exhaustion |
| NFR-06 | Portability | Runs with `uv` only (no Docker, no system deps) |

---

## 4. API Contracts

### 4.1 Gateway endpoints (all proxied to TBRLS `:8080`)

```http
POST /v1/chat
Content-Type: application/json

{ "user_id": "alice", "message": "hello bot" }
# → TBRLS check(client_key="user_alice", cost=1)
```

```http
POST /v1/upload
Content-Type: application/json

{ "user_id": "bob", "filename": "big.mp4", "size_mb": 120 }
# → TBRLS check(client_key="user_bob", cost=120)
```

```http
POST /v1/export
Content-Type: application/json

{ "user_id": "carol", "format": "csv" }
# → TBRLS check(client_key="user_carol", cost=5)
```

```http
GET /v1/users/{user_id}/status
# → proxies TBRLS GET /admin/clients/{client_key}/stats
```

### 4.2 Customer → client_key mapping (seeded by FR-02)

| user_id | TBRLS client_key | algorithm | budget |
|---------|------------------|-----------|--------|
| `alice` | `user_alice` | token_bucket | 10/s, burst 20 |
| `bob` | `user_bob` | sliding_window | 5 req / 60s |
| `carol` | `user_carol` | token_bucket | 2/s, burst 5 |

### 4.3 Relay response format

**ALLOW** (from TBRLS `200`):
```http
HTTP/1.1 200 OK
X-RateLimit-Limit: 10
X-RateLimit-Remaining: 9
X-RateLimit-Reset: 1704067200
Retry-After: 0

{ "decision": "ALLOW", "remaining": 9, "reset_at": 1704067200 }
```

**DENY** (from TBRLS `429`):
```http
HTTP/1.1 429 Too Many Requests
X-RateLimit-Limit: 10
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1704067200
Retry-After: 6

{ "decision": "DENY", "remaining": 0, "reset_at": 1704067200, "retry_after": 6 }
```

**TBRLS down**:
```http
HTTP/1.1 503 Service Unavailable
Retry-After: 1

{ "detail": "rate limiter unavailable" }
```

---

## 5. User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-01 | As an operator, I want to watch 3 customers get enforced live | Simulator traffic shows ALLOW→DENY→recovery per user with correct headers |
| US-02 | As an operator, I want to change a tier without restarting anything | `PATCH /admin/clients/acme` → next request shows the new `X-RateLimit-Limit` |
| US-03 | As an operator, I want to rescue an abusive user mid-demo | `refill` initech's bucket → their next request is ALLOW again |
| US-04 | As an operator, I want to prove weighted cost matters | One 120 MB upload from bob exhausts his whole 5-request window |
| US-05 | As a demo host, I want every step reproducible | Playbook prints exact commands for each action |
| US-06 | As a QA engineer, I want to verify no double-spend under load | `loadtest/local_load.py` reports `double_spend: False` |

---

## 6. Success Metrics

| Metric | Target |
|--------|--------|
| Both algorithms demonstrated live | token_bucket AND sliding_window concurrently |
| Live config propagation shown | header change visible without restart |
| Weighted cost demonstrated | single upload exhausts a full budget |
| Zero double-spend under load | `double_spend: False` |
| Gateway overhead | < 5ms added latency |
| Demo reproducibility | every playbook step has an exact command |

---

## 7. In Scope (v1)
- Standalone gateway wrapping TBRLS `/api/v1/check` directly — **Required**
- 3 seeded customers with both algorithms — **Required**
- Continuous traffic simulator — **Required**
- Operator playbook (live PATCH, refill/reset, new tenant, weighted cost) — **Required**
- Status endpoint proxying TBRLS stats — **Required**
- Health check endpoints for the gateway — **Required**

**Out of scope:**
- Any rate-limiting logic (TBRLS owns it)
- A new dashboard (TBRLS dashboard is the view)
- Persistence, migrations, or a database for APISIM
- gRPC, streaming, or websocket endpoints

---

## 8. Dependencies
- **TBRLS running on `http://127.0.0.1:8080`** (with reachable PostgreSQL)
- **Python 3.11+** (FastAPI, uvicorn, httpx) via `uv`
- **TBRLS admin key** for seeding (default `super-secret-admin-key` in dev)
- **TBRLS `loadtest/local_load.py`** for correctness-under-load verification (optional, P1)

---

## 9. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| TBRLS not running | Medium | High | Gateway returns `503 + Retry-After`; README + playbook start it first; clear error at startup |
| Admin key mismatch | Low | Medium | Seed fails fast with explicit message; single env var `TBRLS_ADMIN_KEY` |
| Login rate-limiter lockout during demo | Low | Medium | Admin limiter is per-IP; playbook keeps admin calls under 100/min |
| `default` admin deactivated | Low | High | Docs/playbook use an active owner key; seeding instructions include reactivation step |
| Simulator exhausts sockets | Medium | Medium | Bounded worker pool + configurable RPS |

---

## 10. Timeline (Suggested)

| Week | Milestone |
|------|-----------|
| 1 | PRD ✓, Architecture doc, repo scaffold (`apisim/` uv project), customer registry |
| 2 | Gateway endpoints (chat/upload/export/status) + faithful header relay |
| 3 | Seeder + 3-customer setup against live TBRLS |
| 4 | Traffic simulator (mixed shapes, configurable RPS) |
| 5 | Operator playbook + real-time demo run-through |
| 6 | Health checks, docs, correctness-under-load verification |
