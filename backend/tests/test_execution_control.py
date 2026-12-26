"""TASK-EXECUTION-004 专项测试：硬取消 / 超时 / 三级预算（迁移 0035）

全部基于真实子进程（`proc_probe` 的 `sleep_probe` / `tree_probe`）+ 真实 HTTP 路由，
不 mock 执行结果、不改状态字段冒充取消：

1. 迁移 0035 的表 / 列 / 种子（另见 var/tmp/verify_0035_migration.py，此处只做结构断言）；
2. 运行中的真实子进程取消：PID 不再存活、状态 CANCELLED、事件与台账齐全；
3. 父子进程树取消：子进程一起退出（无孤儿）；
4. 超时：真实进程被终止、状态 TIMEOUT（不是 FAILED、也不是 CANCELLED）；
5. 重复取消幂等；已完成运行不能被标成取消成功；
6. 节点 / 运行 / 项目三级预算：耗尽拒绝新执行、阻止下游节点、跨项目隔离、重试不重置；
7. 角色与项目隔离：观察方不能取消、不能配预算；跨项目 404；
8. 预算消耗、事件、审计持久化；服务重启后的状态恢复（归还预留）。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.core.security import hash_password
from backend.db.models import (
    AttackTools,
    ExecutionBudgetUsage,
    ExecutionBudgets,
    ExecutionCancelRequests,
    ExecutionControlEvents,
    ExecutionProcesses,
    TestTasks,
    ToolExecutionRuns,
    Users,
)
from backend.services import execution_control as ec
from backend.services import process_control as pc
from backend.services import tool_run as tool_run_service
from backend.tests import factories

# ORM 模型不是测试类
for _model in (
    AttackTools,
    ExecutionBudgets,
    ExecutionBudgetUsage,
    ExecutionProcesses,
    ExecutionCancelRequests,
    ExecutionControlEvents,
    TestTasks,
    ToolExecutionRuns,
    Users,
):
    _model.__test__ = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, *, role: str = "observer") -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@exec004.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=False,
        is_active=True,
        role=role,
        permissions=[],
        date_joined=_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def world(db, superuser):
    project = factories.make_project(db, superuser)
    factories.grant_membership(db, project, superuser, "superadmin")
    env = factories.make_environment(db, project, superuser)
    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == "proc_probe"))
    assert tool is not None, "0035 迁移必须种下 proc_probe"
    tool.enabled = True
    tool.timeout_seconds = 120
    db.add(tool)
    db.commit()
    db.refresh(tool)
    return {"project": project, "env": env, "tool": tool, "superuser": superuser}


def _headers(client, superuser):
    return factories.auth_headers(superuser)


def _set_tool_timeout(db, tool, seconds: int, *, max_seconds: int | None = None) -> None:
    tool.timeout_seconds = seconds
    budget = dict(tool.resource_budget or {})
    budget["max_seconds"] = max_seconds if max_seconds is not None else seconds
    budget.setdefault("max_requests", 10)
    budget.setdefault("max_output_bytes", 65536)
    tool.resource_budget = budget
    db.add(tool)
    db.commit()


def _enqueue(db, world, params, *, actor=None):
    return tool_run_service.enqueue_run(
        db,
        world["tool"],
        environment=world["env"],
        target=None,
        project=world["project"],
        params=params,
        actor=actor or world["superuser"],
    )


def _wait(predicate, *, timeout: float = 30.0, interval: float = 0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return None


def _process_row(db, run_ref: str):
    db.rollback()
    return db.scalar(
        select(ExecutionProcesses)
        .where(ExecutionProcesses.target_ref == run_ref)
        .order_by(ExecutionProcesses.started_at.desc())
    )


def _dead(pid: int) -> bool:
    return not pc.pid_alive(pid)


def _run_status(db, run_ref: str) -> str:
    db.rollback()
    run = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run_ref))
    return run.status


def _cancel(client, headers, kind: str, ref: str, reason: str = "测试取消"):
    return client.post(
        "/api/v1/executions/cancel",
        headers=headers,
        json={"target_kind": kind, "target_ref": ref, "reason": reason},
    )


# ---------------------------------------------------------------------------
# 1. 迁移结构（0035 表与列真实存在）
# ---------------------------------------------------------------------------


def test_migration_0035_tables_and_seed(db):
    from sqlalchemy import inspect

    inspector = inspect(db.get_bind())
    tables = set(inspector.get_table_names())
    assert {
        "execution_budgets",
        "execution_budget_usage",
        "execution_processes",
        "execution_cancel_requests",
        "execution_control_events",
    } <= tables
    assert "budget_reservation" in {c["name"] for c in inspector.get_columns("tool_execution_runs")}
    assert "budget_reservation" in {c["name"] for c in inspector.get_columns("workflow_runs")}
    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == "proc_probe"))
    assert tool is not None and tool.lifecycle_state == "READY"


# ---------------------------------------------------------------------------
# 2. 排队阶段取消（没有进程要杀，直接收口）
# ---------------------------------------------------------------------------


def test_cancel_queued_run_marks_cancelled(client, db, world):
    headers = _headers(client, world["superuser"])
    run = ToolExecutionRuns(
        run_ref=tool_run_service.new_run_ref(),
        tool_pk=world["tool"].id,
        tool_key="proc_probe",
        status="QUEUED",
        params={"command": "sleep_probe", "seconds": 30},
        project_id=world["project"].id,
        created_at=_now(),
    )
    db.add(run)
    db.commit()

    resp = _cancel(client, headers, "tool_run", run.run_ref, "排队取消")
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["effective"] is True
    assert body["status"] == "CANCELLED"
    assert body["request"]["status"] == "APPLIED"

    db.rollback()
    fresh = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run.run_ref))
    assert fresh.status == "CANCELLED"
    assert fresh.finished_at is not None
    # 真的没有任何进程被启动
    assert db.scalar(
        select(ExecutionProcesses).where(ExecutionProcesses.target_ref == run.run_ref)
    ) is None


# ---------------------------------------------------------------------------
# 3. 运行中的真实子进程取消：PID 必须不再存活
# ---------------------------------------------------------------------------


def test_cancel_running_process_kills_pid(client, db, world):
    headers = _headers(client, world["superuser"])
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 60})

    row = _wait(lambda: _process_row(db, run.run_ref) if _process_row(db, run.run_ref) and _process_row(db, run.run_ref).pid else None)
    assert row is not None, "受监督进程应当被登记"
    pid = row.pid
    assert pc.pid_alive(pid), f"执行中 PID {pid} 应当存活"

    resp = _cancel(client, headers, "tool_run", run.run_ref, "运行中取消")
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["effective"] is True, body
    assert body["status"] == "CANCELLED"

    assert _wait(lambda: _dead(pid), timeout=10.0), f"取消后 PID {pid} 仍然存活（未真实终止）"
    db.rollback()
    fresh = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run.run_ref))
    assert fresh.status == "CANCELLED"
    proc_row = _process_row(db, run.run_ref)
    assert proc_row.kill_reason == pc.KILL_CANCEL
    assert proc_row.exited_at is not None

    types = {
        e.event_type
        for e in db.scalars(
            select(ExecutionControlEvents).where(ExecutionControlEvents.run_ref == run.run_ref)
        ).all()
    }
    assert ec.CANCEL_REQUESTED in types and ec.CANCEL_COMPLETED in types
    assert ec.PROC_TERMINATED in types and ec.PROC_EXIT in types


# ---------------------------------------------------------------------------
# 4. 父子进程树取消：子进程一起退出
# ---------------------------------------------------------------------------


def test_cancel_kills_child_process_too(client, db, world):
    headers = _headers(client, world["superuser"])
    run = _enqueue(db, world, {"command": "tree_probe", "seconds": 60, "child_seconds": 60})

    def _procs():
        row = _process_row(db, run.run_ref)
        if row is None or not row.pid:
            return None
        if not row.child_pids:
            return None
        return row

    row = _wait(_procs, timeout=20.0)
    assert row is not None, "父进程应拉起子进程并留下 child_pid"
    parent_pid, child_pids = row.pid, list(row.child_pids)
    assert child_pids, row.detail
    assert pc.pid_alive(parent_pid)
    assert any(pc.pid_alive(pid) for pid in child_pids), "子进程应真实存活"

    resp = _cancel(client, headers, "tool_run", run.run_ref, "树取消")
    assert resp.status_code == 202, resp.text
    assert resp.json()["effective"] is True

    def _all_dead() -> bool:
        return _dead(parent_pid) and all(_dead(pid) for pid in child_pids)

    assert _wait(_all_dead, timeout=15.0), f"仍有进程存活：parent={parent_pid} children={child_pids}"
    proc_row = _process_row(db, run.run_ref)
    assert proc_row.tree_killed is True
    assert _run_status(db, run.run_ref) == "CANCELLED"


# ---------------------------------------------------------------------------
# 5. 超时：真实进程被终止，状态是 TIMEOUT
# ---------------------------------------------------------------------------


def test_timeout_terminates_real_process(client, db, world):
    _set_tool_timeout(db, world["tool"], 2, max_seconds=2)
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 60})
    row = _wait(lambda: _process_row(db, run.run_ref) if (_process_row(db, run.run_ref) or None) and _process_row(db, run.run_ref).pid else None)
    assert row is not None
    pid = row.pid

    finished = tool_run_service.wait_for_run(run.run_ref, timeout=30.0)
    assert finished is not None, "超时后必须收口"
    assert finished.status == "TIMEOUT", finished.error
    assert _wait(lambda: _dead(pid), timeout=10.0), f"超时后 PID {pid} 仍存活"
    db.rollback()
    proc_row = _process_row(db, run.run_ref)
    assert proc_row.kill_reason == pc.KILL_TIMEOUT
    types = {
        e.event_type
        for e in db.scalars(
            select(ExecutionControlEvents).where(ExecutionControlEvents.run_ref == run.run_ref)
        ).all()
    }
    assert ec.EXEC_TIMEOUT in types


# ---------------------------------------------------------------------------
# 6. 幂等与终态保护
# ---------------------------------------------------------------------------


def test_repeat_cancel_is_idempotent(client, db, world):
    headers = _headers(client, world["superuser"])
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 60})
    assert _wait(lambda: (_process_row(db, run.run_ref) or None), timeout=20.0)

    first = _cancel(client, headers, "tool_run", run.run_ref)
    assert first.status_code == 202, first.text
    second = _cancel(client, headers, "tool_run", run.run_ref)
    assert second.status_code == 202, second.text
    assert second.json()["replay"] is True
    assert second.json()["request"]["request_ref"] == first.json()["request"]["request_ref"]
    db.rollback()
    count = len(
        db.scalars(
            select(ExecutionCancelRequests).where(
                ExecutionCancelRequests.target_ref == run.run_ref,
                ExecutionCancelRequests.target_kind == "tool_run",
            )
        ).all()
    )
    assert count == 1, "重复取消不能写出第二条取消请求"


def test_finished_run_cannot_be_cancelled(client, db, world):
    headers = _headers(client, world["superuser"])
    _set_tool_timeout(db, world["tool"], 30, max_seconds=30)
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 0.2})
    finished = tool_run_service.wait_for_run(run.run_ref, timeout=30.0)
    assert finished is not None and finished.status == "SUCCEEDED"

    resp = _cancel(client, headers, "tool_run", run.run_ref)
    assert resp.status_code == 409, resp.text
    db.rollback()
    assert _run_status(db, run.run_ref) == "SUCCEEDED", "已成功运行不能被改成取消"


# ---------------------------------------------------------------------------
# 7. 三级预算：耗尽即拒绝 / 阻止下游 / 跨项目隔离
# ---------------------------------------------------------------------------


def test_project_budget_rejects_new_run(client, db, world):
    headers = _headers(client, world["superuser"])
    ec.upsert_budget(
        db,
        scope_kind=ec.LEVEL_PROJECT,
        scope_ref=world["project"].id,
        limits={"max_runtime_ms": 1},
        project_id=world["project"].id,
        actor=world["superuser"],
    )
    run = ToolExecutionRuns(
        run_ref=tool_run_service.new_run_ref(),
        tool_pk=world["tool"].id,
        tool_key="proc_probe",
        status="QUEUED",
        params={"command": "sleep_probe", "seconds": 1},
        project_id=world["project"].id,
        created_at=_now(),
    )
    db.add(run)
    db.commit()
    # 直接把用量打满，模拟"额度已经用完"
    budget = ec.find_budget(db, ec.LEVEL_PROJECT, world["project"].id)
    usage = ec._usage_row(db, budget)
    usage.used_runtime_ms = 1
    db.add(usage)
    db.commit()

    resp = client.post(
        f"/api/v1/tools/proc_probe/runs",
        headers=headers,
        json={"project_id": world["project"].id, "environment_id": world["env"].environment_id,
              "params": {"command": "sleep_probe", "seconds": 1}},
    )
    assert resp.status_code == 409, resp.text
    assert "预算" in resp.text
    db.rollback()
    rejected = db.scalars(
        select(ExecutionControlEvents).where(ExecutionControlEvents.event_type == ec.BUDGET_REJECTED)
    ).all()
    assert rejected, "预算拒绝必须留事件"


def test_run_budget_blocks_downstream_workflow(client, db, world):
    headers = _headers(client, world["superuser"])
    graph = {
        "nodes": [
            {"key": "start", "type": "start"},
            {"key": "first", "type": "tool", "tool_key": "proc_probe",
             "params": {"command": "sleep_probe", "seconds": 1}, "timeout_seconds": 30},
            {"key": "second", "type": "tool", "tool_key": "proc_probe",
             "params": {"command": "sleep_probe", "seconds": 1}, "timeout_seconds": 30},
            {"key": "end", "type": "end"},
        ],
        "edges": [
            {"from": "start", "to": "first"},
            {"from": "first", "to": "second"},
            {"from": "second", "to": "end"},
        ],
    }
    created = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"project_id": world["project"].id, "name": "预算闸门", "graph": graph},
    )
    assert created.status_code == 201, created.text
    ref = created.json()["workflow_ref"]
    assert client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers).status_code == 200
    assert client.post(f"/api/v1/workflows/{ref}/publish", headers=headers).status_code == 200

    started = client.post(
        f"/api/v1/workflows/{ref}/runs",
        headers=headers,
        json={"environment_id": world["env"].environment_id},
    )
    assert started.status_code == 202, started.text
    run_ref = started.json()["run_ref"]

    # 运行级操作数预算改成 1：第二个节点必须被预算挡住
    budget = ec.find_budget(db, ec.LEVEL_RUN, run_ref)
    # create_run 已建好预算；在第一个节点跑起来之前把操作数上限收紧
    from backend.db.models import WorkflowRuns

    run = db.scalar(select(WorkflowRuns).where(WorkflowRuns.run_ref == run_ref))
    assert run is not None and budget is not None
    budget.limits = {**(budget.limits or {}), "max_operations": 1}
    db.add(budget)
    db.commit()

    deadline = time.monotonic() + 90
    last = None
    while time.monotonic() < deadline:
        resp = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers)
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in ("SUCCEEDED", "PARTIAL", "FAILED", "TIMEOUT", "CANCELLED"):
            break
        time.sleep(0.2)
    assert last is not None
    assert last["status"] in ("TIMEOUT", "PARTIAL", "FAILED"), last
    nodes = {n["node_key"]: n for n in last["nodes"]}
    assert nodes["second"]["status"] in ("SKIPPED", "PENDING"), nodes["second"]
    db.rollback()
    events = {
        e.event_type
        for e in db.scalars(
            select(ExecutionControlEvents).where(ExecutionControlEvents.run_ref == run_ref)
        ).all()
    }
    assert ec.BUDGET_CONSUMED in events


def test_node_budget_exhausted_stops_node(client, db, world):
    """节点级预算：节点自己声明的 max_runtime_ms 必须真的决定进程看门狗期限。"""
    headers = _headers(client, world["superuser"])
    graph = {
        "nodes": [
            {"key": "start", "type": "start"},
            {"key": "slow", "type": "tool", "tool_key": "proc_probe",
             "params": {"command": "sleep_probe", "seconds": 60}, "timeout_seconds": 60,
             "budget": {"max_runtime_ms": 1500}},
            {"key": "end", "type": "end"},
        ],
        "edges": [{"from": "start", "to": "slow"}, {"from": "slow", "to": "end"}],
    }
    created = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"project_id": world["project"].id, "name": "节点预算", "graph": graph},
    )
    assert created.status_code == 201, created.text
    ref = created.json()["workflow_ref"]
    assert client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers).status_code == 200
    assert client.post(f"/api/v1/workflows/{ref}/publish", headers=headers).status_code == 200
    started = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    )
    assert started.status_code == 202, started.text
    run_ref = started.json()["run_ref"]

    # 工作流节点的进程挂在子工具运行上：先拿到节点的 tool_run_ref，再查进程台账
    def _node_tool_run() -> str | None:
        resp = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers)
        if resp.status_code != 200:
            return None
        for node in resp.json().get("nodes") or []:
            if node.get("node_key") == "slow" and node.get("tool_run_ref"):
                return node["tool_run_ref"]
        return None

    tool_run_ref = _wait(_node_tool_run, timeout=20.0)
    assert tool_run_ref, "节点应当拉起子工具运行"
    row = _wait(
        lambda: _process_row(db, tool_run_ref)
        if (_process_row(db, tool_run_ref) or None) and _process_row(db, tool_run_ref).pid
        else None,
        timeout=20.0,
    )
    assert row is not None, "节点应当真实启动进程"
    pid = row.pid
    assert _wait(lambda: _dead(pid), timeout=20.0), f"节点预算到期后 PID {pid} 仍存活"

    last = None
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        resp = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers)
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in ("SUCCEEDED", "PARTIAL", "FAILED", "TIMEOUT", "CANCELLED"):
            break
        time.sleep(0.2)
    assert last["status"] == "TIMEOUT", last
    nodes = {n["node_key"]: n for n in last["nodes"]}
    assert nodes["slow"]["status"] == "TIMEOUT", nodes["slow"]
    assert nodes["end"]["status"] == "SKIPPED", nodes["end"]
    db.rollback()
    node_budget = ec.find_budget(db, ec.LEVEL_NODE, f"{run_ref}:slow")
    assert node_budget is not None
    usage = ec._usage_row(db, node_budget)
    assert int(usage.used_runtime_ms or 0) > 0
    assert usage.exhausted_at is not None or usage.used_runtime_ms >= 1000


def test_cancel_and_timeout_race_single_terminal(client, db, world):
    """取消与超时同时发生：进程只能死一次，终态只能有一个。"""
    headers = _headers(client, world["superuser"])
    _set_tool_timeout(db, world["tool"], 2, max_seconds=2)
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 60})
    assert _wait(lambda: (_process_row(db, run.run_ref) or None), timeout=20.0)
    pid = _process_row(db, run.run_ref).pid

    # 在超时看门狗（2s）临近到期时发起取消
    time.sleep(1.5)
    resp = _cancel(client, headers, "tool_run", run.run_ref, "与超时并发")
    assert resp.status_code in (202, 409), resp.text
    assert _wait(lambda: _dead(pid), timeout=15.0), f"PID {pid} 仍存活"

    finished = tool_run_service.wait_for_run(run.run_ref, timeout=30.0)
    assert finished is not None
    assert finished.status in ("CANCELLED", "TIMEOUT"), finished.status
    final = finished.status
    # 再等一会儿，确认不会有第二个线程把它改成别的终态
    time.sleep(1.5)
    assert _run_status(db, run.run_ref) == final
    db.rollback()
    proc_row = _process_row(db, run.run_ref)
    assert proc_row.kill_reason in (pc.KILL_CANCEL, pc.KILL_TIMEOUT)
    assert proc_row.exited_at is not None


def test_run_budget_not_reset_on_replay(client, db, world):
    """同一个 idempotency_key 重放不会新建运行、也不会重置运行级预算。"""
    headers = _headers(client, world["superuser"])
    graph = {
        "nodes": [
            {"key": "start", "type": "start"},
            {"key": "only", "type": "tool", "tool_key": "proc_probe",
             "params": {"command": "sleep_probe", "seconds": 1}, "timeout_seconds": 30},
            {"key": "end", "type": "end"},
        ],
        "edges": [{"from": "start", "to": "only"}, {"from": "only", "to": "end"}],
    }
    created = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"project_id": world["project"].id, "name": "幂等重放", "graph": graph},
    )
    assert created.status_code == 201, created.text
    ref = created.json()["workflow_ref"]
    assert client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers).status_code == 200
    assert client.post(f"/api/v1/workflows/{ref}/publish", headers=headers).status_code == 200
    body = {"environment_id": world["env"].environment_id, "idempotency_key": "exec004-replay-key"}
    first = client.post(f"/api/v1/workflows/{ref}/runs", headers=headers, json=body)
    assert first.status_code == 202, first.text
    run_ref = first.json()["run_ref"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        resp = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers)
        if resp.json()["status"] in ("SUCCEEDED", "PARTIAL", "FAILED", "TIMEOUT", "CANCELLED"):
            break
        time.sleep(0.2)
    db.rollback()
    budget = ec.find_budget(db, ec.LEVEL_RUN, run_ref)
    usage_before = ec._usage_row(db, budget)
    ops_before = int(usage_before.used_operations or 0)

    replay = client.post(f"/api/v1/workflows/{ref}/runs", headers=headers, json=body)
    assert replay.status_code in (200, 202), replay.text
    assert replay.json()["run_ref"] == run_ref, "同一 idempotency_key 必须复用同一运行"
    db.rollback()
    budgets = db.scalars(
        select(ExecutionBudgets).where(ExecutionBudgets.scope_ref == run_ref)
    ).all()
    assert len(budgets) == 1, "重放不能新建第二条运行级预算"
    usage_after = ec._usage_row(db, budgets[0])
    assert int(usage_after.used_operations or 0) == ops_before, "重放不能重置运行级用量"


def test_concurrent_runs_accumulate_project_budget(db, world, superuser):
    """并发运行在项目预算上累计消耗，不会各记一份、也不会漏记。"""
    ec.upsert_budget(
        db,
        scope_kind=ec.LEVEL_PROJECT,
        scope_ref=world["project"].id,
        limits={"max_operations": 2, "max_concurrent_runs": 2},
        project_id=world["project"].id,
        actor=superuser,
    )
    _set_tool_timeout(db, world["tool"], 30, max_seconds=30)
    first = _enqueue(db, world, {"command": "sleep_probe", "seconds": 1})
    second = _enqueue(db, world, {"command": "sleep_probe", "seconds": 1})
    for run in (first, second):
        done = tool_run_service.wait_for_run(run.run_ref, timeout=60.0)
        assert done is not None and done.status == "SUCCEEDED", (done.status, done.error)

    db.rollback()
    budget = ec.find_budget(db, ec.LEVEL_PROJECT, world["project"].id)
    usage = ec._usage_row(db, budget)
    assert int(usage.used_operations or 0) == 2, "两个运行必须累计记 2 次操作"
    assert int(usage.active_runs or 0) == 0, "结束后并发占用必须归还"
    assert int(usage.used_runtime_ms or 0) > 0

    # 额度用尽后第三次必须被拒绝（不会因为并发/缓存漏扣）
    with pytest.raises(Exception) as exc:
        _enqueue(db, world, {"command": "sleep_probe", "seconds": 1})
    assert "预算" in str(exc.value)


def test_project_budget_isolated_between_projects(db, world, superuser):
    other = factories.make_project(db, superuser)
    ec.upsert_budget(
        db,
        scope_kind=ec.LEVEL_PROJECT,
        scope_ref=world["project"].id,
        limits={"max_operations": 1},
        project_id=world["project"].id,
        actor=superuser,
    )
    budget = ec.find_budget(db, ec.LEVEL_PROJECT, world["project"].id)
    usage = ec._usage_row(db, budget)
    usage.used_operations = 1
    db.add(usage)
    db.commit()
    # A 项目额度已满，B 项目不应该受影响
    remaining_a = ec.remaining_budget(db, run_ref="TRUN-A", project_id=world["project"].id)
    remaining_b = ec.remaining_budget(db, run_ref="TRUN-B", project_id=other.id)
    assert remaining_a["metrics"].get(ec.METRIC_OPERATIONS) == 0
    assert ec.METRIC_OPERATIONS not in remaining_b["metrics"]


# ---------------------------------------------------------------------------
# 8. 权限与项目隔离
# ---------------------------------------------------------------------------


def test_observer_cannot_cancel_and_cannot_set_budget(client, db, world):
    observer = _user(db, "exec004-observer")
    factories.grant_membership(db, world["project"], observer, "observer")
    headers = factories.auth_headers(observer)

    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 30})
    assert _wait(lambda: (_process_row(db, run.run_ref) or None), timeout=20.0)
    resp = _cancel(client, headers, "tool_run", run.run_ref)
    assert resp.status_code in (403, 404), resp.text
    assert _run_status(db, run.run_ref) in ("RUNNING", "SUCCEEDED", "CANCELLED")
    # 收尾：用管理员取消，避免留下长跑进程
    _cancel(client, _headers(client, world["superuser"]), "tool_run", run.run_ref)

    budget_resp = client.put(
        "/api/v1/executions/budgets",
        headers=headers,
        json={"scope_kind": "project", "scope_ref": world["project"].id, "limits": {"max_runtime_ms": 1000}},
    )
    assert budget_resp.status_code == 403, budget_resp.text


def test_cross_project_cancel_returns_404(client, db, world, superuser):
    other = factories.make_project(db, superuser)
    stranger = _user(db, "exec004-other")
    factories.grant_membership(db, other, stranger, "redteam")
    headers = factories.auth_headers(stranger)

    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 30})
    assert _wait(lambda: (_process_row(db, run.run_ref) or None), timeout=20.0)
    resp = _cancel(client, headers, "tool_run", run.run_ref)
    assert resp.status_code == 404, resp.text
    _cancel(client, _headers(client, world["superuser"]), "tool_run", run.run_ref)


# ---------------------------------------------------------------------------
# 9. 预算消耗持久化 + 事件
# ---------------------------------------------------------------------------


def test_budget_consumption_persisted(db, world, superuser):
    _set_tool_timeout(db, world["tool"], 10, max_seconds=10)
    run = _enqueue(db, world, {"command": "sleep_probe", "seconds": 0.3})
    finished = tool_run_service.wait_for_run(run.run_ref, timeout=30.0)
    assert finished is not None and finished.status == "SUCCEEDED", getattr(finished, "error", None)
    budget = ec.find_budget(db, ec.LEVEL_RUN, run.run_ref)
    assert budget is not None
    usage = ec._usage_row(db, budget)
    assert int(usage.used_runtime_ms or 0) > 0, "运行级预算必须按实际耗时记账"
    assert int(usage.used_operations or 0) >= 1
    db.rollback()
    run_row = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run.run_ref))
    assert not run_row.budget_reservation, "结算后必须清空预留，不能永久占额度"
    events = db.scalars(
        select(ExecutionControlEvents).where(
            ExecutionControlEvents.run_ref == run.run_ref,
            ExecutionControlEvents.event_type == ec.BUDGET_CONSUMED,
        )
    ).all()
    assert events


# ---------------------------------------------------------------------------
# 10. 服务重启恢复：中断的执行收口并归还预留
# ---------------------------------------------------------------------------


def test_recover_interrupted_releases_reservation(db, world, superuser):
    run = ToolExecutionRuns(
        run_ref=tool_run_service.new_run_ref(),
        tool_pk=world["tool"].id,
        tool_key="proc_probe",
        status="RUNNING",
        params={"command": "sleep_probe", "seconds": 30},
        project_id=world["project"].id,
        started_at=_now(),
        created_at=_now(),
    )
    db.add(run)
    db.commit()
    ec.ensure_run_budget(db, run_ref=run.run_ref, project_id=world["project"].id, actor=superuser)
    reservation = ec.reserve_budget(
        db,
        run_ref=run.run_ref,
        project_id=world["project"].id,
        requested={ec.METRIC_OPERATIONS: 1},
        runs_delta=1,
        actor=superuser,
    )
    run.budget_reservation = ec.dump_reservation(reservation)
    db.add(run)
    db.commit()
    budget = ec.find_budget(db, ec.LEVEL_RUN, run.run_ref)
    usage = ec._usage_row(db, budget)
    db.refresh(usage)
    assert int(usage.reserved_operations or 0) == 1

    stats = ec.recover_interrupted(db)
    assert stats["tool_runs"] >= 1
    db.rollback()
    fresh = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run.run_ref))
    assert fresh.status == "FAILED"
    assert "重启" in (fresh.error or "")
    assert not fresh.budget_reservation
    usage = ec._usage_row(db, budget)
    db.refresh(usage)
    assert int(usage.reserved_operations or 0) == 0, "重启恢复必须归还预留额度"
    affected = db.scalars(
        select(ExecutionControlEvents).where(
            ExecutionControlEvents.run_ref == run.run_ref,
            ExecutionControlEvents.event_type == "execution.recovered",
        )
    ).all()
    assert affected


# ---------------------------------------------------------------------------
# 11. 重试不能绕过预算（真实执行路径：失败一次 = 真实消耗一次额度）
# ---------------------------------------------------------------------------


def test_retry_cannot_bypass_project_budget(client, db, world):
    """失败的运行同样消耗"操作"额度：反复失败重试无法绕过项目预算。"""
    headers = _headers(client, world["superuser"])
    ec.upsert_budget(
        db,
        scope_kind=ec.LEVEL_PROJECT,
        scope_ref=world["project"].id,
        limits={"max_operations": 2, "max_concurrent_runs": 4},
        project_id=world["project"].id,
        actor=world["superuser"],
    )
    _set_tool_timeout(db, world["tool"], 20, max_seconds=20)
    bad_params = {"command": "sleep_probe", "seconds": 100000}  # 超出可信命令允许范围 → 真实执行失败

    for attempt in (1, 2):
        run = _enqueue(db, world, bad_params)
        done = tool_run_service.wait_for_run(run.run_ref, timeout=60.0)
        # 参数越界在适配器里被拦截（不是预算拦截）：真实尝试过、必须照样记 1 次操作额度
        assert done is not None and done.status in ("FAILED", "BLOCKED"), (
            attempt, getattr(done, "status", None), getattr(done, "error", None)
        )
        assert "预算" not in (done.error or ""), "这次失败不能是预算拒绝（否则测不到重试消耗）"
        db.rollback()
        budget = ec.find_budget(db, ec.LEVEL_PROJECT, world["project"].id)
        usage = ec._usage_row(db, budget)
        db.refresh(usage)
        assert int(usage.used_operations or 0) == attempt, (
            f"第 {attempt} 次失败必须真实消耗 1 次操作额度，实际 {usage.used_operations}"
        )
        assert int(usage.active_runs or 0) == 0, "失败结束必须归还并发占用"

    # 第 3 次（"重试"）必须被后端执行入口拒绝，而不是靠前端数字
    before = db.scalar(
        select(ToolExecutionRuns).where(ToolExecutionRuns.project_id == world["project"].id).order_by(None)
    )
    assert before is not None
    with pytest.raises(tool_run_service.ToolRunBlocked) as exc:
        _enqueue(db, world, {"command": "sleep_probe", "seconds": 1})
    assert "预算" in str(exc.value)
    db.rollback()
    rejected = db.scalars(
        select(ExecutionControlEvents).where(
            ExecutionControlEvents.event_type == ec.BUDGET_REJECTED,
            ExecutionControlEvents.project_id == world["project"].id,
        )
    ).all()
    assert rejected, "预算拒绝必须留下 execution.budget.rejected 事件"
    assert any("operations" in str(item.detail or "") for item in rejected)
    # 被拒绝的这次不能留下"已启动"的运行
    db.rollback()
    running = db.scalars(
        select(ToolExecutionRuns).where(
            ToolExecutionRuns.project_id == world["project"].id,
            ToolExecutionRuns.status.in_(("QUEUED", "RUNNING")),
        )
    ).all()
    assert running == [], f"预算不足不得留下排队/运行中的任务：{running}"


# ---------------------------------------------------------------------------
# 12. 服务异常退出：宿主进程被杀后不留孤儿，重启恢复收口
# ---------------------------------------------------------------------------


def test_crash_kills_orphans_and_recovers(db, world, superuser):
    """真实狂奔：独立进程执行 → 被强杀 → 后代进程必须一起死 → 恢复收口。"""
    repo_root = Path(__file__).resolve().parents[2]
    run = ToolExecutionRuns(
        run_ref=tool_run_service.new_run_ref(),
        tool_pk=world["tool"].id,
        tool_key="proc_probe",
        status="QUEUED",
        params={"command": "tree_probe", "seconds": 120, "child_seconds": 120},
        project_id=world["project"].id,
        created_at=_now(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    ec.ensure_run_budget(db, run_ref=run.run_ref, project_id=world["project"].id, actor=superuser)
    reservation = ec.reserve_budget(
        db,
        run_ref=run.run_ref,
        project_id=world["project"].id,
        requested={ec.METRIC_OPERATIONS: 1},
        runs_delta=1,
        actor=superuser,
    )
    run.budget_reservation = ec.dump_reservation(reservation)
    db.add(run)
    db.commit()
    run_id = run.id
    run_ref = run.run_ref

    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root)
    env["DATABASE_URL"] = os.environ["DATABASE_URL"]
    env["EVIDENCE_STORAGE_PATH"] = os.environ["EVIDENCE_STORAGE_PATH"]
    env["ENVIRONMENT"] = "test"
    env["SECRET_KEY"] = os.environ["SECRET_KEY"]
    child = subprocess.Popen(
        [sys.executable, "-m", "backend.tests.exec_crash_child", run_id],
        cwd=str(repo_root),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        row = _wait(lambda: _process_row(db, run_ref), timeout=60.0)
        assert row is not None, "子进程必须真的起了受监督进程"
        host_pid = row.pid
        assert pc.pid_alive(host_pid), "受监督进程必须真实存活"
        assert pc.pid_alive(child.pid)

        # 模拟服务异常退出：直接杀宿主 Python 进程（不经过产品取消链路）
        child.kill()
        child.wait(timeout=30)
        ended = _wait(lambda: not pc.pid_alive(host_pid), timeout=30.0)
        assert ended, f"Job Object 随宿主进程关闭后必须杀掉后代进程，但 PID {host_pid} 仍存活"

        db.rollback()
        crashed = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run_ref))
        assert crashed.status in ("RUNNING", "QUEUED"), "崩溃现场应保持非终态，交给恢复流程收口"
        stats = ec.recover_interrupted(db)
        assert stats["tool_runs"] >= 1
        db.rollback()
        fresh = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run_ref))
        assert fresh.status == "FAILED" and "重启" in (fresh.error or "")
        assert not fresh.budget_reservation
        events = db.scalars(
            select(ExecutionControlEvents).where(
                ExecutionControlEvents.run_ref == run_ref,
                ExecutionControlEvents.event_type == "execution.recovered",
            )
        ).all()
        assert events
        budget = ec.find_budget(db, ec.LEVEL_RUN, run_ref)
        usage = ec._usage_row(db, budget)
        db.refresh(usage)
        assert int(usage.reserved_operations or 0) == 0
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=30)

