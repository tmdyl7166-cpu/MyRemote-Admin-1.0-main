"""工具 15 态生命周期状态机（TASK-TOOL-001 / 迁移 0033）

设计口径（与用户批准的 TASK-TOOL-001 要求一致）：

- 状态只能由本模块推进。前端/API 只能提交**动作**（action），服务端判定这次迁移是否合法；
  非法迁移直接抛 `IllegalTransition` 并留一条 `result='rejected'` 的账本行，不静默改写状态。
- 每次迁移写 `tool_state_events`（谁、什么时候、从哪到哪、结果、错误原文），只追加不覆盖。
- 只有 `READY` 且 `enabled=True` 的工具才允许被统一执行引擎调用（见 `services/tool_run.py`）。
- 状态含义固定，不允许"已安装 = 可调用"这种偷懒映射：

| 状态 | 含义 |
| --- | --- |
| DRAFT | 草稿（还没登记进台账） |
| REGISTERED | 已登记，但未确认安装 |
| CONFIG_REQUIRED | 缺配置（路径 / 凭据 / 目标参数），装好也不能调用 |
| INSTALL_PENDING | 已排安装，未开始 |
| INSTALLING | 安装中 |
| INSTALLED | 安装完成，未做健康检查 |
| HEALTH_CHECKING | 健康检查中 |
| READY | 可以调用（唯一可执行状态） |
| DEGRADED | 部分能力异常（可调用但不保证结果完整，默认仍拦） |
| DISABLED | 人工禁用 |
| UPDATE_PENDING | 已排更新 |
| UPDATING | 更新中 |
| FAILED | 上一次操作失败（可恢复） |
| REMOVING | 卸载中 |
| REMOVED | 已卸载 |

`DEGRADED` 默认**不放行**执行：只有显式 `allow_degraded=True` 的调用方（当前没有）才放行，
避免"降级状态被当成可用"。
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import AttackTools, ToolStateEvents

STATES: Tuple[str, ...] = (
    "DRAFT",
    "REGISTERED",
    "CONFIG_REQUIRED",
    "INSTALL_PENDING",
    "INSTALLING",
    "INSTALLED",
    "HEALTH_CHECKING",
    "READY",
    "DEGRADED",
    "DISABLED",
    "UPDATE_PENDING",
    "UPDATING",
    "FAILED",
    "REMOVING",
    "REMOVED",
)

STATE_LABELS: Dict[str, str] = {
    "DRAFT": "草稿",
    "REGISTERED": "已登记",
    "CONFIG_REQUIRED": "缺少配置",
    "INSTALL_PENDING": "等待安装",
    "INSTALLING": "安装中",
    "INSTALLED": "已安装",
    "HEALTH_CHECKING": "健康检查中",
    "READY": "可以调用",
    "DEGRADED": "部分能力异常",
    "DISABLED": "已禁用",
    "UPDATE_PENDING": "等待更新",
    "UPDATING": "更新中",
    "FAILED": "操作失败",
    "REMOVING": "卸载中",
    "REMOVED": "已卸载",
}

# action -> (允许的来源状态集合, 目标状态, 中文说明)
TRANSITIONS: Dict[str, Tuple[Tuple[str, ...], str, str]] = {
    "complete_draft": (("DRAFT",), "REGISTERED", "草稿转正式登记"),
    "require_config": (
        ("REGISTERED", "INSTALLED", "READY", "DEGRADED", "FAILED"),
        "CONFIG_REQUIRED",
        "发现缺少必需配置",
    ),
    "provide_config": (("CONFIG_REQUIRED",), "REGISTERED", "补齐配置，回到已登记"),
    "request_install": (
        ("REGISTERED", "CONFIG_REQUIRED", "FAILED", "REMOVED"),
        "INSTALL_PENDING",
        "提交安装任务",
    ),
    "begin_install": (("INSTALL_PENDING",), "INSTALLING", "开始安装"),
    "install_ok": (("INSTALLING",), "INSTALLED", "安装成功"),
    "install_fail": (("INSTALLING",), "FAILED", "安装失败"),
    "begin_health_check": (
        # REGISTERED 是"解除禁用/补齐配置"后的回落态：必须能重新体检回 READY，
        # 否则工具一被 enable 就永久停在 REGISTERED 无法再被执行。
        ("REGISTERED", "INSTALLED", "READY", "DEGRADED"),
        "HEALTH_CHECKING",
        "开始健康检查",
    ),
    "health_ok": (("HEALTH_CHECKING",), "READY", "健康检查通过"),
    "health_degraded": (("HEALTH_CHECKING", "READY"), "DEGRADED", "健康检查部分失败"),
    "health_fail": (("HEALTH_CHECKING",), "FAILED", "健康检查失败"),
    "disable": (
        (
            "REGISTERED",
            "CONFIG_REQUIRED",
            "INSTALLED",
            "HEALTH_CHECKING",
            "READY",
            "DEGRADED",
            "UPDATE_PENDING",
            "FAILED",
        ),
        "DISABLED",
        "人工禁用",
    ),
    "enable": (("DISABLED",), "REGISTERED", "解除禁用（需重新健康检查）"),
    "request_update": (
        ("INSTALLED", "READY", "DEGRADED"),
        "UPDATE_PENDING",
        "提交更新任务",
    ),
    "begin_update": (("UPDATE_PENDING",), "UPDATING", "开始更新"),
    "update_ok": (("UPDATING",), "INSTALLED", "更新完成（需重新健康检查）"),
    "update_fail": (("UPDATING",), "FAILED", "更新失败"),
    "request_remove": (
        (
            "REGISTERED",
            "CONFIG_REQUIRED",
            "INSTALL_PENDING",
            "INSTALLED",
            "READY",
            "DEGRADED",
            "DISABLED",
            "UPDATE_PENDING",
            "FAILED",
        ),
        "REMOVING",
        "提交卸载任务",
    ),
    "remove_ok": (("REMOVING",), "REMOVED", "卸载完成"),
    "remove_fail": (("REMOVING",), "FAILED", "卸载失败"),
    "recover": (("FAILED",), "REGISTERED", "从失败恢复为已登记"),
    # 系统动作：由真实安装探测结果同步状态，不允许人工直接调用
    "sync_detected": (("REGISTERED", "INSTALLED", "CONFIG_REQUIRED"), "INSTALLED", "探测到可执行文件，置已安装"),
}

SYSTEM_ACTIONS = {"sync_detected", "install_ok", "install_fail", "update_ok", "update_fail", "remove_ok", "remove_fail"}

EXECUTABLE_STATES = ("READY",)

TERMINAL_STATES = ("REMOVED",)


class ToolStateError(Exception):
    """状态机基础异常。"""


class UnknownTool(ToolStateError):
    pass


class IllegalTransition(ToolStateError):
    def __init__(self, tool_key: str, action: str, current: str, detail: str):
        self.tool_key = tool_key
        self.action = action
        self.current = current
        super().__init__(detail)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_event_ref() -> str:
    return f"TEV-{secrets.token_hex(4).upper()}"


def resolve_tool(db: Session, tool_key: str) -> Optional[AttackTools]:
    return db.scalar(select(AttackTools).where(AttackTools.tool_key == tool_key))


def current_state(tool: AttackTools) -> str:
    return (getattr(tool, "lifecycle_state", None) or "REGISTERED").upper()


def allowed_actions(state: str) -> List[Dict[str, Any]]:
    """给定状态下的合法动作（前端按钮只从这里来，不自己编）。"""
    items: List[Dict[str, Any]] = []
    for action, (sources, target, label) in TRANSITIONS.items():
        if action in SYSTEM_ACTIONS:
            continue
        if state in sources:
            items.append({"action": action, "to_state": target, "label": label})
    return items


def describe_machine() -> Dict[str, Any]:
    edges = [
        {
            "action": action,
            "from": list(sources),
            "to": target,
            "label": label,
            "system_only": action in SYSTEM_ACTIONS,
        }
        for action, (sources, target, label) in TRANSITIONS.items()
    ]
    return {
        "states": [{"state": s, "label": STATE_LABELS[s]} for s in STATES],
        "edges": edges,
        "executable_states": list(EXECUTABLE_STATES),
    }


def _append_event(
    db: Session,
    tool: AttackTools,
    *,
    from_state: Optional[str],
    to_state: str,
    action: str,
    result: str,
    actor: Any = None,
    reason: Optional[str] = None,
    error: Optional[str] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> ToolStateEvents:
    event = ToolStateEvents(
        event_ref=new_event_ref(),
        tool_pk=tool.id,
        from_state=from_state,
        to_state=to_state,
        action=action,
        result=result,
        actor_id=getattr(actor, "id", None),
        actor_name=(getattr(actor, "username", None) or getattr(actor, "email", None) or "system"),
        reason=reason,
        error=error,
        detail=detail or None,
        created_at=utcnow(),
    )
    db.add(event)
    return event


def transition(
    db: Session,
    tool: AttackTools,
    action: str,
    *,
    actor: Any = None,
    reason: Optional[str] = None,
    system: bool = False,
    updates: Optional[Dict[str, Any]] = None,
    detail: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ToolStateEvents:
    """推进一次状态迁移。

    - 非法动作 / 非法来源状态：写 `rejected` 账本行并抛 `IllegalTransition`；
    - 合法：更新 `lifecycle_state` / `state_changed_at` / `state_changed_by` + 可选字段，写 `ok` 行。
    """
    if action not in TRANSITIONS:
        _append_event(
            db,
            tool,
            from_state=current_state(tool),
            to_state=current_state(tool),
            action=action,
            result="rejected",
            actor=actor,
            reason=reason,
            error=f"未知动作 {action}",
        )
        db.commit()
        raise IllegalTransition(tool.tool_key, action, current_state(tool), f"未知动作：{action}")
    if action in SYSTEM_ACTIONS and not system:
        _append_event(
            db,
            tool,
            from_state=current_state(tool),
            to_state=current_state(tool),
            action=action,
            result="rejected",
            actor=actor,
            reason=reason,
            error=f"动作 {action} 只允许系统调用",
        )
        db.commit()
        raise IllegalTransition(
            tool.tool_key, action, current_state(tool), f"动作 {action} 由系统触发，不接受人工提交"
        )

    sources, target, label = TRANSITIONS[action]
    state = current_state(tool)
    if state not in sources:
        message = f"当前状态 {state}（{STATE_LABELS.get(state, state)}）不允许执行「{label}」，允许来源：{'/'.join(sources)}"
        _append_event(
            db,
            tool,
            from_state=state,
            to_state=state,
            action=action,
            result="rejected",
            actor=actor,
            reason=reason,
            error=message,
        )
        db.commit()
        raise IllegalTransition(tool.tool_key, action, state, message)

    now = utcnow()
    tool.lifecycle_state = target
    tool.state_changed_at = now
    tool.state_changed_by = (
        getattr(actor, "username", None) or getattr(actor, "email", None) or ("system" if system else "unknown")
    )
    if target == "DISABLED":
        tool.enabled = False
    elif state == "DISABLED" and target != "DISABLED":
        tool.enabled = True
    tool.updated_at = now
    for key, value in (updates or {}).items():
        if hasattr(tool, key):
            setattr(tool, key, value)
    db.add(tool)
    event = _append_event(
        db,
        tool,
        from_state=state,
        to_state=target,
        action=action,
        result="ok",
        actor=actor,
        reason=reason,
        detail={"label": label, **(detail or {})},
    )
    if commit:
        db.commit()
        db.refresh(tool)
        db.refresh(event)
    return event


def apply_probe_result(db: Session, tool: AttackTools, *, installed: bool, version: Optional[str], detail: Dict[str, Any]) -> Optional[ToolStateEvents]:
    """把真实安装探测结果同步进状态机（系统动作）。

    - 探测到可执行文件：`REGISTERED/CONFIG_REQUIRED/INSTALLED` → `INSTALLED`（已安装待健康检查）；
    - 没探测到：不伪造安装状态，保持原状态，只把版本清空并把原因写进 `last_error`。
    """
    updates = {"installed_version": version}
    if installed:
        state = current_state(tool)
        if state in ("REGISTERED", "CONFIG_REQUIRED", "INSTALLED"):
            return transition(
                db,
                tool,
                "sync_detected",
                system=True,
                updates=updates,
                detail=detail,
            )
        tool.installed_version = version
        db.add(tool)
        db.commit()
        return None
    tool.last_error = str(detail.get("detail") or "未检测到可执行文件")
    db.add(tool)
    db.commit()
    return None


def ensure_metadata_defaults(db: Session, tool: AttackTools, *, adapter: Any = None) -> bool:
    """补齐缺失的元数据（不覆盖人工已填值），返回是否有改动。

    元数据为空时以适配器/台账已有信息填充；仍为空就留空，**不编造**官方来源或哈希。
    """
    changed = False
    if tool.timeout_seconds in (None, 0):
        tool.timeout_seconds = 120
        changed = True
    if not isinstance(tool.input_schema, dict):
        tool.input_schema = {
            "type": "object",
            "properties": {},
            "additionalProperties": True,
            "description": "由适配器校验实际参数，未填时按适配器默认值",
        }
        changed = True
    if not isinstance(tool.output_schema, dict):
        tool.output_schema = {
            "type": "object",
            "description": "统一工具结果契约 tool-result/1.0",
            "required": ["contract_version", "tool_key", "status", "summary", "findings"],
        }
        changed = True
    if not isinstance(tool.platforms, list) or not tool.platforms:
        tool.platforms = ["windows", "linux"]
        changed = True
    if not isinstance(tool.required_capabilities, list) or not tool.required_capabilities:
        caps = list(getattr(adapter, "capabilities", []) or [])
        tool.required_capabilities = caps or [tool.tool_key]
        changed = True
    if not isinstance(tool.resource_budget, dict) or not tool.resource_budget:
        tool.resource_budget = {"max_output_bytes": 1048576, "max_requests": 1, "max_seconds": tool.timeout_seconds or 120}
        changed = True
    if not tool.health_check_method:
        tool.health_check_method = "builtin" if getattr(adapter, "kind", "") == "builtin" else "path_probe"
        changed = True
    if tool.enabled is None:
        tool.enabled = True
        changed = True
    if changed:
        db.add(tool)
        db.commit()
        db.refresh(tool)
    return changed


def state_payload(db: Session, tool: AttackTools, *, event_limit: int = 20) -> Dict[str, Any]:
    state = current_state(tool)
    events = db.scalars(
        select(ToolStateEvents)
        .where(ToolStateEvents.tool_pk == tool.id)
        .order_by(ToolStateEvents.created_at.desc(), ToolStateEvents.id.desc())
        .limit(max(1, min(event_limit, 200)))
    ).all()
    return {
        "tool_key": tool.tool_key,
        "name": tool.name,
        "lifecycle_state": state,
        "state_label": STATE_LABELS.get(state, state),
        "state_changed_at": tool.state_changed_at,
        "state_changed_by": tool.state_changed_by,
        "enabled": bool(tool.enabled),
        "executable": state in EXECUTABLE_STATES and bool(tool.enabled),
        "installed_version": tool.installed_version or tool.detected_version,
        "install_method": tool.install_method,
        "platforms": tool.platforms or [],
        "dependencies": tool.dependencies or [],
        "input_schema": tool.input_schema or {},
        "output_schema": tool.output_schema or {},
        "timeout_seconds": tool.timeout_seconds,
        "resource_budget": tool.resource_budget or {},
        "required_capabilities": tool.required_capabilities or [],
        "health_check_method": tool.health_check_method,
        "artifact_hash": tool.artifact_hash,
        "last_error": tool.last_error,
        "allowed_actions": allowed_actions(state),
        "events": [event_to_dict(item) for item in events],
    }


def event_to_dict(event: ToolStateEvents) -> Dict[str, Any]:
    return {
        "event_ref": event.event_ref,
        "from_state": event.from_state,
        "to_state": event.to_state,
        "action": event.action,
        "result": event.result,
        "actor_id": event.actor_id,
        "actor_name": event.actor_name,
        "reason": event.reason,
        "error": event.error,
        "detail": event.detail or {},
        "created_at": event.created_at,
    }


def can_execute(tool: AttackTools) -> Tuple[bool, Optional[str]]:
    state = current_state(tool)
    if tool.enabled is False:
        return False, "工具已被禁用（enabled=false）"
    if state not in EXECUTABLE_STATES:
        return False, f"工具当前状态为 {state}（{STATE_LABELS.get(state, state)}），只有 READY 可以调用"
    return True, None


__all__ = [
    "EXECUTABLE_STATES",
    "IllegalTransition",
    "STATE_LABELS",
    "STATES",
    "SYSTEM_ACTIONS",
    "TRANSITIONS",
    "ToolStateError",
    "UnknownTool",
    "allowed_actions",
    "apply_probe_result",
    "can_execute",
    "current_state",
    "describe_machine",
    "ensure_metadata_defaults",
    "event_to_dict",
    "new_event_ref",
    "resolve_tool",
    "state_payload",
    "transition",
]
