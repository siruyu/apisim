"""Application configuration for APISIM, sourced from environment variables."""

from __future__ import annotations

import os

TBRLS_URL = os.environ.get("TBRLS_URL", "http://127.0.0.1:8080")
TBRLS_ADMIN_KEY = os.environ.get("TBRLS_ADMIN_KEY", "super-secret-admin-key")
APISIM_PORT = int(os.environ.get("APISIM_PORT", "9000"))

# Space/comma-separated list of allowed browser origins for CORS. The Vite
# dev server and self-hosted frontend are enabled by default.
_CORS_DEFAULT = ["http://localhost:5173", "http://127.0.0.1:5173",
                 f"http://localhost:{APISIM_PORT}", f"http://127.0.0.1:{APISIM_PORT}"]
APISIM_CORS_ORIGINS = [
    o for o in os.environ.get("APISIM_CORS_ORIGINS", ",".join(_CORS_DEFAULT)).split(",") if o
]

# Relay client timeouts (seconds). 5s total per the APS-102 acceptance criteria.
RELAY_TIMEOUT = float(os.environ.get("APISIM_RELAY_TIMEOUT", "5"))

# Header names forwarded verbatim from TBRLS responses.
RELAY_HEADERS = [
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-ratelimit-limit-reset",
    "retry-after",
]
