"""Declarative customer registry (PRD §4.2 / architecture §2.2).

Maps a gateway ``user_id`` to a TBRLS ``client_key`` and the tier
(algorithm + budget) the customer is seeded with. The mapping is explicit
(``user_alice`` etc.) so it is obvious in the TBRLS dashboard which
customer each key belongs to.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Customer:
    """A single simulated customer and the tier they are seeded with."""

    user_id: str
    client_key: str
    algorithm: str
    budget: dict[str, float | int]
    personality: str = field(default="")


REGISTRY: dict[str, Customer] = {
    "alice": Customer(
        user_id="alice",
        client_key="user_alice",
        algorithm="token_bucket",
        budget={"rate": 10, "burst": 20},
        personality="healthy steady user",
    ),
    "bob": Customer(
        user_id="bob",
        client_key="user_bob",
        algorithm="sliding_window",
        budget={"window_seconds": 60, "max_requests": 5},
        personality="bursty uploader",
    ),
    "carol": Customer(
        user_id="carol",
        client_key="user_carol",
        algorithm="token_bucket",
        budget={"rate": 2, "burst": 5},
        personality='the "abuser", always at the edge',
    ),
}


def lookup(user_id: str) -> Customer | None:
    """Return the customer for a ``user_id`` or ``None`` if unknown.

    The JSON overlay is re-read lazily when its file mtime changes, so a
    tenant added mid-demo (playbook step) is picked up without a restart.
    """
    refresh_overlay()
    return REGISTRY.get(user_id)


def client_key_for(user_id: str) -> str | None:
    """Return the TBRLS client_key for ``user_id`` or ``None`` if unknown."""
    refresh_overlay()
    customer = REGISTRY.get(user_id)
    return customer.client_key if customer is not None else None


# ---------------------------------------------------------------------------
# Optional JSON overlay (architecture §2.2): a static ``customers.json`` next
# to the gateway can add tenants without a code change. The gateway holds no
# rate-limit state, so re-reading config never alters enforcement (FR-05.4).
# ---------------------------------------------------------------------------

_overlay_path: Path = Path(os.getcwd()) / "customers.json"
_overlay_mtime: float = 0.0


def refresh_overlay() -> None:
    """Reload the JSON overlay when its file changes on disk."""
    global _overlay_mtime
    try:
        mtime = _overlay_path.stat().st_mtime
    except OSError:
        return
    if mtime == _overlay_mtime:
        return
    _overlay_mtime = mtime
    if _overlay_path.is_file():
        data = json.loads(_overlay_path.read_text(encoding="utf-8"))
        for entry in data:
            REGISTRY[entry["user_id"]] = Customer(
                user_id=entry["user_id"],
                client_key=entry["client_key"],
                algorithm=entry["algorithm"],
                budget=dict(entry["budget"]),
                personality=entry.get("personality", ""),
            )


def load_json_overlay(path: str | os.PathLike[str] | None = None) -> None:
    """Merge tenants from a JSON file into ``REGISTRY`` in place.

    Expected shape: a list of objects with ``user_id``, ``client_key``,
    ``algorithm``, ``budget``, and optional ``personality``. Silently ignores
    a missing file so the built-in registry is the fallback.
    """
    global _overlay_path, _overlay_mtime
    if path is not None:
        _overlay_path = Path(path)
    _overlay_mtime = 0.0
    refresh_overlay()


def overlay_path() -> Path:
    """Return the path of the JSON tenant overlay currently in use."""
    return _overlay_path


def register_overlay_tenant(
    user_id: str,
    client_key: str,
    algorithm: str,
    budget: dict[str, float | int],
    personality: str = "",
) -> None:
    """Persist a tenant to the JSON overlay and register it in memory.

    Merges with any existing entries (replacing the user if already present)
    and re-acts the overlay so the gateway sees the new tenant immediately.
    """
    entries: list[dict[str, object]] = []
    if _overlay_path.is_file():
        entries = [
            e
            for e in json.loads(_overlay_path.read_text(encoding="utf-8"))
            if e.get("user_id") != user_id
        ]
    entries.append(
        {
            "user_id": user_id,
            "client_key": client_key,
            "algorithm": algorithm,
            "budget": dict(budget),
            "personality": personality,
        }
    )
    _overlay_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    REGISTRY[user_id] = Customer(
        user_id=user_id,
        client_key=client_key,
        algorithm=algorithm,
        budget=dict(budget),
        personality=personality,
    )


load_json_overlay()
