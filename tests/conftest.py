"""Shared fixtures: logged-in browser contexts and bearer clients per role.

Contract (also documented in README):

* `as_role(role)` returns an `AuthSession` with a Playwright `BrowserContext`
  whose localStorage already holds the session token, and an `httpx.Client`
  whose Authorization header carries the same token.
* The session is cached as a Playwright storageState file at
  `.auth/<role>.json`. A later run reads that token back from disk - no login
  round-trip - as long as its `exp` claim is still ahead and the file was
  written for this origin.
* An expired, unreadable or origin-stale cached token is replaced by a real
  login before anything is handed to the test, so a test never sees a dead
  token.
* Tokens are only ever logged through `token_preview()`: first six characters.

`mini_member(certified)` does the same for the mini-program member identity, but
its session comes from the test-environment-only exchange endpoint
`POST /api/mini/auth/exchange` - never from a real WeChat authorization.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
AUTH_DIR = REPO_ROOT / ".auth"
EVIDENCE_DIR = Path(os.environ.get("MS_EVIDENCE_DIR") or (REPO_ROOT / "docs" / "checks"))
SCREENSHOT_DIR = EVIDENCE_DIR / "screenshots"

TOKEN_STORAGE_KEY = "ms.token"
TOKEN_SKEW_SECONDS = 30
HTTP_TIMEOUT = 10.0

ROLES: tuple[str, ...] = (
    "sales_rep_a",
    "sales_rep_b",
    "ops_lead",
    "site_head",
    "member_manager",
    "front_desk",
    "finance",
    "admin",
)

MINI_PREFIX = "mini_member_"


def _log(message: str) -> None:
    print("[fixtures] " + message, flush=True)


def token_preview(token: str) -> str:
    """First six characters only - the one and only way a token is logged.

    Nothing else about the token is printed: not the length, not a checksum.
    """
    if not token:
        return "<none>"
    return token[:6] + "..."


def _payload(token: str) -> dict[str, Any]:
    part = token.split(".", 1)[0]
    padded = part + "=" * (-len(part) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))


def token_expiry(token: str) -> int:
    """Read the exp claim. The signature is still verified server-side."""
    return int(_payload(token)["exp"])


def token_subject(token: str) -> str:
    return str(_payload(token)["sub"])


def storage_state_for(base_url: str, token: str) -> dict[str, Any]:
    return {
        "cookies": [],
        "origins": [
            {"origin": base_url, "localStorage": [{"name": TOKEN_STORAGE_KEY, "value": token}]},
        ],
    }


def read_cached_token(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    for origin in state.get("origins", []):
        for item in origin.get("localStorage", []):
            if item.get("name") == TOKEN_STORAGE_KEY:
                return str(item.get("value") or "") or None
    return None


def cached_origin(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    origins = state.get("origins") or []
    return str(origins[0].get("origin")) if origins else None


def write_storage_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@dataclass
class StubServer:
    base_url: str
    env: str
    password: str
    log_path: Path
    process: "subprocess.Popen[bytes] | None" = None

    def close(self) -> None:
        if self.process is None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            self.process.kill()
            self.process.wait(timeout=20)
        self.process = None


def start_stub(env_name: str, log_path: Path) -> StubServer:
    """Start the stub backend in a child process and wait until /healthz answers."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(18)
    env = os.environ.copy()
    env["MS_ENV"] = env_name
    env["MS_TOKEN_SECRET"] = secrets.token_urlsafe(32)
    env["MS_TEST_PASSWORD"] = password
    env["MS_TOKEN_TTL_SECONDS"] = env.get("MS_TOKEN_TTL_SECONDS", "900")
    # The handshake file is an ephemeral run artifact: it lives in the system
    # temp directory so no runtime file ever lands in docs/checks/ (and therefore
    # never in the published tree).
    ready_file = Path(tempfile.gettempdir()) / ("ms-ready-" + env_name + "-" + secrets.token_hex(6) + ".json")
    if ready_file.exists():
        ready_file.unlink()
    handle = log_path.open("w", encoding="utf-8")
    handle.write("# stub env=" + env_name + " started " + time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
    handle.flush()
    process = subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "scripts" / "run_stub.py"), "--ready-file", str(ready_file), "--env-name", env_name],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    server = StubServer(base_url="", env=env_name, password=password, log_path=log_path, process=process)
    deadline = time.time() + 90
    while time.time() < deadline:
        if ready_file.is_file():
            server.base_url = str(json.loads(ready_file.read_text(encoding="utf-8"))["base_url"]).rstrip("/")
            break
        if process.poll() is not None:
            raise RuntimeError("stub exited before becoming ready; see " + str(log_path))
        time.sleep(0.15)
    if not server.base_url:
        server.close()
        raise RuntimeError("stub did not announce a base url within 90s; see " + str(log_path))
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            if httpx.get(server.base_url + "/healthz", timeout=2.0).status_code == 200:
                return server
        except httpx.HTTPError:
            pass
        time.sleep(0.15)
    server.close()
    raise RuntimeError("stub did not answer /healthz within 90s")


