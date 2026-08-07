# APISIM Demo Cheat Sheet

A one-page "what to click and say" walkthrough of the operator playbook.
Everything here is driven by `playbook.py` — this sheet is the presenter's script.

## Setup (before the audience arrives)

```bash
# terminal 1 — TBRLS
uv run python -m uvicorn tbrls.main:app --host 0.0.0.0 --port 8080

# terminal 2 — APISIM
cd apisim && uv sync
uv run python seed.py
uv run python -m uvicorn gateway:app --host 0.0.0.0 --port 9000

# terminal 3 — live traffic
uv run python simulate.py --rps 30 --duration 600 --live
```

Open `http://127.0.0.1:8080/dashboard` in a browser.

## Running order + presenter narration

1. **Watch live** — `uv run python playbook.py --step 1`
   - Say: *"The dashboard is the TBRLS console feed. You can see per-customer
     ALLOW/DENY decisions ticking in real time as the simulator sends mixed
     traffic through the gateway."*

2. **Live tier bump (doesn't stop)** — `uv run python playbook.py --step 2`
   - We `PATCH /admin/clients/user_alice` from 10/s to 100/s *while* traffic
     flows. Say: "no restart — the next request already shows
     `X-RateLimit-Limit: 100`, thanks to TBRLS's `LISTEN/NOTIFY`."*

3. **Bucket rescue** — `uv run python playbook.py --step 3`
   - Say: "carol is the angry abusive user who keeps getting 429. I refill her
     bucket mid-storm and her next request is `ALLOW` again."

4. **Window reset** — `uv run python playbook.py --step 4`
   - Say: "bob's sliding window is cleared; a 2 MB upload goes through right away."

5. **New tenant on the fly** — `uv run python playbook.py --step 5`
   - Say: "a brand new customer `user_dave` joins mid-demo. The gateway picks it
     up from `customers.json` and TBRLS throttles it immediately — no restart,
     no redeploy."

6. **Weighted cost** — `uv run python playbook.py --step 6`
   - Say: "one 120 MB upload from bob is one single request that costs 120 —
     it exhausts his whole 5-request window in a single call and returns 429
     with a `Retry-After`. Weighted cost matters."

7. **Key rotation** — `uv run python playbook.py --step 7`
   - Say: "rotate the admin key and the old one is revoked instantly (401).
     Security hygiene without a restart."
   - ⚠️ After this step set `TBRLS_ADMIN_KEY` to the printed value.

8. **Metrics** — `uv run python playbook.py --step 8`
   - Say: "here's the live Prometheus surface — decisions, per-algorithm
     latency histograms, bucket usage."

9. **Correctness under load** — `uv run python playbook.py --step 9`
   - Say: "we prove zero double-spend by running the TBRLS loadtest under
     concurrent load. The report shows `double_spend: False`."

10. **Health** — `uv run python playbook.py --step 10`
    - Say: "throughout the whole demo `/health/live` and `/health/ready`
       stay green."

## Key numbers to remember

| User  | Budget           | Expected demo behavior                     |
|-------|------------------|--------------------------------------------|
| alice | 10/s, burst 20   | mostly ALLOW, occasional 429 under burst   |
| bob   | 5 req / 60s      | window exhausts fast under bursty uploads  |
| carol | 2/s, burst 5     | frequent 429 until rescued                 |
| dave  | 1/s, burst 2     | throttled immediately on join              |

## Usually-stable facts

- ALLOW → `200`; DENY → `429`; unknown user → `404`; TBRLS down → `503` + `Retry-After: 1`.
- All `X-RateLimit-*` + `Retry-After` headers are forwarded byte-for-byte from TBRLS.
- APISIM is stateless — restarting it never alters enforcement (TBRLS owns the state).