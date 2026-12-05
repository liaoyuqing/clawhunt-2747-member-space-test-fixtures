"""AC4: mini_member(certified=False) reads back as unverified.

The mini session never comes from a real WeChat authorization: it comes from
POST /api/mini/auth/exchange, which only exists when the backend runs with
MS_ENV=test. The unverified member must report certified=false from
/api/mini/member/certification, while the verified member reports true.
"""

from __future__ import annotations

import httpx


def test_uncertified_member_reads_back_as_unverified(mini_member) -> None:
    session = mini_member(certified=False)
    body = session.certification()

    assert body["certified"] is False
    assert body["status"] == "not_submitted"
    assert body["verified_at"] is None
    assert body["member_id"] == session.member_id

    me = session.api_me()
    assert me["certified"] is False

    print(
        "AC4 member=" + session.member_id + " certified=" + str(body["certified"])
        + " status=" + body["status"] + " token=" + session.preview
    )


def test_certified_member_reads_back_as_verified(mini_member) -> None:
    session = mini_member(certified=True)
    body = session.certification()
    assert body["certified"] is True
    assert body["status"] == "verified"
    assert body["verified_at"] is not None
    assert body["member_id"] != mini_member(certified=False).member_id


def test_full_member_session_never_uses_a_wechat_code(mini_member) -> None:
    """The exchange accepts only the seeded test codes, never a wx.login code."""
    base = mini_member(certified=True).base_url
    for fake in ("wx-code-0001", "081Kq3Ga1abcXY0", "the-real-wechat-code"):
        with httpx.Client(base_url=base, timeout=10.0) as raw:
            response = raw.post("/api/mini/auth/exchange", json={"code": fake})
        assert response.status_code == 401, "a WeChat-style code must be rejected: " + fake


def test_mini_context_storage_state_holds_the_member_token(mini_member) -> None:
    session = mini_member(certified=False)
    page = session.context.new_page()
    try:
        page.goto(session.base_url + "/", wait_until="load")
        stored = page.evaluate("() => window.localStorage.getItem('ms.token')")
        me = page.evaluate(
            "async () => { const r = await fetch('/api/me', {headers: {Authorization: 'bearer ' + window.localStorage.getItem('ms.token')}}); return r.json(); }"
        )
    finally:
        page.close()
    assert stored == session.token
    assert me["role"] == "mini_member"
    assert me["kind"] == "mini_member"


def test_mini_token_is_masked_in_the_log(mini_member, capsys) -> None:
    session = mini_member(certified=False)
    combined = capsys.readouterr()
    captured = combined.out + combined.err
    assert session.token not in captured
