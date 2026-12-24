"""设备登记：生成设备引用与一次性设备令牌，库里只存令牌哈希。"""
import hashlib
import secrets
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import LabDevices


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_ref() -> str:
    return "LD-" + uuid.uuid4().hex[:8].upper()


def create_device(
    db: Session,
    *,
    os_family: str,
    model: Optional[str],
    os_version: Optional[str],
    agent_version: Optional[str],
    owner: Optional[str],
    environment_id: Optional[str] = None,
    note: Optional[str] = None,
) -> tuple[LabDevices, str]:
    token = secrets.token_urlsafe(24)
    device = LabDevices(
        device_ref=new_ref(),
        os_family=os_family,
        model=(model or "").strip() or None,
        os_version=(os_version or "").strip() or None,
        agent_version=(agent_version or "").strip() or None,
        status="PENDING",
        scopes=[],
        device_token_hash=_hash_token(token),
        owner=owner,
        environment_id=environment_id,
        note=note,
        created_at=datetime.now(timezone.utc),
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return device, token


def find_by_token(db: Session, token: str) -> Optional[LabDevices]:
    if not token:
        return None
    return db.scalar(select(LabDevices).where(LabDevices.device_token_hash == _hash_token(token)))


def find_by_ref(db: Session, ref: str) -> Optional[LabDevices]:
    return db.scalar(
        select(LabDevices).where((LabDevices.device_ref == ref) | (LabDevices.id == ref))
    )


def device_to_dict(device: LabDevices, online: bool, stale_seconds: Optional[int]) -> Dict[str, object]:
    return {
        "device_ref": device.device_ref,
        "os_family": device.os_family,
        "model": device.model,
        "os_version": device.os_version,
        "agent_version": device.agent_version,
        "status": device.status,
        "online": online,
        "last_heartbeat": device.last_heartbeat.isoformat() if device.last_heartbeat else None,
        "seconds_since_heartbeat": stale_seconds,
        "scopes": list(device.scopes or []),
        "owner": device.owner,
        "environment_id": device.environment_id,
        "note": device.note,
        "created_at": device.created_at.isoformat() if device.created_at else None,
    }
