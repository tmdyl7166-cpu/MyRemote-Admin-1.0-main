"""撤销：单一 scope 撤销 + 一次性撤销全部（设备离场或用户反悔时用）。"""
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.db.models import LabDevices
from backend.redteam import SCOPES
from backend.redteam.authorization import consent_records


def revoke_scope(
    db: Session, device: LabDevices, scope: str, actor: Optional[str] = None, reason: Optional[str] = None
) -> Dict[str, Any]:
    return consent_records.apply(db, device, scope=scope, action="revoke", actor=actor, reason=reason)


def revoke_all(
    db: Session, device: LabDevices, actor: Optional[str] = None, reason: Optional[str] = None
) -> Dict[str, Any]:
    revoked = []
    for scope in list(device.scopes or []):
        if scope in SCOPES:
            consent_records.apply(db, device, scope=scope, action="revoke", actor=actor, reason=reason)
            revoked.append(scope)
    return {"device_ref": device.device_ref, "revoked": revoked, "scopes": list(device.scopes or [])}
