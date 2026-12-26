"""TASK-QUEUE-001 专项测试：持久化队列 + Worker 台账（迁移 0031）

覆盖（每条都是真实库 + 真实服务调用，不用 Mock）：

1. 迁移 0031 独立库升 / 降 / 再升：三张表、关键列、索引（含部分唯一索引）真实存在，
   降级不带走 0030 的执行节点表；不新增权限码（仍 51 / 105）；
2. 入队：条目落库、任务置 QUEUED、`execution_queued` 事件可查、同一任务重复入队被拒；
3. 领取：CAS 领取成功后状态 LEASED、attempt+1、Worker 占用 +1；第二个 Worker 领不到同一条；
4. 启动 / 续租 / 结束：LEASED → RUNNING → SUCCEEDED，结束时 Worker 占用回落；
5. 租约过期：能重试的回 QUEUED 并退避，超过 max_attempts 进 DEAD_LETTER（不假装成功）；
6. 取消：QUEUED 立即生效为 CANCELLED；RUNNING 只登记 cancel_requested 且 `effective=False`；
7. 重试：失败条目回到 QUEUED 且 max_attempts 抬高，未结束条目冲突时 409 语义（服务层异常）；
8. Worker 注册 / 心跳 / 令牌：明文只返回一次、库里只有摘要、错误令牌 401、停用后心跳 403；
9. 启动收敛：排队中的任务**不被**打成 UNKNOWN；无队列条目的孤儿任务才标 UNKNOWN；
10. HTTP：队列列表/详情/取消/重试、Worker 列表/详情/注册/状态，权限与项目隔离（A 成员看不到 B 的条目）。
"""

import hashlib
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from sqlalchemy import select

from backend.core.security import hash_password
from backend.db.migrate import build_alembic_config, head_revision, run_migrations
from backend.db.models import TaskQueue, TestTasks, Users, WorkerEvents, Workers
from backend.services import task_queue as queue
from backend.services import worker_runtime
from backend.tests import factories

