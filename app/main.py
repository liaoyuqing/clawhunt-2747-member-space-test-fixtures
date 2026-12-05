"""Stub member-space backend: only the endpoints the fixtures touch.

The real platform delegates identity to S2-IAM (see README "对接点"). This stub
keeps the response shapes the conftest fixtures assert on, so the fixture suite
runs in CI without any real deployment:

  POST /api/auth/login                 username + password -> bearer token
  POST /api/auth/logout                revoke the presented session
  GET  /api/me                         account, role, org, site, scopes
  GET  /api/roles                      role directory (8 seeded roles)
  POST /api/mini/auth/exchange         test-env-only mini member session
  GET  /api/mini/member/me             the member behind a mini session
  GET  /api/mini/member/certification  certified flag for that member
  POST /api/test/tokens                test-env-only: mint a token with any ttl
  GET  /api/meta                       environment probe
  GET  /healthz                        readiness probe

"test-env-only" means the route answers 404 whenever MS_ENV is not "test", so
the same shape a missing route would have. tests/test_env_isolation.py proves
this against a second stub process started with MS_ENV=prod.
"""

from __future__ import annotations

import hmac
import logging
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .seed import ACCOUNT_SEEDS, MINI_MEMBER_SEEDS, ORG_ID, account_seed, mini_seed
from .security import Principal, TokenError, decode_token, mask_token, mint_token, parse_authorization
from .settings import SETTINGS
from .store import SessionRecord, SessionRegistry

LOGGER = logging.getLogger("member_space.stub")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

REGISTRY = SessionRegistry()

app = FastAPI(title="member-space fixture stub", version="1.0.0")


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class MiniExchangeBody(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class MintTokenBody(BaseModel):
    role: str = Field(min_length=1, max_length=64)
    ttl_seconds: int = Field(default=900, ge=-86400, le=86400)
    kind: str = Field(default="user", max_length=32)


def _issue(subject: str, role: str, org: str, site: str, *, kind: str, ttl: int, count_login: bool) -> dict[str, Any]:
    now = int(time.time())
    token = mint_token(
        secret=SETTINGS.token_secret,
        subject=subject,
        role=role,
        org_id=org,
        site_id=site,
        kind=kind,
        ttl_seconds=ttl,
        now=now,
    )
    # A negative ttl mints an intentionally expired token for the cache drill;
    # its signature is still verified here, and every real caller (the auth
    # dependency) refuses it because of the exp claim.
    decoded = decode_token(token, secret=SETTINGS.token_secret, now=now, require_unexpired=ttl > 0)
    REGISTRY.register_login(
        SessionRecord(
            token_id=decoded["jti"],
            subject=decoded["sub"],
            role=decoded["role"],
            kind=kind,
            issued_at=decoded["iat"],
            expires_at=decoded["exp"],
        ),
        count_login=count_login,
    )
    if count_login:
        LOGGER.info("issued %s token for %s -> %s", kind, decoded["sub"], mask_token(token))
    return {
        "token": token,
        "token_type": "bearer",
        "expires_at": decoded["exp"],
        "issued_at": decoded["iat"],
        "token_id": decoded["jti"],
    }


def _principal(authorization: str | None = Header(default=None)) -> Principal:
    raw = parse_authorization(authorization)
    try:
        payload = decode_token(raw, secret=SETTINGS.token_secret)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail={"code": exc.code, "message": str(exc)}) from exc
    if REGISTRY.is_revoked(payload["jti"]):
        raise HTTPException(status_code=401, detail={"code": "token_revoked", "message": "session was revoked"})
    return Principal(
        subject=payload["sub"],
        role=payload["role"],
        org_id=payload["org"],
        site_id=payload["site"],
        kind=payload["kind"],
        expires_at=payload["exp"],
        token_id=payload["jti"],
    )


def _require_test_env() -> None:
    if not SETTINGS.is_test_env:
        # Same shape as any unknown route: outside the test environment these
        # helper endpoints do not exist at all.
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "no such endpoint"})


def _resolve_account(username: str):
    try:
        return account_seed(username)
    except KeyError:
        pass
    for item in ACCOUNT_SEEDS:
        if item.id == username:
            return item
    return None


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {"ok": True, "env": SETTINGS.env}


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    return {
        "service": "member-space-fixture-stub",
        "env": SETTINGS.env,
        "test_login_available": SETTINGS.is_test_env,
        "roles": [item.role for item in ACCOUNT_SEEDS],
        "login_count": REGISTRY.login_count,
    }


@app.get("/api/roles")
def roles() -> dict[str, Any]:
    return {
        "items": [
            {"role": item.role, "account_id": item.id, "display_name": item.display_name, "site_id": item.site_id}
            for item in ACCOUNT_SEEDS
        ]
    }


