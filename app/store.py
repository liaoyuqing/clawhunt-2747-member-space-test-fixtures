"""In-memory session registry for the stub backend.

Only the stub keeps sessions in memory; the fixture contract (a bearer token
plus a role) is the same shape S2-IAM issues. The registry exists so tests can
prove a revoked or expired session really is rejected by the server instead of
merely being rejected inside the fixture.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class SessionRecord:
    token_id: str
    subject: str
    role: str
    kind: str
    issued_at: int
    expires_at: int
    revoked: bool = False


@dataclass
class SessionRegistry:
    _records: dict[str, SessionRecord] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    login_count: int = 0

    def note_login(self) -> None:
        with self._lock:
            self.login_count += 1

    def register(self, record: SessionRecord) -> None:
        with self._lock:
            self._records[record.token_id] = record

    def revoke(self, token_id: str) -> bool:
        with self._lock:
            record = self._records.get(token_id)
            if record is None:
                return False
            record.revoked = True
            return True

    def is_revoked(self, token_id: str) -> bool:
        with self._lock:
            record = self._records.get(token_id)
            return bool(record and record.revoked)

    def register_login(self, record: SessionRecord, *, count_login: bool) -> None:
        with self._lock:
            self._records[record.token_id] = record
            if count_login:
                self.login_count += 1
