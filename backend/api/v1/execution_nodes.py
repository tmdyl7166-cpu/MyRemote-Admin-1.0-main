"""执行节点 API（TASK-NODE-001 / 迁移 0030）

边界：

- **注册 / 停用 / 启用 / 轮换令牌**：需要 `node.manage`（仅全局管理员）；
- **列表 / 详情 / 历史**：需要 `node.read`，并且项目绑定节点只对**该项目成员**可见
  （平台级节点 `project_id IS NULL` 对所有持有 `node.read` 的身份可见）；
- **心跳**：走节点令牌（`X-Node-Token`），不使用用户 JWT —— 节点是机器，
  不能借用某个人的会话；令牌不匹配统一 401，且不区分"节点不存在 / 令牌错误"；
- 心跳请求体**只有状态自报字段**（占用、版本、能力标签），没有命令、脚本、参数透传，
  所以即使令牌泄露也无法通过本接口让节点执行任何东西。

明文令牌只出现在注册与轮换的响应里一次；之后只能看到 `…尾部 6 位`。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.authz import AuthzContext
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import ExecutionNodes, Users
from backend.developer_center.security.audit import write_audit
from backend.services import execution_nodes as service

router = APIRouter(prefix="/execution-nodes", tags=["execution-nodes"])


class NodeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    node_type: str = Field(description="local / isolated_lab / remote_agent")
    host: Optional[str] = Field(default=None, max_length=255)
    os_name: Optional[str] = Field(default=None, max_length=64)
    arch: Optional[str] = Field(default=None, max_length=32)
    project_id: Optional[str] = Field(
        default=None, description="留空=平台级节点；填写=只属于该项目的隔离/远程节点"
    )
    max_concurrency: int = Field(default=2, ge=1, le=service.MAX_CONCURRENCY_LIMIT)
    capability_tags: List[str] = Field(default_factory=list)
    declared_tools: List[str] = Field(default_factory=list)
    notes: Optional[str] = Field(default=None, max_length=2000)


class NodeHeartbeat(BaseModel):
    running_tasks: Optional[int] = Field(default=None, ge=0, le=10000)
    agent_version: Optional[str] = Field(default=None, max_length=64)
    os_name: Optional[str] = Field(default=None, max_length=64)
    arch: Optional[str] = Field(default=None, max_length=32)
    capability_tags: Optional[List[str]] = None
    declared_tools: Optional[List[str]] = None


class NodeStatusUpdate(BaseModel):
    status: str = Field(description="offline（解除停用）/ draining（排空）/ disabled（停用）")
    note: Optional[str] = Field(default=None, max_length=1000)


def _scope_node(ctx: AuthzContext, ref: str, permission: str = "node.read") -> ExecutionNodes:
    node = service.resolve_node(ctx.db, ref)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行节点不存在")
    if node.project_id:
        # 项目绑定节点：非成员按 404 处理，避免用编号探测其他项目的基础设施
        ctx.ensure_campaign(node.project_id, permission)
    else:
        ctx.require(permission)
    return node


@router.get("")
async def list_execution_nodes(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    node_type: Optional[str] = None,
    project_id: Optional[str] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """节点列表 + 真实汇总（全部来自节点表，不补默认值）。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.read")

    query = select(ExecutionNodes).order_by(ExecutionNodes.created_at.desc())
    # include_unassigned=True：平台级节点（project_id IS NULL）对持有 node.read 的身份可见
    query = ctx.scope_query(query, ExecutionNodes.project_id, include_unassigned=True)
    if project_id:
        project = ctx.ensure_project(project_id, "node.read")
        query = query.where(ExecutionNodes.project_id == project.id)
    if node_type:
        query = query.where(ExecutionNodes.node_type == node_type)

    rows = list(db.scalars(query.limit(max(1, min(limit, 500)))).all())
    now = service.utcnow()
    if status_filter:
        wanted = {item.strip() for item in status_filter.split(",") if item.strip()}
        rows = [row for row in rows if service.effective_status(row, now=now)["status"] in wanted]
    return {
        "total": len(rows),
        "summary": service.summarize(rows, now=now),
        "items": [service.node_to_dict(row, now=now) for row in rows],
        "heartbeat_timeout_seconds": service.HEARTBEAT_TIMEOUT_SECONDS,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_execution_node(
    payload: NodeCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """注册节点。响应里的 `token` 是**唯一一次**可见的明文。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    if payload.project_id:
        # 项目绑定节点：创建者必须本来就能访问该项目（不能靠注册节点扩大范围）
        ctx.ensure_project(payload.project_id, "node.manage")

    try:
        node, plaintext = service.register_node(
            db,
            name=payload.name,
            node_type=payload.node_type,
            host=payload.host,
            os_name=payload.os_name,
            arch=payload.arch,
            project_id=payload.project_id,
            max_concurrency=payload.max_concurrency,
            capability_tags=payload.capability_tags,
            declared_tools=payload.declared_tools,
            notes=payload.notes,
            actor=current_user,
        )
    except service.UnknownNodeType as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    write_audit(
        action="execution_node.register",
        target_type="execution_node",
        target_ref=node.node_ref,
        actor=current_user,
        after={
            "name": node.name,
            "node_type": node.node_type,
            "project_id": node.project_id,
            "max_concurrency": node.max_concurrency,
            "token_hint": f"…{node.token_hint}",
        },
        result="success",
        risk="medium",
        request=request,
        campaign_id=node.project_id,
    )
    data = service.node_to_dict(node)
    data["token"] = plaintext
    data["token_notice"] = "明文令牌只在此响应中出现一次，请配置到节点本地；服务端只保存摘要"
    return data


@router.post("/{node_ref}/heartbeat")
async def node_heartbeat(
    node_ref: str,
    payload: NodeHeartbeat,
    db: Session = Depends(get_db),
    x_node_token: Optional[str] = Header(default=None, alias="X-Node-Token"),
):
    """节点心跳（令牌认证，不需要用户 JWT；不执行任何指令）。"""
    if not x_node_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少节点令牌 X-Node-Token")
    try:
        node = service.heartbeat(
            db,
            node_ref=node_ref,
            token=x_node_token,
            running_tasks=payload.running_tasks,
            agent_version=payload.agent_version,
            os_name=payload.os_name,
            arch=payload.arch,
            capability_tags=payload.capability_tags,
            declared_tools=payload.declared_tools,
        )
    except service.InvalidNodeToken as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="节点令牌无效") from exc
    except service.NodeDisabled as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {
        "node_ref": node.node_ref,
        "status": service.effective_status(node)["status"],
        "running_tasks": node.running_tasks,
        "available_slots": service.available_slots(node),
        "last_heartbeat_at": node.last_heartbeat_at.isoformat() if node.last_heartbeat_at else None,
        "next_heartbeat_seconds": service.HEARTBEAT_TIMEOUT_SECONDS // 3,
    }


@router.get("/{node_ref}/events")
async def node_events(
    node_ref: str,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """节点历史：注册 / 恢复在线 / 状态变更 / 令牌轮换（不含令牌明文）。"""
    ctx = AuthzContext(db=db, user=current_user)
    node = _scope_node(ctx, node_ref, "node.read")
    return [service.event_to_dict(event) for event in service.list_events(db, node, limit=limit)]


@router.get("/{node_ref}")
async def get_execution_node(
    node_ref: str,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    ctx = AuthzContext(db=db, user=current_user)
    node = _scope_node(ctx, node_ref, "node.read")
    data = service.node_to_dict(node)
    data["events"] = [service.event_to_dict(event) for event in service.list_events(db, node, limit=20)]
    return data


@router.post("/{node_ref}/status")
async def update_node_status(
    node_ref: str,
    payload: NodeStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """人工停用 / 排空 / 解除停用。不能把节点人工设为在线（在线只能由心跳产生）。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    node = service.resolve_node(db, node_ref)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行节点不存在")
    if node.project_id:
        ctx.ensure_project(node.project_id, "node.manage")

    before = node.status
    try:
        node = service.set_status(db, node, status=payload.status, actor=current_user, note=payload.note)
    except service.InvalidNodeStatus as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    write_audit(
        action="execution_node.status",
        target_type="execution_node",
        target_ref=node.node_ref,
        actor=current_user,
        before={"status": before},
        after={"status": node.status, "note": payload.note},
        result="success",
        risk="medium",
        request=request,
        campaign_id=node.project_id,
    )
    return service.node_to_dict(node)


@router.post("/{node_ref}/rotate-token")
async def rotate_node_token(
    node_ref: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """轮换节点令牌：旧令牌立即失效，新明文只在本响应出现一次。"""
    ctx = AuthzContext(db=db, user=current_user)
    ctx.require("node.manage")
    node = service.resolve_node(db, node_ref)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行节点不存在")
    if node.project_id:
        ctx.ensure_project(node.project_id, "node.manage")

    node, plaintext = service.rotate_token(db, node, actor=current_user)
    write_audit(
        action="execution_node.rotate_token",
        target_type="execution_node",
        target_ref=node.node_ref,
        actor=current_user,
        after={"token_hint": f"…{node.token_hint}"},
        result="success",
        risk="high",
        request=request,
        campaign_id=node.project_id,
    )
    data = service.node_to_dict(node)
    data["token"] = plaintext
    data["token_notice"] = "旧令牌已失效；明文只在此响应中出现一次"
    return data
