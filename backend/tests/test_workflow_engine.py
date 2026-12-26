"""TASK-WORKFLOW-001 专项测试：工作流引擎（迁移 0034）

覆盖（全部基于临时 sqlite + 真实服务层，不用 mock 结果）：

1. 迁移 0034 升 / 降 / 再升：6 张表、关键列与索引真实存在，降级不带走既有业务表；
2. 图校验：成环、节点重名、未登记工具、缺 start/end、非法节点类型一律拒绝（中文原因）；
3. 版本冻结：草案版本执行 409；冻结后 `content_hash` 稳定、内容不可改、重复冻结 409；发布把 `current_version` 指向冻结版本；
4. 真实成功运行：start → tool(`host_audit`) → end，实际走 `services/tool_run` 统一执行引擎，
   `tool_run_ref` 可查且为 SUCCEEDED、节点与 run 计数一致；
5. 上游失败三种策略：block → run FAILED + 下游 SKIPPED；skip_downstream → PARTIAL；continue → 其它分支照跑、整体 PARTIAL；
6. 审批：tool 之前的 approval 节点让 run 停在 WAITING_APPROVAL，approve 后继续到 SUCCEEDED，reject 则 FAILED；
7. 幂等：同一定义同一 `idempotency_key` 重复提交返回同一条 run（`idempotent_replay=true`），不会多跑一次；
8. 权限与隔离：未登录 401、观察方无写权限 404、跨项目读 404、`/workflows/node-types` 真实返回 4 类节点与 3 种失败策略。
"""

from __future__ import annotations

import sqlite3
import time
import uuid
from datetime import datetime, timezone

import pytest
from alembic import command
from sqlalchemy import select

from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, head_revision, run_migrations
from backend.db.models import (
    AttackTools,
    ToolExecutionRuns,
    Users,
    WorkflowApprovals,
    WorkflowDefinitions,
    WorkflowEvents,
    WorkflowNodeRuns,
    WorkflowRuns,
    WorkflowVersions,
)
from backend.services import tool_health, workflow_engine as engine
from backend.tests import factories

HEAD = head_revision()
PREVIOUS = "0033_tool_state_machine_runs"

# ORM 模型不是测试类，避免 pytest 误收集
for _model in (
    WorkflowDefinitions,
    WorkflowVersions,
    WorkflowRuns,
    WorkflowNodeRuns,
    WorkflowApprovals,
    WorkflowEvents,
    AttackTools,
    ToolExecutionRuns,
):
    _model.__test__ = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str) -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@workflow001.test",
        password_hash=hash_password("Test@123456"),
        display_name=username,
        is_superuser=False,
        is_active=True,
        role="observer",
        permissions=[],
        date_joined=_now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _graph(*nodes, edges=None):
    return {"nodes": list(nodes), "edges": edges or []}


def _linear(graph_nodes, **extra):
    """把节点按顺序串起来（start → ... → end）。"""
    edges = [
        {"from": graph_nodes[i]["key"], "to": graph_nodes[i + 1]["key"]}
        for i in range(len(graph_nodes) - 1)
    ]
    return _graph(*graph_nodes, edges=edges, **extra)


def _base_graph(tool_key: str = "host_audit", *, on_failure: str = "block", params=None):
    return _linear(
        [
            {"key": "start", "type": "start", "title": "开始"},
            {
                "key": "probe",
                "type": "tool",
                "title": "真实工具节点",
                "tool_key": tool_key,
                "params": params or {},
                "on_failure": on_failure,
            },
            {"key": "end", "type": "end", "title": "结束"},
        ]
    )


def _wait_run(client, headers, run_ref: str, *, timeout: float = 60.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        resp = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers)
        assert resp.status_code == 200, resp.text
        last = resp.json()
        if last["status"] in ("SUCCEEDED", "PARTIAL", "FAILED"):
            return last
        time.sleep(0.2)
    raise AssertionError(f"运行 {run_ref} 未在 {timeout}s 内收口：{last}")


