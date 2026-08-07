# Feature Ticket List
# APISIM — Tiered API Business Simulator

## Ticket Format
| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|

---

## Epic 1: Gateway Service

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-101 | Project scaffolding | chore | P0 | 1h | — | `apisim/` uv project (`pyproject.toml`); deps: fastapi, uvicorn, httpx; `uv sync` works |
| APS-102 | TBRLS relay client | feat | P0 | 2h | APS-101 | `check(client_key, cost)` and `stats(client_key)` via shared `httpx.AsyncClient`; configurable `TBRLS_URL`; 5s timeout |
| APS-103 | `POST /v1/chat` endpoint | feat | P0 | 2h | APS-102 | Relays `check(client_key, cost=1)`; ALLOW→200, DENY→429; unknown user→404 |
| APS-104 | `POST /v1/upload` endpoint | feat | P0 | 2h | APS-102 | Relays `check(client_key, cost=size_mb)` (weighted cost); size validated ≥1 |
| APS-105 | `POST /v1/export` endpoint | feat | P0 | 1h | APS-102 | Relays `check(client_key, cost=5)` |
| APS-106 | `GET /v1/users/{id}/status` | feat | P1 | 2h | APS-102 | Proxies TBRLS `/admin/clients/{key}/stats`; returns budget + usage summary |
| APS-107 | Faithful header passthrough | feat | P0 | 2h | APS-103, APS-104, APS-105 | `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, `X-RateLimit-Limit-Reset`, `Retry-After` forwarded byte-for-byte |
| APS-108 | Fail-closed 503 handling | feat | P0 | 1h | APS-102 | TBRLS unreachable → `503 + Retry-After: 1`; never a silent ALLOW |
| APS-109 | Gateway health endpoints | feat | P1 | 1h | APS-102 | `GET /health/live` 200; `GET /health/ready` 200 iff TBRLS `/health/ready` green |

---

## Epic 2: Customer Registry & Seeding

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-201 | Declarative customer registry | feat | P0 | 1h | APS-101 | `registry` maps user_id → client_key, algorithm, budget; alice/bob/carol defined per PRD §4.2 |
| APS-202 | Seeder script (`seed.py`) | feat | P0 | 2h | APS-201 | Creates the 3 customers via TBRLS admin API; idempotent; uses `TBRLS_ADMIN_KEY`; prints tier table |
| APS-203 | Mixed-algorithm setup | feat | P0 | 1h | APS-202 | alice=token_bucket(10/s,burst20), bob=sliding_window(5/60s), carol=token_bucket(2/s,burst5) verified in TBRLS |
| APS-204 | Seed failure diagnostics | feat | P1 | 1h | APS-202 | TBRLS unreachable or bad admin key → clear actionable error message; exit non-zero |

---

## Epic 3: Traffic Simulator

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-301 | Simulator worker pool | feat | P0 | 3h | APS-103 | Async workers issue gateway requests; bounded concurrency (no socket exhaustion) |
| APS-302 | Per-user traffic profiles | feat | P0 | 2h | APS-301 | alice=steady, bob=bursty(5× spikes), carol=abusive(edge) |
| APS-303 | Endpoint mix + weighted cost | feat | P0 | 2h | APS-301 | chat(cost1) heavy, upload(weighted MB) moderate, export(cost5) rare |
| APS-304 | Live output + summary | feat | P1 | 2h | APS-301 | Per-request ALLOW/DENY + latency; end summary (counts, allow/deny/error, p50/p95/p99) |
| APS-305 | CLI controls | feat | P1 | 1h | APS-301 | `--rps`, `--duration`, `--users`, `--seed/--no-seed` flags |

---

## Epic 4: Operator Playbook (Real-Time Demo)

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-401 | Playbook skeleton | feat | P0 | 2h | APS-102 | `playbook.py` runs numbered steps; each prints the exact command it executed |
| APS-402 | Live tier bump step | feat | P0 | 2h | APS-102, APS-103 | `PATCH /admin/clients/user_alice` rate 10→100 while traffic flows; next check shows `X-RateLimit-Limit: 100` |
| APS-403 | Bucket rescue step | feat | P0 | 1h | APS-102 | `refill` carol mid-storm → next request ALLOW; `reset` bob → window clears |
| APS-404 | New-tenant-on-the-fly step | feat | P0 | 2h | APS-202 | Create `user_dave`, start traffic via simulator, observe immediate throttling |
| APS-405 | Weighted-cost step | feat | P0 | 1h | APS-104 | One `/v1/upload` `size_mb=120` from bob exhausts his whole 5-request window (immediate 429) |
| APS-406 | Key-rotation step | feat | P1 | 2h | APS-102 | `POST /admin/keys/rotate` → old key fails instantly; new key returned once; demo continues with new key |
| APS-407 | Metrics + correctness steps | feat | P1 | 2h | APS-401 | Scrapes `/metrics`; runs `loadtest/local_load.py --rps 300`; asserts `double_spend: False` |

---

## Epic 5: Testing & Verification

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-501 | Gateway unit tests | test | P0 | 2h | APS-103, APS-104, APS-105 | Endpoint→cost mapping; unknown user 404; header passthrough; 503 fallback (mocked relay) |
| APS-502 | Integration tests vs live TBRLS | test | P0 | 3h | APS-202 | Full chat/upload/export against running TBRLS; ALLOW→DENY→recovery cycle observed |
| APS-503 | Simulator soak test | test | P1 | 2h | APS-301 | 60s mixed run completes; no socket/connection errors; counters consistent |
| APS-504 | End-to-end demo dry run | test | P0 | 2h | APS-401..407 | Full playbook runs start-to-finish against a fresh seeded state with zero failures |

---

## Epic 6: Documentation & Release

| ID | Title | Type | Priority | Est. | Dependencies | Acceptance Criteria |
|----|-------|------|----------|------|--------------|---------------------|
| APS-601 | README with quickstart | docs | P0 | 1h | APS-101 | Start TBRLS → seed → start gateway → run simulator → open dashboard; exact commands |
| APS-602 | Demo cheat sheet | docs | P1 | 1h | APS-401 | One-page "what to click and say" walkthrough of the operator playbook |
| APS-603 | OpenAPI spec for gateway | docs | P2 | 1h | APS-101 | `/docs` (Swagger UI) served by FastAPI; gateway contracts documented |

---

## Priority Summary

| Priority | Count | Description |
|----------|-------|-------------|
| P0 | 20 | Must have for v1 — gateway relay, seeding, simulator, core playbook, tests |
| P1 | 9 | Should have — status endpoint, health, CLI, key rotation, soak, cheat sheet |
| P2 | 1 | Nice to have — gateway OpenAPI spec |

---

## Sprint Breakdown (Suggested 1-Week Sprints)

### Sprint 1: Gateway Core
- APS-101, APS-102, APS-103, APS-104, APS-105, APS-107, APS-108

### Sprint 2: Registry + Seeding + Status
- APS-201, APS-202, APS-203, APS-204, APS-106, APS-109

### Sprint 3: Simulator
- APS-301, APS-302, APS-303, APS-304, APS-305, APS-503

### Sprint 4: Playbook + Tests
- APS-401, APS-402, APS-403, APS-404, APS-405, APS-406, APS-407
- APS-501, APS-502, APS-504

### Sprint 5: Docs & Polish
- APS-601, APS-602, APS-603
- Full demo rehearsal; correctness-under-load verification

---

## Definition of Done (Per Ticket)

- [ ] Code passes type check (`mypy` / pyright on `apisim/`)
- [ ] Unit tests pass (`pytest tests/`)
- [ ] Lint clean (`ruff check apisim/`)
- [ ] Integration against a live TBRLS passes (for gateway/seeder tickets)
- [ ] Real-time demo step verified (for playbook tickets)
- [ ] Documentation updated (README, cheat sheet)
- [ ] No new secrets committed; `TBRLS_ADMIN_KEY` stays env-only

---

## Sprint Status (as of 2026-08-04)

| Sprint | Scope | Status |
|--------|-------|--------|
| 1 | Gateway Core (APS-101..108) | ⬜ Planned |
| 2 | Registry + Seeding + Status (APS-201..204, 106, 109) | ⬜ Planned |
| 3 | Simulator (APS-301..305, 503) | ⬜ Planned |
| 4 | Playbook + Tests (APS-401..407, 501, 502, 504) | ⬜ Planned |
| 5 | Docs & Polish (APS-601..603) | ⬜ Planned |
