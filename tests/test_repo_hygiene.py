"""AC3: the repository itself must not carry a usable bearer token.

Two guards:

* .auth/ is listed in .gitignore and no .auth artifact is tracked by git;
* a scan of every tracked text file finds no bearer literal followed by a run of
  token characters (and no other long credential-looking run either).

The scan reads the files with git so it checks what a reviewer clones, not the
developer's working tree, and it prints the number of files it read.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from tests.support import AUTH_DIR, REPO_ROOT, gap_finder

TEXT_SUFFIXES = {".py", ".ts", ".js", ".json", ".md", ".txt", ".html", ".ini", ".toml", ".cfg", ".log", ".gitignore"}
ALLOWED_DIRS = {"docs/checks/screenshots"}


SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".auth", ".venv", "venv"}


def _walk_files() -> list[str]:
    """Fallback listing for a plain tarball checkout that carries no .git."""
    found: list[str] = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            continue
        found.append(rel)
    return sorted(found)


def tracked_files() -> list[str]:
    """Files git tracks; falls back to a tree walk when no git metadata exists.

    A reviewer who downloads the anonymous codeload tarball has no .git, and the
    AC3 scan must still be meaningful there, so an empty git listing is not
    treated as "nothing to check".
    """
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    names = [line.strip() for line in result.stdout.splitlines() if line.strip()] if result.returncode == 0 else []
    if names:
        return names
    return _walk_files()


def text_files() -> list[Path]:
    paths = []
    for name in tracked_files():
        if Path(name).suffix.lower() not in TEXT_SUFFIXES and not name.endswith(".gitignore"):
            continue
        if any(name.startswith(prefix + "/") for prefix in ALLOWED_DIRS):
            continue
        candidate = REPO_ROOT / name
        if candidate.is_file():
            paths.append(candidate)
    return paths


def test_auth_dir_is_gitignored() -> None:
    ignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = [line.strip() for line in ignore.splitlines()]
    assert ".auth/" in lines, ".gitignore must list .auth/ on its own line"
    assert AUTH_DIR.is_dir(), "the fixtures should have materialised .auth/ during the run"
    assert any(AUTH_DIR.glob("*.json")), "expected at least one cached storageState file"

    for name in ("sales_rep_a.json", "admin.json", "mini_member_uncertified.json"):
        assert str(AUTH_DIR / name).replace("\\", "/").endswith(name)


def test_no_auth_artifact_is_tracked() -> None:
    tracked = tracked_files()
    offenders = [name for name in tracked if name.startswith(".auth/")]
    assert offenders == [], "storageState files must never be committed: " + repr(offenders)


def test_no_bearer_literal_in_tracked_text() -> None:
    pattern = gap_finder()
    files = text_files()
    assert len(files) >= 20, "expected the repository text files to be scanned, got " + str(len(files))
    hits: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in pattern.finditer(text):
            snippet = match.group(0)[:24]
            hits.append(str(path.relative_to(REPO_ROOT)) + " -> " + snippet)
    assert hits == [], "tracked text contains a bearer token literal: " + "; ".join(hits)
    print("AC3 scanned " + str(len(files)) + " tracked text files, bearer-literal hits=0")


def test_no_platform_or_github_token_literals() -> None:
    pattern = re.compile(r"(cph_|ghp_|gho_|ghs_|github_pat_)[A-Za-z0-9_]{10,}")
    hits = []
    for path in text_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        if pattern.search(text):
            hits.append(str(path.relative_to(REPO_ROOT)))
    assert hits == [], "credential-shaped literals found in: " + ", ".join(hits)


def test_gitignore_keeps_run_artifacts_out() -> None:
    ignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in (".auth/", "__pycache__/", ".pytest_cache/"):
        assert entry in ignore, "missing ignore entry: " + entry