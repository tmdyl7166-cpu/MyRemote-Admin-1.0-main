"""证据服务测试：SHA-256 校验、防覆盖、篡改检测与状态归一"""

import hashlib
import types
import uuid as uuid_module

import pytest

from backend.services import evidence_service
from backend.services.evidence_service import (
    evidence_file_path,
    store_evidence,
    verify_evidence_record,
)
from backend.services.events import normalize_task_status
from backend.tests.factories import (
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_target,
    make_task,
)


def _task(db, owner, http_target):
    project = make_project(db, owner)
    env = make_environment(db, project, owner)
    target = make_target(db, env, owner, port=http_target["port"])
    return make_task(
        db, project, env, get_scenario(db, "SCN-WEB-001"), get_tool(db, "web_security_runner"), target, owner
    )


def test_store_evidence_computes_sha256_and_verifies(db, superuser, http_target):
    task = _task(db, superuser, http_target)
    content = b"evidence bytes for sha256 verification"
    record = store_evidence(
        db,
        task=task,
        content=content,
        data_type="raw_http_response",
        source="pytest",
        captured_by="pytest",
    )
    db.commit()

    expected = hashlib.sha256(content).hexdigest()
    assert record.evidence_id.startswith("EV-")
    assert record.file_hash == expected
    assert record.original_hash_at_capture == expected
    assert record.file_size == len(content)
    path = evidence_file_path(record)
    assert path.exists()
    assert path.read_bytes() == content
    assert verify_evidence_record(record)["status"] == "verified"


def test_store_evidence_refuses_to_overwrite_existing_file(db, superuser, http_target, monkeypatch):
    task = _task(db, superuser, http_target)
    fixed = uuid_module.UUID("11111111-2222-3333-4444-555555555555")
    monkeypatch.setattr(evidence_service, "uuid", types.SimpleNamespace(uuid4=lambda: fixed))

    first = store_evidence(
        db, task=task, content=b"original evidence", data_type="raw_http_response", source="pytest", captured_by="pytest"
    )
    db.commit()
    path = evidence_file_path(first)
    assert path.exists()

    with pytest.raises(FileExistsError):
        store_evidence(
            db, task=task, content=b"tampered evidence", data_type="raw_http_response", source="pytest", captured_by="pytest"
        )
    # 原文件内容保持不变
    assert path.read_bytes() == b"original evidence"


def test_verify_evidence_detects_tampering_without_modifying_record(db, superuser, http_target):
    task = _task(db, superuser, http_target)
    record = store_evidence(
        db, task=task, content=b"original evidence", data_type="raw_http_response", source="pytest", captured_by="pytest"
    )
    db.commit()
    assert verify_evidence_record(record)["status"] == "verified"

    path = evidence_file_path(record)
    path.write_bytes(path.read_bytes() + b"-tampered")

    result = verify_evidence_record(record)
    assert result["status"] == "mismatch"
    assert result["match"] is False
    assert result["current_hash"] != record.original_hash_at_capture
    assert result["original_hash"] == record.original_hash_at_capture

    db.refresh(record)
    assert record.hash_verification_status == "verified"  # 只读校验，不修改数据库记录


def test_verify_evidence_reports_missing_file(db, superuser, http_target):
    task = _task(db, superuser, http_target)
    record = store_evidence(
        db, task=task, content=b"to be removed", data_type="raw_http_response", source="pytest", captured_by="pytest"
    )
    db.commit()
    evidence_file_path(record).unlink()

    result = verify_evidence_record(record)
    assert result["exists"] is False
    assert result["match"] is False
    assert result["status"] == "mismatch"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("pending", "PLANNED"),
        ("planned", "PLANNED"),
        ("in_progress", "ATTEMPTED"),
        ("running", "ATTEMPTED"),
        ("completed", "EXECUTED"),
        ("error", "FAILED"),
        ("approved", "APPROVED"),
        ("canceled", "CANCELLED"),
        ("PLANNED", "PLANNED"),
        ("BLOCKED", "BLOCKED"),
        (None, "PLANNED"),
    ],
)
def test_normalize_task_status(raw, expected):
    assert normalize_task_status(raw) == expected
