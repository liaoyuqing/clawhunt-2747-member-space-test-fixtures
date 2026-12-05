"""Prove .auth/<role>.json is reusable across separate processes.

Starts one stub on a fixed loopback port, then runs scripts/cache_probe.py twice
in two independent processes. Run 1 must log in; run 2 must report source=cache
without a login round-trip. The transcript lands in
docs/checks/cache-across-processes.log.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.conftest import start_stub  # noqa: E402


def run_probe(base_url: str, password: str, label: str) -> str:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "cache_probe.py"),
            "--base-url",
            base_url,
            "--password",
            password,
            "--run-label",
            label,
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise SystemExit(label + " probe failed:\n" + output)
    return output


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    cache = ROOT / ".auth" / "sales_rep_a.json"
    if cache.exists():
        cache.unlink()
    server = start_stub("test", CHECKS / "stub-cache-across.log")
    try:
        first = run_probe(server.base_url, server.password, "1")
        second = run_probe(server.base_url, server.password, "2")
    finally:
        server.close()

    assert "source=login:" in first, "run 1 should log in: " + first
    assert "source=cache" in second, "run 2 should reuse the cache: " + second
    lines = [
        "check=ac2-cache-across-processes",
        "stub_base_url_logged_as=" + server.base_url,
        "run1=" + first,
        "run2=" + second,
        "result=pass",
    ]
    (CHECKS / "cache-across-processes.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