@dataclass
class AuthSession:
    role: str
    token: str
    expires_at: int
    client: httpx.Client
    context: Any
    storage_state_path: Path
    source: str
    store: "AuthStore" = field(repr=False)

    @property
    def preview(self) -> str:
        return token_preview(self.token)

    @property
    def base_url(self) -> str:
        return str(self.store.base_url)

    def api_me(self) -> dict[str, Any]:
        response = self.client.get("/api/me")
        response.raise_for_status()
        return response.json()

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """Send a request; on 401 log in once and retry (server-side revocation).

        The renewal happens in place so this session keeps working: the point of
        the drill is a token the clock still accepts but the server has revoked.
        """
        response = self.client.request(method, url, **kwargs)
        if response.status_code != 401:
            return response
        self.store.renew_in_place(self, reason="server rejected the cached token")
        return self.client.request(method, url, **kwargs)

    def new_page(self) -> Any:
        page = self.context.new_page()
        page.set_default_timeout(20000)
        return page

    def screenshot(self, name: str) -> Path:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        target = SCREENSHOT_DIR / (name + ".png")
        page = self.new_page()
        try:
            page.goto(self.base_url + "/", wait_until="load")
            page.wait_for_selector("[data-testid=role]", state="visible")
            page.screenshot(path=str(target), full_page=True)
            return target
        finally:
            page.close()


@dataclass
class MiniSession:
    certified: bool
    token: str
    member_id: str
    expires_at: int
    client: httpx.Client
    context: Any
    storage_state_path: Path
    source: str

    @property
    def preview(self) -> str:
        return token_preview(self.token)

    @property
    def base_url(self) -> str:
        return str(self.client.base_url)

    def certification(self) -> dict[str, Any]:
        response = self.client.get("/api/mini/member/certification")
        response.raise_for_status()
        return response.json()

    def api_me(self) -> dict[str, Any]:
        response = self.client.get("/api/mini/member/me")
        response.raise_for_status()
        return response.json()