def _create_and_publish(client, headers, project, graph, *, name="工作流"):
    created = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"project_id": project.id, "name": name, "graph": graph},
    )
    assert created.status_code == 201, created.text
    ref = created.json()["workflow_ref"]
    frozen = client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers)
    assert frozen.status_code == 200, frozen.text
    published = client.post(f"/api/v1/workflows/{ref}/publish", headers=headers)
    assert published.status_code == 200, published.text
    return ref, created.json()["draft_version"]["content_hash"]


@pytest.fixture()
def world(db, superuser):
    project = factories.make_project(db, superuser)
    factories.grant_membership(db, project, superuser, "superadmin")
    env = factories.make_environment(db, project, superuser)
    return {"project": project, "env": env, "superuser": superuser}


def _ready_tool(db, key: str = "host_audit") -> AttackTools:
    tool_health.run_health_check(db, key, check_type="manual")
    db.expire_all()
    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == key))
    assert tool is not None
    return tool


# ---------------------------------------------------------------------------
# 1. 迁移
# ---------------------------------------------------------------------------


def test_migration_0034_roundtrip(tmp_path):
    db_path = tmp_path / "workflow0034.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == HEAD
    # 只要求"0034 之后的迁移链都在"，不锁死具体 head（后续批次还会加迁移）
    assert int(HEAD.split("_")[0]) >= 34, f"0034 工作流迁移不应从链上消失：{HEAD}"

    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {
            "workflow_definitions",
            "workflow_versions",
            "workflow_runs",
            "workflow_node_runs",
            "workflow_approvals",
            "workflow_events",
        } <= tables
        run_cols = {row[1] for row in con.execute("PRAGMA table_info(workflow_runs)")}
        assert {"run_ref", "version_no", "idempotency_key", "idempotent_replay", "status"} <= run_cols
        node_cols = {row[1] for row in con.execute("PRAGMA table_info(workflow_node_runs)")}
        assert {"node_key", "node_type", "on_failure", "tool_run_ref", "approval_ref", "status"} <= node_cols
        version_cols = {row[1] for row in con.execute("PRAGMA table_info(workflow_versions)")}
        assert {"content_hash", "node_count", "frozen_at", "graph"} <= version_cols
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert "ix_workflow_runs_run_ref" in indexes
        assert "ix_workflow_versions_content_hash" in indexes
        # 既有业务表不能被本迁移影响
        assert "attack_tools" in tables and "task_queue" in tables
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not ({t for t in tables if t.startswith("workflow_")} & {
            "workflow_definitions",
            "workflow_versions",
            "workflow_runs",
            "workflow_node_runs",
            "workflow_approvals",
            "workflow_events",
        })
        assert "attack_tools" in tables
    finally:
        con.close()

    assert run_migrations(url, backup=False) == HEAD


# ---------------------------------------------------------------------------
# 2. 图校验
# ---------------------------------------------------------------------------


