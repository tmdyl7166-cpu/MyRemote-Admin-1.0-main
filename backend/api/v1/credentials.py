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

from backend.core.authz import AuthzContext, ensure_credential_access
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


def _require_admin(user: Users, db: Session, campaign_id: Optional[str] = None) -> None:
    """凭据管理权限由 RBAC 的 credential.manage 决定（不再按 is_superuser 硬判）。"""
    AuthzContext(db=db, user=user).require("credential.manage", campaign_id)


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
    """凭据可见性：全局管理员，或凭据所属项目的有效成员且具备 credential.read。"""
    ctx = AuthzContext(db=db, user=user)
    if cred.project_id:
        return ctx.has("credential.read", cred.project_id)
    return ctx.is_global_admin


@router.get("")
async def list_credentials(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """列出凭据引用（按有效项目成员关系在 SQL 阶段过滤；未归属项目的只对全局管理员可见）。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("credential.read")
    query = select(Credentials)
    campaign_ids = ctx.campaign_ids
    if campaign_ids is not None:
        query = query.where(Credentials.project_id.in_(campaign_ids))
    if project_id:
        project = _project_ref(db, project_id)
        if project is None:
            return []
        query = query.where(Credentials.project_id == project.id)
    if status_filter:
        query = query.where(Credentials.status == status_filter)
    rows = db.scalars(query.order_by(Credentials.created_at.desc())).all()
    mask = not ctx.is_global_admin
    return [credential_to_dict(cred, masked=mask) for cred in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_credential(
    payload: CredentialCreate,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """登记一条凭据引用。这里只存"去哪里取秘密"，不存秘密。"""
    _validate_payload(payload.kind, payload.provider, payload.secret_fingerprint)

    ctx = AuthzContext(db=db, user=current_user)
    project_id = None
    if payload.project_id:
        project = _project_ref(db, payload.project_id)
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试项目不存在")
        # 项目归属 + credential.manage：越权统一 404
        ctx.ensure_campaign(project.id, "credential.manage")
        project_id = project.id
    else:
        # 未归属项目的凭据只允许全局管理员创建
        ctx.require("credential.manage")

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
    ctx = AuthzContext(db=db, user=current_user)
    cred = ensure_credential_access(ctx, cred_ref, "credential.read")
    data = credential_to_dict(cred, masked=not ctx.is_global_admin)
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
    cred = ensure_credential_access(
        AuthzContext(db=db, user=current_user), cred_ref, "credential.manage"
    )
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
    cred = ensure_credential_access(
        AuthzContext(db=db, user=current_user), cred_ref, "credential.manage"
    )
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
    cred = ensure_credential_access(
        AuthzContext(db=db, user=current_user), cred_ref, "credential.manage"
    )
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
    cred = ensure_credential_access(
        AuthzContext(db=db, user=current_user), cred_ref, "credential.read"
    )
    return {
        "credential_id": cred.credential_id,
        "provider": cred.provider,
        "status": cred.status,
        "secret_never_returned": True,
        "availability": reference_available(cred.provider, cred.reference),
    }
