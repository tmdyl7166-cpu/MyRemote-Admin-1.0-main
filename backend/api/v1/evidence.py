"""AI Red Team - 原始证据查询与完整性校验 API

原则：
- 只读：不提供覆盖 / 修改 / 删除原始证据的接口；
- 校验：重新计算磁盘文件 SHA-256 并与采集时哈希比对（不写库）；
- 下载：按证据编号读取原始文件字节（application/octet-stream）。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext, ensure_evidence_access
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import EvidenceRecords, TestCampaigns, TestTasks, Users
from backend.services.evidence_service import (
    evidence_file_path,
    evidence_to_dict,
    verify_evidence_record,
)

router = APIRouter(prefix="/evidence", tags=["evidence"])


def _can_access_task(db: Session, user: Users, task: Optional[TestTasks]) -> bool:
    """任务可见性 = 任务所属项目上的有效成员关系（保留给依赖它的旧调用点）。"""
    if task is None:
        return False
    return AuthzContext(db=db, user=user).can_access_campaign(task.campaign_id)


def _can_access_evidence(db: Session, user: Users, record: EvidenceRecords) -> bool:
    """证据可见性 = 证据所属任务的项目成员关系；无任务归属的证据只对全局管理员可见。"""
    ctx = AuthzContext(db=db, user=user)
    if not record.task_id:
        return ctx.is_global_admin
    return _can_access_task(db, user, db.get(TestTasks, record.task_id))


def _record_to_dict(db: Session, record: EvidenceRecords) -> Dict[str, Any]:
    task = db.get(TestTasks, record.task_id) if record.task_id else None
    project = db.get(TestCampaigns, task.campaign_id) if task is not None and task.campaign_id else None
    return evidence_to_dict(
        record,
        task_code=task.task_id if task is not None else None,
        campaign_code=project.campaign_id if project is not None else None,
    )


def _resolve_evidence(db: Session, ref: str) -> Optional[EvidenceRecords]:
    return db.scalar(
        select(EvidenceRecords).where((EvidenceRecords.id == ref) | (EvidenceRecords.evidence_id == ref))
    )


def _require_evidence(db: Session, ref: str, user: Users) -> EvidenceRecords:
    """取证据并校验归属（越权统一 404，避免通过证据编号探测其他项目）。"""
    return ensure_evidence_access(AuthzContext(db=db, user=user), ref, "evidence.read")


@router.get("")
async def list_evidence(
    task_id: Optional[str] = None,
    campaign_id: Optional[str] = None,
    marker_id: Optional[str] = None,
    data_type: Optional[str] = None,
    hash_status: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """查询原始证据元数据列表（按采集时间倒序；项目范围在 SQL 阶段过滤）"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("evidence.read")
    query = select(EvidenceRecords).order_by(EvidenceRecords.captured_at.desc())
    campaign_ids = ctx.campaign_ids
    if campaign_ids is not None:
        # 证据没有自己的 project_id：通过 task_id → 任务 → campaign_id 收敛范围
        scoped_task_ids = select(TestTasks.id).where(TestTasks.campaign_id.in_(campaign_ids))
        query = query.where(EvidenceRecords.task_id.in_(scoped_task_ids))
    if task_id:
        task = db.scalar(select(TestTasks).where((TestTasks.id == task_id) | (TestTasks.task_id == task_id)))
        if task is None:
            return []
        query = query.where(EvidenceRecords.task_id == task.id)
    if campaign_id:
        project = db.scalar(
            select(TestCampaigns).where((TestCampaigns.id == campaign_id) | (TestCampaigns.campaign_id == campaign_id))
        )
        if project is None:
            return []
        task_ids = [t.id for t in db.scalars(select(TestTasks).where(TestTasks.campaign_id == project.id)).all()]
        if not task_ids:
            return []
        query = query.where(EvidenceRecords.task_id.in_(task_ids))
    if marker_id:
        query = query.where(EvidenceRecords.marker_id == marker_id)
    if data_type:
        query = query.where(EvidenceRecords.data_type == data_type)
    if hash_status:
        query = query.where(EvidenceRecords.hash_verification_status == hash_status)

    rows = db.scalars(query.limit(max(1, min(limit, 500)))).all()
    return [_record_to_dict(db, record) for record in rows]


@router.get("/{evidence_ref}")
async def get_evidence(
    evidence_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """获取单条证据元数据"""
    record = _require_evidence(db, evidence_ref, current_user)
    return _record_to_dict(db, record)


@router.get("/{evidence_ref}/verify")
async def verify_evidence(
    evidence_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """只读校验：重新计算文件 SHA-256 并与采集时哈希比对（不修改任何记录）"""
    record = _require_evidence(db, evidence_ref, current_user)
    verification = verify_evidence_record(record)
    return {
        "evidence_id": record.evidence_id,
        "storage_path": record.storage_path,
        "recorded_hash_at_capture": record.original_hash_at_capture,
        "recorded_file_hash": record.file_hash,
        "recorded_hash_verification_status": record.hash_verification_status,
        "verification": verification,
        "read_only": True,
    }


@router.get("/{evidence_ref}/download")
async def download_evidence(
    evidence_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """下载原始证据文件字节（只读，不修改证据）"""
    record = _require_evidence(db, evidence_ref, current_user)
    path = evidence_file_path(record)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="证据文件不存在")
    content = path.read_bytes()
    headers = {
        "Content-Disposition": f'attachment; filename="{record.evidence_id}.bin"',
        "X-Evidence-SHA256": record.original_hash_at_capture,
    }
    return Response(content=content, media_type="application/octet-stream", headers=headers)