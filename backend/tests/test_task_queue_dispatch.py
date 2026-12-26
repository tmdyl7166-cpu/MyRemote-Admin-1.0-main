"""TASK-QUEUE-002 专项测试：多节点能力派发 + 执行代次栅栏（迁移 0032）

全部使用真实库 + 真实服务调用，不 mock、不放宽断言。覆盖：

1. 迁移 0032 独立库升 / 降 / 再升：`generation` 有默认值 1、`requirements` 可空，
   workers 8 个能力列真实存在，降级后列消失且不带走 0031 的表；
2. 能力上报：只写显式字段、非法数值被拒、事件可查、Worker 列表能读回；
3. 派发要求规整：白名单键、os/arch 别名归一、tools 去重排序、非法内存丢弃；
4. 能力匹配：缺工具 / 系统不符 / 内存不足的 Worker 领不到任务（不是"在线就能干"）；
5. 并发竞争：两个 Worker 同时领同一条目，只有一个拿到（CAS + 能力同时成立）；
6. 执行代次：领取后 generation+1；旧代次 start / finish 被拒；新代次结果不被旧代次覆盖；
7. 租约过期重派：旧 Worker 结果被 fence 拒绝，新 Worker 可继续；
8. 停用 / 排空 / 并发占满的 Worker 不领取；
9. HTTP：能力上报端点（令牌认证、错令牌 401、空体 422）+ 异步执行接受 requirements。
"""

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from backend.db.migrate import run_migrations
from backend.db.models import TaskQueue, TestTasks, Workers
from backend.services import task_queue as queue
from backend.tests import factories

HEAD = "0032_node_dispatch_generation"  # 本批引入的迁移（链头随后续批次前进，断言用 _head()）
PREVIOUS = "0031_task_queue_workers"


def _head() -> str:
    """本批断言"独立库能升到链头"，链头随后续迁移前进（0033 已在其后），不能写死。"""
    from backend.db.migrate import head_revision

    return head_revision()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _project_task(db, owner, *, status: str = "APPROVED", name: str = "派发测试任务"):
    project = factories.make_project(db, owner)
    env = factories.make_environment(db, project, owner)
    target = factories.make_target(db, env, owner)
    scenario = factories.get_scenario(db, "SCN-WEB-001")
    tool = factories.get_tool(db, "web_security_runner")
    task = factories.make_task(
        db, project, env, scenario, tool, target, owner, status=status, approved=status == "APPROVED", name=name
    )
    return project, task


def _worker(db, *, name=None, capabilities=None, concurrency=2):
    worker, _token = queue.register_worker(
        db,
        name=name or f"pytest-worker-{uuid.uuid4().hex[:6]}",
        host="127.0.0.1",
        max_concurrency=concurrency,
        capabilities=capabilities,
    )
    return worker


@pytest.fixture(autouse=True)
def _isolate_queue(db):
    """隔离：把上一个用例遗留的未结束条目置 CANCELLED，避免抢错对象。"""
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
# 1. 迁移 0032
# ---------------------------------------------------------------------------


def test_migration_0032_roundtrip_on_isolated_database(tmp_path):
    import sqlite3

    from alembic import command

    from backend.db.migrate import build_alembic_config

    db_path = tmp_path / "queue0032.db"
    url = f"sqlite:///{db_path}"
    assert run_migrations(url, backup=False) == _head()

    con = sqlite3.connect(db_path)
    try:
        queue_cols = {row[1]: row for row in con.execute("PRAGMA table_info(task_queue)")}
        assert {"generation", "requirements"} <= set(queue_cols)
        generation = queue_cols["generation"]
        assert generation[3] == 1  # notnull
        assert str(generation[4]) == "1"  # default 1
        assert queue_cols["requirements"][3] == 0  # nullable

        worker_cols = {row[1] for row in con.execute("PRAGMA table_info(workers)")}
        assert {
            "os_name",
            "arch",
            "cpu_cores",
            "memory_mb",
            "declared_tools",
            "runtime_versions",
            "network_caps",
            "environments",
        } <= worker_cols

        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"task_queue", "workers", "worker_events", "execution_nodes"} <= tables
    finally:
        con.close()

    command.downgrade(build_alembic_config(url), PREVIOUS)
    con = sqlite3.connect(db_path)
    try:
        queue_cols_after = {row[1] for row in con.execute("PRAGMA table_info(task_queue)")}
        worker_cols_after = {row[1] for row in con.execute("PRAGMA table_info(workers)")}
        assert "generation" not in queue_cols_after and "requirements" not in queue_cols_after
        assert "os_name" not in worker_cols_after and "declared_tools" not in worker_cols_after
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"task_queue", "workers", "worker_events"} <= tables  # 0031 的表不被带走
    finally:
        con.close()

    assert run_migrations(url, backup=False) == _head()


