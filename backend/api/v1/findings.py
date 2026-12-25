"""统一发现项 API（TASK-FIND-001 / 迁移 0028）

范围与边界：

- **只读列表 / 详情 / 历史**：任何拥有 `finding.read` 且是该发现项所属项目成员的身份
  （红方 / 蓝方 / 观察方 / 超级管理员）都能看；
- **处置写入**：`PATCH /findings/{ref}` 需要 `finding.manage`，只授予红方与超级管理员；
- **对象级隔离**：项目范围在 SQL 阶段用 `AuthzContext.scope_query` 收住，
  跨项目按编号探测统一返回 404（不泄露对象是否存在）；
- 本模块**不**创建发现项：发现项只能由真实执行结果产生（`executor` → `findings.record_findings`），
  不提供手工造条目的入口，避免伪造。
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import FindingEvents, Findings, TestCampaigns, TestEnvironments, TestTasks, Users
from backend.developer_center.security.audit import write_audit
from backend.services.findings import (
    InvalidTransition,
    change_status,
    event_to_dict,
    finding_to_dict,
    summarize,
)

router = APIRouter(prefix="/findings", tags=["findings"])


class FindingUpdate(BaseModel):
    status: Optional[str] = Field(default=None, description="目标状态（按白名单流转）")
    severity: Optional[str] = Field(default=None, description="人工校正严重级别")
    assignee_id: Optional[str] = Field(default=None, description="处理人用户 id")
    note: Optional[str] = Field(default=None, max_length=2000, description="处置说明（脱敏由审计层负责）")


def _project_of(db: Session, finding: Findings) -> Optional[TestCampaigns]:
    return db.get(TestCampaigns, finding.project_id)


def _enrich(db: Session, finding: Findings) -> Dict[str, Any]:
    project = _project_of(db, finding)
    task = db.get(TestTasks, finding.task_id) if finding.task_id else None
    env = db.get(TestEnvironments, finding.environment_id) if finding.environment_id else None
    assignee = db.get(Users, finding.assignee_id) if finding.assignee_id else None
    return finding_to_dict(
        finding,
        project_code=project.campaign_id if project is not None else None,
        task_code=task.task_id if task is not None else None,
        environment_code=env.environment_id if env is not None else None,
        assignee_name=assignee.username if assignee is not None else None,
    )


def _resolve(db: Session, ref: str) -> Optional[Findings]:
    return db.scalar(
        select(Findings).where((Findings.id == ref) | (Findings.finding_id == ref))
    )


def _require(ctx: AuthzContext, ref: str, permission: str) -> Findings:
    finding = _resolve(ctx.db, ref)
    if finding is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="发现项不存在")
    # 项目级访问：非成员或越权统一 404，避免用编号探测其他项目
    ctx.ensure_campaign(finding.project_id, permission)
    return finding


@router.get("")
async def list_findings(
    project_id: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = None,
    tool_key: Optional[str] = None,
    target_id: Optional[str] = None,
    task_id: Optional[str] = None,
    execution_id: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """项目范围内的发现项列表 + 真实汇总（空集合就是 0，不补默认值）。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("finding.read")

    query = select(Findings).order_by(Findings.last_seen_at.desc())
    query = ctx.scope_query(query, Findings.project_id)

    if project_id:
        project = ctx.ensure_project(project_id, "finding.read")
        query = query.where(Findings.project_id == project.id)
    if status_filter:
        values = [item.strip() for item in status_filter.split(",") if item.strip()]
        if values:
            query = query.where(Findings.status.in_(values))
    if severity:
        values = [item.strip() for item in severity.split(",") if item.strip()]
        if values:
            query = query.where(Findings.severity.in_(values))
    if tool_key:
        query = query.where(Findings.tool_key == tool_key)
    if target_id:
        query = query.where(Findings.target_id == target_id)
    if execution_id:
        query = query.where(Findings.execution_id == execution_id)
    if task_id:
        task = db.scalar(
            select(TestTasks).where((TestTasks.id == task_id) | (TestTasks.task_id == task_id))
        )
        if task is None:
            return {"total": 0, "counts": summarize([]), "items": []}
        ctx.ensure_campaign(task.campaign_id, "finding.read")
        query = query.where(Findings.task_id == task.id)

    rows = db.scalars(query.limit(max(1, min(limit, 500)))).all()
    return {
        "total": len(rows),
        "counts": summarize(rows),
        "items": [_enrich(db, row) for row in rows],
    }


@router.get("/{finding_ref}/events")
async def list_finding_events(
    finding_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """发现项历史（只追加）：创建、复现、状态变化、分配、证据关联。"""
    ctx = AuthzContext(db=db, user=current_user)
    finding = _require(ctx, finding_ref, "finding.read")
    events = db.scalars(
        select(FindingEvents)
        .where(FindingEvents.finding_pk == finding.id)
        .order_by(FindingEvents.created_at.asc())
    ).all()
    return [event_to_dict(event) for event in events]


@router.get("/{finding_ref}")
async def get_finding(
    finding_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """发现项详情（含证据引用与完整历史）。"""
    ctx = AuthzContext(db=db, user=current_user)
    finding = _require(ctx, finding_ref, "finding.read")
    events = db.scalars(
        select(FindingEvents)
        .where(FindingEvents.finding_pk == finding.id)
        .order_by(FindingEvents.created_at.asc())
    ).all()
    detail = _enrich(db, finding)
    detail["events"] = [event_to_dict(event) for event in events]
    return detail


@router.patch("/{finding_ref}")
async def update_finding(
    finding_ref: str,
    payload: FindingUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """处置发现项：状态流转 / 严重级别校正 / 分配处理人。

    只允许白名单流转；非法流转 422；跨项目 404。
    """
    ctx = AuthzContext(db=db, user=current_user)
    finding = _require(ctx, finding_ref, "finding.manage")

    before = {
        "status": finding.status,
        "severity": finding.severity,
        "assignee_id": finding.assignee_id,
    }

    if payload.assignee_id:
        assignee = db.get(Users, payload.assignee_id)
        if assignee is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="处理人不存在")

    if payload.severity:
        from backend.services.tool_result import normalize_severity

        finding.severity = normalize_severity(payload.severity)

    try:
        if payload.status:
            change_status(
                db,
                finding=finding,
                to_status=payload.status,
                actor=current_user,
                note=payload.note,
                assignee_id=payload.assignee_id,
            )
        elif payload.assignee_id:
            change_status(
                db,
                finding=finding,
                to_status=finding.status,
                actor=current_user,
                note=payload.note,
                assignee_id=payload.assignee_id,
            )
        else:
            db.add(finding)
    except InvalidTransition as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    db.commit()
    db.refresh(finding)

    write_audit(
        action="finding.update",
        target_type="finding",
        target_ref=finding.finding_id,
        actor=current_user,
        before=before,
        after={
            "status": finding.status,
            "severity": finding.severity,
            "assignee_id": finding.assignee_id,
            "note": payload.note,
        },
        result="success",
        risk="low",
        request=request,
        campaign_id=finding.project_id,
    )
    return _enrich(db, finding)
