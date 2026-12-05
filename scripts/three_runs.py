"""Run the whole check suite three times in a row and record the exits.

The fixture cache is deleted between runs so each run starts cold, and the raw
pytest/node outputs of every run are kept. docs/checks/three-runs.json is the
machine-readable summary the delivery text cites.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    auth = ROOT / ".auth"
    records = []
    for index in (1, 2, 3):
        if auth.is_dir():
            shutil.rmtree(auth)
        log = CHECKS / ("run-" + str(index) + ".log")
        started = time.time()
        with log.open("w", encoding="utf-8") as handle:
            handle.write("# run " + str(index) + " cold cache\n")
            handle.flush()
            completed = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "run_checks.py")],
                cwd=str(ROOT),
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
        summary = json.loads((CHECKS / "summary.json").read_text(encoding="utf-8"))
        records.append(
            {
                "run": index,
                "exit": completed.returncode,
                "pytest_exit": summary["pytest_exit"],
                "node_test_exit": summary["node_test_exit"],
                "scan_exit": summary["scan_exit"],
                "elapsed_seconds": round(time.time() - started, 1),
                "log": str(log.relative_to(ROOT)),
            }
        )
        print("run " + str(index) + " exit=" + str(completed.returncode), flush=True)

    payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "runs": records}
    (CHECKS / "three-runs.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    ok = all(record["exit"] == 0 for record in records)
    print(json.dumps(payload, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
