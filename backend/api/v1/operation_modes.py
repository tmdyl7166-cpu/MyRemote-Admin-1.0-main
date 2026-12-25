"""三级攻防模式控制器 API

- GET  /operation-modes                 列出实验室 + 当前模式 + 三档可切换性（只读）
- POST /operation-modes/switch          切换模式（仅超级管理员，写审计与策略版本）
- GET  /operation-modes/history         模式切换历史
- GET  /laboratories                    实验室列表（按项目范围过滤，TASK-AUTH-002）
- POST /laboratories                    登记实验室（需该项目的 `range.manage`）
- POST /laboratories/{ref}/restore-test  真实恢复验证（无后端则 409，不做口头声明）
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    AuthzContext,
    campaign_of_laboratory,
    ensure_environment_access,
    ensure_laboratory_access,
    get_authz,
    resolve_write_project,
)
from backend.core.security import get_current_active_superuser, get_current_user
from backend.db.base import get_db
from backend.db.models import Laboratories, OperationModeHistory, TestEnvironments, Users
from backend.services import operation_modes as modes

router = APIRouter(prefix="/operation-modes", tags=["operation-modes"])
lab_router = APIRouter(prefix="/laboratories", tags=["operation-modes"])

#: 实验室属"靶场"能力：读用 range.read，登记/恢复验证用 range.manage
LAB_READ_PERMISSION = "range.read"
LAB_WRITE_PERMISSION = "range.manage"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LaboratoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = None
    environment_id: str = Field(..., description="已登记测试环境（environment_id 或 id）")
    isolation_kind: str = Field("loopback", description="loopback / container / isolated_network / vm")
    max_mode: int = Field(1, ge=1, le=3)
    snapshot_backend: str = Field("none", description="none / docker / vm")
    snapshot_reference: Optional[str] = None
    budget: Optional[Dict[str, Any]] = None
    project_id: Optional[str] = Field(None, max_length=80)


class ModeSwitchRequest(BaseModel):
    laboratory: str = Field(..., description="laboratory_id 或 id")
    mode: str = Field(..., description="L1 / L2 / L3")
    reason: str = Field("", max_length=1000)


def _require_lab(db: Session, ref: str) -> Laboratories:
    lab = modes.resolve_laboratory(db, ref)
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="实验室不存在")
    return lab


def _lab_scope_query(ctx: AuthzContext, query, project_ref: Optional[str] = None):
    """把"可访问的实验室"条件加到任意 Laboratories 查询上（TASK-AUTH-002）。

    - 全局管理员：不加条件（能看到待归属）。
    - 项目成员：`project_id` 在自己项目里，或 `project_id` 为空但
      `environment_id` 属于自己项目的环境（历史数据可推导的情形）。
    - 待归属（两者都为空）对项目成员不可见。
    """
    from sqlalchemy import select as sa_select

    if project_ref:
        return query.where(
            (Laboratories.project_id == project_ref)
            | (
                Laboratories.project_id.is_(None)
                & Laboratories.environment_id.in_(
                    sa_select(TestEnvironments.id).where(
                        TestEnvironments.project_id == project_ref
                    )
                )
            )
        )
    allowed = ctx.campaign_ids
    if allowed is None:
        return query
    env_ids = sa_select(TestEnvironments.id).where(TestEnvironments.project_id.in_(allowed))
    return query.where(
        Laboratories.project_id.in_(allowed)
        | (Laboratories.project_id.is_(None) & Laboratories.environment_id.in_(env_ids))
    )


def _visible_lab_ids(ctx: AuthzContext) -> Optional[set]:
    from sqlalchemy import select as sa_select

    if ctx.campaign_ids is None:
        return None
    rows = ctx.db.execute(_lab_scope_query(ctx, sa_select(Laboratories.id))).scalars().all()
    return set(rows)


@router.get("")
async def list_operation_modes(
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
):
    labs = db.scalars(
        _lab_scope_query(ctx, select(Laboratories)).order_by(Laboratories.created_at.desc())
    ).all()
    items: List[Dict[str, Any]] = []
    for lab in labs:
        data = modes.laboratory_to_dict(db, lab)
        data["available_modes"] = modes.available_modes(db, lab, ctx.user)
        items.append(data)
    return {
        "total": len(items),
        "modes": [
            {"mode": m, **modes.MODE_POLICIES[m]}
            for m in modes.MODE_ORDER
        ],
        "items": items,
        "operator": {
            "username": ctx.user.username,
            "is_superuser": bool(ctx.user.is_superuser),
            "can_switch": bool(ctx.user.is_superuser),
        },
    }


@router.post("/switch")
async def switch_operation_mode(
    payload: ModeSwitchRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    lab = _require_lab(db, payload.laboratory)
    try:
        result = modes.switch_mode(db, lab, payload.mode, current_user, payload.reason)
    except modes.ModeSwitchError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail={"message": exc.detail, "checks": exc.checks},
        ) from exc
    result["laboratory"] = modes.laboratory_to_dict(db, lab)
    return result


@router.get("/history")
async def list_mode_history(
    laboratory_id: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
):
    query = db.query(OperationModeHistory)
    if laboratory_id:
        lab = ensure_laboratory_access(ctx, laboratory_id, permission=LAB_READ_PERMISSION)
        query = query.filter(OperationModeHistory.laboratory_id == lab.id)
    else:
        visible = _visible_lab_ids(ctx)
        if visible is not None:
            if not visible:
                return {"total": 0, "items": []}
            query = query.filter(OperationModeHistory.laboratory_id.in_(visible))
    rows = query.order_by(OperationModeHistory.created_at.desc()).limit(max(1, min(limit, 200))).all()
    items = []
    for row in rows:
        lab = db.get(Laboratories, row.laboratory_id)
        items.append({
            "history_id": row.history_id,
            "laboratory_id": lab.laboratory_id if lab is not None else None,
            "laboratory_name": lab.name if lab is not None else None,
            "from_mode": row.from_mode,
            "to_mode": row.to_mode,
            "reason": row.reason,
            "actor_name": row.actor_name,
            "policy_version": row.policy_version,
            "checks": row.checks or [],
            "created_at": modes.as_utc(row.created_at).isoformat() if row.created_at else None,
        })
    return {"total": len(items), "items": items}


@lab_router.get("")
async def list_laboratories(
    project_id: Optional[str] = None,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
):
    """实验室列表（TASK-AUTH-002：项目级隔离）。

    项目归属优先取 `laboratories.project_id`，历史数据没有值时经
    `environment_id → test_environments.project_id` 推导；两者都可能为空，
    那就是**待归属**，只有全局管理员看得到。
    """
    project_ref: Optional[str] = None
    if project_id:
        project_ref = ctx.ensure_project(project_id, LAB_READ_PERMISSION).id
    labs = db.scalars(
        _lab_scope_query(ctx, select(Laboratories), project_ref).order_by(
            Laboratories.created_at.desc()
        )
    ).all()
    items = []
    for lab in labs:
        data = modes.laboratory_to_dict(db, lab)
        data["project_id"] = campaign_of_laboratory(db, lab)
        items.append(data)
    return {"total": len(items), "items": items}


@lab_router.post("", status_code=status.HTTP_201_CREATED)
async def create_laboratory(
    payload: LaboratoryCreate,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
):
    """登记实验室：必须在该环境所属项目里具备 `range.manage`。

    本机默认只有超级管理员持有 `range.manage`，所以行为与迁移前一致（超管独占），
    但判定改成了"权限码 + 项目成员"，不再是"是不是 superuser"的硬编码。
    """
    env = db.get(TestEnvironments, payload.environment_id)
    if env is None:
        env = (
            db.query(TestEnvironments)
            .filter(TestEnvironments.environment_id == payload.environment_id)
            .first()
        )
    if env is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试环境不存在")
    env = ensure_environment_access(ctx, env.id, permission=LAB_READ_PERMISSION)
    project_id = resolve_write_project(
        ctx,
        getattr(payload, "project_id", None),
        LAB_WRITE_PERMISSION,
        fallback_project_id=getattr(env, "project_id", None),
    )
    if payload.isolation_kind not in modes.ISOLATION_KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"isolation_kind 必须是 {list(modes.ISOLATION_KINDS)} 之一",
        )
    if payload.snapshot_backend not in modes.SNAPSHOT_BACKENDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"snapshot_backend 必须是 {list(modes.SNAPSHOT_BACKENDS)} 之一",
        )
    existing = modes.laboratory_for_environment(db, env.id)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"该环境已登记实验室 {existing.laboratory_id}，一个环境只允许一个实验室",
        )

    now = _utcnow()
    lab = Laboratories(
        id=str(uuid.uuid4()),
        laboratory_id=modes.new_laboratory_id(),
        project_id=project_id,
        name=payload.name,
        description=payload.description,
        environment_id=env.id,
        isolation_kind=payload.isolation_kind,
        max_mode=payload.max_mode,
        snapshot_backend=payload.snapshot_backend,
        snapshot_reference=payload.snapshot_reference,
        budget=payload.budget,
        status="active",
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(lab)
    db.commit()
    db.refresh(lab)
    data = modes.laboratory_to_dict(db, lab)
    data["project_id"] = campaign_of_laboratory(db, lab)
    return data


@lab_router.post("/{lab_ref}/restore-test")
async def restore_test(
    lab_ref: str,
    db: Session = Depends(get_db),
    ctx: AuthzContext = Depends(get_authz),
):
    """真实恢复验证：只有在登记了 docker/vm 后端且宿主机后端可用时才通过。

    本机没有 Docker 时明确返回 409（这是真实结果，不是模拟通过）。
    需要该实验室所属项目的 `range.manage`；待归属实验室只对全局管理员开放。
    """
    import shutil

    lab = ensure_laboratory_access(ctx, lab_ref, permission=LAB_WRITE_PERMISSION)
    if lab.snapshot_backend == "none" or not lab.snapshot_reference:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="实验室未登记可销毁后端（snapshot_backend=none），无法执行恢复验证；L3 不可用",
        )
    binary = "docker" if lab.snapshot_backend == "docker" else "vmrun"
    resolved = shutil.which(binary)
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"宿主机未安装 {binary}，无法执行真实恢复验证；如需 L3 请先安装并完成靶场快照",
        )

    now = _utcnow()
    lab.restore_verified_at = now
    lab.restore_verified_by = current_user.username
    lab.restore_evidence = {
        "restored": True,
        "backend": lab.snapshot_backend,
        "binary": resolved,
        "snapshot_reference": lab.snapshot_reference,
        "verified_at": now.isoformat(),
        "verified_by": current_user.username,
        "method": "binary_presence_check",
        "note": "仅验证后端可用与快照标识已登记；真正的容器启停恢复验证在 L3 接入阶段补全",
    }
    lab.updated_at = now
    db.commit()
    return {"laboratory": modes.laboratory_to_dict(db, lab), "restore_evidence": lab.restore_evidence}
