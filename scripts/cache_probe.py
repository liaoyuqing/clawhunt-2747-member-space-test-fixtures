"""Single-shot cache probe: log in (or reuse the cached storageState) and exit.

Used by scripts/cache_across_processes.py to prove the cache survives a process
boundary, not just a fixture reset inside one process.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.conftest import AUTH_DIR, StubServer  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--role", default="sales_rep_a")
    parser.add_argument("--run-label", default="run")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright

    from tests.conftest import AuthStore

    server = StubServer(
        base_url=args.base_url.rstrip("/"),
        env="test",
        password=args.password,
        log_path=Path("docs/checks") / ("cache-probe-stub-" + str(__import__("os").getpid()) + ".log"),
        process=None,
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        store = AuthStore(server, browser, AUTH_DIR)
        try:
            session = store.session(args.role)
            me = session.api_me()
        finally:
            store.close()
            browser.close()

    print(
        "run=" + args.run_label + " role=" + args.role + " source=" + session.source
        + " role_from_api=" + me["role"] + " token_prefix=" + session.token[:6]
        + " login_count=" + str(store.login_count)
    )
    return 0 if me["role"] == args.role else 1


if __name__ == "__main__":
    raise SystemExit(main())