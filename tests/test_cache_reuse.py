"""AC2: an expired cached token is replaced by the fixture; the case still passes.

The suite parks a genuinely signed but already-expired token in
.auth/<role>.json (minted by the test-only /api/test/tokens route), drops the
in-process session and calls the fixture again. The fixture must notice the
expiry from the cached file itself - not from a 401 round-trip - log in, rewrite
the cache and hand over a live session whose /api/me still names the role.
"""

from __future__ import annotations

import json
import time

from tests.conftest import storage_state_for, token_expiry, write_storage_state


def rewrite_cached_token(session, token: str) -> None:
    state = json.loads(session.storage_state_path.read_text(encoding="utf-8"))
    state["origins"][0]["localStorage"][0]["value"] = token
    write_storage_state(session.storage_state_path, state)


def test_expired_cached_token_triggers_relogin(as_role) -> None:
    role = "sales_rep_a"
    first = as_role(role)
    first_me = first.api_me()
    expired = as_role.store.mint_expired_token(role)
    assert token_expiry(expired) < int(time.time()), "the parked token must already be expired"

    rewrite_cached_token(first, expired)
    as_role.reset(role)
    logins_before = as_role.store.login_count
    second = as_role(role)

    assert second.source.startswith("login:"), "fixture reused a dead cache: " + second.source
    assert "expired" in second.source, "the reason should name the expiry, got: " + second.source
    assert as_role.store.login_count == logins_before + 1, "exactly one fresh login round-trip expected"
    assert second.token != expired
    assert token_expiry(second.token) > int(time.time()) + 30

    me = second.api_me()
    assert me["role"] == role
    assert me["account_id"] == first_me["account_id"]

    on_disk = json.loads(second.storage_state_path.read_text(encoding="utf-8"))
    assert on_disk["origins"][0]["localStorage"][0]["value"] == second.token

    print(
        "AC2 role=" + role + " expired_prefix=" + expired[:6] + " new_prefix=" + second.token[:6]
        + " source=" + second.source + " logins=" + str(as_role.store.login_count)
    )


def test_the_backend_also_rejects_the_parked_token(as_role) -> None:
    """Belt and braces: the parked token really is dead on the server side."""
    role = "finance"
    session = as_role(role)
    expired = as_role.store.mint_expired_token(role)
    import httpx

    with httpx.Client(base_url=session.base_url, timeout=10.0) as raw:
        response = raw.get("/api/me", headers={"Authorization": "bearer " + expired})
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "token_expired"


def test_valid_cached_token_is_reused_without_login(as_role) -> None:
    role = "ops_lead"
    first = as_role(role)
    as_role.reset(role)
    logins_before = as_role.store.login_count
    second = as_role(role)

    assert second.source == "cache", "a valid cache must be reused, got " + second.source
    assert as_role.store.login_count == logins_before, "no login round-trip should happen"
    assert second.token == first.token
    assert second.api_me()["role"] == role

    print("AC2b role=" + role + " source=cache logins=" + str(as_role.store.login_count))


def test_cache_written_for_a_foreign_origin_is_refreshed(as_role) -> None:
    role = "admin"
    first = as_role(role)
    write_storage_state(first.storage_state_path, storage_state_for("http://stub.invalid", first.token))

    as_role.reset(role)
    second = as_role(role)
    assert second.source.startswith("login:")
    assert "origin" in second.source
    assert second.api_me()["role"] == role


def test_fixture_refreshes_after_server_side_revocation(as_role) -> None:
    """A token that is valid on the clock but revoked must be replaced on 401."""
    role = "front_desk"
    session = as_role(role)
    blocked = as_role.login(role, reason="revocation drill")
    response = blocked.client.post("/api/auth/logout")
    assert response.status_code == 200
    assert blocked.client.get("/api/me").status_code == 401

    renewed = blocked.request("GET", "/api/me")
    assert renewed.status_code == 200, "the fixture should have re-logged in on 401"
    assert renewed.json()["role"] == role
