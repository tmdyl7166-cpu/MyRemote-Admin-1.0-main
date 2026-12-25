"""AI Red Team - 后台任务执行入口（Phase 1.4 → TASK-QUEUE-001 改造）

演进历史（不要再看旧注释就以为还是内存队列）：

- Phase 1.4：`POST /tasks/{ref}/execute-async` 用进程内 `ThreadPoolExecutor` + 内存 `set`
  防重。事件循环不再被阻塞，但**进程重启 = 队列丢失**，也无法回答"谁在执行、执行者还活着吗"。
- TASK-QUEUE-001（迁移 0031）：异步执行改为**持久化队列**——执行请求先落 `task_queue`，
  由 `services/worker_runtime.py` 注册的 Worker 领取/续租/执行/回写。
  本模块保留为兼容层：`submit_task_execution` 等旧入口内部改为走队列，签名不变，
  避免外部脚本与旧测试突然失效；新代码请直接用 `enqueue_task_execution`。

两条执行路径（都保留，语义不同）：

1. `/execute`：同步执行并返回结果（内部 `run_in_threadpool`，只防阻塞，不排队）；
2. `/execute-async`：入持久化队列 → 202 → Worker 执行 → 前端轮询步骤/执行记录。

`reconcile_stale_executions()` 仍然保留（把 QUEUED/RUNNING 一律标 UNKNOWN），
它是"没有队列概念时的兜底收敛"。启动流程现在用
`worker_runtime.reconcile_startup()`：先按租约重排，再只把**没有队列条目的孤儿任务**
标 UNKNOWN —— 否则会把排队中的任务一起打死。
"""

import logging

from sqlalchemy import select

from backend.db.base import SessionLocal
from backend.db.models import TaskQueue, TestTasks
from backend.services import task_queue as queue
from backend.services.events import record_task_event, utcnow

logger = logging.getLogger(__name__)


def mark_task_state(db, task: TestTasks, status: str, event_type: str, message: str, **payload) -> None:
    """更新任务状态并落 `task_events`（Worker 执行路径复用，状态与事件必须同时可见）。"""
    now = utcnow()
    task.status = status
    task.updated_at = now
    if status in ("EXECUTED", "FAILED", "BLOCKED", "PARTIAL"):
        task.completed_at = now
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type=event_type,
        status=status,
        action=event_type,
        source="worker_runtime",
        message=message,
        payload=payload or None,
    )
    db.commit()


def is_task_active(task_id: str) -> bool:
    """任务是否已有未结束的队列条目（真实查库，不再靠进程内 set）。"""
    db = SessionLocal()
    try:
        return queue.open_job_for_task(db, task_id) is not None
    finally:
        db.close()


def enqueue_task_execution(db, task: TestTasks, user, **kwargs) -> TaskQueue:
    """把任务排入持久化队列，并把任务状态置 QUEUED。

    抛 `task_queue.JobAlreadyQueued`（调用方映射 409）。
    """
    job = queue.enqueue_job(db, task, requested_by=getattr(user, "id", None), **kwargs)
    task.status = "QUEUED"
    task.updated_at = utcnow()
    db.add(task)
    db.commit()
    db.refresh(task)
    return job


def submit_task_execution(task_id: str, user_id: str) -> bool:
    """兼容入口：按任务主键入队；已有未结束条目时返回 False（调用方 409）。"""
    db = SessionLocal()
    try:
        task = db.get(TestTasks, task_id)
        if task is None:
            return False
        if queue.open_job_for_task(db, task.id) is not None:
            return False
        job = queue.enqueue_job(db, task, requested_by=user_id)
        task.status = "QUEUED"
        task.updated_at = utcnow()
        db.add(task)
        db.commit()
        logger.info("task %s queued as %s", task.task_id, job.job_ref)
        return True
    except queue.JobAlreadyQueued:
        return False
    finally:
        db.close()


def reconcile_stale_executions() -> int:
    """兜底收敛：把 QUEUED/RUNNING 任务标记为 UNKNOWN（没有队列条目时使用）。"""
    db = SessionLocal()
    try:
        stale = db.query(TestTasks).filter(TestTasks.status.in_(["QUEUED", "RUNNING"])).all()
        now = utcnow()
        for task in stale:
            task.status = "UNKNOWN"
            task.updated_at = now
            db.add(task)
            record_task_event(
                db,
                task_id=task.task_id,
                campaign_id=task.campaign_id,
                event_type="execution_interrupted",
                status="UNKNOWN",
                action="reconcile_stale",
                source="execution_runner",
                message="服务重启时任务仍处于排队/执行中，结果未知，已标记 UNKNOWN",
                payload={"previous_status": "QUEUED/RUNNING"},
            )
        if stale:
            db.commit()
        return len(stale)
    finally:
        db.close()


def create_queued_event(db, task: TestTasks) -> None:
    """把任务置 QUEUED 并落事件（仅在"先置状态、后由别处入队"的旧流程里使用）。"""
    now = utcnow()
    task.status = "QUEUED"
    task.updated_at = now
    db.add(task)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="execution_queued",
        status="QUEUED",
        action="enqueue_execution",
        source="execution_runner",
        message=f"任务 {task.task_id} 已进入后台执行队列",
    )
    db.commit()


def latest_open_job(task_id: str):
    """便捷查询：任务的未结束队列条目（前端轮询用）。"""
    db = SessionLocal()
    try:
        return db.scalar(
            select(TaskQueue).where(
                TaskQueue.task_id == task_id, TaskQueue.status.in_(queue.OPEN_STATUSES)
            )
        )
    finally:
        db.close()


__all__ = [
    "create_queued_event",
    "enqueue_task_execution",
    "is_task_active",
    "latest_open_job",
    "reconcile_stale_executions",
    "submit_task_execution",
]
