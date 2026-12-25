"""Phase 1.4 执行引擎基础修复测试

覆盖：
1. 步骤模型：一次真实执行落 4 个步骤，步骤状态/耗时/execution_id 正确；
2. 步骤事件：task_events 中存在 step_started / step_finished（实时执行事件）；
3. 后台执行：/execute-async 立即返回 202，任务进入 QUEUED/RUNNING，最终收敛到 EXECUTED；
4. 状态机：QUEUED / RUNNING / PARTIAL 已纳入统一状态集合与归一映射；
5. 启动收敛：残留 QUEUED 任务被标记 UNKNOWN 并留下事件，不假设成功。
"""

import time

import pytest

from backend.services.events import UNIFIED_STATUSES, normalize_task_status
from backend.services.execution_runner import reconcile_stale_executions
from backend.db import models as db_models
from backend.tests.factories import auth_headers
from backend.tests.test_e2e_core_execution import (
    RUNNERS,
    _create_env,
    _create_project,
    _create_task,
    _register_target,
)

CASE = RUNNERS[0].values[0] if hasattr(RUNNERS[0], "values") else RUNNERS[0]


def _case():
    """取 web_security_runner 用例参数（pytest.param 包装解包）。"""
    for item in RUNNERS:
        values = getattr(item, "values", None)
        if values and values[0]["tool_id"] == "web_security_runner":
            return values[0]
    raise AssertionError("未找到 web_security_runner 用例参数")


def _approved_task(client, admin, http_target):
    case = _case()
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"], case["env_config"])
    target = _register_target(client, admin, env["id"], http_target, case["target_type"])
    assert client.post(f"/api/v1/environments/{env['id']}/check", headers=admin).status_code == 200
    created = _create_task(client, admin, project["id"], env["id"], target["target_id"], case)
    assert created.status_code == 201, created.text
    ref = created.json()["id"]
    assert client.post(f"/api/v1/tasks/{ref}/submit", json={"comment": "提交"}, headers=admin).status_code == 200
    approved = client.post(f"/api/v1/tasks/{ref}/approve", json={"comment": "同意"}, headers=admin)
    assert approved.status_code == 200, approved.text
    return ref, created.json()["task_id"]


def test_execution_records_four_steps(client, superuser, http_target):
    admin = auth_headers(superuser)
    ref, task_id = _approved_task(client, admin, http_target)

    executed = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert executed.status_code == 200, executed.text
    execution = executed.json()["execution"]
    assert execution["status"] == "executed", execution.get("error")

    steps_body = client.get(f"/api/v1/tasks/{ref}/steps", headers=admin).json()
    steps = steps_body["steps"]
    assert steps_body["count"] == 4, steps_body
    assert [s["step_no"] for s in steps] == [1, 2, 3, 4]
    assert all(s["status"] == "EXECUTED" for s in steps), [s["status"] for s in steps]
    assert all(s["duration_ms"] is not None for s in steps), "步骤耗时未记录"
    assert all(s["execution_id"] == execution["execution_id"] for s in steps), "步骤未关联 execution_id"

    # 指定 execution_id 过滤仍应返回同一批步骤
    filtered = client.get(
        f"/api/v1/tasks/{ref}/steps",
        params={"execution_id": execution["execution_id"]},
        headers=admin,
    ).json()
    assert filtered["count"] == 4

    events = client.get("/api/v1/events", params={"task_id": task_id}, headers=admin).json()
    started = [e for e in events if e["event_type"] == "step_started"]
    finished = [e for e in events if e["event_type"] == "step_finished"]
    assert len(started) == 4, [e["event_type"] for e in events]
    assert len(finished) == 4
    assert {e["payload"]["step_no"] for e in finished} == {1, 2, 3, 4}


def test_execute_async_returns_202_and_converges(client, superuser, http_target):
    """TASK-QUEUE-001 之后：202 代表"已入持久化队列"，由真实 Worker 领取执行。

    test 环境不自动起 Worker（避免测试进程里凭空出现后台线程），所以这里**显式**
    启动一个本地 Worker，让用例真正走"入队 → 领取 → 执行 → 回写"这条生产路径。
    """
    admin = auth_headers(superuser)
    ref, task_id = _approved_task(client, admin, http_target)

    from backend.services import worker_runtime

    worker_runtime.start_local_worker(concurrency=1)
    try:
        accepted = client.post(f"/api/v1/tasks/{ref}/execute-async", headers=admin)
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        assert body["accepted"] is True and body["mode"] == "queued"
        assert body["job"]["status"] == "QUEUED"
        assert body["job"]["job_ref"].startswith("JOB-")
        assert body["task"]["status"] in ("QUEUED", "RUNNING", "ATTEMPTED"), body["task"]["status"]

        deadline = time.time() + 30
        final_status = None
        while time.time() < deadline:
            status_body = client.get(f"/api/v1/tasks/{ref}/status", headers=admin).json()
            final_status = status_body["status"]
            if final_status in ("EXECUTED", "FAILED", "BLOCKED"):
                break
            time.sleep(0.5)
        assert final_status == "EXECUTED", f"后台执行未收敛: {final_status}"

        steps_body = client.get(f"/api/v1/tasks/{ref}/steps", headers=admin).json()
        assert steps_body["count"] == 4, steps_body

        events = client.get("/api/v1/events", params={"task_id": task_id}, headers=admin).json()
        event_types = {e["event_type"] for e in events}
        assert "execution_queued" in event_types
        assert "execution_running" in event_types
        assert "execution_completed" in event_types

        # 已到终态后再提交 → 409（仅 APPROVED 可执行）
        again = client.post(f"/api/v1/tasks/{ref}/execute-async", headers=admin)
        assert again.status_code == 409, again.text
    finally:
        worker_runtime.stop_local_worker()


def test_status_machine_contains_new_lifecycle_states():
    for status in ("QUEUED", "RUNNING", "PARTIAL", "UNKNOWN", "EXECUTED"):
        assert status in UNIFIED_STATUSES
    assert normalize_task_status("queued") == "QUEUED"
    assert normalize_task_status("partial") == "PARTIAL"
    # 既有映射不回退
    assert normalize_task_status("executed") == "EXECUTED"
    assert normalize_task_status("running") == "ATTEMPTED"


def test_reconcile_stale_marks_unknown(db):
    task = db_models.TestTasks(
        id="pytest-stale-task",
        task_id="TASK-STALE-0001",
        name="僵尸任务",
        status="QUEUED",
    )
    db.add(task)
    db.commit()
    try:
        reconciled = reconcile_stale_executions()
        assert reconciled >= 1
        db.expire_all()
        refreshed = db.get(db_models.TestTasks, "pytest-stale-task")
        assert refreshed.status == "UNKNOWN"
        events = (
            db.query(db_models.TaskEvents)
            .filter(
                db_models.TaskEvents.task_id == "TASK-STALE-0001",
                db_models.TaskEvents.event_type == "execution_interrupted",
            )
            .all()
        )
        assert events, "收敛僵尸任务必须留下事件"
        assert events[0].status == "UNKNOWN"
    finally:
        db.query(db_models.TaskEvents).filter(db_models.TaskEvents.task_id == "TASK-STALE-0001").delete()
        db.query(db_models.TestTasks).filter(db_models.TestTasks.id == "pytest-stale-task").delete()
        db.commit()