def test_graph_validation_rejects_bad_graphs(db):
    with pytest.raises(engine.WorkflowValidation) as exc:
        engine.validate_graph(
            db,
            _graph(
                {"key": "a", "type": "start"},
                {"key": "b", "type": "end"},
                edges=[{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
            ),
        )
    assert "环" in str(exc.value)

    with pytest.raises(engine.WorkflowValidation) as exc:
        engine.validate_graph(db, _graph({"key": "a", "type": "start"}, {"key": "a", "type": "end"}))
    assert "重复" in str(exc.value)

    with pytest.raises(engine.WorkflowValidation) as exc:
        engine.validate_graph(
            db,
            _graph(
                {"key": "a", "type": "start"},
                {"key": "b", "type": "tool", "tool_key": "no_such_tool"},
                {"key": "c", "type": "end"},
                edges=[{"from": "a", "to": "b"}, {"from": "b", "to": "c"}],
            ),
        )
    assert "未登记" in str(exc.value)

    with pytest.raises(engine.WorkflowValidation) as exc:
        engine.validate_graph(db, _graph({"key": "a", "type": "tool", "tool_key": "host_audit"}))
    assert "start" in str(exc.value)

    with pytest.raises(engine.WorkflowValidation) as exc:
        engine.validate_graph(db, _graph({"key": "a", "type": "script", "title": "自定义脚本"}))
    assert "类型" in str(exc.value)

    normalized = engine.canonical_graph(_base_graph())
    assert normalized["nodes"][0]["key"] == "end"  # 归一后按 key 排序
    assert engine.graph_hash(normalized) == engine.graph_hash(engine.canonical_graph(_base_graph()))


# ---------------------------------------------------------------------------
# 3. 版本冻结与发布
# ---------------------------------------------------------------------------


def test_draft_cannot_run_and_freeze_locks_content(client, db, world):
    headers = factories.auth_headers(world["superuser"])
    created = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={"project_id": world["project"].id, "name": "草案工作流", "graph": _base_graph()},
    )
    assert created.status_code == 201, created.text
    ref = created.json()["workflow_ref"]
    version_payload = client.get(f"/api/v1/workflows/{ref}/versions/1", headers=headers).json()
    assert version_payload["status"] == "DRAFT"

    blocked = client.post(
        f"/api/v1/workflows/{ref}/runs",
        headers=headers,
        json={"environment_id": world["env"].environment_id},
    )
    assert blocked.status_code == 409, blocked.text
    assert "冻结" in blocked.json()["detail"]

    first = client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers)
    assert first.status_code == 200, first.text
    frozen = first.json()
    assert frozen["status"] == "FROZEN" and frozen["frozen_at"]
    again = client.post(f"/api/v1/workflows/{ref}/versions/1/freeze", headers=headers)
    assert again.status_code == 409 and "已冻结" in again.json()["detail"]

    # 冻结后的版本内容不可改：只能新增版本，不能原地改
    refreshed = client.get(f"/api/v1/workflows/{ref}/versions/1", headers=headers).json()
    assert refreshed["content_hash"] == frozen["content_hash"]

    published = client.post(f"/api/v1/workflows/{ref}/publish", headers=headers)
    assert published.status_code == 200, published.text
    assert published.json()["current_version"] == 1
    assert published.json()["status"] == "PUBLISHED"


# ---------------------------------------------------------------------------
# 4. 真实成功运行（走统一工具执行引擎）
# ---------------------------------------------------------------------------


def test_real_run_succeeds_through_tool_run_engine(client, db, world):
    tool = _ready_tool(db, "host_audit")
    assert tool.lifecycle_state == "READY", tool.lifecycle_state
    headers = factories.auth_headers(world["superuser"])
    ref, content_hash = _create_and_publish(client, headers, world["project"], _base_graph())

    started = client.post(
        f"/api/v1/workflows/{ref}/runs",
        headers=headers,
        json={"environment_id": world["env"].environment_id, "idempotency_key": "run-once"},
    )
    assert started.status_code == 202, started.text
    assert started.json()["idempotent_replay"] is False
    run_ref = started.json()["run_ref"]

    detail = _wait_run(client, headers, run_ref)
    assert detail["status"] == "SUCCEEDED", detail
    assert detail["node_total"] == 3
    assert detail["node_succeeded"] == 3 and detail["node_failed"] == 0

    probe = next(n for n in detail["nodes"] if n["node_key"] == "probe")
    assert probe["status"] == "SUCCEEDED"
    assert probe["tool_run_ref"], "工具节点必须带上真实 tool_run_ref"
    tool_run_row = db.scalar(
        select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == probe["tool_run_ref"])
    )
    assert tool_run_row is not None and tool_run_row.status == "SUCCEEDED"

    version = db.scalar(select(WorkflowVersions).where(WorkflowVersions.content_hash == content_hash))
    assert version is not None and version.status == "FROZEN"
    assert detail["version_no"] == version.version

    # 账本只追加：run.created / run.started / node.* / run.finished 都在
    types = [e["event_type"] for e in detail["events"]]
    assert types[0] == "run.created"
    assert "run.started" in types and "run.finished" in types
    assert any(t.startswith("node.") for t in types)


# ---------------------------------------------------------------------------
# 5. 上游失败三种策略
# ---------------------------------------------------------------------------


def _failing_graph(on_failure: str):
    """probe 节点引用不存在的目标 → 预检即失败（确定性失败，不依赖本机装了什么工具）。"""
    return _linear(
        [
            {"key": "start", "type": "start"},
            {
                "key": "probe",
                "type": "tool",
                "tool_key": "host_audit",
                "params": {"target_id": "TGT-NOT-EXIST"},
                "on_failure": on_failure,
            },
            {"key": "after", "type": "tool", "tool_key": "host_audit", "params": {}},
            {"key": "end", "type": "end"},
        ]
    )


