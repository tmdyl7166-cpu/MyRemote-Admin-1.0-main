"""AI Red Team - 统一测试事件记录服务

事件状态严格使用 PROJECT_ARCHITECTURE 第九章定义：
PLANNED / APPROVED / ATTEMPTED / EXECUTED / DETECTED / BLOCKED / RECEIVED / FAILED / UNKNOWN
计划、审批、尝试、实际执行、检测、拦截和失败分别记录，不相互推断。
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db.models import TaskEvents

UNIFIED_STATUSES = {
    "PLANNED", "APPROVED", "ATTEMPTED", "EXECUTED",
    "DETECTED", "BLOCKED", "RECEIVED", "FAILED", "UNKNOWN",
    # 任务生命周期补充状态（仅用于审批/取消/暂停等流程事件，不替代测试结果状态）
    "SUBMITTED", "REJECTED", "CANCELLED", "PAUSED",
    # Phase 1.4：后台执行引入的排队 / 进行中 / 部分成功状态
    "QUEUED", "RUNNING", "PARTIAL",
}

# 旧任务状态兼容映射（既有 test_tasks.status 默认 pending 等）
LEGACY_TASK_STATUS_MAP = {
    "pending": "PLANNED",
    "planned": "PLANNED",
    "submitted": "SUBMITTED",
    "in_progress": "ATTEMPTED",
    "running": "ATTEMPTED",
    "attempted": "ATTEMPTED",
    "completed": "EXECUTED",
    "executed": "EXECUTED",
    "success": "EXECUTED",
    "error": "FAILED",
    "failed": "FAILED",
    "blocked": "BLOCKED",
    "paused": "PAUSED",
    "approved": "APPROVED",
    "rejected": "REJECTED",
    "cancelled": "CANCELLED",
    "canceled": "CANCELLED",
    "unknown": "UNKNOWN",
    # Phase 1.4：后台执行状态
    "queued": "QUEUED",
    "pending_execution": "QUEUED",
    "partial": "PARTIAL",
    "partial_success": "PARTIAL",
}


def normalize_task_status(status: str | None) -> str:
    """将历史/小写状态归一为统一大写任务状态。"""
    if not status:
        return "PLANNED"
    return LEGACY_TASK_STATUS_MAP.get(str(status).strip().lower(), str(status).strip().upper())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_event_id() -> str:
    return f"EVT-{uuid.uuid4().hex[:12].upper()}"


def record_task_event(
    db: Session,
    *,
    task_id: Optional[str],
    campaign_id: Optional[str],
    event_type: str,
    status: str,
    action: str,
    source: str = "attack_simulation",
    event_category: str = "attack_simulation",
    message: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
    evidence_ids: Optional[List[str]] = None,
) -> TaskEvents:
    """写入一条统一事件记录（调用方负责 commit）。"""
    if status not in UNIFIED_STATUSES:
        raise ValueError(f"非法统一状态: {status}")
    event = TaskEvents(
        id=str(uuid.uuid4()),
        event_id=new_event_id(),
        task_id=task_id,
        campaign_id=campaign_id,
        event_category=event_category,
        event_type=event_type,
        source=source,
        action=action,
        status=status,
        message=message,
        payload=payload or {},
        evidence_ids=evidence_ids or [],
        created_at=utcnow(),
    )
    db.add(event)
    return event


def event_to_dict(event: TaskEvents) -> Dict[str, Any]:
    return {
        "id": event.id,
        "event_id": event.event_id,
        "task_id": event.task_id,
        "campaign_id": event.campaign_id,
        "event_category": event.event_category,
        "event_type": event.event_type,
        "source": event.source,
        "action": event.action,
        "status": event.status,
        "message": event.message,
        "payload": event.payload or {},
        "evidence_ids": event.evidence_ids or [],
        "created_at": event.created_at,
    }
