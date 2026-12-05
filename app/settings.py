"""Runtime settings for the stub member-space backend.

Every secret is read from the process environment. There is deliberately no
usable default: `scripts/run_stub.py` mints a random token secret and a random
login password per process and exports them before this module is imported, so
a checkout can never talk to a real deployment by accident.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class MissingSetting(RuntimeError):
    """Raised when a required environment variable is missing."""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingSetting("environment variable " + name + " is required")
    return value


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    env: str
    token_secret: str
    token_ttl_seconds: int
    login_password: str
    mini_session_ttl_seconds: int

    @property
    def is_test_env(self) -> bool:
        return self.env == "test"


def load_settings() -> Settings:
    env = os.environ.get("MS_ENV", "test").strip().lower() or "test"
    return Settings(
        env=env,
        token_secret=_required("MS_TOKEN_SECRET"),
        token_ttl_seconds=_int("MS_TOKEN_TTL_SECONDS", 900),
        login_password=_required("MS_TEST_PASSWORD"),
        mini_session_ttl_seconds=_int("MS_MINI_SESSION_TTL_SECONDS", 600),
    )


SETTINGS = load_settings()