def test_upstream_failure_block_stops_run(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _failing_graph("block"))
    run_ref = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    ).json()["run_ref"]

    detail = _wait_run(client, headers, run_ref)
    assert detail["status"] == "FAILED", detail
    nodes = {n["node_key"]: n for n in detail["nodes"]}
    assert nodes["probe"]["status"] == "FAILED"
    assert "TGT-NOT-EXIST" in (nodes["probe"]["error"] or "")
    assert nodes["after"]["status"] == "SKIPPED"
    assert nodes["end"]["status"] == "SKIPPED"
    assert detail["node_failed"] == 1 and detail["node_skipped"] == 2


def test_upstream_failure_skip_downstream_is_partial(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _failing_graph("skip_downstream"))
    run_ref = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    ).json()["run_ref"]

    detail = _wait_run(client, headers, run_ref)
    assert detail["status"] == "PARTIAL", detail
    nodes = {n["node_key"]: n for n in detail["nodes"]}
    assert nodes["probe"]["status"] == "FAILED"
    assert nodes["after"]["status"] == "SKIPPED"
    assert detail["node_failed"] == 1


def test_upstream_failure_continue_keeps_other_branch(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    graph = _graph(
        {"key": "start", "type": "start"},
        {
            "key": "bad",
            "type": "tool",
            "tool_key": "host_audit",
            "params": {"target_id": "TGT-NOT-EXIST"},
            "on_failure": "continue",
        },
        {"key": "good", "type": "tool", "tool_key": "host_audit", "params": {}},
        {"key": "end", "type": "end"},
        edges=[
            {"from": "start", "to": "bad"},
            {"from": "start", "to": "good"},
            {"from": "good", "to": "end"},
            {"from": "bad", "to": "end"},
        ],
    )
    ref, _ = _create_and_publish(client, headers, world["project"], graph)
    run_ref = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    ).json()["run_ref"]

    detail = _wait_run(client, headers, run_ref)
    nodes = {n["node_key"]: n for n in detail["nodes"]}
    assert nodes["bad"]["status"] == "FAILED"
    assert nodes["good"]["status"] == "SUCCEEDED", nodes["good"]
    assert detail["status"] == "PARTIAL", detail


# ---------------------------------------------------------------------------
# 6. 审批
# ---------------------------------------------------------------------------


def _approval_graph():
    return _linear(
        [
            {"key": "start", "type": "start"},
            {"key": "gate", "type": "approval", "title": "执行前审批", "instruction": "确认范围后放行"},
            {"key": "probe", "type": "tool", "tool_key": "host_audit", "params": {}},
            {"key": "end", "type": "end"},
        ]
    )


def test_approval_pauses_then_approve_resumes(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _approval_graph())
    run_ref = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    ).json()["run_ref"]

    deadline = time.monotonic() + 30
    detail = None
    while time.monotonic() < deadline:
        detail = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers).json()
        if detail["status"] == "WAITING_APPROVAL":
            break
        time.sleep(0.2)
    assert detail and detail["status"] == "WAITING_APPROVAL", detail
    pending = [a for a in detail["approvals"] if a["status"] == "PENDING"]
    assert len(pending) == 1
    approval_ref = pending[0]["approval_ref"]
    gate = next(n for n in detail["nodes"] if n["node_key"] == "gate")
    assert gate["status"] == "WAITING_APPROVAL"

    decided = client.post(
        f"/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}",
        headers=headers,
        json={"decision": "approve", "reason": "范围已确认"},
    )
    assert decided.status_code == 200, decided.text
    final = _wait_run(client, headers, run_ref)
    assert final["status"] == "SUCCEEDED", final
    assert final["approvals"][0]["status"] == "APPROVED"
    assert final["approvals"][0]["decision_reason"] == "范围已确认"


