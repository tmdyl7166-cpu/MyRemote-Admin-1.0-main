"""AI Red Team - 任务执行步骤服务（Phase 1.4）

一次执行被拆成有序步骤（策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档），
每步独立落库并写入统一事件，使"任务卡在哪一步、耗时多少、为什么失败"可查询，
而不是只能看到一个整体 status。
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db.models import TaskSteps, TestTasks
from backend.services.events import record_task_event

STEP_PLANNED = "PLANNED"
STEP_RUNNING = "RUNNING"
STEP_EXECUTED = "EXECUTED"
STEP_FAILED = "FAILED"
STEP_BLOCKED = "BLOCKED"
STEP_SKIPPED = "SKIPPED"

# 步骤状态 -> 统一事件状态（record_task_event 只接受 UNIFIED_STATUSES）
_EVENT_STATUS = {
    STEP_PLANNED: "PLANNED",
    STEP_RUNNING: "RUNNING",
    STEP_EXECUTED: "EXECUTED",
    STEP_FAILED: "FAILED",
    STEP_BLOCKED: "BLOCKED",
    STEP_SKIPPED: "UNKNOWN",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_step_id() -> str:
    return f"STEP-{uuid.uuid4().hex[:12].upper()}"


def start_step(
    db: Session,
    *,
    task: TestTasks,
    step_no: int,
    name: str,
    execution_id: Optional[str] = None,
    log_ref: Optional[str] = None,
    message: Optional[str] = None,
) -> TaskSteps:
    """创建并开始一个步骤（调用方负责 commit）。"""
    now = _utcnow()
    step = TaskSteps(
        id=str(uuid.uuid4()),
        step_id=_new_step_id(),
        task_id=task.id,
        execution_id=execution_id,
        step_no=step_no,
        name=name,
        status=STEP_RUNNING,
        started_at=now,
        log_ref=log_ref,
        created_at=now,
        updated_at=now,
    )
    db.add(step)
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="step_started",
        status=_EVENT_STATUS[STEP_RUNNING],
        action=f"step_{step_no}_start",
        source="executor",
        message=message or f"步骤 {step_no} · {name} 开始",
        payload={
            "step_id": step.step_id,
            "step_no": step_no,
            "name": name,
            "execution_id": execution_id,
        },
    )
    return step


def finish_step(
    db: Session,
    *,
    step: TaskSteps,
    status: str,
    error: Optional[str] = None,
    log_ref: Optional[str] = None,
    message: Optional[str] = None,
    task_ref: Optional[str] = None,
) -> TaskSteps:
    """结束一个步骤，写入耗时 / 结果 / 错误，并记录事件（调用方负责 commit）。

    `task_ref` 必须是任务对外标识（`test_tasks.task_id`，如 TASK-xxx），
    不是数据库主键；事件按 task_id 查询，写错会导致事件查不到。
    """
    if status not in _EVENT_STATUS:
        raise ValueError(f"非法步骤状态: {status}")
    resolved_ref = task_ref or (
        db.query(TestTasks.task_id).filter(TestTasks.id == step.task_id).scalar()
    )
    now = _utcnow()
    started = step.started_at
    if started is not None:
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        step.duration_ms = max(0, int((now - started).total_seconds() * 1000))
    step.status = status
    step.finished_at = now
    step.updated_at = now
    if error:
        step.error = error
    if log_ref:
        step.log_ref = log_ref
    db.add(step)
    record_task_event(
        db,
        task_id=resolved_ref or step.task_id,
        campaign_id=None,
        event_type="step_finished",
        status=_EVENT_STATUS[status],
        action=f"step_{step.step_no}_finish",
        source="executor",
        message=message or f"步骤 {step.step_no} · {step.name} → {status}",
        payload={
            "step_id": step.step_id,
            "step_no": step.step_no,
            "name": step.name,
            "status": status,
            "duration_ms": step.duration_ms,
            "execution_id": step.execution_id,
            "error": error,
        },
    )
    return step


def list_steps(db: Session, task_id: str, execution_id: Optional[str] = None) -> List[TaskSteps]:
    query = db.query(TaskSteps).filter(TaskSteps.task_id == task_id)
    if execution_id:
        query = query.filter(TaskSteps.execution_id == execution_id)
    return query.order_by(TaskSteps.step_no.asc()).all()


def step_to_dict(step: TaskSteps) -> Dict[str, Any]:
    return {
        "step_id": step.step_id,
        "task_id": step.task_id,
        "execution_id": step.execution_id,
        "step_no": step.step_no,
        "name": step.name,
        "status": step.status,
        "started_at": step.started_at,
        "finished_at": step.finished_at,
        "duration_ms": step.duration_ms,
        "log_ref": step.log_ref,
        "error": step.error,
    }
