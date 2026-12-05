"""Token minting, verification and log masking for the stub backend.

The real platform delegates this to S2-IAM. Here we keep the exact shape the
fixtures depend on: an opaque-looking bearer string whose payload carries the
account, role, org and site, an expiry claim, and an HMAC signature bound to a
secret that only lives in the process environment.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any


class TokenError(ValueError):
    """A token that could not be accepted."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(payload_part: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_part.encode("ascii"), hashlib.sha256).digest()
    return _b64encode(digest)


def mint_token(
    *,
    secret: str,
    subject: str,
    role: str,
    org_id: str,
    site_id: str,
    kind: str = "user",
    ttl_seconds: int = 900,
    now: int | None = None,
) -> str:
    issued = int(time.time()) if now is None else now
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "org": org_id,
        "site": site_id,
        "kind": kind,
        "iat": issued,
        "exp": issued + ttl_seconds,
        "jti": _b64encode(hashlib.sha256(("jti:" + subject + ":" + str(issued + ttl_seconds)).encode()).digest())[:16],
    }
    part = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return part + "." + _sign(part, secret)


def decode_token(
    token: str,
    *,
    secret: str,
    now: int | None = None,
    expected_kind: str | None = None,
    require_unexpired: bool = True,
) -> dict[str, Any]:
    if not token or token.count(".") != 1:
        raise TokenError("token_malformed", "token is not a signed payload")
    part, signature = token.split(".", 1)
    if not hmac.compare_digest(signature, _sign(part, secret)):
        raise TokenError("token_invalid_signature", "signature does not match")
    try:
        payload = json.loads(_b64decode(part).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("token_malformed", "payload is not json") from exc
    current = int(time.time()) if now is None else now
    if require_unexpired and int(payload.get("exp", 0)) <= current:
        raise TokenError("token_expired", "token expired at " + str(payload.get("exp")))
    if expected_kind is not None and payload.get("kind") != expected_kind:
        raise TokenError("token_wrong_kind", "expected kind " + expected_kind)
    return payload


def mask_token(token: str) -> str:
    """Only ever log the first six characters of a token.

    The length is not printed either: the log carries the prefix only.
    """
    if not token:
        return "<empty>"
    return token[:6] + "..."


def parse_authorization(header: str | None) -> str:
    if not header:
        raise TokenError("auth_missing", "authorization header is missing")
    scheme, separator, value = header.partition(" ")
    if not separator or scheme.lower() != "bearer" or not value.strip():
        raise TokenError("auth_malformed", "authorization header is not a bearer token")
    return value.strip()


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str
    org_id: str
    site_id: str
    kind: str
    expires_at: int
    token_id: str
