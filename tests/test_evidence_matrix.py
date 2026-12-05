"""Writes the machine-readable AC matrix that the delivery text cites.

The row set is produced by driving the real fixtures, so docs/checks/
role-matrix.json and docs/checks/role-assertions.log are regenerated evidence,
not hand-written notes.
"""

from __future__ import annotations

import json

from tests.conftest import EVIDENCE, EVIDENCE_DIR, ROLES


def test_record_role_matrix(as_role, mini_member, evidence_sink) -> None:
    for role in ROLES:
        session = as_role(role)
        me = session.api_me()
        evidence_sink.add(
            role=role,
            expected_role=role,
            observed_role=me["role"],
            token_prefix=session.token[:6],
            source=session.source,
            login_count=as_role.store.login_count,
            status="pass" if me["role"] == role else "fail",
        )
        assert me["role"] == role

    for certified in (True, False):
        session = mini_member(certified=certified)
        body = session.certification()
        evidence_sink.add(
            role="mini_member",
            expected_role="certified=" + str(certified),
            observed_role="certified=" + str(body["certified"]),
            token_prefix=session.token[:6],
            source=session.source,
            login_count=as_role.store.login_count,
            status="pass" if body["certified"] is certified else "fail",
        )
        assert body["certified"] is certified


def test_evidence_files_are_written(evidence_sink) -> None:
    evidence_sink.flush()
    matrix = EVIDENCE_DIR / "role-matrix.json"
    log = EVIDENCE_DIR / "role-assertions.log"
    assert matrix.is_file() and log.is_file()
    rows = json.loads(matrix.read_text(encoding="utf-8"))["rows"]
    assert len(rows) >= 10, "expected 8 roles plus 2 mini members, got " + str(len(rows))
    assert all(row["status"] == "pass" for row in rows)
    text = log.read_text(encoding="utf-8")
    assert text.count("|pass") >= 10
