"""AC1: one case per role, asserting GET /api/me returns that fixture's role.

Each case drives both halves of the fixture:

* the httpx client, whose Authorization header carries the session token, and
* the Playwright BrowserContext restored from .auth/<role>.json, which loads the
  stub UI and renders the role it read back from /api/me.

A fixture that handed a test the wrong account would fail on the first
assertion (API role) or the second (rendered badge), so the two halves
cross-check the cached storageState itself, not just the token.
"""

from __future__ import annotations

import pytest

role_under_test = pytest.mark.parametrize("role", [
    "sales_rep_a",
    "sales_rep_b",
    "ops_lead",
    "site_head",
    "member_manager",
    "front_desk",
    "finance",
    "admin",
])


def assert_role_matches(as_role, role: str) -> None:
    session = as_role(role)

    me = session.api_me()
    assert me["role"] == role, "api/me returned " + str(me["role"]) + " for fixture " + role
    assert me["account_id"].startswith("acct-")
    assert me["org_id"] == "org-demo-member-space"
    assert session.client.headers["authorization"] == "bearer " + session.token

    page = session.new_page()
    try:
        page.goto(session.base_url + "/", wait_until="load")
        page.wait_for_selector("[data-testid=role]", state="visible")
        rendered = page.inner_text("[data-testid=role]")
        account = page.inner_text("[data-testid=account-id]")
    finally:
        page.close()
    assert rendered == role, "the cached storageState rendered " + rendered + " for fixture " + role
    assert account == me["account_id"]

    print("AC1 role=" + role + " api=" + me["role"] + " browser=" + rendered + " token=" + session.preview)


@role_under_test
def test_role_fixture_matches_me(as_role, role: str) -> None:
    assert_role_matches(as_role, role)


def test_all_eight_roles_are_present(as_role) -> None:
    assert tuple(as_role.roles) == (
        "sales_rep_a",
        "sales_rep_b",
        "ops_lead",
        "site_head",
        "member_manager",
        "front_desk",
        "finance",
        "admin",
    )
    seen = {as_role(role).api_me()["account_id"] for role in as_role.roles}
    assert len(seen) == 8, "every role must map to a distinct account, got " + repr(seen)


def test_two_sales_reps_are_distinct_accounts(as_role) -> None:
    """The pair exists for over-permission comparisons, so they must differ."""
    first = as_role("sales_rep_a").api_me()
    second = as_role("sales_rep_b").api_me()
    assert first["account_id"] != second["account_id"]
    assert first["site_id"] != second["site_id"]
    assert first["role"] != second["role"]
