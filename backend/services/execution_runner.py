"""AI Red Team - 后台任务执行入口（Phase 1.4）

为什么要独立线程 + 独立会话：
- 原实现 `POST /tasks/{ref}/execute` 在 `async def` 里同步调用 `execute_task()`，
  一次 HTTP 探测会把整个事件循环卡住（健康检查、列表轮询、其它请求全部排队）。
- 现在提供两条路径：
  1) `/execute`：仍然同步返回结果，但通过线程池执行，事件循环不再被阻塞；
  2) `/execute-async`：立即返回 202，任务进入 QUEUED/RUNNING，后台线程执行，
     前端通过 `/tasks/{ref}/steps` 与 `/tasks/{ref}/executions` 轮询进度。
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from backend.db.base import SessionLocal
from backend.db.models import TestTasks, Users
from backend.services.events import record_task_event, utcnow
from backend.services.executor import InvalidTaskState, PolicyDenied, execute_task

logger = logging.getLogger(__name__)

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="task-exec")
_ACTIVE_LOCK = threading.Lock()
_ACTIVE: set[str] = set()


def is_task_active(task_id: str) -> bool:
    with _ACTIVE_LOCK:
        return task_id in _ACTIVE


def _claim(task_id: str) -> bool:
    with _ACTIVE_LOCK:
        if task_id in _ACTIVE:
            return False
        _ACTIVE.add(task_id)
        return True


def _release(task_id: str) -> None:
    with _ACTIVE_LOCK:
        _ACTIVE.discard(task_id)


def _mark(db, task: TestTasks, status: str, event_type: str, message: str, **payload) -> None:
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
        source="execution_runner",
        message=message,
        payload=payload or None,
    )
    db.commit()


def _run(task_id: str, user_id: str) -> None:
    db = SessionLocal()
    try:
        task = db.get(TestTasks, task_id)
        user = db.get(Users, user_id)
        if task is None or user is None:
            logger.warning("后台执行跳过：任务或用户不存在 task=%s user=%s", task_id, user_id)
            return
        _mark(
            db,
            task,
            "RUNNING",
            "execution_running",
            f"后台开始执行任务 {task.task_id}",
            task_id=task.task_id,
        )
        execute_task(db, task, user)
    except PolicyDenied as exc:
        task = db.get(TestTasks, task_id)
        if task is not None:
            _mark(db, task, "BLOCKED", "execution_blocked", f"策略拒绝执行: {exc}", task_id=task_id)
    except InvalidTaskState as exc:
        task = db.get(TestTasks, task_id)
        if task is not None:
            _mark(db, task, "FAILED", "execution_failed", f"任务状态非法: {exc}", task_id=task_id)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("后台执行异常 task=%s", task_id)
        task = db.get(TestTasks, task_id)
        if task is not None:
            _mark(
                db,
                task,
                "FAILED",
                "execution_failed",
                f"后台执行异常: {exc.__class__.__name__}: {exc}",
                task_id=task_id,
            )
    finally:
        db.close()
        _release(task_id)


def submit_task_execution(task_id: str, user_id: str) -> bool:
    """提交后台执行；同一任务已有执行在跑时返回 False（调用方返回 409）。"""
    if not _claim(task_id):
        return False
    try:
        _POOL.submit(_run, task_id, user_id)
    except Exception:  # noqa: BLE001
        _release(task_id)
        raise
    return True


def reconcile_stale_executions() -> int:
    """服务启动时收敛僵尸任务：上次进程退出时仍处于 QUEUED/RUNNING 的任务标记为 UNKNOWN。

    这些任务没有真实结果，不能假设成功，也不能吞掉——统一标记 UNKNOWN 并记录事件，
    由人工决定是否重新执行。
    """
    db = SessionLocal()
    try:
        stale = (
            db.query(TestTasks)
            .filter(TestTasks.status.in_(["QUEUED", "RUNNING"]))
            .all()
        )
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
    """在请求线程内把任务置为 QUEUED 并落事件（保证 202 响应的状态是真实的）。"""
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


__all__ = [
    "create_queued_event",
    "is_task_active",
    "reconcile_stale_executions",
    "submit_task_execution",
]