class AuthStore:
    """Owns the .auth cache, the login round-trips and the browser contexts."""

    def __init__(self, server: StubServer, browser: Any, auth_dir: Path) -> None:
        self.server = server
        self.base_url = server.base_url
        self.browser = browser
        self.auth_dir = auth_dir
        self.auth_dir.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, AuthSession] = {}
        self._mini: dict[bool, MiniSession] = {}
        self._contexts: list[Any] = []
        self.login_count = 0
        self.mint_count = 0

    # -- infrastructure -------------------------------------------------
    def _post(self, path: str, body: dict[str, Any]) -> httpx.Response:
        with httpx.Client(base_url=self.base_url, timeout=HTTP_TIMEOUT) as raw:
            return raw.post(path, json=body)

    def _new_context(self, state: dict[str, Any]) -> Any:
        context = self.browser.new_context(
            storage_state=state,
            base_url=self.base_url,
            viewport={"width": 1280, "height": 800},
        )
        context.set_default_timeout(20000)
        self._contexts.append(context)
        return context

    def close(self) -> None:
        for context in self._contexts:
            try:
                context.close()
            except Exception:  # pragma: no cover - best effort teardown
                pass
        self._contexts.clear()
        for session in self._sessions.values():
            session.client.close()
        for mini in self._mini.values():
            mini.client.close()
        self._sessions.clear()
        self._mini.clear()

    # -- cache ----------------------------------------------------------
    def cache_path(self, role: str) -> Path:
        return self.auth_dir / (role + ".json")

    def reset(self, role: str) -> None:
        """Drop the in-process session so the next call re-reads .auth from disk."""
        session = self._sessions.pop(role, None)
        if session is not None:
            session.client.close()

    def cached_token_usable(self, role: str) -> tuple[bool, str | None, str]:
        path = self.cache_path(role)
        if not path.is_file():
            return False, None, "no cached storageState"
        token = read_cached_token(path)
        if not token:
            return False, None, "cached storageState has no token entry"
        origin = cached_origin(path)
        if origin != self.base_url:
            return False, token, "cached origin is stale (" + str(origin) + ")"
        try:
            expires_at = token_expiry(token)
        except (ValueError, KeyError):
            return False, token, "cached token is not a decodable token"
        remaining = expires_at - int(time.time())
        if remaining <= TOKEN_SKEW_SECONDS:
            return False, token, "cached token expired " + str(-remaining) + "s ago"
        return True, token, "cached token valid for " + str(remaining) + "s"

    def mint_expired_token(self, role: str, ttl_seconds: int = -120) -> str:
        """Ask the test-only mint route for a signed token that is already expired."""
        response = self._post("/api/test/tokens", {"role": role, "ttl_seconds": ttl_seconds})
        if response.status_code != 200:
            raise AssertionError("mint failed: " + str(response.status_code) + " " + response.text)
        self.mint_count += 1
        return str(response.json()["token"])

    # -- login ----------------------------------------------------------
    def _open(self, role: str, token: str, expires_at: int, source: str) -> AuthSession:
        state = storage_state_for(self.base_url, token)
        path = self.cache_path(role)
        write_storage_state(path, state)
        context = self._new_context(state)
        client = httpx.Client(
            base_url=self.base_url,
            timeout=HTTP_TIMEOUT,
            headers={"Authorization": "bearer " + token},
        )
        previous = self._sessions.get(role)
        if previous is not None:
            previous.client.close()
        session = AuthSession(role, token, expires_at, client, context, path, source, self)
        self._sessions[role] = session
        _log("as_role=%s source=%s token=%s expires_at=%s" % (role, source, session.preview, expires_at))
        return session

    def login(self, role: str, *, reason: str) -> AuthSession:
        if role not in ROLES:
            raise KeyError("unknown role " + role + "; known roles: " + ", ".join(ROLES))
        response = self._post("/api/auth/login", {"username": role, "password": self.server.password})
        if response.status_code != 200:
            raise AssertionError("login failed for " + role + ": " + str(response.status_code) + " " + response.text)
        payload = response.json()
        self.login_count += 1
        return self._open(
            role,
            str(payload["token"]),
            int(payload["expires_at"]),
            "login:" + reason,
        )

    def session(self, role: str) -> AuthSession:
        if role not in ROLES:
            raise KeyError("unknown role " + role + "; known roles: " + ", ".join(ROLES))
        cached = self._sessions.get(role)
        if cached is not None:
            return cached
        usable, token, why = self.cached_token_usable(role)
        if usable and token is not None:
            try:
                expires_at = token_expiry(token)
            except (ValueError, KeyError):
                usable = False
            else:
                _log("reused storageState role=%s token=%s (%s)" % (role, token_preview(token), why))
                return self._open(role, token, expires_at, "cache")
        _log("cache miss role=%s (%s)" % (role, why))
        return self.login(role, reason=why)

    def renew_in_place(self, session: AuthSession, *, reason: str) -> AuthSession:
        """Log the given role in again and rebind the *same* client and cache."""
        response = self._post("/api/auth/login", {"username": session.role, "password": self.server.password})
        if response.status_code != 200:
            raise AssertionError("renewal failed for " + session.role + ": " + str(response.status_code) + " " + response.text)
        payload = response.json()
        self.login_count += 1
        session.token = str(payload["token"])
        session.expires_at = int(payload["expires_at"])
        session.source = "login:" + reason
        session.client.headers["Authorization"] = "bearer " + session.token
        write_storage_state(session.storage_state_path, storage_state_for(self.base_url, session.token))
        _log("renewed in place role=%s token=%s" % (session.role, session.preview))
        return session

    def adopt(self, role: str, token: str, source: str) -> AuthSession:
        """Install a caller-supplied token (used by the expiry-rollback cases)."""
        self.login_count += 1
        return self._open(role, token, token_expiry(token), source)

    # -- mini program ---------------------------------------------------
    def mini_cache_path(self, certified: bool) -> Path:
        return self.auth_dir / (MINI_PREFIX + ("certified" if certified else "uncertified") + ".json")

    def mini(self, certified: bool) -> MiniSession:
        cached = self._mini.get(certified)
        if cached is not None:
            return cached
        path = self.mini_cache_path(certified)
        token = read_cached_token(path)
        if token and cached_origin(path) == self.base_url:
            try:
                usable = token_expiry(token) - int(time.time()) > TOKEN_SKEW_SECONDS
            except (ValueError, KeyError):
                usable = False
            if usable:
                state = storage_state_for(self.base_url, token)
                context = self._new_context(state)
                client = httpx.Client(
                    base_url=self.base_url,
                    timeout=HTTP_TIMEOUT,
                    headers={"Authorization": "bearer " + token},
                )
                mini = MiniSession(certified, token, token_subject(token), token_expiry(token), client, context, path, "cache")
                self._mini[certified] = mini
                _log("reused mini storageState certified=%s token=%s" % (certified, mini.preview))
                return mini
        code = "mini-code-certified" if certified else "mini-code-unverified"
        response = self._post("/api/mini/auth/exchange", {"code": code})
        if response.status_code != 200:
            raise AssertionError(
                "mini exchange failed for certified=" + str(certified) + ": " + str(response.status_code) + " " + response.text
            )
        payload = response.json()
        token = str(payload["token"])
        state = storage_state_for(self.base_url, token)
        write_storage_state(path, state)
        context = self._new_context(state)
        client = httpx.Client(
            base_url=self.base_url,
            timeout=HTTP_TIMEOUT,
            headers={"Authorization": "bearer " + token},
        )
        mini = MiniSession(
            certified=certified,
            token=token,
            member_id=str(payload["member_id"]),
            expires_at=int(payload["expires_at"]),
            client=client,
            context=context,
            storage_state_path=path,
            source="exchange",
        )
        self._mini[certified] = mini
        _log("mini exchange certified=%s member=%s token=%s" % (certified, mini.member_id, mini.preview))
        return mini