# ---------------------------------------------------------------------------
# 2. 能力上报
# ---------------------------------------------------------------------------


def test_register_and_report_capabilities_are_persisted(db):
    worker = _worker(
        db,
        name="能力 Worker",
        capabilities={
            "os_name": "Windows",
            "arch": "AMD64",
            "cpu_cores": 8,
            "memory_mb": 16384,
            "declared_tools": ["nmap", "curl"],
            "runtime_versions": {"python": "3.12.10"},
            "network_caps": ["ipv4"],
            "environments": ["local-process"],
        },
    )
    db.refresh(worker)
    # 归一：Windows → windows，AMD64 → x86_64
    assert worker.os_name == "windows"
    assert worker.arch == "x86_64"
    assert worker.cpu_cores == 8 and worker.memory_mb == 16384
    assert worker.declared_tools == ["nmap", "curl"]

    queue.set_worker_capabilities(db, worker, payload={"declared_tools": ["curl", "dig"], "memory_mb": 8192})
    db.refresh(worker)
    assert worker.declared_tools == ["curl", "dig"]
    assert worker.memory_mb == 8192
    assert worker.os_name == "windows"  # 未上报的字段不被清空/覆盖

    with pytest.raises(queue.WorkerError):
        queue.set_worker_capabilities(db, worker, payload={"cpu_cores": 0})
    with pytest.raises(queue.WorkerError):
        queue.set_worker_capabilities(db, worker, payload={"memory_mb": "many"})

    events = queue.list_worker_events(db, worker)
    assert any(e.event_type == "capabilities_updated" for e in events)
    payload = queue.worker_to_dict(worker)
    assert payload["os_name"] == "windows" and payload["capabilities_reported"] is True


def test_worker_without_reported_capabilities_is_flagged(db):
    worker = _worker(db, name="裸 Worker")
    payload = queue.worker_to_dict(worker)
    assert payload["capabilities_reported"] is False
    assert payload["os_name"] is None and payload["declared_tools"] == []


# ---------------------------------------------------------------------------
# 3. 派发要求规整
# ---------------------------------------------------------------------------


def test_normalize_requirements_filters_and_canonicalizes():
    assert queue.normalize_requirements(None) is None
    assert queue.normalize_requirements({}) is None
    assert queue.normalize_requirements({"unknown": "x"}) is None
    assert queue.normalize_requirements({"tools": []}) is None

    cleaned = queue.normalize_requirements(
        {
            "os": "Windows",
            "arch": "AMD64",
            "tools": ["nmap", "curl", "nmap", "  "],
            "env_types": ["Web", "web"],
            "min_memory_mb": "2048",
            "junk": "ignored",
        }
    )
    assert cleaned == {
        "os": "windows",
        "arch": "x86_64",
        "tools": ["curl", "nmap"],
        "env_types": ["web"],
        "min_memory_mb": 2048,
    }
    assert queue.normalize_requirements({"min_memory_mb": 0}) is None
    assert queue.normalize_requirements({"min_memory_mb": "abc"}) is None


