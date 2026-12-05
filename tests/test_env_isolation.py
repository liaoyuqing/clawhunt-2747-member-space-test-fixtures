"""The test-only login routes must not exist in a non-test environment.

A second stub process is started with MS_ENV=prod. There, the mini-program
exchange route and the token-minting route answer 404 - the same shape as any
unknown path - so a production build cannot be talked into issuing a member
session from a test code.
"""

from __future__ import annotations

import httpx


def test_mini_exchange_is_404_in_prod(prod_stub_server) -> None:
    with httpx.Client(base_url=prod_stub_server.base_url, timeout=10.0) as raw:
        response = raw.post("/api/mini/auth/exchange", json={"code": "mini-code-certified"})
    assert response.status_code == 404, "prod must answer 404, got " + str(response.status_code)
    assert response.json()["detail"]["code"] == "not_found"
    print("prod mini exchange status=" + str(response.status_code))


def test_token_mint_route_is_404_in_prod(prod_stub_server) -> None:
    with httpx.Client(base_url=prod_stub_server.base_url, timeout=10.0) as raw:
        response = raw.post("/api/test/tokens", json={"role": "admin", "ttl_seconds": -60})
    assert response.status_code == 404


def test_prod_meta_advertises_no_test_login(prod_stub_server) -> None:
    with httpx.Client(base_url=prod_stub_server.base_url, timeout=10.0) as raw:
        meta = raw.get("/api/meta").json()
    assert meta["env"] == "prod"
    assert meta["test_login_available"] is False


def test_test_env_advertises_the_test_login(stub_server) -> None:
    with httpx.Client(base_url=stub_server.base_url, timeout=10.0) as raw:
        meta = raw.get("/api/meta").json()
    assert meta["env"] == "test"
    assert meta["test_login_available"] is True


def test_prod_still_serves_the_ordinary_login(prod_stub_server) -> None:
    """Ordinary account login is not test-only; the fixtures rely on it."""
    with httpx.Client(base_url=prod_stub_server.base_url, timeout=10.0) as raw:
        response = raw.post("/api/auth/login", json={"username": "admin", "password": prod_stub_server.password})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
