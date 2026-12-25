"""远程靶场管理接口（目标档案 / 连接检查 / 授权判定 / 观察方摘要）。

只做登记、真实连通检查和授权判定；不做远程执行、不做端口扫描、不做任意协议代理。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.authz import DENIED_DETAIL, AuthzContext, ensure_range_target_access, get_authz
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import RangeTargets, Users
from backend.developer_center.security.audit import write_audit
from backend.range import registry

router = APIRouter()


class RangeTargetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    address: str = Field(..., min_length=1, max_length=500)
    target_type: str = "website"
    project_id: Optional[str] = None
    environment_note: Optional[str] = None
    owner: Optional[str] = None
    expires_at: Optional[str] = None
    connection_mode: Optional[str] = None
    authorization_scope: Optional[Dict[str, Any]] = None


class RangeTargetUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    target_type: Optional[str] = None
    environment_note: Optional[str] = None
    owner: Optional[str] = None
    expires_at: Optional[str] = None
    authorization_scope: Optional[Dict[str, Any]] = None
    defense_log_status: Optional[str] = None


class RangeAuthorizeRequest(BaseModel):
    data_categories: Optional[List[str]] = None


def _to_http(exc: registry.RangeError) -> HTTPException:
    code = (
        status.HTTP_404_NOT_FOUND
        if exc.code in ("target_not_found", "project_not_found")
        else status.HTTP_409_CONFLICT
        if exc.code in ("name_empty", "address_host")
        else status.HTTP_400_BAD_REQUEST
    )
    return HTTPException(status_code=code, detail={"code": exc.code, "message": exc.message})


@router.get("/overview")
def range_overview(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    """靶场总览：统计口径与列表同源，都按当前用户的有效项目成员关系过滤。"""
    ctx = AuthzContext(db=db, user=user)
    ctx.require("range.read")
    return registry.build_overview(db, campaign_ids=ctx.campaign_ids)


@router.get("/targets")
def list_targets(
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    target_type: Optional[str] = Query(None),
    connection_status: Optional[str] = Query(None),
    project_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    ctx = AuthzContext(db=db, user=user)
    ctx.require("range.read")
    # 项目范围在 SQL 阶段过滤：传其他项目 ID 无法扩大范围
    query = db.query(RangeTargets)
    allowed = ctx.campaign_ids
    if allowed is not None:
        query = query.filter(RangeTargets.project_id.in_(allowed))
    if target_type:
        query = query.filter(RangeTargets.target_type == target_type)
    if connection_status:
        query = query.filter(RangeTargets.connection_status == connection_status)
    if project_id:
        query = query.filter(RangeTargets.project_id == project_id)
    total = query.count()
    items = query.order_by(RangeTargets.created_at.desc()).limit(limit).all()
    return {"total": total, "items": [registry.target_to_dict(t) for t in items]}


@router.post("/targets", status_code=status.HTTP_201_CREATED)
def create_target(
    payload: RangeTargetCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    # 目标创建：给了 project_id 就必须是自己有 range.manage 权限的项目（不信客户端）；
    # 没给 project_id 只允许全局管理员创建"未归属项目"目标，且这类目标只对全局管理员可见。
    ctx = AuthzContext(db=db, user=user)
    if payload.project_id:
        payload.project_id = ctx.ensure_project(payload.project_id, "range.manage").id
    elif not ctx.is_global_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="普通身份创建靶场目标必须指定自己有权限的项目（project_id）",
        )
    elif not ctx.has("range.manage"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=DENIED_DETAIL)
    try:
        target = registry.create_target(db, payload.model_dump(), actor=user.username)
    except registry.RangeError as exc:
        raise _to_http(exc)
    write_audit(
        action="range.target.create",
        target_type="range_target",
        target_ref=target.target_ref,
        actor=user,
        after={"name": target.name, "address": target.address, "target_type": target.target_type},
        risk="medium",
        request=request,
    )
    return registry.target_to_dict(target)


@router.get("/targets/{target_ref}")
def get_target(target_ref: str, db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    ctx = AuthzContext(db=db, user=user)
    target = ensure_range_target_access(ctx, target_ref, "range.read")
    checks = registry.list_checks(db, target.target_ref, limit=10)
    return {**registry.target_to_dict(target, checks=checks), "checks": [registry._check_to_dict(c) for c in checks]}


@router.patch("/targets/{target_ref}")
def update_target(
    target_ref: str,
    payload: RangeTargetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=user)
    ensure_range_target_access(ctx, target_ref, "range.manage")
    try:
        target = registry.update_target(db, target_ref, payload.model_dump(exclude_unset=True), actor=user.username)
    except registry.RangeError as exc:
        raise _to_http(exc)
    write_audit(
        action="range.target.update",
        target_type="range_target",
        target_ref=target_ref,
        actor=user,
        after={"connection_status": target.connection_status, "defense_log_status": target.defense_log_status},
        risk="medium",
        request=request,
    )
    return registry.target_to_dict(target)


@router.post("/targets/{target_ref}/activate")
def activate_target(
    target_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=user)
    ensure_range_target_access(ctx, target_ref, "range.manage")
    try:
        target = registry.activate_target(db, target_ref, actor=user.username)
    except registry.RangeError as exc:
        raise _to_http(exc)
    write_audit(
        action="range.target.activate",
        target_type="range_target",
        target_ref=target_ref,
        actor=user,
        after={"is_active": True},
        risk="medium",
        request=request,
    )
    return registry.target_to_dict(target)


@router.post("/targets/{target_ref}/check")
def check_target(
    target_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    """真实连通检查：DNS / TCP / TLS / HTTP，结果写入 range_checks 并更新目标状态。"""
    ctx = AuthzContext(db=db, user=user)
    ensure_range_target_access(ctx, target_ref, "range.manage")
    try:
        check, target = registry.run_check(db, target_ref, actor=user.username)
    except registry.RangeError as exc:
        raise _to_http(exc)
    write_audit(
        action="range.target.check",
        target_type="range_target",
        target_ref=target_ref,
        actor=user,
        after={"status": check.status, "duration_ms": check.duration_ms},
        risk="low",
        request=request,
    )
    return {"check": registry._check_to_dict(check), "target": registry.target_to_dict(target)}


@router.get("/targets/{target_ref}/checks")
def list_target_checks(
    target_ref: str,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    ctx = AuthzContext(db=db, user=user)
    target = ensure_range_target_access(ctx, target_ref, "range.read")
    try:
        checks = registry.list_checks(db, target.target_ref, limit=limit)
    except registry.RangeError as exc:
        raise _to_http(exc)
    return {"items": [registry._check_to_dict(c) for c in checks]}


@router.post("/targets/{target_ref}/authorize")
def authorize_target(
    target_ref: str,
    payload: Optional[RangeAuthorizeRequest] = Body(default=None),
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=user)
    ensure_range_target_access(ctx, target_ref, "range.read")
    try:
        return registry.authorize(db, target_ref, data_categories=(payload.data_categories if payload else None))
    except registry.RangeError as exc:
        raise _to_http(exc)


@router.get("/observer-summary")
def observer_summary(db: Session = Depends(get_db), user: Users = Depends(get_current_user)):
    ctx = AuthzContext(db=db, user=user)
    ctx.require("range.read")
    return registry.observer_summary(db, campaign_ids=ctx.campaign_ids)
