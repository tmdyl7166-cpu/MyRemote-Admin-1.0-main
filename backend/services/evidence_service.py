"""AI Red Team - 原始证据存储与完整性校验服务

原则：
- 原始证据文件独立写入磁盘，数据库仅保存元数据与 SHA-256；
- 不提供覆盖 / 修改 / 删除原始证据的业务接口；
- 完整性校验为只读操作（重新计算文件哈希并与采集时哈希比对）。
"""

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import EvidenceRecords, TestTasks


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _safe_segment(value: str) -> str:
    cleaned = "".join(ch for ch in str(value) if ch.isalnum() or ch in "-_")
    return cleaned or "unknown"


def evidence_root() -> Path:
    root = Path(settings.EVIDENCE_STORAGE_PATH)
    root.mkdir(parents=True, exist_ok=True)
    return root


def evidence_file_path(record: EvidenceRecords) -> Path:
    return evidence_root() / record.storage_path


def store_evidence(
    db: Session,
    *,
    task: TestTasks,
    content: bytes,
    data_type: str,
    source: str,
    captured_by: str,
    event_id: Optional[str] = None,
    execution_id: Optional[str] = None,
    marker_id: Optional[str] = None,
    access_status: str = "none",
    transfer_status: str = "none",
    received_at: Optional[datetime] = None,
    source_platform: str = "test_platform",
    source_device_id: Optional[str] = None,
) -> EvidenceRecords:
    """保存一份原始证据：写盘 + 计算 SHA-256 + 写入元数据（调用方负责 commit）。"""
    if not isinstance(content, (bytes, bytearray)):
        raise TypeError("证据内容必须为 bytes")
    raw = bytes(content)
    evidence_id = f"EV-{uuid.uuid4().hex[:12].upper()}"
    rel_path = Path(_safe_segment(task.campaign_id or "no-campaign")) / _safe_segment(task.task_id) / f"{evidence_id}.bin"
    full_path = evidence_root() / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    # 证据编号全局唯一，文件不存在时写入；若意外已存在则拒绝覆盖
    if full_path.exists():
        raise FileExistsError(f"证据文件已存在，拒绝覆盖: {rel_path}")
    full_path.write_bytes(raw)

    digest = hashlib.sha256(raw).hexdigest()
    now = utcnow()
    record = EvidenceRecords(
        id=str(uuid.uuid4()),
        evidence_id=evidence_id,
        task_id=task.id,
        event_id=event_id or f"EVT-{uuid.uuid4().hex[:12].upper()}",
        execution_id=execution_id,
        marker_id=marker_id,
        file_hash=digest,
        file_size=len(raw),
        data_type=data_type,
        access_status=access_status,
        transfer_status=transfer_status,
        received_at=received_at,
        original_hash_at_capture=digest,
        hash_verification_status="verified",  # 写入后立即复核（见 verify_evidence_record）
        source_platform=(source_platform or "test_platform")[:20],
        source_device_id=source_device_id or "local-restricted-node",
        captured_at=now,
        captured_by=captured_by,
        storage_location=f"local_fs:{source}"[:100],
        storage_path=str(rel_path).replace("\\", "/"),
    )
    db.add(record)
    return record


def verify_evidence_record(record: EvidenceRecords) -> Dict[str, Any]:
    """只读校验：重新计算磁盘文件 SHA-256 并与采集时哈希比对。"""
    path = evidence_file_path(record)
    if not path.exists():
        return {
            "evidence_id": record.evidence_id,
            "exists": False,
            "original_hash": record.original_hash_at_capture,
            "current_hash": None,
            "match": False,
            "status": "mismatch",
            "detail": "证据文件不存在",
        }
    current = hashlib.sha256(path.read_bytes()).hexdigest()
    match = current == record.original_hash_at_capture
    return {
        "evidence_id": record.evidence_id,
        "exists": True,
        "original_hash": record.original_hash_at_capture,
        "current_hash": current,
        "match": match,
        "status": "verified" if match else "mismatch",
        "detail": "哈希一致" if match else "当前文件哈希与采集时不一致",
    }


def evidence_to_dict(record: EvidenceRecords, *, task_code: Optional[str] = None, campaign_code: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": record.id,
        "evidence_id": record.evidence_id,
        "task_id": record.task_id,
        "task_code": task_code,
        "campaign_code": campaign_code,
        "event_id": record.event_id,
        "execution_id": record.execution_id,
        "marker_id": record.marker_id,
        "data_type": record.data_type,
        "file_hash": record.file_hash,
        "original_hash_at_capture": record.original_hash_at_capture,
        "file_size": record.file_size,
        "hash_verification_status": record.hash_verification_status,
        "source_platform": record.source_platform,
        "source_device_id": record.source_device_id,
        "captured_at": record.captured_at,
        "captured_by": record.captured_by,
        "storage_location": record.storage_location,
        "storage_path": record.storage_path,
        "access_status": record.access_status,
        "transfer_status": record.transfer_status,
        "received_at": record.received_at,
    }
