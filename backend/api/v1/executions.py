"""执行控制 API（TASK-EXECUTION-004 / 0035）

取消、超时记录、进程台账、三级预算。复用既有权限码，不新增：

- 取消写操作：`task.update`（项目作用域，观察方 403）
- 预算配置：`tool.manage`（全局管理员）
- 读取：`task.read`（观察方可读自己项目的执行控制记录）

跨项目一律 404，不泄露对象是否存在。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import NOT_FOUND_DETAIL, AuthzContext, get_authz
from backend.db.base import get_db
from backend.db.models import ExecutionCancelRequests
from backend.developer_center.security import audit as audit_service
from backend.services import execution_control as ec

router = APIRouter(prefix="/executions", tags=["executions"])


class CancelRequest(BaseModel):
    target_kind: str = Field(..., description="task / tool_run / workflow_run")
    target_ref: str = Field(..., min_length=1, max_length=64)
    reason: Optional[str] = Field(default=None, max_length=1000)


class BudgetUpsert(BaseModel):
    scope_kind: str = Field(..., description="node / run / project")
    scope_ref: str = Field(..., min_length=1, max_length=120)
    limits: Dict[str, int] = Field(
        default_factory=dict,
        description="max_runtime_ms / max_output_bytes / max_operations / max_concurrent_runs / max_runs_per_window",
    )
    project_id: Optional[str] = None
    window_seconds: int = Field(default=86400, ge=60, le=2_592_000)
    enabled: bool = True
    note: Optional[str] = Field(default=None, max_length=500)


def _project_ids(authz: AuthzContext) -> Optional[List[str]]:
    return list(authz.campaign_ids) if authz.campaign_ids is not None else None


def _cancel_to_dict(row: ExecutionCancelRequests) -> Dict[str, Any]:
    return {
        "request_ref": row.request_ref,
        "target_kind": row.target_kind,
        "target_ref": row.target_ref,
        "project_id": row.project_id,
        "status": row.status,
        "reason": row.reason,
        "requested_by": row.requested_by,
        "actor_name": row.actor_name,
        "requested_at": row.requested_at,
        "applied_at": row.applied_at,
        "effective": bool(row.effective),
        "detail": row.detail or {},
    }


@router.post("/cancel", status_code=status.HTTP_202_ACCEPTED)
async def cancel_target(
    payload: CancelRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """取消任务 / 工具运行 / 工作流运行（真终止受监督进程，重复请求幂等）。"""
    if payload.target_kind not in ("task", "tool_run", "workflow_run"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="target_kind 必须是 task / tool_run / workflow_run",
        )
    target = ec._resolve_target(db, payload.target_kind, payload.target_ref)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    project_id = ec._target_project_id(payload.target_kind, target)
    if project_id is None or not authz.can_access_campaign(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    authz.require("task.update", project_id)
    try:
        result = ec.request_cancel(
            db,
            target_kind=payload.target_kind,
            target_ref=payload.target_ref,
            actor=authz.user,
            reason=payload.reason or "用户请求取消",
            project_id=project_id,
        )
    except ec.TargetNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ec.TargetNotCancellable as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    audit_service.write_audit(
        action=f"execution.cancel.{payload.target_kind}",
        target_type=payload.target_kind,
        target_ref=payload.target_ref,
        actor=authz.user,
        after={
            "request_ref": result["request"].request_ref,
            "effective": result["effective"],
            "status": result["status"],
            "replay": result["replay"],
        },
        risk="high",
        request=http_request,
        campaign_id=project_id,
    )
    return {
        "target_kind": payload.target_kind,
        "target_ref": payload.target_ref,
        "request": _cancel_to_dict(result["request"]),
        "status": result["status"],
        "effective": result["effective"],
        "replay": result["replay"],
        "detail": result["detail"],
    }


@router.get("/cancel-requests")
async def list_cancel_requests(
    target_kind: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    project_ids = _project_ids(authz)
    if project_ids is not None and not project_ids:
        return {"total": 0, "items": []}
    query = select(ExecutionCancelRequests).order_by(ExecutionCancelRequests.requested_at.desc())
    if project_ids is not None:
        query = query.where(ExecutionCancelRequests.project_id.in_(project_ids))
    if target_kind:
        query = query.where(ExecutionCancelRequests.target_kind == target_kind)
    if status_filter:
        query = query.where(ExecutionCancelRequests.status == status_filter)
    rows = list(db.scalars(query.limit(limit)).all())
    return {"total": len(rows), "items": [_cancel_to_dict(row) for row in rows]}


@router.get("/events")
async def list_events(
    event_type: Optional[str] = Query(default=None),
    run_ref: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    project_ids = _project_ids(authz)
    if project_ids is not None and not project_ids:
        return {"total": 0, "items": []}
    rows = ec.list_events(db, project_ids=project_ids, event_type=event_type, run_ref=run_ref, limit=limit)
    return {"total": len(rows), "items": [ec.event_to_dict(row) for row in rows]}


@router.get("/processes")
async def list_processes(
    target_ref: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    project_ids = _project_ids(authz)
    if project_ids is not None and not project_ids:
        return {"total": 0, "items": []}
    rows = ec.list_processes(db, project_ids=project_ids, target_ref=target_ref, limit=limit)
    return {
        "total": len(rows),
        "items": [ec.process_to_dict(row) for row in rows],
        "live": len([p for p in rows if not p.exited_at]),
    }


@router.get("/budgets")
async def list_budgets(
    project_id: Optional[str] = Query(default=None),
    run_ref: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    if project_id is not None and not authz.can_access_campaign(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    project_ids = _project_ids(authz)
    overview = ec.budget_overview(db, project_id=project_id, run_ref=run_ref)
    items = overview["items"]
    if project_ids is not None:
        items = [item for item in items if item.get("project_id") in project_ids]
    return {"total": len(items), "items": items, "hard_caps": overview["hard_caps"]}


@router.put("/budgets")
async def upsert_budget(
    payload: BudgetUpsert,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """预算配置（全局管理员）。超硬顶的配置会被夹到硬顶并留痕，不会静默放大。"""
    authz.require("tool.manage")
    if payload.project_id is not None and not authz.can_access_campaign(payload.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    try:
        row = ec.upsert_budget(
            db,
            scope_kind=payload.scope_kind,
            scope_ref=payload.scope_ref,
            limits=payload.limits,
            project_id=payload.project_id,
            window_seconds=payload.window_seconds,
            note=payload.note,
            actor=authz.user,
            enabled=payload.enabled,
        )
    except ec.ExecutionControlError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.write_audit(
        action="execution.budget.upsert",
        target_type="execution_budget",
        target_ref=row.budget_ref,
        actor=authz.user,
        after={
            "scope_kind": row.scope_kind,
            "scope_ref": row.scope_ref,
            "limits": row.limits,
            "enabled": bool(row.enabled),
            "requested_limits": payload.limits,
        },
        risk="medium",
        request=http_request,
        campaign_id=row.project_id,
    )
    overview = ec.budget_overview(db, project_id=row.project_id, run_ref=row.scope_ref)
    match = [item for item in overview["items"] if item["budget_ref"] == row.budget_ref]
    return match[0] if match else {"budget_ref": row.budget_ref}


__all__ = ["router"]
