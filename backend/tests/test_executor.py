"""执行器纵深防御与执行编排测试"""

import pytest

from backend.db.models import EvidenceRecords, TaskEvents, TaskExecutions
from backend.db.models import TestEnvironments as EnvModel
from backend.services.evidence_service import verify_evidence_record
from backend.services.executor import InvalidTaskState, PolicyDenied, execute_task
from backend.services.runners import RunnerBlocked, RunnerContext
from backend.services.runners.web_security import WebSecurityRunner
from backend.tests.factories import (
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_target,
    make_task,
)


def _approved_task(db, owner, http_target, **task_kwargs):
    project = make_project(db, owner)
    env = make_environment(db, project, owner)
    target = make_target(db, env, owner, port=http_target["port"])
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    kwargs = {"status": "APPROVED", "approved": True}
    kwargs.update(task_kwargs)
    return make_task(db, project, env, scenario, tool, target, owner, **kwargs)


def _context(db, owner, http_target, *, env_verified=True, target_enabled=True, network_cidr="127.0.0.0/8"):
    project = make_project(db, owner)
    env = make_environment(db, project, owner, verified=env_verified, network_cidr=network_cidr)
    target = make_target(db, env, owner, port=http_target["port"], enabled=target_enabled)
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    task = make_task(db, project, env, scenario, tool, target, owner)
    ctx = RunnerContext(
        task=task,
        environment=env,
        target=target,
        scenario=scenario,
        tool=tool,
        operator_id=owner.id,
        timeout_seconds=3,
        max_requests=5,
        max_file_bytes=4096,
    )
    return task, ctx


def test_runner_guard_blocks_unverified_environment(db, superuser, http_target):
    _, ctx = _context(db, superuser, http_target, env_verified=False)
    with pytest.raises(RunnerBlocked):
        WebSecurityRunner().run(ctx)


def test_runner_guard_blocks_disabled_target(db, superuser, http_target):
    _, ctx = _context(db, superuser, http_target, target_enabled=False)
    with pytest.raises(RunnerBlocked):
        WebSecurityRunner().run(ctx)


def test_runner_guard_blocks_target_outside_scope(db, superuser, http_target):
    _, ctx = _context(db, superuser, http_target, network_cidr="10.0.0.0/8")
    with pytest.raises(RunnerBlocked):
        WebSecurityRunner().run(ctx)


def test_execute_task_runs_runner_writes_evidence_and_events(db, superuser, http_target):
    task = _approved_task(db, superuser, http_target)
    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "executed"
    assert execution.runner_key == "web_security_runner"
    assert execution.attempt_number == 1
    assert task.status == "EXECUTED"
    assert task.started_at is not None and task.completed_at is not None
    assert execution.output["requests_sent"] == 1
    assert execution.output["cleanup"]["status"] == "completed"
    assert execution.output["policy_evaluation_id"].startswith("POL-")

    records = db.query(EvidenceRecords).filter(EvidenceRecords.task_id == task.id).all()
    assert len(records) == 2
    for record in records:
        verification = verify_evidence_record(record)
        assert verification["match"] is True
        assert verification["status"] == "verified"
        assert record.hash_verification_status == "verified"

    events = db.query(TaskEvents).filter(TaskEvents.task_id == task.task_id).all()
    statuses = {e.status for e in events}
    assert {"ATTEMPTED", "EXECUTED"} <= statuses
    completed = [e for e in events if e.event_type == "execution_completed"]
    assert len(completed) == 1
    assert completed[0].evidence_ids
    assert len(completed[0].evidence_ids) == 2


def test_execute_task_denied_when_environment_deactivated(db, superuser, http_target):
    task = _approved_task(db, superuser, http_target)
    env = db.get(EnvModel, task.environment_id)
    env.status = "disabled"
    env.isolation_verified = False
    db.commit()

    with pytest.raises(PolicyDenied) as exc_info:
        execute_task(db, task, superuser)

    assert any("environment_active" in reason for reason in exc_info.value.result.reasons)
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0


def test_execute_task_rejects_non_approved_status(db, superuser, http_target):
    task = _approved_task(db, superuser, http_target)
    task.status = "PLANNED"
    db.commit()

    with pytest.raises(InvalidTaskState):
        execute_task(db, task, superuser)
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0