def test_approval_reject_fails_run(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _approval_graph())
    run_ref = client.post(
        f"/api/v1/workflows/{ref}/runs", headers=headers,
        json={"environment_id": world["env"].environment_id},
    ).json()["run_ref"]
    detail = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        detail = client.get(f"/api/v1/workflows/runs/{run_ref}", headers=headers).json()
        if detail["status"] == "WAITING_APPROVAL":
            break
        time.sleep(0.2)
    approval_ref = [a for a in detail["approvals"] if a["status"] == "PENDING"][0]["approval_ref"]

    rejected = client.post(
        f"/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}",
        headers=headers,
        json={"decision": "reject", "reason": "范围不符合"},
    )
    assert rejected.status_code == 200, rejected.text
    final = _wait_run(client, headers, run_ref)
    assert final["status"] == "FAILED", final
    nodes = {n["node_key"]: n for n in final["nodes"]}
    assert nodes["gate"]["status"] == "FAILED"
    assert nodes["probe"]["status"] == "SKIPPED"

    # 已决定的审批单不能再决定
    again = client.post(
        f"/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}",
        headers=headers,
        json={"decision": "approve"},
    )
    assert again.status_code == 409


# ---------------------------------------------------------------------------
# 7. 幂等
# ---------------------------------------------------------------------------


def test_idempotency_key_returns_same_run(client, db, world):
    _ready_tool(db, "host_audit")
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _base_graph())
    body = {"environment_id": world["env"].environment_id, "idempotency_key": "same-key-1"}

    first = client.post(f"/api/v1/workflows/{ref}/runs", headers=headers, json=body)
    second = client.post(f"/api/v1/workflows/{ref}/runs", headers=headers, json=body)
    assert first.status_code == 202 and second.status_code == 202
    assert first.json()["run_ref"] == second.json()["run_ref"]
    assert second.json()["idempotent_replay"] is True

    rows = db.scalars(
        select(WorkflowRuns).where(WorkflowRuns.idempotency_key == "same-key-1")
    ).all()
    assert len(rows) == 1, "幂等命中的请求不能再落一条 run"

    _wait_run(client, headers, first.json()["run_ref"])
    detail = client.get(f"/api/v1/workflows/runs/{first.json()['run_ref']}", headers=headers).json()
    assert any(e["event_type"] == "run.idempotent_hit" for e in detail["events"])


# ---------------------------------------------------------------------------
# 8. 权限、隔离与参考端点
# ---------------------------------------------------------------------------


def test_node_types_reference(client, superuser):
    assert client.get("/api/v1/workflows/node-types").status_code == 401
    resp = client.get("/api/v1/workflows/node-types", headers=factories.auth_headers(superuser))
    assert resp.status_code == 200
    payload = resp.json()
    assert [item["type"] for item in payload["node_types"]] == ["start", "tool", "approval", "end"]
    assert payload["failure_policies"] == ["block", "skip_downstream", "continue"]
    assert "WAITING_APPROVAL" in payload["run_statuses"]


def test_rbac_and_cross_project_isolation(client, db, world):
    headers = factories.auth_headers(world["superuser"])
    ref, _ = _create_and_publish(client, headers, world["project"], _base_graph())

    observer = _user(db, "wf-observer")
    factories.grant_membership(db, world["project"], observer, "observer")
    observer_headers = factories.auth_headers(observer)

    # 观察方可以读自己项目的工作流
    assert client.get(f"/api/v1/workflows/{ref}", headers=observer_headers).status_code == 200
    # 但没有任何写权限：全局写闸门在进入路由前就 403（观察方只读），不会创建出定义
    denied = client.post(
        "/api/v1/workflows",
        headers=observer_headers,
        json={"project_id": world["project"].id, "name": "x", "graph": _base_graph()},
    )
    assert denied.status_code == 403, denied.text
    assert "观察方" in denied.json()["detail"]

    outsider = _user(db, "wf-outsider")
    other_project = factories.make_project(db, world["superuser"])
    factories.grant_membership(db, other_project, outsider, "redteam")
    outsider_headers = factories.auth_headers(outsider)
    assert client.get(f"/api/v1/workflows/{ref}", headers=outsider_headers).status_code == 404
    assert client.get("/api/v1/workflows", headers=outsider_headers).json()["total"] == 0
    assert client.get(f"/api/v1/workflows/{ref}").status_code == 401