@app.post("/api/auth/login")
def login(body: LoginBody) -> dict[str, Any]:
    seed = _resolve_account(body.username)
    if seed is None:
        LOGGER.info("login rejected for unknown account %s", body.username)
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "unknown account"})
    if not hmac.compare_digest(body.password, SETTINGS.login_password):
        LOGGER.info("login rejected for %s (bad password)", seed.role)
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "bad password"})
    issued = _issue(seed.id, seed.role, ORG_ID, seed.site_id, kind="user", ttl=SETTINGS.token_ttl_seconds, count_login=True)
    return {
        "account_id": seed.id,
        "role": seed.role,
        "org_id": ORG_ID,
        "site_id": seed.site_id,
        "scopes": list(seed.scopes),
        **issued,
    }


@app.post("/api/auth/logout")
def logout(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    REGISTRY.revoke(principal.token_id)
    LOGGER.info("revoked session of role=%s", principal.role)
    return {"revoked": True, "token_id": principal.token_id}


@app.get("/api/me")
def me(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    if principal.kind == "mini_member":
        seed = mini_seed(True) if principal.subject == mini_seed(True).id else mini_seed(False)
        return {
            "account_id": seed.id,
            "username": seed.code,
            "role": "mini_member",
            "display_name": seed.display_name,
            "org_id": principal.org_id,
            "site_id": principal.site_id,
            "scopes": ["mini:self"],
            "kind": principal.kind,
            "expires_at": principal.expires_at,
        }
    seed = account_seed(principal.role)
    return {
        "account_id": seed.id,
        "username": seed.username,
        "role": principal.role,
        "display_name": seed.display_name,
        "org_id": principal.org_id,
        "site_id": principal.site_id,
        "scopes": list(seed.scopes),
        "kind": principal.kind,
        "expires_at": principal.expires_at,
    }


@app.post("/api/test/tokens")
def mint_test_token(body: MintTokenBody) -> dict[str, Any]:
    """Mint a token with an arbitrary ttl - including a negative one.

    This is what lets the suite park a genuinely signed, genuinely expired
    token in .auth/<role>.json: the fixture must recognise the expiry from the
    file, and the backend must independently reject the same token with 401.
    """
    _require_test_env()
    seed = _resolve_account(body.role)
    if seed is None:
        raise HTTPException(status_code=404, detail={"code": "unknown_role", "message": body.role})
    issued = _issue(seed.id, seed.role, ORG_ID, seed.site_id, kind=body.kind, ttl=body.ttl_seconds, count_login=False)
    return {"account_id": seed.id, "role": seed.role, **issued}


@app.post("/api/mini/auth/exchange")
def mini_exchange(body: MiniExchangeBody) -> dict[str, Any]:
    _require_test_env()
    target = None
    for item in MINI_MEMBER_SEEDS:
        if hmac.compare_digest(body.code, item.code):
            target = item
            break
    if target is None:
        raise HTTPException(status_code=401, detail={"code": "invalid_code", "message": "unknown test login code"})
    issued = _issue(
        target.id,
        "mini_member",
        target.org_id,
        "site-west",
        kind="mini_member",
        ttl=SETTINGS.mini_session_ttl_seconds,
        count_login=True,
    )
    LOGGER.info("mini exchange for %s -> %s", target.id, mask_token(issued["token"]))
    return {
        "member_id": target.id,
        "display_name": target.display_name,
        "org_id": target.org_id,
        "certified": target.certified,
        "env": SETTINGS.env,
        **issued,
    }


@app.get("/api/mini/member/me")
def mini_me(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    if principal.kind != "mini_member":
        raise HTTPException(status_code=403, detail={"code": "wrong_kind", "message": "not a mini member session"})
    seed = mini_seed(True) if principal.subject == mini_seed(True).id else mini_seed(False)
    return {
        "member_id": seed.id,
        "display_name": seed.display_name,
        "org_id": principal.org_id,
        "certified": seed.certified,
        "verified_at": seed.verified_at,
    }


@app.get("/api/mini/member/certification")
def mini_certification(principal: Principal = Depends(_principal)) -> dict[str, Any]:
    if principal.kind != "mini_member":
        raise HTTPException(status_code=403, detail={"code": "wrong_kind", "message": "not a mini member session"})
    seed = mini_seed(True) if principal.subject == mini_seed(True).id else mini_seed(False)
    return {
        "member_id": seed.id,
        "certified": seed.certified,
        "status": "verified" if seed.certified else "not_submitted",
        "verified_at": seed.verified_at,
        "checked_at_epoch": int(time.time()),
    }


@app.exception_handler(TokenError)
async def token_error_handler(request: Request, exc: TokenError) -> JSONResponse:
    return JSONResponse(status_code=401, content={"detail": {"code": exc.code, "message": str(exc)}})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(__file__).replace("main.py", "static/index.html"))
