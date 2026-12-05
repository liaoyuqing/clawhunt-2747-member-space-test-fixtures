"""Start the fixture stub on an ephemeral loopback port and announce it.

Used by tests/conftest.py, and usable by hand. Secrets come from the process
environment (MS_TOKEN_SECRET, MS_TEST_PASSWORD); if they are absent this
script mints throwaway random values so a bare `python scripts/run_stub.py`
works without touching any real deployment. The ready file is written only
after the socket is actually accepting connections, and it carries no secret.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="run the member-space fixture stub")
    parser.add_argument("--ready-file", default="")
    parser.add_argument("--env-name", default="test")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()

    os.environ.setdefault("MS_ENV", args.env_name)
    os.environ.setdefault("MS_TOKEN_SECRET", secrets.token_urlsafe(32))
    os.environ.setdefault("MS_TEST_PASSWORD", secrets.token_urlsafe(18))

    import uvicorn  # imported after the env is in place: settings read env at import time

    port = args.port or free_port()
    base_url = "http://127.0.0.1:" + str(port)
    ready = Path(args.ready_file) if args.ready_file else Path(tempfile.gettempdir()) / "ms-stub-ready.json"
    ready.parent.mkdir(parents=True, exist_ok=True)

    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=port, log_level="info")
    server = uvicorn.Server(config)

    def announce() -> None:
        deadline = time.time() + 60
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        if not server.started:
            return
        payload = {"base_url": base_url, "env": os.environ["MS_ENV"], "pid": os.getpid()}
        ready.write_text(json.dumps(payload), encoding="utf-8")
        print(json.dumps({"event": "ready", **payload}), flush=True)

    threading.Thread(target=announce, daemon=True).start()
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
