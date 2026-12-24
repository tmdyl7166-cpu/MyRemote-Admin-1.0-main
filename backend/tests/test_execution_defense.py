"""执行器纵深防御、资源上限、失败 / 超时 / 拦截路径与证据-执行关联测试"""

import hashlib
import types

import pytest

from backend.core.config import settings
from backend.db.models import EvidenceRecords, TaskEvents, TaskExecutions
from backend.services.evidence_service import evidence_file_path, verify_evidence_record
from backend.services.executor import (
    InvalidTaskState,
    PolicyDenied,
    _limits,
    _preflight_block_reason,
    execute_task,
)
from backend.services.runners import RunnerBlocked, RunnerMetadata
from backend.services.runners.web_security import WebSecurityRunner
from backend.tests.factories import (
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_target,
    make_task,
)


def _approved_task(db, owner, http_target, *, env_verified=True, network_cidr="127.0.0.0/8"):
    project = make_project(db, owner)
    env = make_environment(db, project, owner, verified=env_verified, network_cidr=network_cidr)
    target = make_target(db, env, owner, port=http_target["port"])
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    task = make_task(
        db, project, env, scenario, tool, target, owner, status="APPROVED", approved=True
    )
    return task, env, target


def test_limits_are_clamped_to_global_maxima():
    meta = WebSecurityRunner.metadata
    tool = types.SimpleNamespace(
        resource_limits={"max_requests": 999, "max_file_bytes": 10_000_000},
        timeout_seconds=999,
    )
    limits = _limits(tool, meta)
    assert limits["max_requests"] == settings.EXECUTION_MAX_REQUESTS
    assert limits["max_file_bytes"] == settings.EXECUTION_MAX_FILE_BYTES
    assert limits["timeout_seconds"] == min(
        settings.EXECUTION_REQUEST_TIMEOUT, settings.EXECUTION_MAX_TIMEOUT
    )

    # 工具只能收紧上限，不能突破；也不能把限制降到 0 以下
    tightened = types.SimpleNamespace(
        resource_limits={"max_requests": 2, "max_file_bytes": 512}, timeout_seconds=1
    )
    limits = _limits(tightened, meta)
    assert limits == {"max_requests": 2, "max_file_bytes": 512, "timeout_seconds": 1}

    # 缺失 / 0 值回落到 Runner 默认值与全局请求超时，不会被解释为“无限制”
    zeroed = types.SimpleNamespace(resource_limits={"max_requests": 0, "max_file_bytes": 0}, timeout_seconds=0)
    limits = _limits(zeroed, meta)
    assert limits["max_requests"] == meta.default_max_requests
    assert limits["max_file_bytes"] == meta.default_max_file_bytes
    assert limits["timeout_seconds"] == settings.EXECUTION_REQUEST_TIMEOUT


def test_preflight_requires_isolation_evidence_and_pinned_target(db, superuser, http_target):
    _, env, target = _approved_task(db, superuser, http_target)
    assert _preflight_block_reason(env, target) is None

    env.isolation_evidence = None
    assert "隔离验证证据" in _preflight_block_reason(env, target)

    env.isolation_evidence = {"passed": False}
    assert "隔离验证证据" in _preflight_block_reason(env, target)

    env.isolation_evidence = {"passed": True}
    target.verified_ips = ["10.9.9.9"]
    reason = _preflight_block_reason(env, target)
    assert reason and "固定解析地址" in reason


