"""Strip machine-specific paths and user names out of the evidence logs.

The logs are published, so they must not carry the build machine directory
layout, the user account name, or the interpreter path. This script rewrites
the log files in place, replacing those values with stable placeholders that
keep the log readable without disclosing anything about the runner.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
LOG_NAMES = (
    "pytest.log",
    "mini-node-test.log",
    "stub-test.log",
    "stub-prod.log",
    "stub-for-node.log",
    "stub-for-node.err.log",
    "stub-capture.log",
    "stub-cache-across.log",
    "stub-mini-states.log",
    "cache-across-processes.log",
    "run-1.log",
    "run-2.log",
    "run-3.log",
    "ac3-bearer-scan.log",
    "ac-states.log",
    "role-assertions.log",
    "mini-member-states.log",
    "summary.json",
    "three-runs.json",
    "role-matrix.json",
)

ABS_PATH = re.compile(r"[A-Za-z]:\\[^\r\n\"']*")


def build_rules():
    """Literal paths of this machine, longest first so the most specific wins."""
    rules = []
    home = os.environ.get("USERPROFILE") or os.environ.get("HOME") or ""
    if home:
        rules.append((home, "<HOME>"))
    rules.append((str(ROOT), "<REPO>"))
    rules.sort(key=lambda item: len(item[0]), reverse=True)
    return rules


def scrub(text):
    for literal, replacement in build_rules():
        text = text.replace(literal, replacement)
    text = ABS_PATH.sub("<PATH>", text)
    return text


def main():
    changed = []
    for name in LOG_NAMES:
        path = CHECKS / name
        if not path.is_file():
            continue
        original = path.read_text(encoding="utf-8", errors="replace")
        cleaned = scrub(original)
        if cleaned != original:
            path.write_text(cleaned, encoding="utf-8")
            changed.append(name)
    print("sanitized=" + (", ".join(changed) if changed else "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
