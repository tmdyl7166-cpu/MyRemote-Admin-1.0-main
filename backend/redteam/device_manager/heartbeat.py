"""心跳：设备主动上报，服务端只记录时间与状态，不主动连设备、不做隐蔽保活。"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.db.models import LabDevices, LabEvents
from backend.redteam import HEARTBEAT_TTL_SECONDS


def _emit(db: Session, device: LabDevices, message: str, payload: Optional[Dict[str, Any]] = None) -> None:
    db.add(
        LabEvents(
            device_id=device.id,
            event_type="heartbeat",
            message=message,
            payload=payload or {},
            created_at=datetime.now(timezone.utc),
        )
    )


def record(db: Session, device: LabDevices, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """记录一次心跳；顺带更新设备自报的型号/版本（设备自己说的，不做推断）。"""
    now = datetime.now(timezone.utc)
    first = device.last_heartbeat is None
    device.last_heartbeat = now
    device.status = "ONLINE"
    if payload:
        for key in ("model", "os_version", "agent_version"):
            value = (payload.get(key) or "").strip() if isinstance(payload.get(key), str) else None
            if value:
                setattr(device, key, value)
    _emit(
        db,
        device,
        "设备首次心跳，标记为在线" if first else "设备心跳",
        {"agent_version": payload.get("agent_version") if payload else None},
    )
    db.commit()
    db.refresh(device)
    return {
        "device_ref": device.device_ref,
        "status": device.status,
        "last_heartbeat": device.last_heartbeat.isoformat(),
        "ttl_seconds": HEARTBEAT_TTL_SECONDS,
    }