def test_execute_task_links_evidence_to_execution_and_isolation(db, superuser, http_target):
    task, env, target = _approved_task(db, superuser, http_target)

    execution = execute_task(db, task, superuser)
    db.refresh(execution)

    records = db.query(EvidenceRecords).filter(EvidenceRecords.task_id == task.id).all()
    assert len(records) == 2
    for record in records:
        assert record.execution_id == execution.execution_id
        verification = verify_evidence_record(record)
        assert verification["match"] is True
        # 独立读取磁盘字节复核 SHA-256
        raw = evidence_file_path(record).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == record.file_hash == record.original_hash_at_capture

    output = execution.output
    assert output["isolation"]["isolation_verified_at"] is not None
    assert output["isolation"]["target_verified_ips"] == ["127.0.0.1"]
    assert output["isolation"]["execution_node"] == "local-restricted"
    assert {item["evidence_id"] for item in output["evidence"]} == {r.evidence_id for r in records}

    events = db.query(TaskEvents).filter(TaskEvents.task_id == task.task_id).all()
    completed = [e for e in events if e.event_type == "execution_completed"]
    assert len(completed) == 1
    payload = completed[0].payload
    assert payload["isolation_evidence_passed"] is True
    assert payload["target_verified_ips"] == ["127.0.0.1"]
    assert sorted(payload["evidence_ids"]) == sorted(r.evidence_id for r in records)
    assert completed[0].evidence_ids


def test_execute_task_denied_when_target_pinning_drifted(db, superuser, http_target):
    task, _, target = _approved_task(db, superuser, http_target)
    target.verified_ips = ["10.0.0.9"]
    db.commit()

    with pytest.raises(PolicyDenied) as exc_info:
        execute_task(db, task, superuser)

    assert any("target_dns_pinned" in reason for reason in exc_info.value.result.reasons)
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0


def test_execute_task_denied_when_isolation_evidence_cleared(db, superuser, http_target):
    task, env, _ = _approved_task(db, superuser, http_target)
    env.isolation_evidence = None
    db.commit()

    with pytest.raises(PolicyDenied) as exc_info:
        execute_task(db, task, superuser)
    assert any("execution_isolation" in reason for reason in exc_info.value.result.reasons)
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0


def test_duplicate_execution_rejected_after_success(db, superuser, http_target):
    task, _, _ = _approved_task(db, superuser, http_target)
    first = execute_task(db, task, superuser)
    assert first.status == "executed"

    with pytest.raises(InvalidTaskState):
        execute_task(db, task, superuser)
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 1


class _StubRunner:
    metadata = RunnerMetadata(
        runner_key="web_security_runner",
        name="stub",
        version="0.0.0",
        purpose="pytest stub runner",
        category="web_security",
    )

    def __init__(self, exc):
        self._exc = exc

    def run(self, ctx):
        raise self._exc


def test_runner_exception_marks_task_failed_and_records_event(db, superuser, http_target, monkeypatch):
    task, _, _ = _approved_task(db, superuser, http_target)
    monkeypatch.setattr(
        "backend.services.executor.get_runner",
        lambda plugin_key: _StubRunner(RuntimeError("boom")),
    )

    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "failed"
    assert "RuntimeError" in execution.error
    assert task.status == "FAILED"
    assert db.query(EvidenceRecords).filter(EvidenceRecords.task_id == task.id).count() == 0
    events = db.query(TaskEvents).filter(TaskEvents.task_id == task.task_id).all()
    failed = [e for e in events if e.event_type == "execution_failed"]
    assert len(failed) == 1 and failed[0].status == "FAILED"


def test_runner_blocked_marks_task_blocked(db, superuser, http_target, monkeypatch):
    task, _, _ = _approved_task(db, superuser, http_target)
    monkeypatch.setattr(
        "backend.services.executor.get_runner",
        lambda plugin_key: _StubRunner(RunnerBlocked("目标已停用")),
    )

    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "blocked"
    assert task.status == "BLOCKED"
    events = db.query(TaskEvents).filter(TaskEvents.task_id == task.task_id).all()
    blocked = [e for e in events if e.event_type == "execution_blocked"]
    assert len(blocked) == 1 and blocked[0].status == "BLOCKED"


def test_real_request_timeout_marks_task_failed(db, superuser, slow_http_target):
    task, _, _ = _approved_task(db, superuser, slow_http_target)

    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "failed"
    assert "timeout" in (execution.error or "").lower()
    assert task.status == "FAILED"
    assert execution.output.get("requests_sent") == 0