def test_match_job_to_worker_reports_missing_capabilities(db, superuser):
    _, task = _project_task(db, superuser, name="匹配判定")
    job = queue.enqueue_job(
        db,
        task,
        requested_by=superuser.id,
        requirements={"os": "linux", "tools": ["nmap"], "min_memory_mb": 4096},
    )
    bare = _worker(db, name="无能力 Worker")
    ok, reason = queue.match_job_to_worker(job, bare)
    assert ok is False
    assert "系统" in reason and "缺少工具" in reason and "内存" in reason

    good = _worker(
        db,
        name="合格 Worker",
        capabilities={"os_name": "linux", "arch": "x86_64", "declared_tools": ["nmap"], "memory_mb": 8192},
    )
    ok, reason = queue.match_job_to_worker(job, good)
    assert ok is True, reason

    no_requirements = queue.enqueue_job(db, _project_task(db, superuser, name="无要求")[1], requested_by=superuser.id)
    assert queue.match_job_to_worker(no_requirements, bare)[0] is True


# ---------------------------------------------------------------------------
# 4. 能力派发：不匹配的 Worker 领不到
# ---------------------------------------------------------------------------


def test_claim_requires_capability_match(db, superuser):
    _, task = _project_task(db, superuser, name="需要 nmap")
    job = queue.enqueue_job(db, task, requested_by=superuser.id, requirements={"tools": ["nmap"]})

    weak = _worker(db, name="缺工具 Worker", capabilities={"declared_tools": ["curl"]})
    assert queue.claim_job(db, weak) is None
    db.refresh(job)
    assert job.status == "QUEUED"
    assert job.generation == 1  # 领取失败不能消耗代次

    strong = _worker(db, name="有 nmap Worker", capabilities={"declared_tools": ["nmap"]})
    claimed = queue.claim_job(db, strong)
    assert claimed is not None and claimed.job_ref == job.job_ref
    db.refresh(job)
    assert job.status == "LEASED"
    assert job.generation == 2  # 每次成功领取 +1
    assert job.worker_pk == strong.id


def test_claim_skips_exhausted_and_disabled_workers(db, superuser):
    _, task = _project_task(db, superuser, name="并发占满")
    job = queue.enqueue_job(db, task, requested_by=superuser.id)

    busy = _worker(db, name="满负荷 Worker", concurrency=1)
    busy.running_tasks = 1
    db.add(busy)
    db.commit()
    assert queue.claim_job(db, busy) is None

    queue.set_worker_status(db, busy, status="draining", actor=superuser)
    busy.running_tasks = 0
    db.add(busy)
    db.commit()
    assert queue.claim_job(db, busy) is None

    db.refresh(job)
    assert job.status == "QUEUED"
    assert job.generation == 1


# ---------------------------------------------------------------------------
# 5. 并发竞争：两个 Worker 只有一个领到
# ---------------------------------------------------------------------------


