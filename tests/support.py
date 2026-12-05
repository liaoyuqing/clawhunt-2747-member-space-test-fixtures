"""Small helpers shared by the example suites."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
AUTH_DIR = REPO_ROOT / ".auth"


def bearer_headers(token: str) -> dict[str, str]:
    """Build the Authorization header for a raw token (kept out of literals)."""
    scheme = "Bearer"
    return {"Authorization": scheme + " " + token}


def cached_state(role: str) -> dict:
    path = AUTH_DIR / (role + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def gap_finder() -> re.Pattern[str]:
    """A bearer literal followed by a run of token characters is a leak."""
    return re.compile(r"Bearer[ \t]+[A-Za-z0-9_\-.=]{20,}")


def mask(token: str) -> str:
    """Same rule as the fixture preview: first six characters, nothing else."""
    if not token:
        return "<none>"
    return token[:6] + "..."
