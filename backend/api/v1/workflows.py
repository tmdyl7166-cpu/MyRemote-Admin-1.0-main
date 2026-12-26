"""工作流引擎 API（TASK-WORKFLOW-001 / 0034）

权限口径（不新增权限码，工作流即任务编排）：

- 读：`task.read`（观察方可读自己项目的工作流与执行记录）
- 建/改/冻结/发布：`task.create` / `task.update`（红方项目内）
- 发起运行：`task.update` + 环境写权限（`ensure_environment_access(..., permission="task.update")`）
- 审批决定：`task.approve`（只有超管/具备审批权的人）
- 跨项目一律 404，不泄露对象是否存在
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.authz import (
    NOT_FOUND_DETAIL,
    AuthzContext,
    ensure_environment_access,
    get_authz,
)
from backend.db.base import get_db
from backend.db.models import WorkflowApprovals
from backend.developer_center.security import audit as audit_service
from backend.services import execution_control
from backend.services import workflow_engine as engine

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowCreate(BaseModel):
    project_id: str = Field(..., description="所属项目（内部 id 或 campaign_id）")
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    graph: Dict[str, Any] = Field(..., description="节点与边：{nodes:[...], edges:[...]}")


class WorkflowUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    enabled: Optional[bool] = None


class VersionCreate(BaseModel):
    graph: Dict[str, Any]


class RunCreate(BaseModel):
    environment_id: str = Field(..., description="执行环境（业务编号或内部 id）")
    version: Optional[int] = Field(default=None, description="指定已冻结版本；默认用 current_version")
    input: Dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = Field(
        default=None, max_length=120, description="同一定义内唯一的幂等键；重复提交返回同一条运行"
    )


class ApprovalDecision(BaseModel):
    decision: str = Field(..., description="approve 或 reject")
    reason: Optional[str] = Field(default=None, max_length=1000)


class RunCancel(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000, description="取消原因（写审计）")


def _definition_or_404(db: Session, workflow_ref: str, authz: AuthzContext):
    definition = engine.get_definition(db, workflow_ref)
    if definition is None or not authz.can_access_campaign(definition.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    return definition


@router.get("/node-types")
async def node_types(authz: AuthzContext = Depends(get_authz)):
    """节点类型参考（只读，不需要项目上下文）。"""
    authz.require("task.read")
    return {
        "node_types": engine.NODE_TYPE_GUIDE,
        "failure_policies": list(engine.FAILURE_POLICIES),
        "run_statuses": [
            engine.RUN_QUEUED,
            engine.RUN_RUNNING,
            engine.RUN_WAITING,
            engine.RUN_SUCCEEDED,
            engine.RUN_PARTIAL,
            engine.RUN_FAILED,
        ],
    }


@router.get("")
async def list_workflows(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    project_ids = list(authz.campaign_ids) if authz.campaign_ids is not None else None
    rows = engine.list_definitions(db, project_ids=project_ids, limit=limit)
    return {"total": len(rows), "items": [engine.definition_to_dict(db, row) for row in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workflow(
    payload: WorkflowCreate,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    project = authz.ensure_project(payload.project_id, permission="task.create")
    try:
        definition, version = engine.create_definition(
            db,
            project=project,
            name=payload.name,
            description=payload.description,
            graph=payload.graph,
            actor=authz.user,
        )
    except engine.WorkflowValidation as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.write_audit(
        action="workflow.create",
        target_type="workflow",
        target_ref=definition.workflow_ref,
        actor=authz.user,
        after={"name": definition.name, "version": version.version, "content_hash": version.content_hash},
        risk="medium",
        request=http_request,
        campaign_id=definition.project_id,
    )
    return {
        **engine.definition_to_dict(db, definition, include_versions=False),
        "draft_version": engine.version_to_dict(version),
    }


@router.get("/runs")
async def list_runs(
    workflow_ref: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    project_ids = list(authz.campaign_ids) if authz.campaign_ids is not None else None
    rows = engine.list_runs(db, project_ids=project_ids, workflow_ref=workflow_ref, limit=limit)
    return {
        "total": len(rows),
        "items": [engine.run_to_dict(db, row, include_detail=False) for row in rows],
    }


@router.get("/runs/{run_ref}")
async def get_run(run_ref: str, db: Session = Depends(get_db), authz: AuthzContext = Depends(get_authz)):
    authz.require("task.read")
    run = engine.get_run(db, run_ref)
    if run is None or not authz.can_access_campaign(run.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    return engine.run_to_dict(db, run)


@router.post("/runs/{run_ref}/cancel")
async def cancel_run(
    run_ref: str,
    http_request: Request,
    payload: Optional[RunCancel] = None,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """取消一次运行（TASK-EXECUTION-004）：真终止子进程，重复请求幂等。"""
    run = engine.get_run(db, run_ref)
    if run is None or not authz.can_access_campaign(run.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    authz.require("task.update", run.project_id)
    reason = (payload.reason if payload else None) or "用户请求取消运行"
    try:
        result = execution_control.request_cancel(
            db,
            target_kind="workflow_run",
            target_ref=run.run_ref,
            actor=authz.user,
            reason=reason,
            project_id=run.project_id,
        )
    except execution_control.TargetNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except execution_control.TargetNotCancellable as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    audit_service.write_audit(
        action="workflow.run.cancel",
        target_type="workflow_run",
        target_ref=run.run_ref,
        actor=authz.user,
        after={
            "request_ref": result["request"].request_ref,
            "effective": result["effective"],
            "status": result["status"],
        },
        risk="high",
        request=http_request,
        campaign_id=run.project_id,
    )
    return {
        "run_ref": run.run_ref,
        "target_kind": "workflow_run",
        "request_ref": result["request"].request_ref,
        "request_status": result["request"].status,
        "status": result["status"],
        "effective": result["effective"],
        "replay": result["replay"],
        "detail": result["detail"],
        "run": engine.run_to_dict(db, engine.get_run(db, run.run_ref)),
    }


@router.get("/runs/{run_ref}/budget")
async def run_budget(
    run_ref: str,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """运行的预算与用量（三级预算里的运行级 + 各节点级）。"""
    authz.require("task.read")
    run = engine.get_run(db, run_ref)
    if run is None or not authz.can_access_campaign(run.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    overview = execution_control.budget_overview(db, project_id=run.project_id, run_ref=run.run_ref)
    return {
        "run_ref": run.run_ref,
        "status": run.status,
        "remaining": execution_control.remaining_budget(
            db, run_ref=run.run_ref, project_id=run.project_id
        ),
        **overview,
    }


@router.post("/runs/{run_ref}/approvals/{approval_ref}")
async def decide_approval(
    run_ref: str,
    approval_ref: str,
    payload: ApprovalDecision,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    run = engine.get_run(db, run_ref)
    if run is None or not authz.can_access_campaign(run.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    authz.require("task.approve", run.project_id)
    approval = db.query(WorkflowApprovals).filter(
        WorkflowApprovals.run_id == run.id, WorkflowApprovals.approval_ref == approval_ref
    ).first()
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    try:
        engine.decide_approval(
            db, run, approval, decision=payload.decision, reason=payload.reason, actor=authz.user
        )
    except engine.WorkflowConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except engine.WorkflowValidation as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.write_audit(
        action=f"workflow.approval.{payload.decision}",
        target_type="workflow_run",
        target_ref=run.run_ref,
        actor=authz.user,
        after={"approval_ref": approval_ref, "reason": payload.reason},
        risk="high",
        request=http_request,
        campaign_id=run.project_id,
    )
    return engine.run_to_dict(db, run)


@router.get("/{workflow_ref}")
async def get_workflow(
    workflow_ref: str, db: Session = Depends(get_db), authz: AuthzContext = Depends(get_authz)
):
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    payload = engine.definition_to_dict(db, definition, include_versions=True)
    payload["runs"] = [
        engine.run_to_dict(db, row, include_detail=False)
        for row in engine.list_runs(db, project_ids=[definition.project_id], workflow_ref=definition.workflow_ref, limit=20)
    ]
    return payload


@router.patch("/{workflow_ref}")
async def update_workflow(
    workflow_ref: str,
    payload: WorkflowUpdate,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    authz.require("task.update", definition.project_id)
    before = {"name": definition.name, "description": definition.description, "enabled": bool(definition.enabled)}
    if payload.name is not None:
        definition.name = payload.name.strip()
    if payload.description is not None:
        definition.description = payload.description.strip() or None
    if payload.enabled is not None:
        definition.enabled = payload.enabled
    from backend.services.workflow_engine import utcnow

    definition.updated_at = utcnow()
    db.add(definition)
    db.commit()
    db.refresh(definition)
    audit_service.write_audit(
        action="workflow.update",
        target_type="workflow",
        target_ref=definition.workflow_ref,
        actor=authz.user,
        before=before,
        after={"name": definition.name, "description": definition.description,
               "enabled": bool(definition.enabled)},
        risk="medium" if before["enabled"] == bool(definition.enabled) else "high",
        request=http_request,
        campaign_id=definition.project_id,
    )
    return engine.definition_to_dict(db, definition)


@router.post("/{workflow_ref}/versions", status_code=status.HTTP_201_CREATED)
async def create_version(
    workflow_ref: str,
    payload: VersionCreate,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    authz.require("task.update", definition.project_id)
    try:
        version = engine.add_version(db, definition, payload.graph, authz.user)
    except engine.WorkflowValidation as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.write_audit(
        action="workflow.version.create",
        target_type="workflow",
        target_ref=definition.workflow_ref,
        actor=authz.user,
        after={"version": version.version, "content_hash": version.content_hash},
        risk="medium",
        request=http_request,
        campaign_id=definition.project_id,
    )
    return engine.version_to_dict(version)


@router.get("/{workflow_ref}/versions/{version_no}")
async def get_version(
    workflow_ref: str,
    version_no: int,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    version = engine.get_version(db, definition, version_no)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    return engine.version_to_dict(version)


@router.post("/{workflow_ref}/versions/{version_no}/freeze")
async def freeze_version(
    workflow_ref: str,
    version_no: int,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """冻结版本（幂等：已冻结再调直接 409，不静默成功）。"""
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    authz.require("task.update", definition.project_id)
    version = engine.get_version(db, definition, version_no)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    try:
        version = engine.freeze_version(db, definition, version, authz.user)
    except engine.WorkflowConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except engine.WorkflowValidation as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    audit_service.write_audit(
        action="workflow.version.freeze",
        target_type="workflow",
        target_ref=definition.workflow_ref,
        actor=authz.user,
        after={"version": version.version, "content_hash": version.content_hash},
        risk="medium",
        request=http_request,
        campaign_id=definition.project_id,
    )
    return engine.version_to_dict(version)


@router.post("/{workflow_ref}/publish")
async def publish_workflow(
    workflow_ref: str,
    http_request: Request,
    version: Optional[int] = Query(default=None, description="默认发布最新冻结版本"),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    authz.require("task.update", definition.project_id)
    target = engine.get_version(db, definition, version) if version else None
    if target is None:
        versions = [v for v in engine.list_versions(db, definition) if v.status == "FROZEN"]
        if not versions:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="没有可发布的冻结版本，先冻结版本"
            )
        target = versions[-1]
    before = {"current_version": definition.current_version, "status": definition.status}
    try:
        definition = engine.publish(db, definition, target)
    except engine.WorkflowConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    audit_service.write_audit(
        action="workflow.publish",
        target_type="workflow",
        target_ref=definition.workflow_ref,
        actor=authz.user,
        before=before,
        after={"current_version": definition.current_version, "status": definition.status},
        risk="medium",
        request=http_request,
        campaign_id=definition.project_id,
    )
    return engine.definition_to_dict(db, definition)


@router.post("/{workflow_ref}/runs", status_code=status.HTTP_202_ACCEPTED)
async def create_run(
    workflow_ref: str,
    payload: RunCreate,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """发起一次真实运行（202 + run_ref）。幂等键命中返回同一条运行（`idempotent_replay=true`）。"""
    authz.require("task.read")
    definition = _definition_or_404(db, workflow_ref, authz)
    authz.require("task.update", definition.project_id)
    environment = ensure_environment_access(authz, payload.environment_id, permission="task.update")
    if environment.project_id != definition.project_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="工作流与执行环境不属于同一项目",
        )
    version = engine.get_version(db, definition, payload.version) if payload.version else None
    if payload.version and version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
    try:
        run, replay = engine.create_run(
            db,
            definition,
            version=version,
            environment=environment,
            project=authz.ensure_project(definition.project_id),
            payload=payload.input,
            idempotency_key=payload.idempotency_key,
            actor=authz.user,
        )
    except engine.WorkflowConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except engine.WorkflowValidation as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    if not replay:
        audit_service.write_audit(
            action="workflow.run.start",
            target_type="workflow",
            target_ref=definition.workflow_ref,
            actor=authz.user,
            after={
                "run_ref": run.run_ref,
                "version_no": run.version_no,
                "environment_id": environment.environment_id,
                "idempotency_key": run.idempotency_key,
            },
            risk="high",
            request=http_request,
            campaign_id=definition.project_id,
        )
    return {
        "run_ref": run.run_ref,
        "status": run.status,
        "workflow_ref": run.workflow_ref,
        "version_no": run.version_no,
        "idempotent_replay": replay,
        "poll": f"/workflows/runs/{run.run_ref}",
    }
