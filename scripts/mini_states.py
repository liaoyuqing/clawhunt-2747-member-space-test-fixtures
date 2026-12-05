"""Write docs/checks/mini-member-states.log from a live stub process."""
from __future__ import annotations

import sys
import httpx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.conftest import EVIDENCE_DIR, start_stub  # noqa: E402


def main() -> int:
    server = start_stub("test", EVIDENCE_DIR / "stub-mini-states.log")
    rows = ["# member | expected_certified | actual_certified | status | verified_at"]
    try:
        for certified, code in ((True, "mini-code-certified"), (False, "mini-code-unverified")):
            with httpx.Client(base_url=server.base_url, timeout=10.0) as raw:
                exchange = raw.post("/api/mini/auth/exchange", json={"code": code})
                token = exchange.json()["token"]
                body = raw.get("/api/mini/member/certification", headers={"Authorization": "bearer " + token}).json()
            rows.append(
                "member=" + body["member_id"] + " | " + str(certified) + " | " + str(body["certified"])
                + " | " + body["status"] + " | " + str(body["verified_at"])
            )
    finally:
        server.close()
    target = EVIDENCE_DIR / "mini-member-states.log"
    target.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())