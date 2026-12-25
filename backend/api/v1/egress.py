"""攻击方出口配置 API（代理 / 代理池 API / 出口 IP 查询 / 证书）。

- GET    /egress/profiles          列表 + 当前生效项（按项目范围过滤）
- POST   /egress/profiles          新建（需 `tool.manage`，可指定 project_id）
- PATCH  /egress/profiles/{ref}    修改
- POST   /egress/profiles/{ref}/activate    启用（同作用域同类型互斥）
- POST   /egress/profiles/{ref}/deactivate  停用
- POST   /egress/profiles/{ref}/test        真实连通测试并写回结论
- DELETE /egress/profiles/{ref}    删除
- GET    /egress/exit-ip           用当前出口查一次公网 IP

密钥永不入库、永不回显：只接受 `auth_ref`（环境变量名），
`endpoint` 中若带 userinfo 会被剥掉后再返回。

项目隔离（TASK-AUTH-002 / 0025）：
- `project_id IS NULL` 是**全局公共出口**，所有项目都能用，只有全局管理员能改；
- 有值的出口只属于该项目：项目成员只能看到自己项目的出口 + 全局公共出口；
- 列表/统计在 SQL 阶段过滤；改/启用/停用/删除/测试都先做对象级校验，
  越权统一 404 并写 `audit_log`；
- 运行时链路（爬虫、内容匹配）仍调用 `egress.active_proxy(db)` 拿全局出口，
  不受本次改造影响，也不会因为项目出口被启用而断掉。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    ensure_egress_profile_access,
    get_authz,
    resolve_write_project,
)
from backend.db.base import get_db
from backend.db.models import EgressProfiles
from backend.services import egress

router = APIRouter(prefix="/egress", tags=["egress"])

#: 读出口配置需要的权限码；改动需要 tool.manage（与工具管理同一套，不另建权限）
READ_PERMISSION = "tool.read"
WRITE_PERMISSION = "tool.manage"


class ProfileCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    kind: str = Field(..., max_length=30)
    endpoint: Optional[str] = Field(None, max_length=500)
    auth_ref: Optional[str] = Field(None, max_length=200)
    ca_bundle_path: Optional[str] = Field(None, max_length=500)
    client_cert_path: Optional[str] = Field(None, max_length=500)
    client_key_path: Optional[str] = Field(None, max_length=500)
    verify_tls: bool = True
    waiver_acknowledged: bool = False
    notes: Optional[str] = Field(None, max_length=2000)
    project_id: Optional[str] = Field(None, max_length=80)


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    endpoint: Optional[str] = Field(None, max_length=500)
    auth_ref: Optional[str] = Field(None, max_length=200)
    ca_bundle_path: Optional[str] = Field(None, max_length=500)
    client_cert_path: Optional[str] = Field(None, max_length=500)
    client_key_path: Optional[str] = Field(None, max_length=500)
    verify_tls: Optional[bool] = None
    waiver_acknowledged: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=2000)


class TestRequest(BaseModel):
    target_url: Optional[str] = Field(None, max_length=500)


def _new_profile_id() -> str:
    import uuid

    return "EGR-" + uuid.uuid4().hex[:10].upper()


def _resolve(db: Session, ref: str) -> EgressProfiles:
    row = db.scalar(
        select(EgressProfiles).where(
            (EgressProfiles.profile_id == ref) | (EgressProfiles.id == ref)
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="出口配置不存在")
    return row


@router.get("/profiles")
async def list_profiles(
    project_id: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    query = select(EgressProfiles)
    allowed = ctx.campaign_ids
    if project_id:
        project = ctx.ensure_project(project_id, READ_PERMISSION)
        query = query.where(EgressProfiles.project_id == project.id)
        summary_ids = [project.id]
    elif allowed is None:
        summary_ids = None
    else:
        # 项目成员：自己项目的出口 + 全局公共出口
        query = query.where(
            EgressProfiles.project_id.in_(allowed) | EgressProfiles.project_id.is_(None)
        )
        summary_ids = list(allowed)
    rows = db.scalars(query.order_by(EgressProfiles.created_at.desc())).all()
    return {
        "profiles": [egress.profile_to_dict(row) for row in rows],
        "summary": egress.summary(db, summary_ids),
        "kinds": [
            {"kind": kind, "label": label} for kind, label in egress.KIND_LABELS.items()
        ],
    }


@router.post("/profiles", status_code=status.HTTP_201_CREATED)
async def create_profile(
    payload: ProfileCreate,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    if payload.kind not in egress.PROFILE_KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"kind 只能是 {'/'.join(egress.PROFILE_KINDS)}",
        )
    try:
        egress.validate_endpoint(payload.kind, payload.endpoint)
    except egress.EgressError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    if payload.kind == "proxy" and not payload.waiver_acknowledged:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="代理模式下无法校验对端 IP，必须显式确认该豁免（waiver_acknowledged=true）",
        )
    project_id = resolve_write_project(ctx, payload.project_id, WRITE_PERMISSION)
    row = EgressProfiles(
        profile_id=_new_profile_id(),
        project_id=project_id,
        name=payload.name,
        kind=payload.kind,
        endpoint=payload.endpoint,
        auth_ref=payload.auth_ref,
        ca_bundle_path=(payload.ca_bundle_path or None) if payload.kind != "proxy" else payload.ca_bundle_path,
        client_cert_path=payload.client_cert_path,
        client_key_path=payload.client_key_path,
        verify_tls=payload.verify_tls,
        waiver_acknowledged=payload.waiver_acknowledged,
        notes=payload.notes,
        created_by=getattr(ctx.user, "username", None),
        status="unverified",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return egress.profile_to_dict(row)


@router.patch("/profiles/{ref}")
async def update_profile(
    ref: str,
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    row = ensure_egress_profile_access(ctx, ref, permission=WRITE_PERMISSION)
    data = payload.model_dump(exclude_unset=True)
    if "endpoint" in data:
        try:
            egress.validate_endpoint(row.kind, data["endpoint"])
        except egress.EgressError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    for key, value in data.items():
        setattr(row, key, value)
    from datetime import datetime, timezone

    row.updated_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()
    db.refresh(row)
    return egress.profile_to_dict(row)


@router.post("/profiles/{ref}/activate")
async def activate_profile(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    row = ensure_egress_profile_access(ctx, ref, permission=WRITE_PERMISSION)
    if row.kind == "proxy" and not row.waiver_acknowledged:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="代理配置必须先确认「对端 IP 校验豁免」才能启用",
        )
    row.is_active = True
    db.add(row)
    db.commit()
    egress.deactivate_others(db, row)
    db.refresh(row)
    return {
        "profile": egress.profile_to_dict(row),
        "detail": f"{egress.KIND_LABELS.get(row.kind, row.kind)} 已切换为当前生效项",
    }


@router.post("/profiles/{ref}/deactivate")
async def deactivate_profile(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    row = ensure_egress_profile_access(ctx, ref, permission=WRITE_PERMISSION)
    row.is_active = False
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"profile": egress.profile_to_dict(row), "detail": "已停用，后续请求回落到直连"}


@router.post("/profiles/{ref}/test")
async def test_profile(
    ref: str,
    payload: TestRequest,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    row = ensure_egress_profile_access(ctx, ref, permission=WRITE_PERMISSION)
    result = egress.test_profile(db, row, payload.target_url or "")
    return {"profile": egress.profile_to_dict(row), "result": result}


@router.delete("/profiles/{ref}")
async def delete_profile(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    row = ensure_egress_profile_access(ctx, ref, permission=WRITE_PERMISSION)
    profile_id = row.profile_id
    db.delete(row)
    db.commit()
    return {"deleted": profile_id}


@router.get("/exit-ip")
async def exit_ip(
    project_id: Optional[str] = Query(None, max_length=80),
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
) -> Dict[str, Any]:
    effective_project: Optional[str] = None
    if project_id:
        effective_project = ctx.ensure_project(project_id, READ_PERMISSION).id
    elif not ctx.is_global_admin:
        # 项目成员：用自己的项目出口（没有就用全局公共出口）
        owned = sorted(ctx.memberships.keys())
        effective_project = owned[0] if owned else None
    proxy = egress.active_proxy(db, effective_project)
    info = egress.ip_lookup(db, proxy)
    return {
        "project_id": effective_project,
        "active_proxy": egress.profile_to_dict(proxy) if proxy else None,
        **info,
    }
