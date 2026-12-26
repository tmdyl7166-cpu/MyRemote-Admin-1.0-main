"""持久化任务队列与 Worker 台账（TASK-QUEUE-001 / 迁移 0031）

为什么要有这一层（审计结论）：

- 旧实现是**进程内** `ThreadPoolExecutor(4)` + 内存 `set`（`services/execution_runner.py`）：
  进程重启后排队的任务直接标 `UNKNOWN`，等于队列被丢弃；也没有"谁在执行""执行者还活着吗"
  这类事实可查。
- 本模块把"执行请求"和"执行者"都落库：队列条目有租约（Worker 挂了租约自然过期，
  由 `release_expired` 重排或进 `DEAD_LETTER`），Worker 有令牌与心跳，在线与否按最后一次
  心跳计算。

边界（必须保持）：

- **不执行任何工具**：本模块只做排队/领取/租约/状态机；真正的执行仍在
  `services/executor.execute_task`。
- **不新增权限体系**：队列读用 `task.read`、取消/重试用 `task.update`；Worker 台账复用
  `node.read` / `node.manage`。
- **取消不撒谎**：`QUEUED` 可立即取消；`LEASED/RUNNING` 只能登记 `cancel_requested`，
  因为已经在跑的子进程无法从另一个线程安全中断。接口返回值必须区分这两种语义。
"""

from __future__ import annotations

import hmac
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db.models import ExecutionNodes, TaskQueue, TestTasks, WorkerEvents, Workers
from backend.services.events import record_task_event
from backend.services.execution_nodes import (
    _as_utc,
    generate_token,
    hash_token,
    utcnow,
)

# --- 常量 ---

QUEUE_STATUSES = (
    "QUEUED",
    "LEASED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
    "TIMEOUT",
    "DEAD_LETTER",
)
OPEN_STATUSES = ("QUEUED", "LEASED", "RUNNING")
TERMINAL_STATUSES = ("SUCCEEDED", "FAILED", "CANCELLED", "TIMEOUT", "DEAD_LETTER")

DEFAULT_LEASE_SECONDS = 300
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_TIMEOUT_SECONDS = 1800
RETRY_BACKOFF_SECONDS = 30
WORKER_HEARTBEAT_TIMEOUT_SECONDS = 90
WORKER_MAX_CONCURRENCY_LIMIT = 32
WORKER_MANAGED_STATUSES = ("offline", "draining", "disabled")


# --- 异常 ---

class QueueError(Exception):
    pass


class JobNotFound(QueueError):
    pass


class JobAlreadyQueued(QueueError):
    """同一任务已有未结束的队列条目（由部分唯一索引与显式检查共同保证）。"""


class InvalidLease(QueueError):
    pass


class JobNotCancellable(QueueError):
    pass


class WorkerError(Exception):
    pass


class InvalidWorkerToken(WorkerError):
    pass


class WorkerDisabled(WorkerError):
    pass


class InvalidWorkerStatus(WorkerError):
    pass


# --- 编号 / 令牌 ---

def new_job_ref() -> str:
    return f"JOB-{uuid.uuid4().hex[:8].upper()}"


def new_worker_ref() -> str:
    return f"WRK-{uuid.uuid4().hex[:8].upper()}"


def new_worker_event_ref() -> str:
    return f"WEV-{uuid.uuid4().hex[:10].upper()}"


def new_lease_token() -> str:
    return f"lease_{uuid.uuid4().hex}"


def worker_token_bundle() -> Tuple[str, str, str]:
    """Worker 令牌：与执行节点同一套摘要机制，但前缀区分（`workertok_`）。"""
    plaintext = f"workertok_{uuid.uuid4().hex}{uuid.uuid4().hex}"
    return plaintext, hash_token(plaintext), plaintext[-6:]


# --- 队列：入队 / 领取 / 租约 ---

def open_job_for_task(db: Session, task_id: str) -> Optional[TaskQueue]:
    return db.scalar(
        select(TaskQueue).where(TaskQueue.task_id == task_id, TaskQueue.status.in_(OPEN_STATUSES))
    )


