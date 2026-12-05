"""One-command reproduction: stub backend -> pytest -> node --test -> evidence.

Starts no long-lived services: the pytest suite itself launches the stub on an
ephemeral loopback port. This script only (1) checks the toolchain, (2) runs the
Python suite, (3) starts a second stub for the TypeScript fixture tests, and
(4) writes docs/checks/summary.json plus the two raw logs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"


def run(argv: list[str], *, log: Path | None, env: dict[str, str] | None = None) -> int:
    """Run a command. With log=None the output goes to this process' stdout.

    The credential scan writes its own report file, so its stdout must not be
    redirected into that same file: two writers on one path interleave and
    duplicate the header lines.
    """
    started = time.time()
    if log is None:
        completed = subprocess.run(argv, cwd=str(ROOT), env=env)
        print("exit=" + str(completed.returncode) + " elapsed=" + str(round(time.time() - started, 1)) + "s")
        return completed.returncode
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(argv) + "\n")
        handle.flush()
        completed = subprocess.run(argv, cwd=str(ROOT), stdout=handle, stderr=subprocess.STDOUT, env=env)
        handle.write("\nexit=" + str(completed.returncode) + " elapsed=" + str(round(time.time() - started, 1)) + "s\n")
    return completed.returncode


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    pytest_log = CHECKS / "pytest.log"
    node_log = CHECKS / "mini-node-test.log"
    scan_log = CHECKS / "ac3-bearer-scan.log"

    print("[1/3] python -m pytest", flush=True)
    pytest_code = run([sys.executable, "-m", "pytest", "-v"], log=pytest_log)

    print("[2/3] node --test mini", flush=True)
    node_code = 0
    # The handshake file is an ephemeral run artifact and stays in the system
    # temp directory, so docs/checks/ only ever holds deliberate evidence.
    ready = Path(tempfile.gettempdir()) / "ms-mini-stub-ready.json"
    if ready.exists():
        ready.unlink()  # never trust a ready file from a previous run
    stub = subprocess.Popen(
        [sys.executable, str(ROOT / "scripts" / "run_stub.py"), "--ready-file", str(ready)],
        cwd=str(ROOT),
        stdout=(CHECKS / "stub-for-node.log").open("w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "MS_ENV": "test", "MS_TOKEN_SECRET": "node-suite-secret", "MS_TEST_PASSWORD": "node-suite-pw"},
    )
    try:
        deadline = time.time() + 60
        base_url = ""
        while time.time() < deadline:
            if ready.is_file():
                base_url = json.loads(ready.read_text(encoding="utf-8"))["base_url"]
                break
            if stub.poll() is not None:
                break
            time.sleep(0.2)
        if base_url:
            import httpx

            health_deadline = time.time() + 60
            healthy = False
            while time.time() < health_deadline:
                try:
                    if httpx.get(base_url + "/healthz", timeout=1.0).status_code == 200:
                        healthy = True
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            if not healthy:
                base_url = ""
        if not base_url:
            print("stub for node tests did not become ready", file=sys.stderr)
            node_code = 1
        else:
            env = {**os.environ, "MS_STUB_BASE": base_url}
            node_code = run(["node", "--test", "mini/tests/"], log=node_log, env=env)
    finally:
        stub.terminate()
        try:
            stub.wait(timeout=15)
        except subprocess.TimeoutExpired:
            stub.kill()

    # Sanitize first: the credential scan must judge the bytes that are
    # actually published, not the raw ones with the runner's absolute paths.
    print("[2b/3] sanitize published logs", flush=True)
    sanitize_code = run([sys.executable, str(ROOT / "scripts" / "sanitize_logs.py")], log=None)

    print("[2c/3] git-tracked credential scan", flush=True)
    # log=None: the scan writes docs/checks/ac3-bearer-scan.log itself.
    scan_code = run([sys.executable, str(ROOT / "scripts" / "scan_tokens.py")], log=None)
    if scan_code != 0:
        print("credential scan reported findings; see " + str(scan_log), file=sys.stderr)

    print("[3/3] summary", flush=True)
    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "python": sys.version.split()[0],
        "pytest_exit": pytest_code,
        "node_test_exit": node_code,
        "scan_exit": scan_code,
        "sanitize_exit": sanitize_code,
        "logs": {
            "pytest": "docs/checks/pytest.log",
            "node": "docs/checks/mini-node-test.log",
            "scan": "docs/checks/ac3-bearer-scan.log",
        },
    }
    (CHECKS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if pytest_code == 0 and node_code == 0 and scan_code == 0 and sanitize_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())