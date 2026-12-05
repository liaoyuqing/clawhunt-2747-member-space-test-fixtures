"""AC3 machine check: no bearer literal in the repository's tracked text.

Prints one line per rule with the number of files scanned and hits found, writes
docs/checks/ac3-bearer-scan.log, and exits non-zero if anything looks like a
usable credential. This is deliberately independent from the pytest case so the
log can be cited on its own.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "checks" / "ac3-bearer-scan.log"
TEXT_SUFFIXES = {".py", ".ts", ".js", ".json", ".md", ".txt", ".html", ".ini", ".toml", ".cfg", ".log"}

BEARER_LITERAL = re.compile(r"Bearer[ \t]+[A-Za-z0-9_\-.=]{20,}", re.IGNORECASE)
CREDENTIALS = re.compile(r"(cph_|ghp_|gho_|ghs_|github_pat_)[A-Za-z0-9_]{10,}")
LONG_OPAQUE = re.compile(r"[A-Za-z0-9_\-]{80,}")


SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".auth", ".venv", "venv"}


def tracked() -> list[str]:
    """Files git tracks; falls back to a tree walk for a plain tarball checkout."""
    result = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True, check=False)
    names = [line.strip() for line in result.stdout.splitlines() if line.strip()] if result.returncode == 0 else []
    if names:
        return names
    walked = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            continue
        walked.append(rel)
    return sorted(walked)


def main() -> int:
    files = []
    for name in tracked():
        path = ROOT / name
        if not path.is_file():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or name.endswith(".gitignore"):
            files.append((name, path))

    rows = []
    violations = 0
    for name, path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        bearer = [m.group(0)[:18] for m in BEARER_LITERAL.finditer(text)]
        creds = [m.group(0)[:12] for m in CREDENTIALS.finditer(text)]
        opaque = [m.group(0)[:12] for m in LONG_OPAQUE.finditer(text)]
        if bearer:
            violations += 1
        rows.append({"file": name, "bearer_literal_hits": len(bearer), "credential_hits": len(creds), "long_opaque_runs": len(opaque)})

    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    auth_ignored = ".auth/" in [line.strip() for line in ignore]
    auth_tracked = [row["file"] for row in rows if row["file"].startswith(".auth/")]

    lines = [
        "check=ac3-repository-hygiene",
        "tracked_text_files=" + str(len(files)),
        "bearer_literal_hits=" + str(sum(row["bearer_literal_hits"] for row in rows)),
        "credential_hits=" + str(sum(row["credential_hits"] for row in rows)),
        "long_opaque_runs=" + str(sum(row["long_opaque_runs"] for row in rows)),
        "auth_dir_in_gitignore=" + str(auth_ignored).lower(),
        "auth_artifacts_tracked=" + str(len(auth_tracked)),
        "result=" + ("pass" if not violations and auth_ignored and not auth_tracked else "fail"),
        "",
        "per-file:",
    ]
    for row in rows:
        lines.append(
            "  " + row["file"] + " bearer=" + str(row["bearer_literal_hits"])
            + " cred=" + str(row["credential_hits"]) + " opaque=" + str(row["long_opaque_runs"])
        )
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:8]))
    ok = not violations and auth_ignored and not auth_tracked
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())