def enqueue_job(
    db: Session,
    task: TestTasks,
    *,
    requested_by: Optional[str] = None,
    priority: Optional[int] = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
    requirements: Optional[Dict[str, Any]] = None,
) -> TaskQueue:
    """把任务放入持久化队列；同一任务已有未结束条目时抛 `JobAlreadyQueued`。"""
    existing = open_job_for_task(db, task.id)
    if existing is not None:
        raise JobAlreadyQueued(f"任务 {task.task_id} 已有未结束的队列条目 {existing.job_ref}")

    now = utcnow()
    # 显式传 None 与不传等价：回落到默认值，别让调用方因为省略可选参数而报 TypeError
    max_attempts = DEFAULT_MAX_ATTEMPTS if max_attempts is None else max_attempts
    timeout_seconds = DEFAULT_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    lease_seconds = DEFAULT_LEASE_SECONDS if lease_seconds is None else lease_seconds
    job = TaskQueue(
        id=str(uuid.uuid4()),
        job_ref=new_job_ref(),
        task_id=task.id,
        campaign_id=task.campaign_id,
        requested_by=requested_by,
        status="QUEUED",
        priority=priority if priority is not None else (task.priority or 100),
        attempt=0,
        max_attempts=max(1, int(max_attempts)),
        available_at=now,
        timeout_seconds=max(30, int(timeout_seconds)),
        lease_seconds=max(30, int(lease_seconds)),
        cancel_requested=False,
        generation=1,
        requirements=normalize_requirements(requirements),
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError as exc:  # 部分唯一索引兜底（并发入队）
        db.rollback()
        raise JobAlreadyQueued(f"任务 {task.task_id} 已有未结束的队列条目（并发入队被数据库拒绝）") from exc
    db.refresh(job)
    _record_job_event(
        db,
        job,
        task,
        event_type="execution_queued",
        status="QUEUED",
        message=f"任务 {task.task_id} 已入队 {job.job_ref}（优先级 {job.priority}，上限 {job.max_attempts} 次尝试）",
        payload={"max_attempts": job.max_attempts},
    )
    return job


def claim_job(
    db: Session,
    worker: Workers,
    *,
    now: Optional[datetime] = None,
) -> Optional[TaskQueue]:
    """为 Worker 领取一条**能力匹配**的可执行条目（CAS：只有仍为 QUEUED 才算领到）。

    派发规则（TASK-QUEUE-002）：

    - 只要 Worker 未停用/排空，且 `running_tasks < max_concurrency`；
    - 队列条目的 `requirements` 必须被该 Worker 自报的能力满足（空 = 不限制）；
    - 绑定节点被人工停用的 Worker 不领取新任务；
    - 领取即 `generation + 1`：旧代次（租约过期后被重新派发）的 Worker 回写会被拒绝。

    说明：这是**拉取式**派发——忙的 Worker 不来领取，因此天然趋近 least-loaded；
    不做服务端推送，避免引入第二套调度通道。
    """
    now = now or utcnow()
    if worker.configured_status in ("disabled", "draining"):
        return None
    if int(worker.running_tasks or 0) >= int(worker.max_concurrency or 1):
        return None
    node = db.get(ExecutionNodes, worker.node_pk) if worker.node_pk else None
    if node is not None and node.configured_status in ("disabled", "draining"):
        return None

    cand_q = (
        select(TaskQueue)
        .where(
            TaskQueue.status == "QUEUED",
            TaskQueue.available_at <= now,
            TaskQueue.cancel_requested.is_(False),
        )
        .order_by(TaskQueue.priority.desc(), TaskQueue.created_at.asc())
        .limit(50)
    )
    candidates = list(db.scalars(cand_q).all())
    for job in candidates:
        matched, reason = match_job_to_worker(job, worker)
        if not matched:
            continue
        lease_token = new_lease_token()
        lease_expires = now + timedelta(seconds=job.lease_seconds or DEFAULT_LEASE_SECONDS)
        result = db.execute(
            update(TaskQueue)
            .where(TaskQueue.id == job.id, TaskQueue.status == "QUEUED")
            .values(
                status="LEASED",
                lease_token=lease_token,
                lease_expires_at=lease_expires,
                worker_pk=worker.id,
                attempt=TaskQueue.attempt + 1,
                generation=TaskQueue.generation + 1,
                updated_at=now,
            )
        )
        db.commit()
        if result.rowcount != 1:  # 被别的 Worker 抢先领取
            continue
        db.refresh(job)
        worker.running_tasks = int(worker.running_tasks or 0) + 1
        worker.updated_at = now
        db.add(worker)
        db.commit()
        task = db.get(TestTasks, job.task_id)
        _record_job_event(
            db,
            job,
            task,
            event_type="job_leased",
            status="LEASED",
            message=f"{worker.worker_ref} 领取 {job.job_ref}（第 {job.attempt}/{job.max_attempts} 次尝试）",
            payload={"worker_ref": worker.worker_ref, "attempt": job.attempt},
        )
        return job
    return None


def start_job(
    db: Session,
    job: TaskQueue,
    *,
    lease_token: str,
    execution_id: Optional[str] = None,
    generation: Optional[int] = None,
    now: Optional[datetime] = None,
) -> TaskQueue:
    """LEASED → RUNNING；租约延长到 `timeout_seconds`（执行期间由 Worker 续租）。

    `generation` 传入时要求与当前代次一致：租约过期被重新派发后，旧 Worker 不能把
    新代次的条目改成 RUNNING。
    """
    now = now or utcnow()
    if job.status != "LEASED" or job.lease_token != lease_token:
        raise InvalidLease(f"队列条目 {job.job_ref} 当前状态 {job.status}，无法以该租约启动")
    if generation is not None and int(generation) != int(job.generation or 1):
        raise InvalidLease(
            f"队列条目 {job.job_ref} 已进入第 {job.generation} 代，旧代次 {generation} 不得启动"
        )
    lease_expires = now + timedelta(seconds=job.lease_seconds or DEFAULT_LEASE_SECONDS)
    result = db.execute(
        update(TaskQueue)
        .where(TaskQueue.id == job.id, TaskQueue.status == "LEASED", TaskQueue.lease_token == lease_token)
        .values(
            status="RUNNING",
            started_at=now,
            lease_expires_at=lease_expires,
            execution_id=execution_id,
            updated_at=now,
        )
    )
    db.commit()
    if result.rowcount != 1:
        raise InvalidLease(f"队列条目 {job.job_ref} 启动失败（租约已被占用或过期）")
    db.refresh(job)
    task = db.get(TestTasks, job.task_id)
    _record_job_event(
        db,
        job,
        task,
        event_type="job_started",
        status="RUNNING",
        message=f"{job.job_ref} 开始执行（第 {job.attempt} 次尝试）",
        payload={"worker_ref": _worker_ref(db, job), "execution_id": execution_id},
    )
    return job


def renew_lease(
    db: Session,
    job: TaskQueue,
    *,
    lease_token: str,
    extra_seconds: Optional[int] = None,
    now: Optional[datetime] = None,
) -> bool:
    now = now or utcnow()
    seconds = extra_seconds or job.lease_seconds or DEFAULT_LEASE_SECONDS
    result = db.execute(
        update(TaskQueue)
        .where(
            TaskQueue.id == job.id,
            TaskQueue.status.in_(("LEASED", "RUNNING")),
            TaskQueue.lease_token == lease_token,
        )
        .values(lease_expires_at=now + timedelta(seconds=seconds), updated_at=now)
    )
    db.commit()
    return result.rowcount == 1


def finish_job(
    db: Session,
    job: TaskQueue,
    *,
    lease_token: Optional[str] = None,
    status: str,
    execution_id: Optional[str] = None,
    error: Optional[str] = None,
    generation: Optional[int] = None,
    now: Optional[datetime] = None,
) -> TaskQueue:
    """结束条目：只允许终态；未知状态直接拒绝（不猜测）。

    代次栅栏（fencing）：传入 `generation` 时必须与当前代次一致，否则抛 `InvalidLease`，
    旧 Worker 的迟到结果不会覆盖新执行者的条目状态。
    """
    if status not in TERMINAL_STATUSES:
        raise QueueError(f"不是终态：{status}")
    now = now or utcnow()
    if generation is not None and int(generation) != int(job.generation or 1):
        raise InvalidLease(
            f"队列条目 {job.job_ref} 已进入第 {job.generation} 代，旧代次 {generation} 的结果被拒绝"
        )
    conditions = [TaskQueue.id == job.id, TaskQueue.status.in_(("LEASED", "RUNNING"))]
    if lease_token is not None:
        conditions.append(TaskQueue.lease_token == lease_token)
    if generation is not None:
        conditions.append(TaskQueue.generation == int(generation))
    result = db.execute(
        update(TaskQueue)
        .where(*conditions)
        .values(
            status=status,
            finished_at=now,
            last_error=error,
            execution_id=execution_id or job.execution_id,
            lease_token=None,
            cancel_requested=False,
            updated_at=now,
        )
    )
    db.commit()
    if result.rowcount != 1:
        raise InvalidLease(f"队列条目 {job.job_ref} 结束失败（状态 {job.status} 或租约不匹配）")
    db.refresh(job)
    worker = db.get(Workers, job.worker_pk) if job.worker_pk else None
    if worker is not None:
        worker.running_tasks = max(0, int(worker.running_tasks or 0) - 1)
        worker.updated_at = now
        db.add(worker)
        db.commit()
    task = db.get(TestTasks, job.task_id)
    _record_job_event(
        db,
        job,
        task,
        event_type=f"job_{status.lower()}",
        status=status,
        message=f"{job.job_ref} 结束：{status}" + (f"（{error}）" if error else ""),
        payload={"worker_ref": worker.worker_ref if worker else None, "execution_id": job.execution_id},
    )
    return job


def release_expired(db: Session, *, now: Optional[datetime] = None) -> Dict[str, int]:
    """扫租约过期条目：能重试的回 QUEUED（退避），超过 `max_attempts` 进 DEAD_LETTER。"""
    now = now or utcnow()
    rows = list(
        db.scalars(
            select(TaskQueue).where(
                TaskQueue.status.in_(("LEASED", "RUNNING")),
                TaskQueue.lease_expires_at.is_not(None),
                TaskQueue.lease_expires_at <= now,
            )
        ).all()
    )
    requeued = 0
    dead = 0
    for job in rows:
        task = db.get(TestTasks, job.task_id)
        worker = db.get(Workers, job.worker_pk) if job.worker_pk else None
        previous_worker_ref = worker.worker_ref if worker is not None else None
        if worker is not None:
            worker.running_tasks = max(0, int(worker.running_tasks or 0) - 1)
            worker.updated_at = now
            db.add(worker)
        if job.attempt < job.max_attempts:
            job.status = "QUEUED"
            job.lease_token = None
            job.lease_expires_at = None
            # 重排时必须断开旧执行者：否则条目上挂着一个"已完成/已失联"的 Worker，
            # 后续代次与旧执行者的归属会混在一起（TASK-QUEUE-002）
            job.worker_pk = None
            job.started_at = None
            job.available_at = now + timedelta(seconds=RETRY_BACKOFF_SECONDS * max(1, job.attempt))
            job.last_error = "租约过期（Worker 未续租），已重新排队"
            job.updated_at = now
            db.add(job)
            db.commit()
            requeued += 1
            _record_job_event(
                db,
                job,
                task,
                event_type="job_lease_expired",
                status="QUEUED",
                message=f"{job.job_ref} 租约过期，第 {job.attempt}/{job.max_attempts} 次尝试失败，已退避重排",
                payload={
                    "backoff_seconds": RETRY_BACKOFF_SECONDS * max(1, job.attempt),
                    "previous_worker_ref": previous_worker_ref,
                    "generation": int(job.generation or 1),
                },
            )
        else:
            job.status = "DEAD_LETTER"
            job.finished_at = now
            job.last_error = "租约反复过期，超过最大尝试次数"
            job.lease_token = None
            job.lease_expires_at = None
            job.updated_at = now
            db.add(job)
            db.commit()
            dead += 1
            _record_job_event(
                db,
                job,
                task,
                event_type="job_dead_letter",
                status="DEAD_LETTER",
                message=f"{job.job_ref} 超过最大尝试次数 {job.max_attempts}，转入 DEAD_LETTER（需人工处理）",
                payload={"attempt": job.attempt},
            )
    return {"requeued": requeued, "dead_lettered": dead, "scanned": len(rows)}


def request_cancel(
    db: Session,
    job: TaskQueue,
    *,
    actor: Any = None,
    reason: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """取消：排队中立即生效；执行中先尝试真实终止受监督进程，再如实返回结果。

    TASK-EXECUTION-004：执行中的任务不再只是"登记请求"——若执行走了受监督子进程，
    这里会真的终止整棵进程树并等它退出；如果执行是进程内 Python 调用（没有子进程可杀），
    仍然如实返回 `effective=False`，绝不谎报已中断。
    """
    now = now or utcnow()
    task = db.get(TestTasks, job.task_id)
    if job.status in TERMINAL_STATUSES:
        raise JobNotCancellable(f"队列条目 {job.job_ref} 已是终态 {job.status}")
    if job.status == "QUEUED":
        result = db.execute(
            update(TaskQueue)
            .where(TaskQueue.id == job.id, TaskQueue.status == "QUEUED")
            .values(
                status="CANCELLED",
                cancel_requested=True,
                finished_at=now,
                last_error=reason or "排队中被取消",
                updated_at=now,
            )
        )
        db.commit()
        if result.rowcount != 1:
            raise JobNotCancellable(f"队列条目 {job.job_ref} 状态已变化，取消未生效")
        db.refresh(job)
        _record_job_event(
            db,
            job,
            task,
            event_type="job_cancelled",
            status="CANCELLED",
            message=f"{job.job_ref} 在排队阶段被取消" + (f"：{reason}" if reason else ""),
            payload={"actor": _actor_name(actor), "effective": True},
        )
        # 任务状态收敛：排队阶段取消时任务还没真正跑过，必须把任务从 QUEUED 收敛到 CANCELLED，
        # 否则任务会永久挂在 QUEUED，下次启动收敛时被误判成"孤儿 UNKNOWN"（TASK-QUEUE-002 修复）
        if task is not None and task.status in ("QUEUED", "APPROVED"):
            task.status = "CANCELLED"
            task.updated_at = now
            db.add(task)
            db.commit()
            record_task_event(
                db,
                task_id=task.task_id,
                campaign_id=task.campaign_id,
                event_type="job_cancelled",
                status="CANCELLED",
                action="queue_cancel",
                source="task_queue",
                message=f"任务未执行即被取消（{reason or '未填写原因'}）",
                payload={"job_ref": job.job_ref, "actor": _actor_name(actor)},
            )
            db.commit()
        return {"job": job, "effective": True, "detail": "排队中，已立即取消"}

    db.execute(
        update(TaskQueue)
        .where(TaskQueue.id == job.id)
        .values(cancel_requested=True, last_error=reason or "已登记取消请求", updated_at=now)
    )
    db.commit()
    db.refresh(job)

    # 先看有没有真实的受监督进程：有的就真杀，没有就如实说只能协作式取消
    from backend.services import process_control as pc

    kill = pc.request_cancel("task", task.task_id if task is not None else job.job_ref,
                             reason=pc.KILL_CANCEL, note=reason)
    if kill.get("supervised"):
        alive = [item for item in kill["terminated"] if item.get("pid_alive")]
        effective = not alive
        detail = (
            "已终止受监督进程并确认退出"
            if effective
            else f"已发出终止，但仍有 {len(alive)} 个进程存活（未报告取消成功）"
        )
    else:
        effective = False
        detail = "已在执行：当前执行没有受监督子进程（进程内调用），只能协作式取消，请求已登记"

    _record_job_event(
        db,
        job,
        task,
        event_type="job_cancel_requested",
        status=job.status,
        message=f"{job.job_ref} 取消请求：{detail}" + (f"（{reason}）" if reason else ""),
        payload={"actor": _actor_name(actor), "effective": effective, "process_control": kill},
    )
    return {
        "job": job,
        "effective": effective,
        "supervised": bool(kill.get("supervised")),
        "processes": kill.get("terminated") or [],
        "detail": detail,
    }


def retry_job(db: Session, job: TaskQueue, *, actor: Any = None, now: Optional[datetime] = None) -> TaskQueue:
    """把终态失败条目重新放回队列（保留历史 attempt，不重置为 0）。"""
    now = now or utcnow()
    if job.status not in ("FAILED", "DEAD_LETTER", "TIMEOUT", "CANCELLED"):
        raise JobNotCancellable(f"队列条目 {job.job_ref} 当前 {job.status}，不需要重试")
    if open_job_for_task(db, job.task_id) is not None:
        raise JobAlreadyQueued(f"任务 {job.task_id} 已有未结束的队列条目，不能重复入队")
    result = db.execute(
        update(TaskQueue)
        .where(TaskQueue.id == job.id, TaskQueue.status == job.status)
        .values(
            status="QUEUED",
            available_at=now,
            cancel_requested=False,
            last_error=None,
            finished_at=None,
            lease_token=None,
            lease_expires_at=None,
            worker_pk=None,
            updated_at=now,
            max_attempts=func.max(TaskQueue.max_attempts, TaskQueue.attempt + 1),
        )
    )
    db.commit()
    if result.rowcount != 1:
        raise JobNotCancellable(f"队列条目 {job.job_ref} 重试失败（状态已变化）")
    db.refresh(job)
    task = db.get(TestTasks, job.task_id)
    _record_job_event(
        db,
        job,
        task,
        event_type="job_requeued",
        status="QUEUED",
        message=f"{job.job_ref} 由 {_actor_name(actor)} 重新入队（新上限 {job.max_attempts}）",
        payload={"actor": _actor_name(actor)},
    )
    return job


# --- 队列：查询与汇总 ---

def resolve_job(db: Session, ref: str) -> Optional[TaskQueue]:
    return db.scalar(select(TaskQueue).where(TaskQueue.job_ref == ref))


def list_jobs(
    db: Session,
    *,
    query=None,
    limit: int = 200,
) -> List[TaskQueue]:
    stmt = select(TaskQueue).order_by(TaskQueue.created_at.desc())
    if query is not None:
        stmt = query
    return list(db.scalars(stmt.limit(max(1, min(limit, 500)))).all())


def job_to_dict(
    job: TaskQueue,
    *,
    task: Optional[TestTasks] = None,
    worker_ref: Optional[str] = None,
) -> Dict[str, Any]:
    now = utcnow()
    lease_expires = _as_utc(job.lease_expires_at)
    return {
        "job_ref": job.job_ref,
        "task_id": task.task_id if task is not None else None,
        "task_pk": job.task_id,
        "task_name": task.name if task is not None else None,
        "task_status": task.status if task is not None else None,
        "campaign_id": job.campaign_id,
        "requested_by": job.requested_by,
        "status": job.status,
        "priority": job.priority,
        "attempt": job.attempt,
        "max_attempts": job.max_attempts,
        "available_at": _iso(_as_utc(job.available_at)),
        "lease_expires_at": _iso(lease_expires),
        "lease_expired": bool(lease_expires and lease_expires <= now and job.status in ("LEASED", "RUNNING")),
        "worker_ref": worker_ref,
        "execution_id": job.execution_id,
        "cancel_requested": bool(job.cancel_requested),
        "generation": int(job.generation or 1),
        "requirements": job.requirements or {},
        "timeout_seconds": job.timeout_seconds,
        "last_error": job.last_error,
        "started_at": _iso(_as_utc(job.started_at)),
        "finished_at": _iso(_as_utc(job.finished_at)),
        "created_at": _iso(_as_utc(job.created_at)),
        "updated_at": _iso(_as_utc(job.updated_at)),
    }


def summarize_jobs(db: Session, jobs: Sequence[TaskQueue]) -> Dict[str, Any]:
    by_status: Dict[str, int] = {code: 0 for code in QUEUE_STATUSES}
    for job in jobs:
        by_status[job.status] = by_status.get(job.status, 0) + 1
    now = utcnow()
    expired = sum(
        1
        for job in jobs
        if job.status in ("LEASED", "RUNNING")
        and _as_utc(job.lease_expires_at) is not None
        and _as_utc(job.lease_expires_at) <= now
    )
    waiting = sum(1 for job in jobs if job.status == "QUEUED")
    workers_total = db.scalar(select(func.count(Workers.id))) or 0
    return {
        "total": len(jobs),
        "by_status": by_status,
        "waiting": waiting,
        "expired_leases": expired,
        "cancel_requested": sum(1 for job in jobs if job.cancel_requested),
        "workers_total": workers_total,
        "generated_at": now.isoformat(),
    }


# --- Worker ---

REQUIREMENT_KEYS = ("os", "arch", "tools", "env_types", "min_memory_mb")
CAPABILITY_LIST_KEYS = ("declared_tools", "network_caps", "environments")

_OS_ALIASES = {
    "windows": "windows",
    "win": "windows",
    "win32": "windows",
    "nt": "windows",
    "linux": "linux",
    "gnu/linux": "linux",
    "darwin": "macos",
    "macos": "macos",
    "mac": "macos",
}
_ARCH_ALIASES = {
    "amd64": "x86_64",
    "x86-64": "x86_64",
    "x64": "x86_64",
    "x86_64": "x86_64",
    "i386": "x86",
    "i686": "x86",
    "x86": "x86",
    "arm64": "arm64",
    "aarch64": "arm64",
    "armv7l": "armv7",
}


def normalize_os_name(value: Any) -> Optional[str]:
    if not value:
        return None
    text = str(value).strip().lower()
    return _OS_ALIASES.get(text, text)


def normalize_arch(value: Any) -> Optional[str]:
    if not value:
        return None
    text = str(value).strip().lower()
    return _ARCH_ALIASES.get(text, text)


def normalize_requirements(raw: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """规整派发要求：只保留白名单键；空值/空列表一律丢弃（表示不限制）。"""
    if not raw:
        return None
    cleaned: Dict[str, Any] = {}
    for key in REQUIREMENT_KEYS:
        value = raw.get(key)
        if value in (None, "", []):
            continue
        if key in ("tools", "env_types"):
            # tools / env_types 统一小写后再去重：匹配时也是大小写无关的
            items = (
                [str(item).strip().lower() for item in value if str(item).strip()]
                if isinstance(value, (list, tuple))
                else []
            )
            if items:
                cleaned[key] = sorted(set(items))
        elif key == "min_memory_mb":
            try:
                number = int(value)
            except (TypeError, ValueError):
                continue
            if number > 0:
                cleaned[key] = number
        else:
            cleaned[key] = str(value).strip().lower()
    if "os" in cleaned:
        cleaned["os"] = normalize_os_name(cleaned["os"])
    if "arch" in cleaned:
        cleaned["arch"] = normalize_arch(cleaned["arch"])
    return cleaned or None


def match_job_to_worker(job: TaskQueue, worker: Workers) -> Tuple[bool, str]:
    """判断 Worker 能力是否满足条目要求；返回 (是否匹配, 不匹配原因)。

    规则：`requirements` 为空 = 不限制；否则逐项比对 Worker **自报**的能力，
    缺字段视为不匹配（不猜默认值，也不假设 Worker 什么都能干）。
    """
    requirements = job.requirements if isinstance(job.requirements, dict) else None
    if not requirements:
        return True, "无派发要求"
    missing: List[str] = []
    if requirements.get("os") and normalize_os_name(worker.os_name) != requirements["os"]:
        missing.append(f"系统 {worker.os_name or '未上报'} ≠ {requirements['os']}")
    if requirements.get("arch") and normalize_arch(worker.arch) != requirements["arch"]:
        missing.append(f"架构 {worker.arch or '未上报'} ≠ {requirements['arch']}")
    tools_required = requirements.get("tools") or []
    if tools_required:
        have = {str(item).lower() for item in (worker.declared_tools or [])}
        lack = [tool for tool in tools_required if str(tool).lower() not in have]
        if lack:
            missing.append(f"缺少工具 {', '.join(lack)}")
    env_required = requirements.get("env_types") or []
    if env_required:
        accepts = {str(item).lower() for item in (worker.environments or [])}
        if not accepts.intersection({str(item).lower() for item in env_required}):
            missing.append(f"不支持环境类型 {', '.join(env_required)}")
    need_memory = requirements.get("min_memory_mb")
    if need_memory:
        memory = worker.memory_mb
        if memory is None or int(memory) < int(need_memory):
            missing.append(f"内存 {memory if memory is not None else '未上报'}MB < {need_memory}MB")
    if missing:
        return False, "；".join(missing)
    return True, "能力匹配"


def set_worker_capabilities(
    db: Session,
    worker: Workers,
    *,
    payload: Dict[str, Any],
    actor: Any = None,
    now: Optional[datetime] = None,
) -> Workers:
    """写入 Worker 本机自检后上报的能力（不推断、不补默认值）。"""
    now = now or utcnow()
    scalar_fields = ("os_name", "arch", "cpu_cores", "memory_mb", "version", "host")
    changed: Dict[str, Any] = {}
    for field in scalar_fields:
        if field not in payload:
            continue
        value = payload.get(field)
        if value is None or value == "":
            continue
        if field in ("cpu_cores", "memory_mb"):
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise WorkerError(f"{field} 必须是整数")
            if value <= 0:
                raise WorkerError(f"{field} 必须大于 0")
        else:
            value = str(value).strip()[:64]
            if field == "os_name":
                value = normalize_os_name(value) or value
            elif field == "arch":
                value = normalize_arch(value) or value
        setattr(worker, field, value)
        changed[field] = value
    for field in CAPABILITY_LIST_KEYS:
        if field not in payload:
            continue
        raw = payload.get(field)
        items = [str(item).strip() for item in raw] if isinstance(raw, (list, tuple)) else []
        setattr(worker, field, _clean_tags(items) or None)
        changed[field] = getattr(worker, field)
    if "runtime_versions" in payload:
        raw_versions = payload.get("runtime_versions")
        if isinstance(raw_versions, dict):
            worker.runtime_versions = {str(k)[:40]: str(v)[:40] for k, v in raw_versions.items()}
            changed["runtime_versions"] = worker.runtime_versions
    if "capability_tags" in payload:
        raw_tags = payload.get("capability_tags")
        items = [str(item).strip() for item in raw_tags] if isinstance(raw_tags, (list, tuple)) else []
        worker.capability_tags = _clean_tags(items) or None
        changed["capability_tags"] = worker.capability_tags
    worker.updated_at = now
    db.add(worker)
    db.commit()
    db.refresh(worker)
    _record_worker_event(
        db,
        worker,
        event_type="capabilities_updated",
        actor=actor,
        detail={"changed": sorted(changed.keys())},
    )
    return worker


def resolve_worker(db: Session, ref: str) -> Optional[Workers]:
    return db.scalar(select(Workers).where(Workers.worker_ref == ref))


def effective_worker_status(worker: Workers, *, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or utcnow()
    last = _as_utc(worker.last_heartbeat_at)
    age = int((now - last).total_seconds()) if last is not None else None
    if worker.configured_status == "disabled":
        return {"status": "disabled", "reason": "管理员已停用该 Worker，心跳被拒绝", "heartbeat_age_seconds": age, "stale": True}
    if worker.configured_status == "draining":
        return {"status": "draining", "reason": "已进入排空状态：不再领取新条目", "heartbeat_age_seconds": age, "stale": False}
    if last is None:
        return {"status": "offline", "reason": "从未上报心跳", "heartbeat_age_seconds": None, "stale": True}
    if age is not None and age > WORKER_HEARTBEAT_TIMEOUT_SECONDS:
        return {
            "status": "heartbeat_timeout",
            "reason": f"最后一次心跳在 {age} 秒前，超过 {WORKER_HEARTBEAT_TIMEOUT_SECONDS} 秒阈值",
            "heartbeat_age_seconds": age,
            "stale": True,
        }
    return {"status": "online", "reason": "心跳在阈值内", "heartbeat_age_seconds": age, "stale": False}


def register_worker(
    db: Session,
    *,
    name: str,
    host: Optional[str] = None,
    process_id: Optional[int] = None,
    version: Optional[str] = None,
    node_ref: Optional[str] = None,
    max_concurrency: int = 2,
    capability_tags: Optional[Iterable[str]] = None,
    capabilities: Optional[Dict[str, Any]] = None,
    actor: Any = None,
    notes: Optional[str] = None,
) -> Tuple[Workers, str]:
    from backend.services import execution_nodes as nodes_service

    name = (name or "").strip()
    if not name:
        raise ValueError("Worker 名称不能为空")
    if not (1 <= int(max_concurrency) <= WORKER_MAX_CONCURRENCY_LIMIT):
        raise ValueError(f"并发上限必须在 1–{WORKER_MAX_CONCURRENCY_LIMIT} 之间")

    node_pk = None
    node_ref_value = None
    if node_ref:
        node = nodes_service.resolve_node(db, node_ref)
        if node is None:
            raise ValueError(f"执行节点不存在：{node_ref}")
        node_pk = node.id
        node_ref_value = node.node_ref

    plaintext, token_hash, token_hint = worker_token_bundle()
    now = utcnow()
    worker = Workers(
        id=str(uuid.uuid4()),
        worker_ref=new_worker_ref(),
        name=name,
        host=host,
        process_id=process_id,
        version=version,
        node_pk=node_pk,
        configured_status="offline",
        status="offline",
        capability_tags=_clean_tags(capability_tags),
        max_concurrency=int(max_concurrency),
        running_tasks=0,
        started_at=now,
        last_heartbeat_at=None,
        token_hash=token_hash,
        token_hint=token_hint,
        notes=notes,
        created_by=getattr(actor, "id", None),
        created_at=now,
        updated_at=now,
    )
    caps = capabilities if isinstance(capabilities, dict) else {}
    for field in ("os_name", "arch"):
        if caps.get(field):
            text = str(caps[field]).strip()
            setattr(worker, field, (normalize_os_name(text) if field == "os_name" else normalize_arch(text)) or text[:32])
    for field in ("cpu_cores", "memory_mb"):
        if caps.get(field) not in (None, ""):
            try:
                number = int(caps[field])
            except (TypeError, ValueError):
                raise ValueError(f"{field} 必须是整数")
            if number <= 0:
                raise ValueError(f"{field} 必须大于 0")
            setattr(worker, field, number)
    for field in CAPABILITY_LIST_KEYS:
        raw = caps.get(field)
        if isinstance(raw, (list, tuple)):
            setattr(worker, field, _clean_tags(list(raw)) or None)
    if isinstance(caps.get("runtime_versions"), dict):
        worker.runtime_versions = {str(k)[:40]: str(v)[:40] for k, v in caps["runtime_versions"].items()}
    db.add(worker)
    db.commit()
    db.refresh(worker)
    _record_worker_event(
        db,
        worker,
        event_type="registered",
        actor=actor,
        detail={
            "name": name,
            "node_ref": node_ref_value,
            "max_concurrency": worker.max_concurrency,
            "token_hint": f"…{worker.token_hint}",
        },
    )
    return worker, plaintext


def authenticate_worker(db: Session, worker_ref: str, token: str) -> Workers:
    worker = resolve_worker(db, worker_ref)
    candidate = hash_token((token or "").strip())
    if worker is None or not hmac.compare_digest(candidate, worker.token_hash or ""):
        raise InvalidWorkerToken("Worker 令牌无效")
    return worker


def worker_heartbeat(
    db: Session,
    *,
    worker_ref: str,
    token: str,
    running_tasks: Optional[int] = None,
    max_concurrency: Optional[int] = None,
    capability_tags: Optional[Iterable[str]] = None,
    version: Optional[str] = None,
) -> Workers:
    worker = authenticate_worker(db, worker_ref, token)
    if worker.configured_status == "disabled":
        raise WorkerDisabled("该 Worker 已被停用，心跳被拒绝")
    now = utcnow()
    before = effective_worker_status(worker, now=now)["status"]
    if running_tasks is not None:
        worker.running_tasks = max(0, int(running_tasks))
    if max_concurrency is not None:
        if not (1 <= int(max_concurrency) <= WORKER_MAX_CONCURRENCY_LIMIT):
            raise ValueError(f"并发上限必须在 1–{WORKER_MAX_CONCURRENCY_LIMIT} 之间")
        worker.max_concurrency = int(max_concurrency)
    if capability_tags is not None:
        worker.capability_tags = _clean_tags(capability_tags)
    if version:
        worker.version = version[:64]
    worker.last_heartbeat_at = now
    worker.status = "draining" if worker.configured_status == "draining" else "online"
    worker.updated_at = now
    db.add(worker)
    db.commit()
    db.refresh(worker)
    after = effective_worker_status(worker, now=now)["status"]
    if before != after:
        _record_worker_event(
            db,
            worker,
            event_type="heartbeat",
            actor=None,
            detail={"from": before, "to": after, "running_tasks": worker.running_tasks},
            actor_name=f"worker:{worker.worker_ref}",
        )
    return worker


def set_worker_status(db: Session, worker: Workers, *, status: str, actor: Any = None, note: Optional[str] = None) -> Workers:
    if status not in WORKER_MANAGED_STATUSES:
        raise InvalidWorkerStatus(
            f"只能人工设置 {'/'.join(WORKER_MANAGED_STATUSES)}；online 只能由真实心跳产生"
        )
    before = worker.configured_status
    now = utcnow()
    worker.configured_status = status
    worker.status = status
    worker.updated_at = now
    db.add(worker)
    db.commit()
    db.refresh(worker)
    _record_worker_event(
        db,
        worker,
        event_type="status_changed",
        actor=actor,
        detail={"from": before, "to": status, "note": note},
    )
    return worker


def rotate_worker_token(db: Session, worker: Workers, *, actor: Any = None) -> Tuple[Workers, str]:
    plaintext, token_hash, token_hint = worker_token_bundle()
    now = utcnow()
    worker.token_hash = token_hash
    worker.token_hint = token_hint
    worker.token_rotated_at = now
    worker.updated_at = now
    db.add(worker)
    db.commit()
    db.refresh(worker)
    _record_worker_event(
        db,
        worker,
        event_type="token_rotated",
        actor=actor,
        detail={"token_hint": f"…{worker.token_hint}"},
    )
    return worker, plaintext


def worker_to_dict(worker: Workers, *, node_ref: Optional[str] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    info = effective_worker_status(worker, now=now)
    return {
        "worker_ref": worker.worker_ref,
        "name": worker.name,
        "host": worker.host,
        "process_id": worker.process_id,
        "version": worker.version,
        "node_ref": node_ref,
        "configured_status": worker.configured_status,
        "status": info["status"],
        "status_reason": info["reason"],
        "heartbeat_age_seconds": info["heartbeat_age_seconds"],
        "stale": info["stale"],
        "last_heartbeat_at": _iso(_as_utc(worker.last_heartbeat_at)),
        "capability_tags": list(worker.capability_tags or []),
        # 0032：Worker 自检上报的能力（未上报就是 None，不用默认值填充）
        "os_name": worker.os_name,
        "arch": worker.arch,
        "cpu_cores": worker.cpu_cores,
        "memory_mb": worker.memory_mb,
        "declared_tools": list(worker.declared_tools or []),
        "runtime_versions": dict(worker.runtime_versions or {}),
        "network_caps": list(worker.network_caps or []),
        "environments": list(worker.environments or []),
        "capabilities_reported": any(
            getattr(worker, field, None) not in (None, "", [], {})
            for field in ("os_name", "arch", "cpu_cores", "memory_mb", "declared_tools", "environments")
        ),
        "max_concurrency": worker.max_concurrency,
        "running_tasks": worker.running_tasks,
        "available_slots": max(0, int(worker.max_concurrency or 0) - int(worker.running_tasks or 0)),
        "started_at": _iso(_as_utc(worker.started_at)),
        "token_hint": f"…{worker.token_hint}" if worker.token_hint else None,
        "token_rotated_at": _iso(_as_utc(worker.token_rotated_at)),
        "notes": worker.notes,
        "created_by": worker.created_by,
        "created_at": _iso(_as_utc(worker.created_at)),
        "updated_at": _iso(_as_utc(worker.updated_at)),
    }


def summarize_workers(workers: Sequence[Workers], *, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or utcnow()
    by_status = {"online": 0, "offline": 0, "heartbeat_timeout": 0, "draining": 0, "disabled": 0}
    for worker in workers:
        code = effective_worker_status(worker, now=now)["status"]
        by_status[code] = by_status.get(code, 0) + 1
    return {
        "total": len(workers),
        "by_status": by_status,
        "max_concurrency": sum(int(w.max_concurrency or 0) for w in workers),
        "running_tasks": sum(int(w.running_tasks or 0) for w in workers),
        "available_slots": sum(max(0, int(w.max_concurrency or 0) - int(w.running_tasks or 0)) for w in workers),
        "heartbeat_timeout_seconds": WORKER_HEARTBEAT_TIMEOUT_SECONDS,
        "generated_at": now.isoformat(),
    }


def list_worker_events(db: Session, worker: Workers, *, limit: int = 100) -> List[WorkerEvents]:
    return list(
        db.scalars(
            select(WorkerEvents)
            .where(WorkerEvents.worker_pk == worker.id)
            .order_by(WorkerEvents.created_at.desc())
            .limit(max(1, min(limit, 500)))
        ).all()
    )


def worker_event_to_dict(event: WorkerEvents) -> Dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "actor_id": event.actor_id,
        "actor_name": event.actor_name,
        "detail": event.detail or {},
        "created_at": _iso(_as_utc(event.created_at)),
    }


# --- 内部 ---

def _record_worker_event(
    db: Session,
    worker: Workers,
    *,
    event_type: str,
    actor: Any = None,
    detail: Optional[Dict[str, Any]] = None,
    actor_name: Optional[str] = None,
) -> WorkerEvents:
    event = WorkerEvents(
        id=str(uuid.uuid4()),
        worker_pk=worker.id,
        event_id=new_worker_event_ref(),
        event_type=event_type,
        actor_id=getattr(actor, "id", None),
        actor_name=actor_name or (_actor_name(actor) if actor is not None else None),
        detail=detail or {},
        created_at=utcnow(),
    )
    db.add(event)
    db.commit()
    return event


TASK_EVENT_STATUS_MAP = {
    # 队列状态 → 任务统一状态（task_events 只接受 UNIFIED_STATUSES，
    # 队列自己的 LEASED/DEAD_LETTER/TIMEOUT 不能直接写进去，必须映射，不能放宽校验）
    "QUEUED": "QUEUED",
    "LEASED": "QUEUED",
    "RUNNING": "RUNNING",
    "SUCCEEDED": "EXECUTED",
    "FAILED": "FAILED",
    "CANCELLED": "CANCELLED",
    "TIMEOUT": "UNKNOWN",
    "DEAD_LETTER": "FAILED",
}


def _record_job_event(
    db: Session,
    job: TaskQueue,
    task: Optional[TestTasks],
    *,
    event_type: str,
    status: str,
    message: str,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    if task is None:
        return
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type=event_type,
        status=TASK_EVENT_STATUS_MAP.get(status, "UNKNOWN"),
        action=event_type,
        source="task_queue",
        message=message,
        payload={"job_ref": job.job_ref, "job_status": status, **(payload or {})},
    )
    db.commit()


def _worker_ref(db: Optional[Session], job: TaskQueue) -> Optional[str]:
    if job.worker_pk is None:
        return None
    if db is None:
        return None
    worker = db.get(Workers, job.worker_pk)
    return worker.worker_ref if worker else None


def _clean_tags(value: Optional[Iterable[str]]) -> List[str]:
    result: List[str] = []
    for item in value or []:
        text = str(item).strip()
        if text and text not in result:
            result.append(text[:32])
    return result[:16]


def _actor_name(actor: Any) -> Optional[str]:
    if actor is None:
        return None
    return getattr(actor, "username", None) or getattr(actor, "id", None)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


__all__ = [
    "DEFAULT_LEASE_SECONDS",
    "DEFAULT_MAX_ATTEMPTS",
    "DEFAULT_TIMEOUT_SECONDS",
    "OPEN_STATUSES",
    "QUEUE_STATUSES",
    "RETRY_BACKOFF_SECONDS",
    "TERMINAL_STATUSES",
    "WORKER_HEARTBEAT_TIMEOUT_SECONDS",
    "WORKER_MANAGED_STATUSES",
    "InvalidLease",
    "InvalidWorkerStatus",
    "InvalidWorkerToken",
    "JobAlreadyQueued",
    "JobNotCancellable",
    "JobNotFound",
    "QueueError",
    "WorkerDisabled",
    "WorkerError",
    "authenticate_worker",
    "claim_job",
    "effective_worker_status",
    "enqueue_job",
    "finish_job",
    "job_to_dict",
    "list_jobs",
    "list_worker_events",
    "match_job_to_worker",
    "normalize_requirements",
    "new_job_ref",
    "new_worker_ref",
    "open_job_for_task",
    "register_worker",
    "release_expired",
    "renew_lease",
    "request_cancel",
    "resolve_job",
    "resolve_worker",
    "retry_job",
    "rotate_worker_token",
    "set_worker_capabilities",
    "set_worker_status",
    "start_job",
    "summarize_jobs",
    "summarize_workers",
    "worker_event_to_dict",
    "worker_heartbeat",
    "worker_to_dict",
]
