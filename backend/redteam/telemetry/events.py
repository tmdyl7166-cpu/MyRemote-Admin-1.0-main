"""事件流：注册 / 心跳 / 授权 / 任务 / 结果，全部落 `lab_events`，供监控页轮询。"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import LabDevices, LabEvents


def emit(
    db: Session,
    device: Optional[LabDevices],
    event_type: str,
    message: str,
    payload: Optional[Dict[str, Any]] = None,
) -> LabEvents:
    row = LabEvents(
        device_id=device.id if device is not None else None,
        event_type=event_type,
        message=message,
        payload=payload or {},
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def recent(
    db: Session,
    limit: int = 50,
    device_ref: Optional[str] = None,
    device_ids: Optional[set] = None,
) -> List[Dict[str, Any]]:
    """最近事件。`device_ids` 为可访问设备 id 集合（None=全局），过滤在 SQL 阶段完成。"""
    query = select(LabEvents)
    if device_ids is not None:
        query = query.where(LabEvents.device_id.in_(device_ids))
    if device_ref:
        target = next(
            (row for row in db.scalars(select(LabDevices)).all() if row.device_ref == device_ref),
            None,
        )
        if target is None:
            return []
        query = query.where(LabEvents.device_id == target.id)
    rows = db.scalars(query.order_by(LabEvents.created_at.desc()).limit(limit)).all()
    refs = {d.id: d.device_ref for d in db.scalars(select(LabDevices)).all()}
    return [
        {
            "event_type": row.event_type,
            "device_ref": refs.get(row.device_id),
            "message": row.message,
            "payload": row.payload,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
