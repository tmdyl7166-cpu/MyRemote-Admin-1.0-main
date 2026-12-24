"""授权记录的授予/撤销：写历史 + 改设备当前范围 + 记事件。"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.db.models import LabConsents, LabDevices, LabEvents
from backend.redteam import SCOPES
from backend.redteam.authorization import permission_manager


def _event(db: Session, device: LabDevices, action: str, scope: str, actor: Optional[str]) -> None:
    label = SCOPES.get(scope, scope)
    verb = "授予" if action == "grant" else "撤销"
    db.add(
        LabEvents(
            device_id=device.id,
            event_type="consent",
            message=f"{actor or '未知'} {verb}了「{label}」测试范围",
            payload={"action": action, "scope": scope, "actor": actor},
            created_at=datetime.now(timezone.utc),
        )
    )


def apply(
    db: Session,
    device: LabDevices,
    *,
    scope: str,
    action: str,
    actor: Optional[str] = None,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    if scope not in SCOPES:
        raise ValueError(f"不支持的授权项: {scope}")
    if action not in ("grant", "revoke"):
        raise ValueError("action 只能是 grant 或 revoke")

    scopes = permission_manager.normalize(device.scopes)
    if action == "grant":
        if scope not in scopes:
            scopes.append(scope)
    else:
        scopes = [s for s in scopes if s != scope]

    device.scopes = scopes
    db.add(
        LabConsents(
            device_id=device.id,
            scope=scope,
            action=action,
            actor=actor,
            reason=reason,
            created_at=datetime.now(timezone.utc),
        )
    )
    _event(db, device, action, scope, actor)
    db.commit()
    db.refresh(device)
    return {
        "device_ref": device.device_ref,
        "scopes": list(device.scopes or []),
        "scopes_label": permission_manager.describe(device.scopes),
        "action": action,
        "scope": scope,
    }


def history(db: Session, device: LabDevices, limit: int = 50) -> list:
    from sqlalchemy import select

    rows = db.scalars(
        select(LabConsents)
        .where(LabConsents.device_id == device.id)
        .order_by(LabConsents.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "scope": row.scope,
            "action": row.action,
            "actor": row.actor,
            "reason": row.reason,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