def test_two_workers_compete_for_one_job_only_one_wins(db, superuser):
    _, task = _project_task(db, superuser, name="并发竞争")
    job = queue.enqueue_job(db, task, requested_by=superuser.id)

    first = _worker(db, name="竞争 A")
    second = _worker(db, name="竞争 B")

    results = []
    lock = threading.Lock()

    def _claim(worker_ref):
        from backend.db.base import SessionLocal

        session = SessionLocal()
        try:
            worker = queue.resolve_worker(session, worker_ref)
            claimed = queue.claim_job(session, worker)
            with lock:
                results.append(claimed.job_ref if claimed else None)
        finally:
            session.close()

    threads = [
        threading.Thread(target=_claim, args=(first.worker_ref,)),
        threading.Thread(target=_claim, args=(second.worker_ref,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    winners = [ref for ref in results if ref]
    assert winners == [job.job_ref], results  # 恰好一个领到，没有双领
    db.refresh(job)
    assert job.generation == 2


# ---------------------------------------------------------------------------
# 6. 执行代次栅栏
# ---------------------------------------------------------------------------


def test_generation_fence_rejects_stale_start_and_finish(db, superuser):
    _, task = _project_task(db, superuser, name="代次栅栏")
    job = queue.enqueue_job(db, task, requested_by=superuser.id)
    worker = _worker(db, name="代次 Worker")

    claimed = queue.claim_job(db, worker)
    assert claimed is not None
    stale_generation = claimed.generation - 1  # 模拟旧代次执行者
    lease_token = claimed.lease_token

    with pytest.raises(queue.InvalidLease):
        queue.start_job(db, job, lease_token=lease_token, generation=stale_generation)

    queue.start_job(db, job, lease_token=lease_token, generation=claimed.generation)
    db.refresh(job)
    assert job.status == "RUNNING"

    with pytest.raises(queue.InvalidLease):
        queue.finish_job(
            db, job, lease_token=lease_token, generation=stale_generation, status="SUCCEEDED", error=None
        )
    db.refresh(job)
    assert job.status == "RUNNING"  # 旧代次写不进结果

    queue.finish_job(
        db, job, lease_token=lease_token, generation=claimed.generation, status="SUCCEEDED", error=None
    )
    db.refresh(job)
    assert job.status == "SUCCEEDED"


def test_expired_lease_requeues_and_old_generation_cannot_overwrite(db, superuser):
    _, task = _project_task(db, superuser, name="租约过期重派")
    job = queue.enqueue_job(db, task, requested_by=superuser.id, max_attempts=3)

    old_worker = _worker(db, name="旧 Worker")
    claimed = queue.claim_job(db, old_worker)
    assert claimed is not None
    old_token = claimed.lease_token
    old_generation = claimed.generation
    queue.start_job(db, job, lease_token=old_token, generation=old_generation)

    # 人为把租约推到过期，走真实的 release_expired 路径
    job.lease_expires_at = _now() - timedelta(seconds=5)
    db.add(job)
    db.commit()
    sweep = queue.release_expired(db)
    assert sweep["requeued"] == 1, sweep
    db.refresh(job)
    assert job.status == "QUEUED"
    assert job.worker_pk is None and job.lease_token is None

    job.available_at = _now() - timedelta(seconds=1)
    db.add(job)
    db.commit()

    new_worker = _worker(db, name="新 Worker")
    reclaimed = queue.claim_job(db, new_worker)
    assert reclaimed is not None and reclaimed.job_ref == job.job_ref
    new_generation = reclaimed.generation
    assert new_generation > old_generation

    # 旧 Worker 带着旧代次回来提交：必须被拒，且不改变条目状态
    with pytest.raises(queue.InvalidLease):
        queue.finish_job(
            db, job, lease_token=old_token, generation=old_generation, status="SUCCEEDED", error=None
        )
    db.refresh(job)
    assert job.status == "LEASED"
    assert job.generation == new_generation

    # 新代次正常跑完
    queue.start_job(db, job, lease_token=reclaimed.lease_token, generation=new_generation)
    queue.finish_job(
        db, job, lease_token=reclaimed.lease_token, generation=new_generation, status="SUCCEEDED", error=None
    )
    db.refresh(job)
    assert job.status == "SUCCEEDED"
    # 旧 Worker 再提交一次：状态不能被改回，代次不变
    with pytest.raises(queue.InvalidLease):
        queue.finish_job(
            db, job, lease_token=old_token, generation=old_generation, status="FAILED", error="旧执行者晚到"
        )
    db.refresh(job)
    assert job.status == "SUCCEEDED"


def test_control_plane_sweeper_requeues_expired_lease_without_local_worker(db, superuser):
    """LOCAL_WORKER_ENABLED=false 时也必须有人扫过期租约。

    0031 把巡检挂在 LocalWorkerRuntime 的线程里：关掉本机 Worker（纯控制面 + 外部 Worker）
    就没人做租约巡检，外部 Worker 掉线会让条目永久停在 RUNNING。0032 起巡检是进程级
    后台线程 `start_queue_sweeper()`，与本机 Worker 无关。
    """
    from backend.services import worker_runtime

    _, task = _project_task(db, superuser, name="控制面巡检")
    job = queue.enqueue_job(db, task, requested_by=superuser.id, max_attempts=3)
    worker = _worker(db, name="掉线 Worker")
    claimed = queue.claim_job(db, worker)
    assert claimed is not None
    queue.start_job(db, job, lease_token=claimed.lease_token, generation=claimed.generation)
    assert job.status == "RUNNING"

    job.lease_expires_at = _now() - timedelta(seconds=5)
    db.add(job)
    db.commit()

    sweeper = worker_runtime.start_queue_sweeper(interval=1)
    try:
        deadline = time.time() + 15
        while time.time() < deadline:
            db.expire_all()
            fresh = db.get(type(job), job.id)
            if fresh.status == "QUEUED" and fresh.worker_pk is None:
                break
            time.sleep(0.5)
        db.expire_all()
        fresh = db.get(type(job), job.id)
        assert fresh.status == "QUEUED", fresh.status
        assert fresh.worker_pk is None and fresh.lease_token is None
        assert sweeper.sweeps >= 1
    finally:
        worker_runtime.stop_queue_sweeper()
    assert worker_runtime.queue_sweeper_status()["started"] is False


def test_job_payload_exposes_generation_and_requirements(db, superuser):
    _, task = _project_task(db, superuser, name="响应字段")
    job = queue.enqueue_job(
        db, task, requested_by=superuser.id, requirements={"os": "windows", "tools": ["curl"]}
    )
    payload = queue.job_to_dict(job)
    assert payload["generation"] == 1
    assert payload["requirements"] == {"os": "windows", "tools": ["curl"]}


# ---------------------------------------------------------------------------
# 7. HTTP：能力上报 + 异步执行接受 requirements
# ---------------------------------------------------------------------------


def test_http_worker_capabilities_endpoint(client, db, superuser):
    headers = factories.auth_headers(superuser)
    resp = client.post(
        "/api/v1/workers",
        json={
            "name": "HTTP 能力 Worker",
            "max_concurrency": 2,
            "capabilities": {"os_name": "Windows", "arch": "AMD64", "cpu_cores": 4, "memory_mb": 8192},
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    worker_ref, token = body["worker_ref"], body["token"]
    assert body["os_name"] == "windows" and body["arch"] == "x86_64"

    # 无令牌 / 错令牌
    assert client.post(f"/api/v1/workers/{worker_ref}/capabilities", json={"cpu_cores": 2}).status_code == 401
    assert (
        client.post(
            f"/api/v1/workers/{worker_ref}/capabilities",
            json={"cpu_cores": 2},
            headers={"X-Worker-Token": "workertok_wrong"},
        ).status_code
        == 401
    )

    # 空体 422
    assert (
        client.post(
            f"/api/v1/workers/{worker_ref}/capabilities", json={}, headers={"X-Worker-Token": token}
        ).status_code
        == 422
    )

    # 正常上报
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/capabilities",
        json={"declared_tools": ["nmap", "curl"], "environments": ["local-process"], "network_caps": ["ipv4"]},
        headers={"X-Worker-Token": token},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["declared_tools"] == ["nmap", "curl"]  # 保留上报顺序
    assert resp.json()["cpu_cores"] == 4  # 之前上报的值保留

    events = client.get(f"/api/v1/workers/{worker_ref}/events", headers=headers).json()
    assert any(e["event_type"] == "capabilities_updated" for e in events)

    # 落审计
    from backend.db.models import AuditLog

    audits = db.scalars(select(AuditLog).where(AuditLog.action == "worker.capabilities")).all()
    assert audits


def test_http_execute_async_accepts_requirements(client, db, superuser):
    _, task = _project_task(db, superuser, name="异步派发要求")
    headers = factories.auth_headers(superuser)
    resp = client.post(
        f"/api/v1/tasks/{task.task_id}/execute-async",
        json={"requirements": {"os": "windows", "tools": ["curl"], "min_memory_mb": 1024}},
        headers=headers,
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    job = db.scalar(select(TaskQueue).where(TaskQueue.job_ref == body["job"]["job_ref"]))
    assert job is not None
    assert job.requirements == {"os": "windows", "tools": ["curl"], "min_memory_mb": 1024}
    assert job.generation == 1


def test_local_worker_capabilities_are_really_detected():
    from backend.services import worker_runtime

    caps = worker_runtime.detect_local_capabilities()
    assert caps["os_name"] in {"windows", "linux", "darwin", "macos", "unknown"}
    assert caps.get("cpu_cores", 0) >= 1
    assert "environments" in caps and caps["environments"]
    # 只报真实探测到的工具：声明项必须是本机 which 得到的
    import shutil

    for tool in caps.get("declared_tools", []):
        assert shutil.which(tool), tool


def test_http_worker_claim_start_finish_protocol_with_fencing(client, db, superuser):
    """外部 Worker 的 HTTP 协议：claim → start → finish，代次不符 409，旧结果写不进。"""
    headers = factories.auth_headers(superuser)
    resp = client.post(
        "/api/v1/workers",
        json={
            "name": "协议 Worker",
            "max_concurrency": 1,
            "capabilities": {"os_name": "linux", "arch": "x86_64", "declared_tools": ["curl"]},
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    worker_ref, token = resp.json()["worker_ref"], resp.json()["token"]
    auth = {"X-Worker-Token": token}

    # 空队列：204，不是错误
    assert client.post(f"/api/v1/workers/{worker_ref}/jobs/claim", headers=auth).status_code == 204
    assert client.post(f"/api/v1/workers/{worker_ref}/jobs/claim").status_code == 401

    _, task = _project_task(db, superuser, name="协议任务")
    job = queue.enqueue_job(db, task, requested_by=superuser.id, requirements={"tools": ["curl"]})

    resp = client.post(f"/api/v1/workers/{worker_ref}/jobs/claim", headers=auth)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["job_ref"] == job.job_ref
    assert body["generation"] == 2
    assert body["task"]["task_id"] == task.task_id
    lease_token = body["lease_token"]
    assert lease_token

    # 代次不符：启动被拒
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/jobs/{job.job_ref}/start",
        json={"lease_token": lease_token, "generation": 1},
        headers=auth,
    )
    assert resp.status_code == 409, resp.text

    resp = client.post(
        f"/api/v1/workers/{worker_ref}/jobs/{job.job_ref}/start",
        json={"lease_token": lease_token, "generation": 2},
        headers=auth,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "RUNNING"

    # Worker 不能把条目写成 CANCELLED
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/jobs/{job.job_ref}/finish",
        json={"lease_token": lease_token, "generation": 2, "status": "CANCELLED"},
        headers=auth,
    )
    assert resp.status_code == 422, resp.text

    # 旧代次回写被拒，条目仍是 RUNNING
    resp = client.post(
        f"/api/v1/workers/{worker_ref}/jobs/{job.job_ref}/finish",
        json={"lease_token": lease_token, "generation": 1, "status": "SUCCEEDED"},
        headers=auth,
    )
    assert resp.status_code == 409, resp.text
    db.refresh(job)
    assert job.status == "RUNNING"

    resp = client.post(
        f"/api/v1/workers/{worker_ref}/jobs/{job.job_ref}/finish",
        json={"lease_token": lease_token, "generation": 2, "status": "FAILED", "error": "协议探针：无真实执行"},
        headers=auth,
    )
    assert resp.status_code == 200, resp.text
    db.refresh(job)
    assert job.status == "FAILED"
    assert "协议探针" in (job.last_error or "")

    # 别的 Worker 令牌不能操作该条目
    other = client.post("/api/v1/workers", json={"name": "旁观 Worker"}, headers=headers).json()
    resp = client.post(
        f"/api/v1/workers/{other['worker_ref']}/jobs/{job.job_ref}/start",
        json={"lease_token": lease_token, "generation": 2},
        headers={"X-Worker-Token": other["token"]},
    )
    assert resp.status_code == 404, resp.text

