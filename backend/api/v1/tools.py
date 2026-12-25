"""AI Red Team - 测试工具注册表 API

工具状态不虚构：仅返回数据库中真实登记的插件，并实时标注后端是否存在对应执行器。
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import (
    NOT_FOUND_DETAIL,
    AuthzContext,
    ensure_environment_access,
    get_authz,
)
from backend.core.security import get_current_active_superuser, get_current_user
from backend.db.base import get_db
from backend.db.models import EnvironmentTargets, TestEnvironments, TestTools, Users
from backend.developer_center.security import audit as audit_service
from backend.services import tool_lifecycle
from backend.services.runners import has_runner, list_runners

router = APIRouter(prefix="/tools", tags=["tools"])

EXECUTION_STATUSES = {"available", "unavailable"}
AUTH_REQUIREMENTS = {"none", "task-approval", "super-admin"}


class ToolUpdate(BaseModel):
    enabled: Optional[bool] = None
    execution_status: Optional[str] = None
    timeout_seconds: Optional[int] = Field(None, ge=1, le=30)
    authorization_requirement: Optional[str] = None


def _resolve(db: Session, ref: str) -> Optional[TestTools]:
    return db.scalar(
        select(TestTools).where((TestTools.id == ref) | (TestTools.tool_id == ref) | (TestTools.plugin_key == ref))
    )


def _tool_to_dict(tool: TestTools) -> Dict[str, Any]:
    executor_available = has_runner(tool.plugin_key)
    return {
        "id": tool.id,
        "tool_id": tool.tool_id,
        "name": tool.name,
        "category": tool.category,
        "purpose": tool.purpose,
        "version": tool.version,
        "plugin_key": tool.plugin_key,
        "runtime": tool.runtime,
        "environment_requirements": tool.environment_requirements or {},
        "authorization_requirement": tool.authorization_requirement,
        "resource_limits": tool.resource_limits or {},
        "timeout_seconds": tool.timeout_seconds,
        "execution_status": tool.execution_status,
        "enabled": bool(tool.enabled),
        "risk_level": tool.risk_level,
        "executor_available": executor_available,
        "runnable": bool(tool.enabled and tool.execution_status == "available" and executor_available),
        "created_at": tool.created_at,
        "updated_at": tool.updated_at,
    }


@router.get("")
async def list_tools(
    enabled: Optional[bool] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    query = select(TestTools).order_by(TestTools.tool_id.asc())
    if enabled is not None:
        query = query.where(TestTools.enabled.is_(enabled))
    if category:
        query = query.where(TestTools.category == category)
    return [_tool_to_dict(t) for t in db.scalars(query).all()]


@router.get("/runners")
async def registered_runners(current_user: Users = Depends(get_current_user)):
    """后端代码中已注册的受限执行器插件（真实注册表，不含未实现插件）"""
    return [
        {
            "runner_key": m.runner_key,
            "name": m.name,
            "version": m.version,
            "purpose": m.purpose,
            "category": m.category,
            "authorization_requirement": m.authorization_requirement,
            "default_max_requests": m.default_max_requests,
            "default_max_file_bytes": m.default_max_file_bytes,
            "runtime": "python-restricted-http",
        }
        for m in list_runners()
    ]


@router.get("/lifecycle")
async def tool_lifecycle_list(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """全部工具的六阶段生命周期评估（TASK-TOOL-001）。

    不带环境 / 目标上下文时，阶段 4「环境检测」与阶段 5「授权检查」一律为
    ``NOT_EVALUATED``（不默认通过）。本接口只读，不写台账、不执行任何工具。
    """
    return tool_lifecycle.list_lifecycles(db)


@router.get("/lifecycle/{tool_key}")
async def tool_lifecycle_detail(
    tool_key: str,
    environment_id: Optional[str] = Query(default=None, description="环境业务编号或内部 id"),
    target_id: Optional[str] = Query(default=None, description="环境目标的 target_id"),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """单个工具的六阶段评估；可带环境 / 目标上下文评估阶段 4/5。

    上下文对象复用项目读取权限（``project.read``）：非项目成员统一 404，不泄露对象是否存在。
    """
    environment = None
    target = None
    if environment_id:
        environment = ensure_environment_access(authz, environment_id, permission="project.read")
    if target_id:
        target = db.scalar(select(EnvironmentTargets).where(EnvironmentTargets.target_id == target_id))
        if target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
        if environment is not None and target.environment_id != environment.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
        if environment is None:
            env = db.get(TestEnvironments, target.environment_id)
            if env is None or not authz.can_access_campaign(env.project_id):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
            authz.require("project.read", env.project_id)
            environment = env
    result = tool_lifecycle.evaluate_tool(db, tool_key, environment=environment, target=target)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工具未登记")
    result["context"] = (
        {
            "environment_id": environment.environment_id,
            "target_id": target.target_id if target is not None else None,
        }
        if environment is not None
        else None
    )
    return result


class HealthCheckRequest(BaseModel):
    tool_key: Optional[str] = Field(
        default=None, description="只检查指定工具；为空则检查全部已登记工具"
    )
    check_type: str = Field(default="manual", description="manual / api / scheduled")


@router.post("/health-checks")
async def run_tool_health_check(
    payload: HealthCheckRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """触发一次真实工具健康检查并落库（需 ``tool.manage``，仅全局角色具备）。

    检查内容与 ``/tools/lifecycle`` 同一套探测：PATH 可执行文件、版本、适配器、
    环境兼容性（无上下文时不判定），结果写进 ``tool_health_checks`` 并返回相对上一条的差异。
    """
    authz.require("tool.manage")
    from backend.services import tool_health

    try:
        if payload.tool_key:
            rows = [
                tool_health.run_health_check(
                    db, payload.tool_key, actor=authz.user, check_type=payload.check_type
                )
            ]
        else:
            rows = tool_health.run_all(db, actor=authz.user, check_type=payload.check_type)
    except tool_health.UnknownTool as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"工具未登记：{exc}"
        ) from exc
    audit_service.write_audit(
        action="tool.health_check",
        target_type="tool",
        target_ref=payload.tool_key or "all",
        actor=authz.user,
        after={"checks": [row.check_ref for row in rows]},
        risk="low",
        request=http_request,
    )
    return {
        "total": len(rows),
        "checks": [tool_health.check_to_dict(row) for row in rows],
        "summary": tool_health.summarize(db),
    }


@router.get("/health-checks")
async def list_tool_health_checks(
    tool_key: Optional[str] = Query(default=None, description="按 tool_key 过滤"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    authz: AuthzContext = Depends(get_authz),
):
    """健康检查历史（只读，需 ``tool.read``）+ 每工具最近状态与告警。"""
    authz.require("tool.read")
    from backend.services import tool_health

    rows = tool_health.list_checks(db, tool_key=tool_key, limit=limit)
    latest = tool_health.latest_by_tool(db, [tool_key] if tool_key else None)
    return {
        "total": len(rows),
        "items": [tool_health.check_to_dict(row) for row in rows],
        "latest": {key: tool_health.check_to_dict(row) for key, row in latest.items()},
        "summary": tool_health.summarize(db),
    }


@router.get("/{tool_ref}")
async def get_tool(
    tool_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    tool = _resolve(db, tool_ref)
    if tool is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试工具不存在")
    return _tool_to_dict(tool)


@router.put("/{tool_ref}")
async def update_tool(
    tool_ref: str,
    payload: ToolUpdate,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """启停 / 调整已登记工具（仅超级管理员）；不能新增未在代码中注册的执行器"""
    tool = _resolve(db, tool_ref)
    if tool is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="测试工具不存在")
    if payload.execution_status is not None and payload.execution_status not in EXECUTION_STATUSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="执行状态必须为 available 或 unavailable")
    if payload.authorization_requirement is not None and payload.authorization_requirement not in AUTH_REQUIREMENTS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="授权要求必须为 none / task-approval / super-admin")
    before = {
        "enabled": bool(tool.enabled),
        "execution_status": tool.execution_status,
        "timeout_seconds": tool.timeout_seconds,
        "authorization_requirement": tool.authorization_requirement,
    }
    if payload.enabled is not None:
        tool.enabled = payload.enabled
    if payload.execution_status is not None:
        tool.execution_status = payload.execution_status
    if payload.timeout_seconds is not None:
        tool.timeout_seconds = payload.timeout_seconds
    if payload.authorization_requirement is not None:
        tool.authorization_requirement = payload.authorization_requirement
    tool.updated_at = datetime.now(timezone.utc)
    db.add(tool)
    db.commit()
    db.refresh(tool)
    after = {
        "enabled": bool(tool.enabled),
        "execution_status": tool.execution_status,
        "timeout_seconds": tool.timeout_seconds,
        "authorization_requirement": tool.authorization_requirement,
    }
    # 工具启停属"会影响平台可执行能力"的管理操作：改与不改都留痕（未变化记 risk=low）
    audit_service.write_audit(
        action="tool.update",
        target_type="test_tool",
        target_ref=tool.tool_id or tool.id,
        actor=current_user,
        before=before,
        after=after,
        risk="high" if before["enabled"] != after["enabled"] else "medium",
        request=http_request,
    )
    return _tool_to_dict(tool)
