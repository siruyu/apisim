"""Seeder (architecture §2.4 / APS-202) — idempotent customer provisioning.

Reads the customer registry and creates-or-updates each client in TBRLS via
the admin API. Idempotent: existing clients are PATCHed to match the tier,
so re-running is safe. Prints the tier table before traffic starts.
"""

from __future__ import annotations

import sys
from typing import Any

import httpx

from apisim.admin import AdminClient
from apisim.registry import REGISTRY

_stdout = sys.stdout
if _stdout.encoding and _stdout.encoding.lower() not in ("utf-8", "cp65001"):
    reconfigure = getattr(_stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")

TIER_HEADER = (
    f"{'user_id':<8} {'client_key':<12} {'algorithm':<15} {'budget':<22} personality"
)


def _budget_label(customer: Any) -> str:
    parts = []
    b = customer.budget
    if "rate" in b:
        parts.append(f"{b['rate']}/s burst {b['burst']}")
    if "window_seconds" in b:
        parts.append(f"{b['max_requests']} req/{b['window_seconds']}s")
    return ", ".join(parts)


def _print_tier_table() -> None:
    print(TIER_HEADER)
    print("-" * len(TIER_HEADER))
    for customer in REGISTRY.values():
        print(
            f"{customer.user_id:<8} {customer.client_key:<12} "
            f"{customer.algorithm:<15} {_budget_label(customer):<22} {customer.personality}"
        )


def seed(admin: AdminClient) -> list[dict[str, Any]]:
    """Create-or-update every registry customer. Returns TBRLS client rows."""
    results: list[dict[str, Any]] = []
    for customer in REGISTRY.values():
        exists = admin.get_client(customer.client_key).status_code == 200
        if not exists:
            resp = admin.create_client(
                customer.client_key, customer.algorithm, dict(customer.budget)
            )
            resp.raise_for_status()
            results.append(resp.json())
            print(f"created  {customer.client_key}")
        else:
            patch: dict[str, Any] = {
                "algorithm": customer.algorithm,
                **{k: v for k, v in customer.budget.items()},
            }
            pr = admin.patch_client(customer.client_key, patch)
            pr.raise_for_status()
            results.append(pr.json())
            print(f"updated  {customer.client_key} (already existed)")
    return results


def main() -> int:
    admin = AdminClient()
    print("== APISIM seed — provisioning customers on TBRLS ==")
    _print_tier_table()
    print()
    try:
        seed(admin)
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text
        print(f"seed failed: {exc.response.status_code} {detail}", file=sys.stderr)
        return 1
    except httpx.HTTPError as exc:
        print(
            f"seed failed: cannot reach TBRLS at {admin.base_url} ({exc})",
            file=sys.stderr,
        )
        return 1
    print("\nseeding complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
