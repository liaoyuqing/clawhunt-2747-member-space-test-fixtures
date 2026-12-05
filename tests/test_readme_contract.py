"""The README must document adding a role and must not carry secrets."""

from __future__ import annotations

import re

from tests.support import REPO_ROOT

README = REPO_ROOT / "README.md"


def test_readme_documents_adding_a_role() -> None:
    text = README.read_text(encoding="utf-8")
    assert "新增角色" in text or "adding a role" in text.lower()
    for marker in ("conftest.py", "ROLES", "seed.py", "as_role"):
        assert marker in text, "README should mention " + marker


def test_readme_documents_run_and_test_commands() -> None:
    text = README.read_text(encoding="utf-8")
    assert "pytest" in text
    assert "requirements.txt" in text
    assert "docs/checks" in text


def test_readme_has_no_absolute_windows_paths() -> None:
    text = README.read_text(encoding="utf-8")
    pattern = re.compile("[A-Za-z]" + ":" + chr(92) + chr(92))
    assert not pattern.search(text), "README leaks a local absolute path"
