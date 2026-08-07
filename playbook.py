"""Operator Playbook (architecture §7 / APS-401..407).

A scripted, self-narrating demo of TBRLS enforced live through the APISIM
gateway. Each step prints the exact command it executes so the demo can be
re-run manually. Run it while ``simulate.py`` is producing traffic.

Usage:
    uv run python playbook.py                # full scripted run
    uv run python playbook.py --step 3       # single step (see --list)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from apisim.admin import AdminClient
from apisim.config import APISIM_PORT

_stdout = sys.stdout
if _stdout.encoding and _stdout.encoding.lower() not in ("utf-8", "cp65001"):
    reconfigure = getattr(_stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")

GATEWAY = f"http://127.0.0.1:{APISIM_PORT}"
CUSTOMERS_FILE = Path(__file__).resolve().parent / "customers.json"


# ---------------------------------------------------------------------------
# Step helpers
# ---------------------------------------------------------------------------


def say(title: str) -> None:
    print(f"\n{'=' * 72}\n[{title}]\n{'=' * 72}")


def show(cmd: str) -> None:
    print(f"  $ {cmd}")


def gw_post(path: str, payload: dict[str, object]) -> httpx.Response:
    return httpx.post(f"{GATEWAY}{path}", json=payload, timeout=10)


def admin_call(fn: Callable[[], httpx.Response]) -> httpx.Response:
    """Call an admin API, backing off and retrying on TBRLS 429 rate-limit.

    Keeps the playbook within TBRLS's per-minute admin budget without
    cancelling a live demo mid-step (PRD §9 risk mitigation).
    """
    for attempt in range(5):
        resp = fn()
        if resp.status_code != 429:
            return resp
        delay = 2 ** (attempt + 1)  # 2, 4, 8, 16, 32 s
        print(f"    admin rate-limited (429); retrying in {delay}s…")
        time.sleep(delay)
    resp.raise_for_status()
    return resp


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

_ADMIN = AdminClient()  # shared so step 7's rotated key propagates forward


def step_watch_live() -> None:
    say("Step 1 — Watch live traffic")
    show(
        "uv run python simulate.py --rps 30 --duration 120   # terminal 3"
    )
    show("open http://127.0.0.1:8080/dashboard                 # TBRLS dashboard")
    print("    allow/deny ticks per customer in the console feed.")


def step_tier_bump() -> None:
    say("Step 2 — Live tier bump (acme 10/s → 100/s, no restart)")
    show(
        'curl -X PATCH http://127.0.0.1:8080/admin/clients/user_alice '
        '-H "X-Admin-Key: ..." -d \'{"rate":100,"burst":100}\''
    )
    resp = admin_call(lambda: _ADMIN.patch_client("user_alice", {"rate": 100, "burst": 100}))
    resp.raise_for_status()
    print(f"    patched: {json.dumps(resp.json())}")
    check = gw_post("/v1/chat", {"user_id": "alice", "message": "post-bump"})
    print(f"    next chat → status={check.status_code} "
          f"limit={check.headers.get('x-ratelimit-limit')}")


def step_bucket_rescue() -> None:
    say("Step 3 — Bucket rescue (refill carol mid-storm)")
    show(
        'curl -X POST http://127.0.0.1:8080/admin/clients/user_carol/bucket/refill '
        '-H "X-Admin-Key: ..."'
    )
    before = gw_post("/v1/chat", {"user_id": "carol", "message": "before"})
    resp = admin_call(lambda: _ADMIN.refill_bucket("user_carol"))
    resp.raise_for_status()
    print(f"    refilled: current_tokens={resp.json().get('state', {}).get('tokens')}")
    after = gw_post("/v1/chat", {"user_id": "carol", "message": "after"})
    print(f"    before refill → {before.status_code}; after refill → {after.status_code}")


def step_window_reset() -> None:
    say("Step 4 — Window reset (clear bob's sliding window)")
    show(
        'curl -X POST http://127.0.0.1:8080/admin/clients/user_bob/bucket/reset '
        '-H "X-Admin-Key: ..."'
    )
    resp = admin_call(lambda: _ADMIN.reset_bucket("user_bob"))
    resp.raise_for_status()
    print(f"    reset: {json.dumps(resp.json()['state'])}")
    check = gw_post("/v1/upload", {"user_id": "bob", "filename": "r.bin", "size_mb": 2})
    print(f"    next upload → status={check.status_code}")


def step_new_tenant() -> None:
    say("Step 5 — New tenant on the fly (user_dave, throttled immediately)")
    show(
        'curl -X POST http://127.0.0.1:8080/admin/clients '
        '-H "X-Admin-Key: ..." -d \'{"client_key":"user_dave",'
        '"algorithm":"token_bucket","rate":1,"burst":2}\''
    )
    if admin_call(lambda: _ADMIN.get_client("user_dave")).status_code == 200:
        admin_call(
            lambda: _ADMIN.patch_client(
                "user_dave", {"algorithm": "token_bucket", "rate": 1, "burst": 2}
            )
        ).raise_for_status()
        print("    user_dave already exists — aligned tier (idempotent)")
    else:
        resp = admin_call(
            lambda: _ADMIN.create_client("user_dave", "token_bucket", {"rate": 1, "burst": 2})
        )
        resp.raise_for_status()
        print("    created user_dave")

    # register dave in the gateway's JSON overlay so it is routable
    entries: list[dict[str, object]] = []
    if CUSTOMERS_FILE.is_file():
        entries = json.loads(CUSTOMERS_FILE.read_text(encoding="utf-8"))
    entries = [e for e in entries if e["user_id"] != "dave"]
    entries.append(
        {
            "user_id": "dave",
            "client_key": "user_dave",
            "algorithm": "token_bucket",
            "budget": {"rate": 1, "burst": 2},
            "personality": "brand-new tenant, throttle on sight",
        }
    )
    CUSTOMERS_FILE.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    print(f"    wrote {CUSTOMERS_FILE.name}: user_dave now routable")

    for i in range(3):
        check = gw_post("/v1/chat", {"user_id": "dave", "message": f"hi-{i}"})
        print(f"    dave request {i + 1} → status={check.status_code} "
              f"remaining={check.headers.get('x-ratelimit-remaining')}")
        time.sleep(0.6)


def step_weighted_cost() -> None:
    say("Step 6 — Weighted cost (one 120 MB upload exhausts bob's whole window)")
    show(
        'curl -X POST http://127.0.0.1:9000/v1/upload '
        '-H "Content-Type: application/json" '
        '-d \'{"user_id":"bob","filename":"big.mp4","size_mb":120}\''
    )
    check = gw_post("/v1/upload", {"user_id": "bob", "filename": "big.mp4", "size_mb": 120})
    print(f"    bob upload 120MB → status={check.status_code} "
          f"retry_after={check.headers.get('retry-after')}")


def step_key_rotation() -> None:
    say("Step 7 — Admin key rotation (old key stops instantly)")
    show("curl -X POST http://127.0.0.1:8080/admin/keys/rotate -H 'X-Admin-Key: ...'")
    old_key = _ADMIN.headers["X-Admin-Key"]
    resp = admin_call(lambda: _ADMIN.rotate_key())
    resp.raise_for_status()
    new_key = resp.json().get("key")
    _ADMIN.headers["X-Admin-Key"] = new_key
    print(f"    rotated: new key prefix={resp.json().get('key_prefix')}")
    print("    NOTE: the old key is now invalid. Set TBRLS_ADMIN_KEY="
          f"{new_key!r} before re-running the playbook/seed.")
    show("curl -X GET http://127.0.0.1:8080/admin/clients -H 'X-Admin-Key: <old>'")
    stale = httpx.get(
        "http://127.0.0.1:8080/admin/clients", headers={"X-Admin-Key": old_key}, timeout=10
    )
    print(f"    old key → {stale.status_code} (401 = revoked)")


def step_metrics() -> None:
    say("Step 8 — Scrape TBRLS Prometheus metrics")
    show("curl -s http://127.0.0.1:8080/metrics | grep '^tb_'")
    resp = httpx.get("http://127.0.0.1:8080/metrics", timeout=10)
    lines = [ln for ln in resp.text.splitlines() if ln.startswith("tb_")]
    for ln in lines[:12]:
        print(f"    {ln}")


def step_correctness() -> None:
    say("Step 9 — Correctness under load (zero double-spend)")
    show("cd ../p01 && uv run python loadtest/local_load.py --rps 300")
    print("    run the TBRLS loadtest in a separate terminal and confirm")
    print("    `double_spend: False` in its report.")


def step_health() -> None:
    say("Step 10 — Health endpoints stay green")
    show("curl -s http://127.0.0.1:9000/health/live")
    show("curl -s http://127.0.0.1:9000/health/ready")
    live = httpx.get(f"{GATEWAY}/health/live", timeout=10)
    ready = httpx.get(f"{GATEWAY}/health/ready", timeout=10)
    print(f"    live → {live.status_code} {live.text}")
    print(f"    ready → {ready.status_code} {ready.text}")


STEPS: dict[int, tuple[str, Callable[[], None]]] = {
    1: ("Watch live", step_watch_live),
    2: ("Live tier bump", step_tier_bump),
    3: ("Bucket rescue", step_bucket_rescue),
    4: ("Window reset", step_window_reset),
    5: ("New tenant on the fly", step_new_tenant),
    6: ("Weighted cost", step_weighted_cost),
    7: ("Key rotation", step_key_rotation),
    8: ("Metrics", step_metrics),
    9: ("Correctness under load", step_correctness),
    10: ("Health", step_health),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="APISIM operator playbook")
    parser.add_argument("--step", type=int, help="run a single step by number")
    parser.add_argument("--list", action="store_true", help="list steps and exit")
    args = parser.parse_args()

    if args.list:
        for num, (name, _) in STEPS.items():
            print(f"{num:>2}  {name}")
        return 0

    if args.step is not None:
        if args.step not in STEPS:
            print(f"unknown step {args.step}; use --list", file=sys.stderr)
            return 1
        STEPS[args.step][1]()
        return 0

    for num in sorted(STEPS):
        STEPS[num][1]()
    print("\n== playbook complete ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
