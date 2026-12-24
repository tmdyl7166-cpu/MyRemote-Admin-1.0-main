"""凭据引用中心 API（环境连接中心的一部分）。

只登记"秘密放在哪里"，不接收也不返回秘密本身：
- 创建 / 轮换 / 停用仅管理员（superuser）可执行；
- 输入模型 `extra="forbid"`，请求体里出现 password / private_key / token 之类字段直接 422；
- 输出对非管理员做引用掩码，并且永远不含 secret 明文；
- `GET /{ref}/availability` 只回答"这条引用当前是否可用"，不读取内容。
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import Credentials, TestCampaigns, Users
from backend.services.credentials import (
    ALLOWED_KINDS,
    ALLOWED_PROVIDERS,
    credential_to_dict,
    get_credential,
    reference_available,
)

router = APIRouter(prefix="/credentials", tags=["credentials"])

FINGERPRINT_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CredentialCreate(BaseModel):
    """创建凭据引用。严格禁止任何秘密字段：多余字段直接 422。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=100)
    kind: str = Field(..., description="ssh_key / password / api_token / agent_token")
    provider: str = Field(..., description="windows_credential_manager / env / file / external")
    reference: str = Field(..., min_length=1, max_length=255, description="秘密的存放位置引用，不是秘密本身")
    username: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    secret_fingerprint: Optional[str] = Field(
        None,
        description="管理员在受控环境计算的 SHA-256，仅用于轮换比对",
    )
    project_id: Optional[str] = None


class CredentialRotate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference: Optional[str] = Field(None, min_length=1, max_length=255)
    secret_fingerprint: Optional[str] = None
    comment: Optional[str] = Field(None, max_length=255)


def _require_admin(user: Users) -> None:
    if not user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可以管理凭据引用")


def _validate_payload(kind: str, provider: str, fingerprint: Optional[str]) -> None:
    if kind not in ALLOWED_KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"凭据类型必须为 {sorted(ALLOWED_KINDS)} 之一",
        )
    if provider not in ALLOWED_PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"凭据提供方必须为 {sorted(ALLOWED_PROVIDERS)} 之一",
        )
    if fingerprint and not FINGERPRINT_PATTERN.match(fingerprint):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="secret_fingerprint 必须是 64 位十六进制 SHA-256",
        )


def _project_ref(db: Session, ref: str) -> Optional[TestCampaigns]:
    return db.scalar(
        select(TestCampaigns).where((TestCampaigns.id == ref) | (TestCampaigns.campaign_id == ref))
    )


def _can_read(db: Session, user: Users, cred: Credentials) -> bool:
    if user.is_superuser:
        return True
    if cred.created_by == user.id:
        return True
    if cred.project_id:
        project = db.get(TestCampaigns, cred.project_id)
        if project is not None and project.created_by == user.id:
            return True
    return False


@router.get("")
async def list_credentials(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """列出凭据引用（管理员看全部，其他用户只看自己的/自己项目的，且引用掩码）。"""
    project_filter_id = None
    if project_id:
        project = _project_ref(db, project_id)
        if project is None:
            return []
        project_filter_id = project.id
    rows = db.scalars(select(Credentials).order_by(Credentials.created_at.desc())).all()
    result = []
    for cred in rows:
        if not _can_read(db, current_user, cred):
            continue
        if project_filter_id and cred.project_id != project_filter_id:
            continue
        if status_filter and cred.status != status_filter:
            continue
        result.append(credential_to_dict(cred, masked=not current_user.is_superuser))
    return result


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_credential(
    payload: CredentialCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记一条凭据引用。这里只存"去哪里取秘密"，不存秘密。"""
    _require_admin(current_user)
    _validate_payload(payload.kind, payload.provider, payload.secret_fingerprint)

    project_id = None
    if payload.project_id:
        project = _project_ref(db, payload.project_id)
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试项目不存在")
        project_id = project.id

    credential_code = f"CRED-{uuid.uuid4().hex[:8].upper()}"
    now = _utcnow()
    cred = Credentials(
        id=str(uuid.uuid4()),
        credential_id=credential_code,
        name=payload.name,
        kind=payload.kind,
        provider=payload.provider,
        reference=payload.reference.strip(),
        username=payload.username,
        description=payload.description,
        secret_fingerprint=payload.secret_fingerprint.lower() if payload.secret_fingerprint else None,
        status="active",
        project_id=project_id,
        created_by=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(cred)
    db.commit()
    db.refresh(cred)
    data = credential_to_dict(cred)
    data["availability"] = reference_available(cred.provider, cred.reference)
    return data


@router.get("/{cred_ref}")
async def get_credential_detail(
    cred_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    cred = get_credential(db, cred_ref)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    if not _can_read(db, current_user, cred):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此凭据引用")
    data = credential_to_dict(cred, masked=not current_user.is_superuser)
    data["availability"] = reference_available(cred.provider, cred.reference)
    return data


@router.post("/{cred_ref}/rotate")
async def rotate_credential(
    cred_ref: str,
    payload: CredentialRotate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """轮换引用：更新指向位置与指纹，记录 rotated_at；不接收新秘密。"""
    _require_admin(current_user)
    cred = get_credential(db, cred_ref)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    if cred.status == "disabled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已停用的凭据引用不能轮换，请先启用")
    if payload.secret_fingerprint and not FINGERPRINT_PATTERN.match(payload.secret_fingerprint):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="secret_fingerprint 必须是 64 位十六进制 SHA-256",
        )
    changed = False
    if payload.reference is not None and payload.reference.strip() != cred.reference:
        cred.reference = payload.reference.strip()
        changed = True
    if payload.secret_fingerprint is not None:
        cred.secret_fingerprint = payload.secret_fingerprint.lower()
        changed = True
    if not changed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未提供任何需要轮换的字段")
    cred.rotated_at = _utcnow()
    cred.updated_at = cred.rotated_at
    db.add(cred)
    db.commit()
    db.refresh(cred)
    data = credential_to_dict(cred)
    data["availability"] = reference_available(cred.provider, cred.reference)
    return data


@router.post("/{cred_ref}/disable")
async def disable_credential(
    cred_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    _require_admin(current_user)
    cred = get_credential(db, cred_ref)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    cred.status = "disabled"
    cred.updated_at = _utcnow()
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return credential_to_dict(cred)


@router.post("/{cred_ref}/enable")
async def enable_credential(
    cred_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    _require_admin(current_user)
    cred = get_credential(db, cred_ref)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    cred.status = "active"
    cred.updated_at = _utcnow()
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return credential_to_dict(cred)


@router.get("/{cred_ref}/availability")
async def credential_availability(
    cred_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """只回答引用是否可用（环境变量是否设置 / 文件是否存在），不读取秘密内容。"""
    cred = get_credential(db, cred_ref)
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="凭据引用不存在")
    if not _can_read(db, current_user, cred):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此凭据引用")
    return {
        "credential_id": cred.credential_id,
        "provider": cred.provider,
        "status": cred.status,
        "secret_never_returned": True,
        "availability": reference_available(cred.provider, cred.reference),
    }
