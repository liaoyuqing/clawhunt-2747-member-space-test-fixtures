"""Capture browser evidence: one screenshot per role plus a text state log.

Runs the real fixtures against a fresh stub process, so the screenshots show the
storageState-restored browser rendering the role it read back from /api/me. The
text log (docs/checks/ac-states.log) carries the same values as fixed fields, so
the evidence stays checkable without opening any image.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.conftest import (  # noqa: E402
    AUTH_DIR,
    EVIDENCE_DIR,
    ROLES,
    AuthStore,
    start_stub,
    token_preview,
)


def main() -> int:
    from playwright.sync_api import sync_playwright

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    shots = EVIDENCE_DIR / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    server = start_stub("test", EVIDENCE_DIR / "stub-capture.log")
    rows: list[str] = ["# AC | item | expected | actual | evidence"]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            store = AuthStore(server, browser, AUTH_DIR)
            try:
                for role in ROLES:
                    session = store.session(role)
                    me = session.api_me()
                    path = session.screenshot("role-" + role)
                    rows.append(
                        "AC1 | role:" + role + " | role=" + role
                        + " | role=" + me["role"] + ", account=" + me["account_id"]
                        + ", token_prefix=" + session.token[:6] + " | docs/checks/screenshots/" + path.name
                    )
                    print("captured " + role + " -> " + path.name + " (" + str(path.stat().st_size) + " bytes)", flush=True)

                uncertified = store.mini(False)
                page = uncertified.context.new_page()
                try:
                    page.goto(server.base_url + "/", wait_until="load")
                    page.wait_for_selector("[data-testid=status]", state="visible")
                finally:
                    page.close()
                cert = uncertified.certification()
                rows.append(
                    "AC4 | mini_member(certified=False) | certified=false"
                    + " | certified=" + str(cert["certified"]) + ", status=" + cert["status"]
                    + " | docs/checks/mini-member-states.log"
                )
            finally:
                store.close()
            browser.close()
    finally:
        server.close()

    (EVIDENCE_DIR / "ac-states.log").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("wrote docs/checks/ac-states.log (" + str(len(rows) - 1) + " rows)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
