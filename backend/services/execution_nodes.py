"""执行节点注册、心跳与状态判定（TASK-NODE-001 / 迁移 0030）

这一层的**唯一职责**是把"节点"从环境配置里的一个字符串，变成可注册、可认证、
可观察、可停用的真实实体。它不负责派发任务，也**不接受任意命令**：

- 注册（`register_node`）：只保存描述性元数据 + 令牌摘要；
- 心跳（`heartbeat`）：节点携带 `X-Node-Token` 自报 `running_tasks` / 版本 / 能力标签；
- 状态（`effective_status`）：**读取时计算**，不改写数据库。`disabled` 是人工决定，
  不会被心跳"复活"；`offline` 只表示"最后一次心跳太久了"，不代表节点坏了。

安全约定：

1. 明文令牌只在注册/轮换的响应里出现一次，数据库只有 `sha256` 摘要与尾部提示；
2. 令牌比较用 `hmac.compare_digest`，避免按字节提前返回；
3. 停用节点的心跳返回 403（`NodeDisabled`），不会把节点状态改回在线；
4. 心跳**不接受**任何"要执行的命令""要跑的工具"，只接受状态自报字段，
   因此即使令牌泄露，也不能通过心跳接口让节点执行任何东西。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import ExecutionNodeEvents, ExecutionNodes, TestCampaigns, Users

# 心跳超过这个秒数没有更新，就按"心跳超时/离线"展示（不修改数据库）。
HEARTBEAT_TIMEOUT_SECONDS = 120

NODE_TYPES: Tuple[str, ...] = ("local", "isolated_lab", "remote_agent")
# 人工可设置的状态：online 只能由心跳产生，disabled 只能由管理员设置/解除。
MANAGED_STATUSES: Tuple[str, ...] = ("offline", "draining", "disabled")
EFFECTIVE_STATUSES: Tuple[str, ...] = ("online", "offline", "heartbeat_timeout", "draining", "disabled")

MAX_CONCURRENCY_LIMIT = 64


class NodeError(Exception):
    """节点业务错误基类。"""


class UnknownNodeType(NodeError):
    pass


class InvalidNodeToken(NodeError):
    """令牌不匹配：调用方应返回 401，且不泄露节点是否存在。"""


class NodeDisabled(NodeError):
    """节点已被人工停用：心跳被拒绝（403），状态不会被改回在线。"""


class InvalidNodeStatus(NodeError):
    pass


# --- 时间与编号 ---

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def new_node_ref() -> str:
    return f"NODE-{uuid.uuid4().hex[:8].upper()}"


def new_event_ref() -> str:
    return f"NEV-{uuid.uuid4().hex[:10].upper()}"


# --- 令牌 ---

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token() -> Tuple[str, str, str]:
    """返回 (明文, sha256 摘要, 尾部提示)。明文不落库。"""
    plaintext = f"nodetok_{secrets.token_urlsafe(32)}"
    return plaintext, hash_token(plaintext), plaintext[-6:]


def verify_token(node: ExecutionNodes, token: str) -> bool:
    candidate = hash_token((token or "").strip())
    return hmac.compare_digest(candidate, node.token_hash or "")


# --- 状态计算 ---

def effective_status(node: ExecutionNodes, now: Optional[datetime] = None) -> Dict[str, Any]:
    """读取时计算状态，返回可解释的原因与心跳年龄（不写库）。"""
    now = now or utcnow()
    last = _as_utc(node.last_heartbeat_at)
    age = int((now - last).total_seconds()) if last is not None else None

    if node.status == "disabled":
        return {
            "status": "disabled",
            "reason": "管理员已停用该节点，心跳被拒绝",
            "heartbeat_age_seconds": age,
            "stale": True,
        }
    if node.status == "draining":
        return {
            "status": "draining",
            "reason": "节点处于排空中：不再接新任务，等待在跑任务结束",
            "heartbeat_age_seconds": age,
            "stale": age is None or age > HEARTBEAT_TIMEOUT_SECONDS,
        }
    if last is None:
        return {
            "status": "offline",
            "reason": "节点从未上报心跳",
            "heartbeat_age_seconds": None,
            "stale": True,
        }
    if age is not None and age > HEARTBEAT_TIMEOUT_SECONDS:
        return {
            "status": "heartbeat_timeout",
            "reason": f"最后一次心跳在 {age} 秒前，超过 {HEARTBEAT_TIMEOUT_SECONDS} 秒阈值",
            "heartbeat_age_seconds": age,
            "stale": True,
        }
    return {
        "status": "online",
        "reason": "心跳在阈值内",
        "heartbeat_age_seconds": age,
        "stale": False,
    }


def available_slots(node: ExecutionNodes) -> int:
    """节点还能接几个任务（自报占用，可能是负值 → 归零）。"""
    return max(0, int(node.max_concurrency or 0) - int(node.running_tasks or 0))


# --- 序列化 ---

def node_to_dict(node: ExecutionNodes, *, now: Optional[datetime] = None) -> Dict[str, Any]:
    state = effective_status(node, now=now)
    return {
        "node_ref": node.node_ref,
        "name": node.name,
        "node_type": node.node_type,
        "host": node.host,
        "os_name": node.os_name,
        "arch": node.arch,
        "agent_version": node.agent_version,
        "configured_status": node.status,
        "status": state["status"],
        "status_reason": state["reason"],
        "heartbeat_age_seconds": state["heartbeat_age_seconds"],
        "stale": state["stale"],
        "last_heartbeat_at": node.last_heartbeat_at.isoformat() if node.last_heartbeat_at else None,
        "capability_tags": list(node.capability_tags or []),
        "declared_tools": list(node.declared_tools or []),
        "max_concurrency": node.max_concurrency,
        "running_tasks": node.running_tasks,
        "available_slots": available_slots(node),
        "project_id": node.project_id,
        "token_hint": f"…{node.token_hint}" if node.token_hint else None,
        "token_rotated_at": node.token_rotated_at.isoformat() if node.token_rotated_at else None,
        "notes": node.notes,
        "created_by": node.created_by,
        "created_at": node.created_at.isoformat() if node.created_at else None,
        "updated_at": node.updated_at.isoformat() if node.updated_at else None,
    }


def event_to_dict(event: ExecutionNodeEvents) -> Dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "actor_id": event.actor_id,
        "actor_name": event.actor_name,
        "detail": event.detail or {},
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def _record_event(
    db: Session,
    node: ExecutionNodes,
    *,
    event_type: str,
    actor: Optional[Users] = None,
    actor_name: Optional[str] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> ExecutionNodeEvents:
    event = ExecutionNodeEvents(
        node_pk=node.id,
        event_id=new_event_ref(),
        event_type=event_type,
        actor_id=actor.id if actor is not None else None,
        actor_name=(actor.username if actor is not None else actor_name),
        detail=detail or {},
        created_at=utcnow(),
    )
    db.add(event)
    return event


# --- 注册 / 心跳 / 状态 ---

def _normalize_str_list(value: Optional[Iterable[str]]) -> List[str]:
    if not value:
        return []
    seen: List[str] = []
    for item in value:
        text = str(item).strip()
        if text and text not in seen:
            seen.append(text)
    return seen


def register_node(
    db: Session,
    *,
    name: str,
    node_type: str,
    host: Optional[str] = None,
    os_name: Optional[str] = None,
    arch: Optional[str] = None,
    project_id: Optional[str] = None,
    max_concurrency: int = 2,
    capability_tags: Optional[Sequence[str]] = None,
    declared_tools: Optional[Sequence[str]] = None,
    notes: Optional[str] = None,
    actor: Optional[Users] = None,
) -> Tuple[ExecutionNodes, str]:
    """注册节点，返回 (节点, 明文令牌)。明文不再可获取。"""
    node_type = (node_type or "").strip()
    if node_type not in NODE_TYPES:
        raise UnknownNodeType(f"节点类型必须是 {', '.join(NODE_TYPES)} 之一，收到：{node_type or '空'}")

    name = (name or "").strip()
    if not name:
        raise ValueError("节点名称不能为空")
    if max_concurrency < 1 or max_concurrency > MAX_CONCURRENCY_LIMIT:
        raise ValueError(f"并发上限必须在 1–{MAX_CONCURRENCY_LIMIT} 之间")

    if project_id:
        project = db.scalar(
            select(TestCampaigns).where(
                (TestCampaigns.id == project_id) | (TestCampaigns.campaign_id == project_id)
            )
        )
        if project is None:
            raise ValueError(f"项目不存在：{project_id}")
        project_id = project.id

    plaintext, token_hash, hint = generate_token()
    node = ExecutionNodes(
        node_ref=new_node_ref(),
        name=name,
        node_type=node_type,
        host=(host or None),
        os_name=(os_name or None),
        arch=(arch or None),
        status="offline",
        capability_tags=_normalize_str_list(capability_tags),
        declared_tools=_normalize_str_list(declared_tools),
        max_concurrency=max_concurrency,
        running_tasks=0,
        project_id=project_id or None,
        token_hash=token_hash,
        token_hint=hint,
        notes=(notes or None),
        created_by=actor.id if actor is not None else None,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(node)
    db.flush()
    _record_event(
        db,
        node,
        event_type="registered",
        actor=actor,
        detail={
            "node_type": node_type,
            "project_id": node.project_id,
            "max_concurrency": max_concurrency,
            "token_hint": f"…{hint}",
        },
    )
    db.commit()
    db.refresh(node)
    return node, plaintext


def resolve_node(db: Session, ref: str) -> Optional[ExecutionNodes]:
    return db.scalar(
        select(ExecutionNodes).where(
            (ExecutionNodes.id == ref) | (ExecutionNodes.node_ref == ref)
        )
    )


def authenticate(db: Session, node_ref: str, token: str) -> ExecutionNodes:
    """令牌认证：不匹配统一抛 InvalidNodeToken（不区分"节点不存在"与"令牌错误"）。"""
    node = resolve_node(db, node_ref)
    if node is None or not verify_token(node, token):
        raise InvalidNodeToken("节点令牌无效")
    return node


def heartbeat(
    db: Session,
    *,
    node_ref: str,
    token: str,
    running_tasks: Optional[int] = None,
    agent_version: Optional[str] = None,
    os_name: Optional[str] = None,
    arch: Optional[str] = None,
    capability_tags: Optional[Sequence[str]] = None,
    declared_tools: Optional[Sequence[str]] = None,
) -> ExecutionNodes:
    """节点心跳：更新事实字段；不执行任何指令，不接受命令参数。"""
    node = authenticate(db, node_ref, token)
    if node.status == "disabled":
        raise NodeDisabled("节点已停用，心跳被拒绝；请联系管理员解除停用")

    now = utcnow()
    previous = effective_status(node, now=now)
    if running_tasks is not None:
        if running_tasks < 0:
            raise ValueError("running_tasks 不能为负数")
        node.running_tasks = int(running_tasks)
    if agent_version:
        node.agent_version = agent_version.strip()[:64]
    if os_name:
        node.os_name = os_name.strip()[:64]
    if arch:
        node.arch = arch.strip()[:32]
    if capability_tags is not None:
        node.capability_tags = _normalize_str_list(capability_tags)
    if declared_tools is not None:
        node.declared_tools = _normalize_str_list(declared_tools)

    node.last_heartbeat_at = now
    # 排空（draining）是人工决定：心跳只证明节点还活着，不能把"排空"擦掉。
    node.status = "draining" if node.status == "draining" else "online"
    node.updated_at = now

    detail = {
        "running_tasks": node.running_tasks,
        "available_slots": available_slots(node),
        "agent_version": node.agent_version,
        "previous_status": previous["status"],
    }
    # 只有状态发生变化（首次上线 / 超时后恢复）才追加心跳事件，避免每 30 秒写一行噪音；
    # 每次心跳的时间与占用仍然完整保存在节点行上，不存在"心跳没记录"。
    if previous["status"] != effective_status(node, now=now)["status"]:
        _record_event(db, node, event_type="heartbeat", actor_name=f"node:{node.node_ref}", detail=detail)
    db.commit()
    db.refresh(node)
    return node


def rotate_token(
    db: Session, node: ExecutionNodes, *, actor: Optional[Users] = None
) -> Tuple[ExecutionNodes, str]:
    plaintext, token_hash, hint = generate_token()
    node.token_hash = token_hash
    node.token_hint = hint
    node.token_rotated_at = utcnow()
    node.updated_at = utcnow()
    _record_event(
        db,
        node,
        event_type="token_rotated",
        actor=actor,
        detail={"token_hint": f"…{hint}"},
    )
    db.commit()
    db.refresh(node)
    return node, plaintext


def set_status(
    db: Session,
    node: ExecutionNodes,
    *,
    status: str,
    actor: Optional[Users] = None,
    note: Optional[str] = None,
) -> ExecutionNodes:
    """人工设置节点状态（offline / draining / disabled）。

    `online` 不允许人工设置：在线只能由真实心跳产生，否则就是伪造在线状态。
    """
    status = (status or "").strip()
    if status == "online":
        raise InvalidNodeStatus("不能人工把节点设为在线：在线状态只能由真实心跳产生")
    if status not in MANAGED_STATUSES:
        raise InvalidNodeStatus(f"状态必须是 {', '.join(MANAGED_STATUSES)} 之一")

    previous = node.status
    node.status = status
    node.updated_at = utcnow()
    if status == "offline":
        # 解除停用只是"允许再次心跳"，在线与否仍看下一次真实心跳。
        node.running_tasks = 0
    _record_event(
        db,
        node,
        event_type="status_changed",
        actor=actor,
        detail={"from": previous, "to": status, "note": note},
    )
    db.commit()
    db.refresh(node)
    return node


def list_nodes(
    db: Session,
    *,
    status: Optional[str] = None,
    node_type: Optional[str] = None,
    project_id: Optional[str] = None,
    limit: int = 200,
) -> List[ExecutionNodes]:
    query = select(ExecutionNodes).order_by(ExecutionNodes.created_at.desc())
    if node_type:
        query = query.where(ExecutionNodes.node_type == node_type)
    if project_id:
        query = query.where(ExecutionNodes.project_id == project_id)
    rows = db.scalars(query.limit(max(1, min(limit, 500)))).all()
    if not status:
        return list(rows)
    # 状态含"计算状态"（heartbeat_timeout），只能在应用层过滤，但范围已由 SQL 收窄。
    now = utcnow()
    return [row for row in rows if effective_status(row, now=now)["status"] == status]


def summarize(nodes: Sequence[ExecutionNodes], *, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or utcnow()
    counts: Dict[str, int] = {status: 0 for status in EFFECTIVE_STATUSES}
    for node in nodes:
        counts[effective_status(node, now=now)["status"]] += 1
    return {
        "total": len(nodes),
        "by_status": counts,
        "max_concurrency": sum(int(node.max_concurrency or 0) for node in nodes),
        "running_tasks": sum(int(node.running_tasks or 0) for node in nodes),
        "available_slots": sum(available_slots(node) for node in nodes),
        "platform_nodes": sum(1 for node in nodes if not node.project_id),
        "project_nodes": sum(1 for node in nodes if node.project_id),
        "generated_at": now.isoformat(),
    }


def list_events(db: Session, node: ExecutionNodes, *, limit: int = 100) -> List[ExecutionNodeEvents]:
    return list(
        db.scalars(
            select(ExecutionNodeEvents)
            .where(ExecutionNodeEvents.node_pk == node.id)
            .order_by(ExecutionNodeEvents.created_at.desc())
            .limit(max(1, min(limit, 500)))
        ).all()
    )
