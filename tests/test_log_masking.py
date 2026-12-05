"""Log masking: a token is only ever printed as its first six characters."""

from __future__ import annotations

import re

from tests.conftest import AuthStore, token_preview


def test_token_preview_keeps_six_characters() -> None:
    token = "abcdef" + "0123456789" * 5
    preview = token_preview(token)
    assert preview.startswith("abcdef...")
    assert token not in preview
    assert "0123456789" not in preview


def test_token_preview_does_not_reveal_short_tokens() -> None:
    assert token_preview("abcde") == "abcde...(5 chars)"
    assert token_preview("") == "<none>"


def test_login_log_line_contains_only_the_preview(as_role, capsys) -> None:
    role = "front_desk"
    as_role.reset(role)
    session = as_role.login(role, reason="log masking check")
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert session.token not in combined, "the full token leaked into the log"
    assert session.preview in combined
    long_runs = [m.group(0) for m in re.finditer(r"[A-Za-z0-9_\-]{40,}", combined)]
    assert long_runs == [], "a long opaque run appeared in the log: " + repr(long_runs[:3])