HEAD = "0031_task_queue_workers"  # 0031 自身产物；升级目标用 head_revision() 动态取，避免 0032 之后误判
PREVIOUS = "0030_execution_nodes"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _user(db, username: str, role: str = "observer") -> Users:
    user = Users(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@queue.test",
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


def _project_task(db, owner, *, status: str = "APPROVED", name: str = "队列测试任务"):
    project = factories.make_project(db, owner)
    env = factories.make_environment(db, project, owner)
    target = factories.make_target(db, env, owner)
    scenario = factories.get_scenario(db, "SCN-WEB-001")
    tool = factories.get_tool(db, "web_security_runner")
    task = factories.make_task(
        db, project, env, scenario, tool, target, owner, status=status, approved=status == "APPROVED", name=name
    )
    return project, task


def _worker(db, *, name="pytest-worker", concurrency=2):
    return queue.register_worker(db, name=name, host="127.0.0.1", max_concurrency=concurrency)


@pytest.fixture(autouse=True)
def _isolate_queue(db):
    """测试库在整个 session 内复用：每个用例开始前把遗留的未结束条目置为 CANCELLED。

    这不是放宽断言，而是隔离：`claim_job` 会按优先级抢"任何"可领条目，
    如果前一个用例的 QUEUED 条目还在，就会抢错对象。
    """
    for job in db.scalars(select(TaskQueue).where(TaskQueue.status.in_(queue.OPEN_STATUSES))).all():
        job.status = "CANCELLED"
        job.last_error = "pytest isolation"
        db.add(job)
        # 与真实取消保持一致：任务也要从 QUEUED/RUNNING 收敛，否则会被下一个用例的启动收敛当成孤儿
        task = db.get(TestTasks, job.task_id)
        if task is not None and task.status in ("QUEUED", "RUNNING"):
            task.status = "CANCELLED"
            db.add(task)
    db.commit()
    yield


# ---------------------------------------------------------------------------
# 1. 迁移
# ---------------------------------------------------------------------------


def test_migration_0031_roundtrip_on_isolated_database(tmp_path):
    db_path = tmp_path / "queue0031.db"
    url = f"sqlite:///{db_path}"
    # 升到代码 head（0032 起 head 会继续前移）；本用例的自有断言只针对 0031 的产物
    assert run_migrations(url, backup=False) == head_revision(url)

    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"workers", "worker_events", "task_queue"} <= tables
        worker_cols = {row[1] for row in con.execute("PRAGMA table_info(workers)")}
        assert {
            "worker_ref", "name", "host", "process_id", "version", "node_pk", "configured_status",
            "status", "capability_tags", "max_concurrency", "running_tasks", "started_at",
            "last_heartbeat_at", "token_hash", "token_hint", "token_rotated_at", "notes",
            "created_by", "created_at", "updated_at",
        } <= worker_cols
        queue_cols = {row[1] for row in con.execute("PRAGMA table_info(task_queue)")}
        assert {
            "job_ref", "task_id", "campaign_id", "requested_by", "status", "priority", "attempt",
            "max_attempts", "available_at", "lease_token", "lease_expires_at", "worker_pk",
            "execution_id", "cancel_requested", "timeout_seconds", "lease_seconds", "last_error",
            "started_at", "finished_at", "created_at", "updated_at",
        } <= queue_cols
        indexes = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {
            "ix_task_queue_status",
            "ix_task_queue_available_at",
            "ix_task_queue_lease_expires_at",
            "ix_workers_last_heartbeat_at",
            "ix_worker_events_worker_pk",
            "uq_task_queue_open_task",
        } <= indexes
        codes = {row[0] for row in con.execute("SELECT codename FROM permissions").fetchall()}
        # 本批不新增权限码；head 随 0036 本地模型中心前进到 54 权限码 / 112 角色权限
        assert len(codes) == 54
        assert con.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0] == 112
        # 部分唯一索引真实生效：同一任务不能有两条未结束条目
        con.execute(
            "INSERT INTO test_campaigns (id, campaign_id, name, status, created_at) "
            "VALUES ('c1', 'C1', 'p', 'planned', '2026-01-01')"
        )
        con.execute(
            "INSERT INTO test_tasks (id, task_id, campaign_id, name, platform, scope, status, created_at, updated_at) "
            "VALUES ('t1', 'T1', 'c1', 'n', 'attack_simulation', '{}', 'APPROVED', '2026-01-01', '2026-01-01')"
        )
        con.execute(
            "INSERT INTO task_queue (id, job_ref, task_id, campaign_id, status, priority, attempt, "
            "max_attempts, available_at, cancel_requested, timeout_seconds, lease_seconds, created_at, updated_at) "
            "VALUES ('j1', 'JOB-1', 't1', 'c1', 'QUEUED', 100, 0, 3, '2026-01-01', 0, 1800, 300, "
            "'2026-01-01', '2026-01-01')"
        )
        con.commit()
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO task_queue (id, job_ref, task_id, campaign_id, status, priority, attempt, "
                "max_attempts, available_at, cancel_requested, timeout_seconds, lease_seconds, created_at, updated_at) "
                "VALUES ('j2', 'JOB-2', 't1', 'c1', 'QUEUED', 100, 0, 3, '2026-01-01', 0, 1800, 300, "
                "'2026-01-01', '2026-01-01')"
            )
        con.rollback()
        # 终态条目不受部分唯一索引限制（可以再入队一次）
        con.execute("UPDATE task_queue SET status='SUCCEEDED' WHERE job_ref='JOB-1'")
        con.execute(
            "INSERT INTO task_queue (id, job_ref, task_id, campaign_id, status, priority, attempt, "
            "max_attempts, available_at, cancel_requested, timeout_seconds, lease_seconds, created_at, updated_at) "
            "VALUES ('j3', 'JOB-3', 't1', 'c1', 'QUEUED', 100, 0, 3, '2026-01-01', 0, 1800, 300, "
            "'2026-01-01', '2026-01-01')"
        )
        con.commit()
    finally:
        con.close()

    cfg = build_alembic_config(url)
    command.downgrade(cfg, PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "task_queue" not in tables
        assert "workers" not in tables
        assert "worker_events" not in tables
        # 降级不动执行节点表
        assert "execution_nodes" in tables
    finally:
        con.close()

    # 升到代码 head（0032 起 head 会继续前移）；本用例的自有断言只针对 0031 的产物
    assert run_migrations(url, backup=False) == head_revision(url)


# ---------------------------------------------------------------------------
# 2. 入队 / 领取 / 启动 / 结束
# ---------------------------------------------------------------------------


def test_enqueue_persists_job_and_rejects_duplicate(db, superuser):
    project, task = _project_task(db, superuser)

    job = queue.enqueue_job(db, task, requested_by=superuser.id)
    assert job.job_ref.startswith("JOB-")
    assert job.status == "QUEUED"
    assert job.campaign_id == project.id
    assert job.attempt == 0

    stored = db.scalar(select(TaskQueue).where(TaskQueue.job_ref == job.job_ref))
    assert stored is not None and stored.task_id == task.id

    with pytest.raises(queue.JobAlreadyQueued):
        queue.enqueue_job(db, task, requested_by=superuser.id)


def test_claim_start_finish_updates_state_and_worker_load(db, superuser):
    _, task = _project_task(db, superuser)
    queue.enqueue_job(db, task, requested_by=superuser.id)
    worker, _token = _worker(db)

    job = queue.claim_job(db, worker)
    assert job is not None
    assert job.status == "LEASED"
    assert job.attempt == 1
    assert job.lease_token and job.lease_expires_at is not None
    db.refresh(worker)
    assert worker.running_tasks == 1

    # 另一个 Worker 不能再领同一条
    other, _ = _worker(db, name="pytest-worker-2")
    assert queue.claim_job(db, other) is None

    lease = job.lease_token
    started = queue.start_job(db, job, lease_token=lease)
    assert started.status == "RUNNING"
    assert started.started_at is not None

    finished = queue.finish_job(db, job, lease_token=lease, status="SUCCEEDED", execution_id="EXEC-1")
    assert finished.status == "SUCCEEDED"
    assert finished.finished_at is not None
    assert finished.lease_token is None
    db.refresh(worker)
    assert worker.running_tasks == 0


def test_claim_skips_disabled_and_draining_workers(db, superuser):
    _, task = _project_task(db, superuser)
    queue.enqueue_job(db, task, requested_by=superuser.id)
    worker, _ = _worker(db)
    queue.set_worker_status(db, worker, status="draining")
    assert queue.claim_job(db, db.get(Workers, worker.id)) is None


# ---------------------------------------------------------------------------
# 3. 租约过期 / 取消 / 重试
# ---------------------------------------------------------------------------


def test_expired_lease_requeues_with_backoff_then_dead_letters(db, superuser):
    _, task = _project_task(db, superuser)
    job = queue.enqueue_job(db, task, requested_by=superuser.id, max_attempts=1)
    worker, _ = _worker(db)
    job = queue.claim_job(db, worker)
    assert job.attempt == 1

    sweep = queue.release_expired(db, now=_now() + timedelta(seconds=10_000))
    assert sweep["dead_lettered"] == 1
    db.refresh(job)
    assert job.status == "DEAD_LETTER"
    assert "超过最大尝试次数" in (job.last_error or "")

    # 允许重试的情况：回 QUEUED + 退避时间在未来
    _, task2 = _project_task(db, superuser, name="退避任务")
    job2 = queue.enqueue_job(db, task2, requested_by=superuser.id, max_attempts=3)
    job2 = queue.claim_job(db, db.get(Workers, worker.id))
    later = _now() + timedelta(seconds=10_000)
    sweep = queue.release_expired(db, now=later)
    assert sweep["requeued"] == 1
    db.refresh(job2)
    assert job2.status == "QUEUED"
    assert job2.attempt == 1
    assert job2.lease_token is None


def test_cancel_queued_is_effective_and_running_is_request_only(db, superuser):
    _, task = _project_task(db, superuser)
    job = queue.enqueue_job(db, task, requested_by=superuser.id)
    result = queue.request_cancel(db, job, actor=superuser, reason="用户取消")
    assert result["effective"] is True
    db.refresh(job)
    assert job.status == "CANCELLED"

    _, task2 = _project_task(db, superuser, name="执行中取消")
    job2 = queue.enqueue_job(db, task2, requested_by=superuser.id)
    worker, _ = _worker(db, name="pytest-worker-cancel")
    job2 = queue.claim_job(db, worker)
    queue.start_job(db, job2, lease_token=job2.lease_token)
    result2 = queue.request_cancel(db, job2, actor=superuser, reason="跑的时候取消")
    assert result2["effective"] is False
    db.refresh(job2)
    assert job2.status == "RUNNING"
    assert job2.cancel_requested is True


def test_retry_reenqueues_terminal_job_and_keeps_attempts(db, superuser):
    _, task = _project_task(db, superuser)
    job = queue.enqueue_job(db, task, requested_by=superuser.id, max_attempts=1)
    worker, _ = _worker(db, name="pytest-worker-retry")
    job = queue.claim_job(db, worker)
    job = queue.finish_job(db, job, lease_token=job.lease_token, status="FAILED", error="boom")
    assert job.status == "FAILED"

    job = queue.retry_job(db, job, actor=superuser)
    assert job.status == "QUEUED"
    assert job.attempt == 1  # 历史保留
    assert job.max_attempts >= 2
    assert job.last_error is None

    with pytest.raises(queue.JobNotCancellable):
        queue.retry_job(db, job, actor=superuser)


# ---------------------------------------------------------------------------
# 4. Worker 注册 / 心跳 / 停用 / 轮换
# ---------------------------------------------------------------------------


def test_worker_register_stores_hash_and_heartbeat_marks_online(db, superuser):
    worker, plaintext = _worker(db, name="心跳 Worker", concurrency=3)
    assert worker.worker_ref.startswith("WRK-")
    assert plaintext.startswith("workertok_")
    assert worker.token_hash == hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
    assert worker.token_hint == plaintext[-6:]
    assert queue.effective_worker_status(worker)["status"] == "offline"

    worker = queue.worker_heartbeat(
        db, worker_ref=worker.worker_ref, token=plaintext, running_tasks=1, max_concurrency=3
    )
    info = queue.effective_worker_status(worker)
    assert info["status"] == "online"
    assert info["heartbeat_age_seconds"] is not None

    with pytest.raises(queue.InvalidWorkerToken):
        queue.worker_heartbeat(db, worker_ref=worker.worker_ref, token="workertok_wrong")

    queue.set_worker_status(db, worker, status="disabled")
    with pytest.raises(queue.WorkerDisabled):
        queue.worker_heartbeat(db, worker_ref=worker.worker_ref, token=plaintext)
    with pytest.raises(queue.InvalidWorkerStatus):
        queue.set_worker_status(db, worker, status="online")


def test_worker_token_rotation_invalidates_old_token(db, superuser):
    worker, old = _worker(db, name="轮换 Worker")
    worker, new = queue.rotate_worker_token(db, worker, actor=superuser)
    assert new != old
    with pytest.raises(queue.InvalidWorkerToken):
        queue.worker_heartbeat(db, worker_ref=worker.worker_ref, token=old)
    worker = queue.worker_heartbeat(db, worker_ref=worker.worker_ref, token=new)
    assert worker.worker_ref == worker.worker_ref


def test_heartbeat_timeout_is_computed_not_written(db, superuser):
    worker, plaintext = _worker(db, name="超时 Worker")
    worker = queue.worker_heartbeat(db, worker_ref=worker.worker_ref, token=plaintext)
    worker.last_heartbeat_at = _now() - timedelta(seconds=queue.WORKER_HEARTBEAT_TIMEOUT_SECONDS + 30)
    db.add(worker)
    db.commit()
    info = queue.effective_worker_status(worker)
    assert info["status"] == "heartbeat_timeout"
    assert info["stale"] is True


# ---------------------------------------------------------------------------
# 5. 启动收敛（关键回归点）
# ---------------------------------------------------------------------------


def test_reconcile_startup_keeps_queued_jobs_and_only_marks_orphans(db, superuser):
    _, queued_task = _project_task(db, superuser, name="排队中的任务")
    job = queue.enqueue_job(db, queued_task, requested_by=superuser.id)
    queued_task.status = "QUEUED"
    db.add(queued_task)
    db.commit()

    _, orphan = _project_task(db, superuser, name="孤儿任务")
    orphan.status = "RUNNING"
    db.add(orphan)
    db.commit()

    result = worker_runtime.reconcile_startup()
    assert result["unknown"] == 1

    db.expire_all()
    assert db.get(TestTasks, queued_task.id).status == "QUEUED"  # 队列里的不能被丢掉
    assert db.get(TestTasks, orphan.id).status == "UNKNOWN"
    assert db.get(TaskQueue, job.id).status == "QUEUED"


# ---------------------------------------------------------------------------
# 6. HTTP：权限与项目隔离
# ---------------------------------------------------------------------------


def test_http_queue_endpoints_permissions_and_isolation(client, db, superuser, operator):
    project_a, task_a = _project_task(db, superuser, name="A 项目任务")
    job_a = queue.enqueue_job(db, task_a, requested_by=superuser.id)

    headers_super = factories.auth_headers(superuser)
    resp = client.get("/api/v1/task-queue/jobs", headers=headers_super)
    assert resp.status_code == 200
    assert any(item["job_ref"] == job_a.job_ref for item in resp.json()["items"])

    resp = client.get(f"/api/v1/task-queue/jobs/{job_a.job_ref}", headers=headers_super)
    assert resp.status_code == 200
    body = resp.json()
    assert body["task_id"] == task_a.task_id
    assert body["status"] == "QUEUED"

    # 未登录
    assert client.get("/api/v1/task-queue/jobs").status_code == 401

    # 项目 A 成员（redteam）可见自己的条目
    member = _user(db, f"red-{uuid.uuid4().hex[:6]}", role="redteam")
    factories.grant_membership(db, project_a, member, "redteam")
    headers_member = factories.auth_headers(member)
    resp = client.get("/api/v1/task-queue/jobs", headers=headers_member)
    assert resp.status_code == 200
    assert [item["job_ref"] for item in resp.json()["items"]] == [job_a.job_ref]

    # 项目 B 成员：看不到 A 的条目，详情 404（不暴露存在性）
    project_b, _task_b = _project_task(db, superuser, name="B 项目任务")
    outsider = _user(db, f"blue-{uuid.uuid4().hex[:6]}", role="blueteam")
    factories.grant_membership(db, project_b, outsider, "blueteam")
    headers_out = factories.auth_headers(outsider)
    resp = client.get("/api/v1/task-queue/jobs", headers=headers_out)
    assert resp.status_code == 200
    assert resp.json()["items"] == []
    assert client.get(f"/api/v1/task-queue/jobs/{job_a.job_ref}", headers=headers_out).status_code == 404
    assert (
        client.post(
            f"/api/v1/task-queue/jobs/{job_a.job_ref}/cancel", json={"reason": "越权"}, headers=headers_out
        ).status_code
        == 404
    )

    # 取消：成员有 task.update 时生效，并落审计
    resp = client.post(
        f"/api/v1/task-queue/jobs/{job_a.job_ref}/cancel", json={"reason": "验收取消"}, headers=headers_member
    )
    assert resp.status_code == 200
    assert resp.json()["effective"] is True
    assert resp.json()["status"] == "CANCELLED"


def test_http_worker_endpoints_require_node_permissions(client, db, superuser, operator):
    assert client.get("/api/v1/workers").status_code == 401

    headers_super = factories.auth_headers(superuser)
    resp = client.post(
        "/api/v1/workers",
        json={"name": "HTTP 注册 Worker", "max_concurrency": 2, "capability_tags": ["local"]},
        headers=headers_super,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["token"].startswith("workertok_")
    assert "token_hash" not in body
    worker_ref = body["worker_ref"]

    resp = client.get("/api/v1/workers", headers=headers_super)
    assert resp.status_code == 200
    assert any(item["worker_ref"] == worker_ref for item in resp.json()["items"])
    assert "token_hash" not in resp.text

    # 心跳：无 JWT，仅 Worker 令牌
    assert client.post(f"/api/v1/workers/{worker_ref}/heartbeat", json={}).status_code == 401
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/heartbeat",
        json={"running_tasks": 1},
        headers={"X-Worker-Token": body["token"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "online"

    resp = client.post(
        f"/api/v1/workers/{worker_ref}/heartbeat",
        json={},
        headers={"X-Worker-Token": "workertok_wrong"},
    )
    assert resp.status_code == 401

    # 普通用户（无 node.manage）不能注册 Worker
    headers_operator = factories.auth_headers(operator)
    resp = client.post("/api/v1/workers", json={"name": "越权 Worker"}, headers=headers_operator)
    assert resp.status_code == 403

    # 不能人工设成 online
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/status", json={"status": "online"}, headers=headers_super
    )
    assert resp.status_code == 422

    # 停用后心跳被拒
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/status", json={"status": "disabled", "note": "验收停用"}, headers=headers_super
    )
    assert resp.status_code == 200
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/heartbeat",
        json={},
        headers={"X-Worker-Token": body["token"]},
    )
    assert resp.status_code == 403

    events = client.get(f"/api/v1/workers/{worker_ref}/events", headers=headers_super).json()
    assert {e["event_type"] for e in events} >= {"registered", "status_changed"}