class Evidence:
    """Collects machine-readable rows so docs/checks can be regenerated."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def add(self, **row: Any) -> None:
        self.rows.append(row)

    def flush(self) -> None:
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        (EVIDENCE_DIR / "role-matrix.json").write_text(
            json.dumps({"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "rows": self.rows}, indent=2, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )
        header = "role,expected_role,observed_role,token_prefix,source,login_count,status"
        lines = [header]
        for row in self.rows:
            lines.append(
                "|".join(
                    str(row.get(key, ""))
                    for key in ("role", "expected_role", "observed_role", "token_prefix", "source", "login_count", "status")
                )
            )
        (EVIDENCE_DIR / "role-assertions.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


EVIDENCE = Evidence()


@pytest.fixture(scope="session")
def stub_server() -> Iterable[StubServer]:
    server = start_stub("test", EVIDENCE_DIR / "stub-test.log")
    yield server
    server.close()


@pytest.fixture(scope="session")
def prod_stub_server() -> Iterable[StubServer]:
    server = start_stub("prod", EVIDENCE_DIR / "stub-prod.log")
    yield server
    server.close()


@pytest.fixture(scope="session")
def browser() -> Iterable[Any]:
    playwright = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    manager = playwright.sync_playwright()
    instance = manager.start()
    try:
        launched = instance.chromium.launch(headless=True)
    except Exception as exc:  # pragma: no cover - only when no browser binary exists
        instance.stop()
        pytest.skip("chromium could not be launched: " + str(exc))
    yield launched
    launched.close()
    instance.stop()


@pytest.fixture(scope="session")
def auth_store(stub_server: StubServer, browser: Any) -> Iterable[AuthStore]:
    store = AuthStore(stub_server, browser, AUTH_DIR)
    yield store
    store.close()


@pytest.fixture(scope="session")
def evidence_sink() -> Iterable[Evidence]:
    yield EVIDENCE
    EVIDENCE.flush()


@pytest.fixture(scope="session")
def as_role(auth_store: AuthStore) -> Any:
    """as_role(role) -> AuthSession (a Playwright context + a bearer httpx client)."""

    def factory(role: str) -> AuthSession:
        return auth_store.session(role)

    factory.store = auth_store  # type: ignore[attr-defined]
    factory.reset = auth_store.reset  # type: ignore[attr-defined]
    factory.login = auth_store.login  # type: ignore[attr-defined]
    factory.adopt = auth_store.adopt  # type: ignore[attr-defined]
    factory.roles = ROLES  # type: ignore[attr-defined]
    return factory


@pytest.fixture(scope="session")
def mini_member(auth_store: AuthStore) -> Any:
    """mini_member(certified) -> MiniSession from the test-only exchange route."""

    def factory(certified: bool) -> MiniSession:
        return auth_store.mini(certified)

    factory.store = auth_store  # type: ignore[attr-defined]
    return factory
