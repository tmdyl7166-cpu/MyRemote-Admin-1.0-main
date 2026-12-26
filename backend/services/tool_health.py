"""工具健康检查历史（TASK-TOOL-002 / 迁移 0029）

职责边界：

- **探测** 复用 `tool_lifecycle`（真实 PATH / 适配器 / 版本探测），本模块不重复实现探测逻辑；
- **落库** 只写"检查记录"（`tool_health_checks`），不改 `attack_tools` / `test_tools` 台账字段；
- **差异** 与同一工具的上一条记录比较，输出 `version_changed` / `installation_changed` /
  `adapter_changed`，供页面提示"版本变了 / 工具被卸了 / 适配器丢了"；
- **诚实性**：不带环境与目标的检查无法判定阶段 ④⑤，因此 `ready=False`、`blocked_at` 取真实
  阻塞阶段（通常是 `compatibility`），**绝不**因为"它登记过"就写 ready。

本模块不做周期性调度（Phase 9 Automation Center 负责触发），但把 `check_type` 区分开，
调度器落库时写 `scheduled`，人工/页面触发写 `manual` / `api`。
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import ToolHealthChecks, Users
from backend.services import tool_lifecycle


class UnknownTool(Exception):
    """工具未登记（attack_tools / test_tools 都查不到）。"""


CHECK_TYPES = ("manual", "api", "scheduled")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def _stage(lifecycle: Dict[str, Any], name: str) -> Dict[str, Any]:
    for item in lifecycle.get("stages") or []:
        if item.get("stage") == name:
            return item
    return {}


def _diff(previous: Optional[ToolHealthChecks], current: Dict[str, Any]) -> Dict[str, Any]:
    """与上一条记录比较；没有上一条时返回空对象（不伪造"变化"）。"""
    if previous is None:
        return {}
    changes: Dict[str, Any] = {}
    if (previous.version or None) != (current.get("version") or None):
        changes["version_changed"] = {"from": previous.version, "to": current.get("version")}
    if (previous.installation_status or None) != (current.get("installation_status") or None):
        changes["installation_changed"] = {
            "from": previous.installation_status,
            "to": current.get("installation_status"),
        }
    if (previous.adapter_status or None) != (current.get("adapter_status") or None):
        changes["adapter_changed"] = {
            "from": previous.adapter_status,
            "to": current.get("adapter_status"),
        }
    if previous.path != current.get("path"):
        changes["path_changed"] = {"from": previous.path, "to": current.get("path")}
    return changes


def check_to_dict(row: ToolHealthChecks) -> Dict[str, Any]:
    return {
        "check_ref": row.check_ref,
        "tool_key": row.tool_key,
        "tool_source": row.tool_source,
        "check_type": row.check_type,
        "installation_status": row.installation_status,
        "version": row.version,
        "path": row.path,
        "probe_command": row.probe_command,
        "adapter_status": row.adapter_status,
        "compatible": row.compatible,
        "ready": bool(row.ready),
        "blocked_at": row.blocked_at,
        "detail": row.detail,
        "changes": row.changes or {},
        "duration_ms": row.duration_ms,
        "actor_name": row.actor_name,
        "created_at": _iso(row.created_at),
    }


def run_health_check(
    db: Session,
    tool_key: str,
    *,
    actor: Optional[Users] = None,
    check_type: str = "api",
) -> ToolHealthChecks:
    """对单个工具做一次真实检查并落库；未知工具抛 `UnknownTool`。"""
    key = (tool_key or "").strip()
    started = time.perf_counter()
    lifecycle = tool_lifecycle.evaluate_tool(db, key) if key else None
    if lifecycle is None:
        raise UnknownTool(key)

    installation = _stage(lifecycle, "installation")
    adaptation = _stage(lifecycle, "adaptation")
    compatibility = _stage(lifecycle, "compatibility")
    evidence = installation.get("evidence") or {}

    current = {
        "version": evidence.get("detected_version") or installation.get("version"),
        "installation_status": installation.get("status"),
        "adapter_status": adaptation.get("status"),
        "path": evidence.get("detected_path"),
    }

    previous = db.scalar(
        select(ToolHealthChecks)
        .where(ToolHealthChecks.tool_key == lifecycle["tool_key"])
        .order_by(ToolHealthChecks.created_at.desc(), ToolHealthChecks.id.desc())
        .limit(1)
    )
    changes = _diff(previous, current)

    blocked_at = lifecycle.get("blocked_at")
    detail_parts: List[str] = []
    if installation.get("detail"):
        detail_parts.append(installation["detail"])
    if adaptation.get("detail") and adaptation.get("status") != "ADAPTER_READY":
        detail_parts.append(adaptation["detail"])
    if compatibility.get("status") == "NOT_EVALUATED":
        detail_parts.append("未提供环境/目标上下文，阶段 ④⑤ 无法判定（不代表可执行）")
    if changes.get("version_changed"):
        delta = changes["version_changed"]
        detail_parts.append(f"版本变化：{delta['from'] or '未知'} → {delta['to'] or '未知'}")

    row = ToolHealthChecks(
        id=str(uuid.uuid4()),
        check_ref=f"HC-{uuid.uuid4().hex[:10].upper()}",
        tool_key=lifecycle["tool_key"],
        tool_source=lifecycle.get("source") or "external",
        check_type=check_type if check_type in CHECK_TYPES else "api",
        installation_status=current["installation_status"],
        version=current["version"],
        path=current["path"],
        probe_command=evidence.get("probe_command"),
        adapter_status=current["adapter_status"],
        compatible=True if compatibility.get("status") == "COMPATIBLE" else (
            False if compatibility.get("status") == "INCOMPATIBLE" else None
        ),
        ready=bool(lifecycle.get("ready_for_execution")),
        blocked_at=blocked_at,
        detail="；".join([p for p in detail_parts if p]) or (lifecycle.get("blocker") or ""),
        changes=changes or None,
        duration_ms=int((time.perf_counter() - started) * 1000),
        actor_id=getattr(actor, "id", None),
        actor_name=getattr(actor, "username", None),
        created_at=utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _sync_state_machine(db, lifecycle, row, actor=actor)
    return row


def _sync_state_machine(
    db: Session,
    lifecycle: Dict[str, Any],
    row: ToolHealthChecks,
    *,
    actor: Optional[Users] = None,
) -> None:
    """把真实健康检查结果推进到 15 态状态机（TASK-TOOL-001 / 0033）。

    规则（全部基于本次检查的真实结果，不猜）：
    - 已安装（含 builtin）+ 适配器就绪 → HEALTH_CHECKING → READY；
    - 未安装 / 适配器缺失 → 从 READY/INSTALLED/DEGRADED 降为 CONFIG_REQUIRED（说明缺什么）。

    只处理 `attack_tools` 台账里的外部工具；`test_tools`（内置 Runner）不参与状态机。
    状态迁移失败（例如目标状态不允许）只记日志，不影响健康检查记录本身。
    """
    from backend.db.models import AttackTools
    from backend.services import tool_state

    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == row.tool_key))
    if tool is None:
        return
    installation_ok = (row.installation_status or "").lower() in ("installed", "builtin")
    adapter_ok = (row.adapter_status or "") == "ADAPTER_READY"
    state = tool_state.current_state(tool)
    try:
        if installation_ok and adapter_ok:
            if state in ("REGISTERED", "INSTALLED", "CONFIG_REQUIRED", "DEGRADED", "FAILED"):
                tool_state.transition(
                    db,
                    tool,
                    "begin_health_check",
                    system=True,
                    reason=f"健康检查 {row.check_ref}",
                )
                tool_state.transition(
                    db,
                    tool,
                    "health_ok",
                    system=True,
                    reason=f"健康检查通过：安装 {row.installation_status}，适配器 {row.adapter_status}",
                    updates={"installed_version": row.version},
                    detail={"check_ref": row.check_ref},
                )
        else:
            if state in ("READY", "INSTALLED", "DEGRADED"):
                reason = (
                    f"健康检查未发现可执行文件（{row.installation_status}）"
                    if not installation_ok
                    else f"适配器不可用（{row.adapter_status}）"
                )
                tool_state.transition(
                    db,
                    tool,
                    "require_config",
                    system=True,
                    reason=reason,
                    detail={"check_ref": row.check_ref},
                )
    except tool_state.IllegalTransition:
        db.rollback()
    except Exception:  # noqa: BLE001 - 状态同步失败不能拖垮健康检查
        import logging

        logging.getLogger(__name__).exception("health check state sync failed for %s", row.tool_key)
        db.rollback()


def discover_tool_keys(db: Session) -> List[str]:
    """当前已登记的全部工具 key（与 `/tools/lifecycle` 同源，避免两份清单）。"""
    listing = tool_lifecycle.list_lifecycles(db)
    return [item["tool_key"] for item in listing.get("items") or []]


def run_all(db: Session, *, actor: Optional[Users] = None, check_type: str = "api") -> List[ToolHealthChecks]:
    rows: List[ToolHealthChecks] = []
    for key in discover_tool_keys(db):
        rows.append(run_health_check(db, key, actor=actor, check_type=check_type))
    return rows


def list_checks(
    db: Session,
    *,
    tool_key: Optional[str] = None,
    limit: int = 100,
) -> List[ToolHealthChecks]:
    query = select(ToolHealthChecks).order_by(
        ToolHealthChecks.created_at.desc(), ToolHealthChecks.id.desc()
    )
    if tool_key:
        query = query.where(ToolHealthChecks.tool_key == tool_key.strip())
    return list(db.scalars(query.limit(max(1, min(limit, 500)))).all())


def latest_by_tool(db: Session, tool_keys: Optional[Iterable[str]] = None) -> Dict[str, ToolHealthChecks]:
    """每个工具最近一条检查；`tool_keys` 为空时取全表。"""
    query = select(ToolHealthChecks).order_by(
        ToolHealthChecks.created_at.desc(), ToolHealthChecks.id.desc()
    )
    if tool_keys is not None:
        keys = [k for k in tool_keys if k]
        if not keys:
            return {}
        query = query.where(ToolHealthChecks.tool_key.in_(keys))
    latest: Dict[str, ToolHealthChecks] = {}
    for row in db.scalars(query).all():
        latest.setdefault(row.tool_key, row)
    return latest


def summarize(db: Session) -> Dict[str, Any]:
    """真实汇总 + 需要关注的告警（缺失 / 版本变化 / 适配器丢失）。"""
    rows = list_checks(db, limit=500)
    latest = latest_by_tool(db)
    installed = sum(
        1 for row in latest.values() if (row.installation_status or "").lower() == "installed"
    )
    missing = sorted(
        key
        for key, row in latest.items()
        if (row.installation_status or "").lower() not in ("installed", "builtin")
    )
    version_changes = [
        {
            "tool_key": row.tool_key,
            "from": (row.changes or {}).get("version_changed", {}).get("from"),
            "to": (row.changes or {}).get("version_changed", {}).get("to"),
            "at": _iso(row.created_at),
        }
        for row in rows
        if (row.changes or {}).get("version_changed")
    ]
    adapter_missing = sorted(
        key for key, row in latest.items() if (row.adapter_status or "") in ("MISSING", "NOT_REGISTERED")
    )
    return {
        "checks_total": len(rows),
        "tools_checked": len(latest),
        "installed": installed,
        "missing": missing,
        "adapter_missing": adapter_missing,
        "version_changes": version_changes[:20],
        "last_checked_at": _iso(rows[0].created_at) if rows else None,
    }
