"""任务队列：创建前做四道闸门，设备取任务时再校验一次（防止授权在排队期间被撤销）。"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import LabDevices, LabTasks
from backend.redteam import SCOPES, TASK_SCOPE
from backend.redteam.authorization import permission_manager
from backend.redteam.device_manager import device_status
from backend.redteam.evidence import store as evidence_store
from backend.redteam.telemetry import events as telemetry


class TaskRejected(Exception):
    """带机器可读原因的拒绝（接口层转 409/422）。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def new_ref() -> str:
    return "LT-" + uuid.uuid4().hex[:8].upper()


def queued_count(db: Session, device: LabDevices) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(LabTasks).where(
                LabTasks.device_id == device.id, LabTasks.status == "QUEUED"
            )
        )
        or 0
    )


def create(
    db: Session,
    device: LabDevices,
    *,
    kind: str,
    actor: Optional[str],
    require_online: bool = True,
    max_queued: int = 3,
) -> LabTasks:
    if kind not in TASK_SCOPE:
        raise TaskRejected("unsupported_kind", f"不支持的任务类型：{kind}；只支持合成样本任务 {sorted(TASK_SCOPE)}")

    online, _seconds = device_status.evaluate(device)
    if require_online and not online:
        raise TaskRejected("device_offline", "设备当前不在线（超过心跳有效期或从未心跳），不下发任务")

    scope = permission_manager.required_scope(kind)
    if not permission_manager.has_scope(device.scopes, scope):
        raise TaskRejected(
            "scope_not_granted",
            f"设备侧用户尚未授予「{SCOPES[scope]}」范围，任务被拒绝；请先在授权中心授予并留痕",
        )

    if max_queued >= 0 and queued_count(db, device) >= max_queued:
        raise TaskRejected(
            "queue_full", f"该设备排队任务已达上限 {max_queued}，等前面的任务完成后才能继续"
        )

    task = LabTasks(
        task_ref=new_ref(),
        device_id=device.id,
        kind=kind,
        status="QUEUED",
        payload={
            "synthetic_only": True,
            "scope": scope,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        },
        created_by=actor,
        created_at=datetime.now(timezone.utc),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    telemetry.emit(
        db,
        device,
        "task_queued",
        f"{actor or '未知'} 下发 {kind}（仅合成样本）",
        {"task_ref": task.task_ref, "kind": kind},
    )
    return task


def pending_for(db: Session, device: LabDevices, limit: int = 20) -> List[LabTasks]:
    return list(
        db.scalars(
            select(LabTasks)
            .where(LabTasks.device_id == device.id, LabTasks.status == "QUEUED")
            .order_by(LabTasks.created_at.asc())
            .limit(limit)
        ).all()
    )


def complete(
    db: Session, device: LabDevices, task_ref: str, result: Dict[str, Any]
) -> LabTasks:
    task = db.scalar(
        select(LabTasks).where(LabTasks.task_ref == task_ref, LabTasks.device_id == device.id)
    )
    if task is None:
        raise TaskRejected("task_not_found", "任务不存在或不属于该设备")
    if task.status != "QUEUED":
        raise TaskRejected("task_not_queued", f"任务当前状态是 {task.status}，不能重复完成")

    # 排队期间授权被撤销 -> 结果作废，如实记录
    scope = permission_manager.required_scope(task.kind)
    if not permission_manager.has_scope(device.scopes, scope):
        task.status = "REJECTED"
        task.reject_reason = "执行前授权已被撤销，结果拒收"
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        telemetry.emit(db, device, "task_rejected", f"{task.task_ref} 因授权已撤销被拒收", {"task_ref": task.task_ref})
        raise TaskRejected("scope_revoked", "该范围的授权已被撤销，结果无法接收")

    task.result = evidence_store.attach(task.task_ref, result)
    task.status = "DONE"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    telemetry.emit(
        db,
        device,
        "task_done",
        f"{task.task_ref} 执行完成（合成样本，已附证据哈希）",
        {"task_ref": task.task_ref, "kind": task.kind},
    )
    return task


def task_to_dict(task: LabTasks) -> Dict[str, Any]:
    return {
        "task_ref": task.task_ref,
        "kind": task.kind,
        "status": task.status,
        "payload": task.payload,
        "result": task.result,
        "reject_reason": task.reject_reason,
        "created_by": task.created_by,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
