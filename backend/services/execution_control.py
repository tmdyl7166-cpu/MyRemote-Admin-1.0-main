"""执行控制：硬取消 / 超时 / 三级预算（TASK-EXECUTION-004 / 0035）

三条真实链路，缺一不可：

1. **取消**：API → 权限/项目校验（在 api 层）→ 这里的状态检查 → 取消请求落库（`execution_cancel_requests`）
   → `services/process_control.py` 终止真实进程树 → 等退出 → 收敛终态（`CANCELLED`）
   → 写事件账本（`execution_control_events`）→ 关联工作流节点/队列条目同步。
   进程未被托管（内置 Python httpx 调用）时**如实**返回"只能协作式取消"，绝不提前报 CANCELLED。
2. **超时**：用 `time.monotonic()` 计算期限（不受系统时间调整影响）；受监督进程由看门狗到点
   `TerminateJobObject`；进程内执行在步骤边界检查，超时即收口 `TIMEOUT`（与 FAILED / CANCELLED 分开）。
3. **三级预算**：node（单节点）/ run（单次运行）/ project（项目，按窗口）。生效值 = min(本级, 上级, 硬顶)；
   扣减用条件 UPDATE（`used + reserved + delta <= limit`），数据库保证并发下不超额；
   预留（reserved）在执行结束按实际用量结算；重试沿用同一 run 预算，不会重置。

事件类型（写入 `execution_control_events`）：
`execution.cancel.requested` / `.completed` / `.failed`、`execution.timeout`、
`execution.process.terminated` / `.exit`、`execution.budget.consumed` / `.exhausted` / `.rejected`。
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db.models import (
    ExecutionBudgetUsage,
    ExecutionBudgets,
    ExecutionCancelRequests,
    ExecutionControlEvents,
    ExecutionProcesses,
    TaskQueue,
    TestTasks,
    ToolExecutionRuns,
    WorkflowNodeRuns,
    WorkflowRuns,
)
from backend.services import process_control as pc

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

LEVEL_NODE = "node"
LEVEL_RUN = "run"
LEVEL_PROJECT = "project"
LEVELS = (LEVEL_NODE, LEVEL_RUN, LEVEL_PROJECT)

METRIC_RUNTIME = "runtime_ms"
METRIC_OUTPUT = "output_bytes"
METRIC_OPERATIONS = "operations"
METRICS = (METRIC_RUNTIME, METRIC_OUTPUT, METRIC_OPERATIONS)

RESERVE_FIELDS = {
    METRIC_RUNTIME: "reserved_runtime_ms",
    METRIC_OUTPUT: "reserved_output_bytes",
    METRIC_OPERATIONS: "reserved_operations",
}
USED_FIELDS = {
    METRIC_RUNTIME: "used_runtime_ms",
    METRIC_OUTPUT: "used_output_bytes",
    METRIC_OPERATIONS: "used_operations",
}

# 系统硬顶：任何项目/运行/节点配置都不能突破（可由 .env 收紧）
HARD_CAPS: Dict[str, int] = {
    "max_runtime_ms": 30 * 60 * 1000,
    "max_output_bytes": 4 * 1024 * 1024,
    "max_operations": 400,
    "max_concurrent_runs": 8,
    "max_runs_per_window": 200,
    "max_nodes": 200,
}

BUDGET_REJECTED = "execution.budget.rejected"
BUDGET_EXHAUSTED = "execution.budget.exhausted"
BUDGET_CONSUMED = "execution.budget.consumed"

CANCEL_REQUESTED = "execution.cancel.requested"
CANCEL_COMPLETED = "execution.cancel.completed"
CANCEL_FAILED = "execution.cancel.failed"
EXEC_TIMEOUT = "execution.timeout"
PROC_TERMINATED = "execution.process.terminated"
PROC_EXIT = "execution.process.exit"

STATUS_CANCELLED = "CANCELLED"
STATUS_TIMEOUT = "TIMEOUT"

CANCEL_PENDING = "PENDING"
CANCEL_APPLIED = "APPLIED"
CANCEL_FAILED = "FAILED"
CANCEL_IGNORED = "IGNORED"

TASK_TERMINAL = ("EXECUTED", "FAILED", "BLOCKED", "PARTIAL", "CANCELLED", "TIMEOUT", "UNKNOWN")
TOOL_RUN_TERMINAL = ("SUCCEEDED", "FAILED", "BLOCKED", STATUS_CANCELLED, STATUS_TIMEOUT)
WORKFLOW_TERMINAL = ("SUCCEEDED", "PARTIAL", "FAILED", "BLOCKED", STATUS_CANCELLED, STATUS_TIMEOUT)


class ExecutionControlError(Exception):
    status_code = 400


class TargetNotFound(ExecutionControlError):
    status_code = 404


class TargetNotCancellable(ExecutionControlError):
    status_code = 409


class BudgetRejected(ExecutionControlError):
    status_code = 409

    def __init__(self, level: str, metric: str, limit: int, used: int, scope: str):
        self.level = level
        self.metric = metric
        self.limit = limit
        self.used = used
        self.scope = scope
        super().__init__(
            f"{level} 预算不足以继续：{metric} 已用 {used} / 上限 {limit}（范围 {scope}）"
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.level,
            "metric": self.metric,
            "limit": self.limit,
            "used": self.used,
            "scope": self.scope,
            "reason": str(self),
        }


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _new_ref(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def _actor_name(actor: Any) -> Optional[str]:
    if actor is None:
        return None
    return getattr(actor, "username", None) or getattr(actor, "display_name", None) or str(
        getattr(actor, "id", None) or actor
    )


# ---------------------------------------------------------------------------
# 事件账本
# ---------------------------------------------------------------------------


def record_event(
    db: Session,
    event_type: str,
    *,
    project_id: Optional[str] = None,
    workflow_ref: Optional[str] = None,
    run_ref: Optional[str] = None,
    node_ref: Optional[str] = None,
    execution_ref: Optional[str] = None,
    actor: Any = None,
    detail: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ExecutionControlEvents:
    event = ExecutionControlEvents(
        event_ref=_new_ref("EVT"),
        event_type=event_type,
        project_id=project_id,
        workflow_ref=workflow_ref,
        run_ref=run_ref,
        node_ref=node_ref,
        execution_ref=execution_ref,
        actor_id=getattr(actor, "id", None) if actor is not None else None,
        actor_name=_actor_name(actor),
        detail=detail or {},
        created_at=utcnow(),
    )
    db.add(event)
    if commit:
        db.commit()
    return event


def list_events(
    db: Session,
    *,
    project_ids: Optional[List[str]] = None,
    event_type: Optional[str] = None,
    run_ref: Optional[str] = None,
    limit: int = 100,
) -> List[ExecutionControlEvents]:
    query = select(ExecutionControlEvents).order_by(ExecutionControlEvents.created_at.desc())
    if project_ids is not None:
        if not project_ids:
            return []
        query = query.where(ExecutionControlEvents.project_id.in_(project_ids))
    if event_type:
        query = query.where(ExecutionControlEvents.event_type == event_type)
    if run_ref:
        query = query.where(ExecutionControlEvents.run_ref == run_ref)
    query = query.limit(max(1, min(int(limit), 500)))
    return list(db.scalars(query).all())


def event_to_dict(event: ExecutionControlEvents) -> Dict[str, Any]:
    return {
        "event_ref": event.event_ref,
        "event_type": event.event_type,
        "project_id": event.project_id,
        "workflow_ref": event.workflow_ref,
        "run_ref": event.run_ref,
        "node_ref": event.node_ref,
        "execution_ref": event.execution_ref,
        "actor_id": event.actor_id,
        "actor_name": event.actor_name,
        "detail": event.detail or {},
        "created_at": event.created_at,
    }


# ---------------------------------------------------------------------------
# 预算：配置
# ---------------------------------------------------------------------------


def _window_start(now: datetime, window_seconds: int) -> datetime:
    seconds = max(1, int(window_seconds or 86400))
    epoch = int(now.replace(tzinfo=timezone.utc).timestamp())
    return datetime(1970, 1, 1) + timedelta(seconds=(epoch // seconds) * seconds)


def _clamp_limits(limits: Dict[str, Any]) -> Dict[str, int]:
    """把配置夹到硬顶内（只收紧，不放大）。未知键原样拒绝，避免沉默忽略预算意图。"""
    result: Dict[str, int] = {}
    for key, value in (limits or {}).items():
        if key not in HARD_CAPS:
            raise ExecutionControlError(f"未知预算项：{key}（可用：{sorted(HARD_CAPS)}）")
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ExecutionControlError(f"预算项 {key} 必须是整数：{value!r}") from exc
        if number < 0:
            raise ExecutionControlError(f"预算项 {key} 不能为负：{number}")
        result[key] = min(number, HARD_CAPS[key])
    return result


def upsert_budget(
    db: Session,
    *,
    scope_kind: str,
    scope_ref: str,
    limits: Dict[str, Any],
    project_id: Optional[str] = None,
    window_seconds: int = 86400,
    note: Optional[str] = None,
    actor: Any = None,
    enabled: bool = True,
) -> ExecutionBudgets:
    if scope_kind not in LEVELS:
        raise ExecutionControlError(f"未知预算层级：{scope_kind}（可用：{LEVELS}）")
    if not str(scope_ref or "").strip():
        raise ExecutionControlError("预算范围不能为空")
    clamped = _clamp_limits(limits)
    # 未显式声明的指标按硬顶补齐：额度不设限，但消耗仍然要真实累计
    # （否则项目层"累计运行时间/总请求数"这类统计会因为没写这一项而永远为 0）。
    for cap_key, cap_value in HARD_CAPS.items():
        clamped.setdefault(cap_key, cap_value)
    row = db.scalar(
        select(ExecutionBudgets).where(
            ExecutionBudgets.scope_kind == scope_kind,
            ExecutionBudgets.scope_ref == str(scope_ref),
        )
    )
    now = utcnow()
    if row is None:
        row = ExecutionBudgets(
            budget_ref=_new_ref("BUD"),
            scope_kind=scope_kind,
            scope_ref=str(scope_ref),
            project_id=project_id,
            limits=clamped,
            window_seconds=max(1, int(window_seconds or 86400)),
            enabled=bool(enabled),
            note=note,
            created_by=getattr(actor, "id", None) if actor is not None else None,
            created_at=now,
        )
        db.add(row)
    else:
        row.limits = clamped
        row.window_seconds = max(1, int(window_seconds or row.window_seconds or 86400))
        row.enabled = bool(enabled)
        row.note = note if note is not None else row.note
        if project_id:
            row.project_id = project_id
        row.updated_at = now
        db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.scalar(
            select(ExecutionBudgets).where(
                ExecutionBudgets.scope_kind == scope_kind,
                ExecutionBudgets.scope_ref == str(scope_ref),
            )
        )
        if row is None:
            raise
    db.refresh(row)
    return row


def find_budget(db: Session, scope_kind: str, scope_ref: str) -> Optional[ExecutionBudgets]:
    return db.scalar(
        select(ExecutionBudgets).where(
            ExecutionBudgets.scope_kind == scope_kind,
            ExecutionBudgets.scope_ref == str(scope_ref),
        )
    )


def _usage_row(db: Session, budget: ExecutionBudgets, *, now: Optional[datetime] = None) -> ExecutionBudgetUsage:
    start = _window_start(now or utcnow(), budget.window_seconds or 86400)
    row = db.scalar(
        select(ExecutionBudgetUsage).where(
            ExecutionBudgetUsage.budget_id == budget.id,
            ExecutionBudgetUsage.window_start == start,
        )
    )
    if row is None:
        row = ExecutionBudgetUsage(
            budget_id=budget.id,
            window_start=start,
            created_at=utcnow(),
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            row = db.scalar(
                select(ExecutionBudgetUsage).where(
                    ExecutionBudgetUsage.budget_id == budget.id,
                    ExecutionBudgetUsage.window_start == start,
                )
            )
            if row is None:
                raise
        db.refresh(row)
    else:
        # 同一 Session 里的 identity map 会缓存旧用量：别的线程/连接已经扣过额度后，
        # 这里必须回读到最新的 used/reserved，否则条件 UPDATE 与"还剩多少"会算错。
        db.refresh(row)
    return row


def _levels_chain(scope_kind: str, scope_ref: str, project_id: Optional[str]) -> List[Tuple[str, str]]:
    """从最内层到最外层的预算范围（内层不能突破外层）。"""
    chain: List[Tuple[str, str]] = [(scope_kind, scope_ref)]
    if scope_kind == LEVEL_NODE:
        run_ref = scope_ref.split(":")[0]
        chain.append((LEVEL_RUN, run_ref))
    if scope_kind in (LEVEL_NODE, LEVEL_RUN) and project_id:
        chain.append((LEVEL_PROJECT, str(project_id)))
    return chain


# ---------------------------------------------------------------------------
# 预算：预留 / 结算
# ---------------------------------------------------------------------------


@dataclass
class BudgetReservation:
    """一笔在途额度。`settle()` 按实际用量结算，`release()` 只退预留。"""

    run_ref: str
    scope_kind: str
    scope_ref: str
    project_id: Optional[str]
    requested: Dict[str, int]
    rows: List[Tuple[str, str, int]] = field(default_factory=list)  # (budget_id, metric, amount)
    settled: bool = False
    active_reserved: List[str] = field(default_factory=list)  # 已占用的并发计数预算 id

    def settle(self, db: Session, actual: Optional[Dict[str, int]] = None) -> None:
        if self.settled:
            return
        actual = dict(actual or {})
        now = utcnow()
        for budget_id, metric, amount in self.rows:
            budget = db.get(ExecutionBudgets, budget_id)
            if budget is None:
                continue
            usage = _usage_row(db, budget, now=now)
            used_field = USED_FIELDS[metric]
            reserve_field = RESERVE_FIELDS[metric]
            consumed = max(0, int(actual.get(metric, 0)))
            remaining_reserved = max(0, int(getattr(usage, reserve_field) or 0) - amount)
            db.execute(
                update(ExecutionBudgetUsage)
                .where(ExecutionBudgetUsage.id == usage.id)
                .values(
                    **{
                        used_field: int(getattr(usage, used_field) or 0) + consumed,
                        reserve_field: remaining_reserved,
                        "updated_at": now,
                    }
                )
            )
        for budget_id in self.active_reserved:
            db.execute(
                update(ExecutionBudgetUsage)
                .where(
                    ExecutionBudgetUsage.budget_id == budget_id,
                    ExecutionBudgetUsage.active_runs > 0,
                )
                .values(active_runs=ExecutionBudgetUsage.active_runs - 1, updated_at=now)
            )
        self.settled = True
        db.commit()
        for budget_id, metric, amount in self.rows:
            budget = db.get(ExecutionBudgets, budget_id)
            if budget is None:
                continue
            usage = _usage_row(db, budget, now=now)
            record_event(
                db,
                BUDGET_CONSUMED,
                project_id=budget.project_id or self.project_id,
                run_ref=self.run_ref,
                detail={
                    "level": budget.scope_kind,
                    "scope": budget.scope_ref,
                    "metric": metric,
                    "reserved": amount,
                    "consumed": max(0, int(actual.get(metric, 0))),
                    "used_after": _metric_used(usage, metric),
                    "limit": (budget.limits or {}).get(_limit_key(metric)),
                },
            )

    def release(self, db: Session) -> None:
        self.settle(db, actual={})


def _limit_key(metric: str) -> str:
    return {
        METRIC_RUNTIME: "max_runtime_ms",
        METRIC_OUTPUT: "max_output_bytes",
        METRIC_OPERATIONS: "max_operations",
    }[metric]


def _metric_used(usage: ExecutionBudgetUsage, metric: str) -> int:
    return int(getattr(usage, USED_FIELDS[metric]) or 0)


def _metric_reserved(usage: ExecutionBudgetUsage, metric: str) -> int:
    return int(getattr(usage, RESERVE_FIELDS[metric]) or 0)


def _remaining_for(db: Session, budget: ExecutionBudgets, metric: str, *, now: Optional[datetime] = None) -> Optional[int]:
    if not budget.enabled:
        return None
    limits = budget.limits or {}
    key = _limit_key(metric)
    if key not in limits:
        return None
    usage = _usage_row(db, budget, now=now)
    return max(0, int(limits[key]) - _metric_used(usage, metric) - _metric_reserved(usage, metric))


def remaining_budget(
    db: Session,
    *,
    run_ref: str,
    project_id: Optional[str],
    node_ref: Optional[str] = None,
) -> Dict[str, Any]:
    """给执行线程用：按内层优先列出各指标"还能用多少毫秒/字节/次"。"""
    scope_kind = LEVEL_NODE if node_ref else LEVEL_RUN
    scope_ref = f"{run_ref}:{node_ref}" if node_ref else run_ref
    result: Dict[str, Any] = {"run_ref": run_ref, "levels": [], "metrics": {}}
    for kind, ref in _levels_chain(scope_kind, scope_ref, project_id):
        budget = find_budget(db, kind, ref)
        if budget is None:
            continue
        item = {"level": kind, "scope": ref, "limits": budget.limits or {}, "metrics": {}}
        for metric in METRICS:
            item["metrics"][metric] = _remaining_for(db, budget, metric)
        result["levels"].append(item)
        for metric, value in item["metrics"].items():
            if value is None:
                continue
            current = result["metrics"].get(metric)
            result["metrics"][metric] = value if current is None else min(current, value)
    return result


def reserve_budget(
    db: Session,
    *,
    run_ref: str,
    project_id: Optional[str],
    requested: Dict[str, int],
    scope_kind: str = LEVEL_RUN,
    scope_ref: Optional[str] = None,
    node_ref: Optional[str] = None,
    runs_delta: int = 0,
    actor: Any = None,
) -> BudgetReservation:
    """在入口处预留额度；任何一层不够都抛 `BudgetRejected`（并写 rejected 事件）。"""
    if scope_kind == LEVEL_NODE and not node_ref:
        raise ExecutionControlError("节点级预算必须提供 node_ref")
    scope_ref = scope_ref or (f"{run_ref}:{node_ref}" if scope_kind == LEVEL_NODE else run_ref)
    requested = {metric: max(0, int(value)) for metric, value in (requested or {}).items()}
    for metric in list(requested):
        if metric not in METRICS:
            raise ExecutionControlError(f"未知预算指标：{metric}（可用：{METRICS}）")

    reservation = BudgetReservation(
        run_ref=run_ref,
        scope_kind=scope_kind,
        scope_ref=scope_ref,
        project_id=project_id,
        requested=requested,
    )
    now = utcnow()
    for kind, ref in _levels_chain(scope_kind, scope_ref, project_id):
        budget = find_budget(db, kind, ref)
        if budget is None or not budget.enabled:
            continue
        limits = budget.limits or {}
        usage = _usage_row(db, budget, now=now)

        # 1) 用量指标：条件 UPDATE（used + reserved + delta <= limit），数据库保证不超额
        for metric, amount in requested.items():
            key = _limit_key(metric)
            if key not in limits:
                continue
            if amount <= 0:
                # 只跟踪不预留（例如运行时长的真实值要等执行结束才知道），
                # 仍然登记一行，结算时把实际用量记到这个额度上
                reservation.rows.append((budget.id, metric, 0))
                continue
            used_col = getattr(ExecutionBudgetUsage, USED_FIELDS[metric])
            reserved_col = getattr(ExecutionBudgetUsage, RESERVE_FIELDS[metric])
            stmt = (
                update(ExecutionBudgetUsage)
                .where(
                    ExecutionBudgetUsage.id == usage.id,
                    used_col + reserved_col + amount <= int(limits[key]),
                )
                .values(**{RESERVE_FIELDS[metric]: reserved_col + amount, "updated_at": now})
            )
            if db.execute(stmt).rowcount != 1:
                db.rollback()
                _release_rows(db, reservation.rows, reservation.active_reserved)
                rejected = BudgetRejected(
                    kind,
                    metric,
                    int(limits[key]),
                    _metric_used(_usage_row(db, budget, now=now), metric),
                    ref,
                )
                record_event(
                    db,
                    BUDGET_REJECTED,
                    project_id=project_id,
                    run_ref=run_ref,
                    node_ref=node_ref,
                    actor=actor,
                    detail={**rejected.to_dict(), "requested": requested},
                )
                raise rejected
            reservation.rows.append((budget.id, metric, amount))

        # 2) 并发配额：同时只允许 N 个运行占用
        if runs_delta and "max_concurrent_runs" in limits:
            if db.execute(
                update(ExecutionBudgetUsage)
                .where(
                    ExecutionBudgetUsage.id == usage.id,
                    ExecutionBudgetUsage.active_runs + runs_delta <= int(limits["max_concurrent_runs"]),
                )
                .values(active_runs=ExecutionBudgetUsage.active_runs + runs_delta, updated_at=now)
            ).rowcount != 1:
                db.rollback()
                _release_rows(db, reservation.rows, reservation.active_reserved)
                rejected = BudgetRejected(
                    kind,
                    "concurrent_runs",
                    int(limits["max_concurrent_runs"]),
                    int(usage.active_runs or 0),
                    ref,
                )
                record_event(
                    db,
                    BUDGET_REJECTED,
                    project_id=project_id,
                    run_ref=run_ref,
                    node_ref=node_ref,
                    actor=actor,
                    detail={**rejected.to_dict(), "requested_runs": runs_delta},
                )
                raise rejected
            reservation.active_reserved.append(budget.id)

        # 3) 窗口内运行次数配额
        if runs_delta and "max_runs_per_window" in limits:
            if db.execute(
                update(ExecutionBudgetUsage)
                .where(
                    ExecutionBudgetUsage.id == usage.id,
                    ExecutionBudgetUsage.runs_started + runs_delta <= int(limits["max_runs_per_window"]),
                )
                .values(runs_started=ExecutionBudgetUsage.runs_started + runs_delta, updated_at=now)
            ).rowcount != 1:
                db.rollback()
                _release_rows(db, reservation.rows, reservation.active_reserved)
                rejected = BudgetRejected(
                    kind,
                    "runs_per_window",
                    int(limits["max_runs_per_window"]),
                    int(usage.runs_started or 0),
                    ref,
                )
                record_event(
                    db,
                    BUDGET_REJECTED,
                    project_id=project_id,
                    run_ref=run_ref,
                    node_ref=node_ref,
                    actor=actor,
                    detail={**rejected.to_dict(), "requested_runs": runs_delta},
                )
                raise rejected
        db.commit()
    return reservation


def _release_rows(
    db: Session,
    rows: List[Tuple[str, str, int]],
    active_budget_ids: Optional[List[str]] = None,
) -> None:
    now = utcnow()
    for budget_id, metric, amount in rows:
        db.execute(
            update(ExecutionBudgetUsage)
            .where(
                ExecutionBudgetUsage.budget_id == budget_id,
                getattr(ExecutionBudgetUsage, RESERVE_FIELDS[metric]) >= amount,
            )
            .values(
                **{RESERVE_FIELDS[metric]: getattr(ExecutionBudgetUsage, RESERVE_FIELDS[metric]) - amount},
                updated_at=now,
            )
        )
    for budget_id in active_budget_ids or []:
        db.execute(
            update(ExecutionBudgetUsage)
            .where(
                ExecutionBudgetUsage.budget_id == budget_id,
                ExecutionBudgetUsage.active_runs > 0,
            )
            .values(active_runs=ExecutionBudgetUsage.active_runs - 1, updated_at=now)
        )
    db.commit()


def consume_budget(
    db: Session,
    *,
    run_ref: str,
    project_id: Optional[str],
    actual: Dict[str, int],
    scope_kind: str = LEVEL_RUN,
    scope_ref: Optional[str] = None,
    node_ref: Optional[str] = None,
    include_project: bool = False,
    levels: Optional[List[Tuple[str, str]]] = None,
    actor: Any = None,
) -> List[Dict[str, Any]]:
    """按已发生用量直接记账（不预留，用于工作流"跑完一个节点就累计"）。

    条件 UPDATE 保证 `used + delta <= limit`；超了就先记到上限再抛 `BudgetRejected`，
    调用方据此阻止后续节点。`include_project=False` 表示项目额度已由子执行（工具运行）
    计入，避免同一笔消耗在项目预算里重复扣两次。
    """
    scope_ref = scope_ref or (f"{run_ref}:{node_ref}" if scope_kind == LEVEL_NODE else run_ref)
    if levels is not None:
        chain: List[Tuple[str, str]] = list(levels)
    else:
        chain = [(scope_kind, scope_ref)]
        if scope_kind == LEVEL_NODE:
            chain.append((LEVEL_RUN, run_ref))
        if include_project and project_id:
            chain.append((LEVEL_PROJECT, str(project_id)))
    applied: List[Dict[str, Any]] = []
    now = utcnow()
    for kind, ref in chain:
        budget = find_budget(db, kind, ref)
        if budget is None or not budget.enabled:
            continue
        limits = budget.limits or {}
        usage = _usage_row(db, budget, now=now)
        for metric, amount in actual.items():
            if metric not in METRICS or int(amount) <= 0:
                continue
            key = _limit_key(metric)
            if key not in limits:
                continue
            limit = int(limits[key])
            used = _metric_used(usage, metric)
            delta = int(amount)
            if used + delta > limit:
                # 先记到上限，再带着真实差额报耗尽
                db.execute(
                    update(ExecutionBudgetUsage)
                    .where(ExecutionBudgetUsage.id == usage.id)
                    .values(**{USED_FIELDS[metric]: limit, "updated_at": now})
                )
                db.commit()
                mark_exhausted(
                    db,
                    run_ref=run_ref,
                    project_id=project_id,
                    level=kind,
                    scope_ref=ref,
                    reason=f"{metric} 已用 {used} + {delta} 超过上限 {limit}",
                    metric=metric,
                )
                raise BudgetRejected(kind, metric, limit, used, ref)
            result = db.execute(
                update(ExecutionBudgetUsage)
                .where(
                    ExecutionBudgetUsage.id == usage.id,
                    getattr(ExecutionBudgetUsage, USED_FIELDS[metric]) + delta <= limit,
                )
                .values(**{USED_FIELDS[metric]: getattr(ExecutionBudgetUsage, USED_FIELDS[metric]) + delta, "updated_at": now})
            )
            db.commit()
            db.refresh(usage)
            if result.rowcount != 1:
                # 数据库侧条件不成立（并发或读取陈旧）：真实用量已经打满，必须拦住后续动作
                current = _metric_used(usage, metric)
                mark_exhausted(
                    db,
                    run_ref=run_ref,
                    project_id=project_id,
                    level=kind,
                    scope_ref=ref,
                    reason=f"{metric} 已用 {current} + {delta} 超过上限 {limit}",
                    metric=metric,
                )
                raise BudgetRejected(kind, metric, limit, current, ref)
            applied.append(
                {
                    "level": kind,
                    "scope": ref,
                    "metric": metric,
                    "amount": delta,
                    "used_after": _metric_used(usage, metric),
                    "limit": limit,
                }
            )
        db.commit()
    if applied:
        record_event(
            db,
            BUDGET_CONSUMED,
            project_id=project_id,
            run_ref=run_ref,
            node_ref=node_ref,
            actor=actor,
            detail={"entries": applied, "actual": dict(actual)},
        )
    return applied


def mark_exhausted(    db: Session,
    *,
    run_ref: str,
    project_id: Optional[str],
    level: str,
    scope_ref: str,
    reason: str,
    metric: Optional[str] = None,
) -> None:
    budget = find_budget(db, level, scope_ref)
    if budget is not None:
        usage = _usage_row(db, budget)
        usage.exhausted_at = utcnow()
        usage.exhausted_reason = reason
        db.add(usage)
        db.commit()
    record_event(
        db,
        BUDGET_EXHAUSTED,
        project_id=project_id,
        run_ref=run_ref,
        detail={"level": level, "scope": scope_ref, "metric": metric, "reason": reason},
    )


def budget_overview(db: Session, *, project_id: Optional[str] = None, run_ref: Optional[str] = None) -> Dict[str, Any]:
    query = select(ExecutionBudgets).order_by(ExecutionBudgets.scope_kind, ExecutionBudgets.created_at.desc())
    if project_id:
        query = query.where(ExecutionBudgets.project_id == project_id)
    if run_ref:
        query = query.where(
            (ExecutionBudgets.scope_ref == run_ref)
            | (ExecutionBudgets.scope_ref.like(f"{run_ref}:%"))
        )
    items = []
    for budget in db.scalars(query.limit(200)).all():
        usage = _usage_row(db, budget)
        metrics = {}
        for metric in METRICS:
            key = _limit_key(metric)
            limit = (budget.limits or {}).get(key)
            used = _metric_used(usage, metric)
            reserved = _metric_reserved(usage, metric)
            metrics[metric] = {
                "limit": limit,
                "used": used,
                "reserved": reserved,
                "remaining": None if limit is None else max(0, int(limit) - used - reserved),
            }
        items.append(
            {
                "budget_ref": budget.budget_ref,
                "level": budget.scope_kind,
                "scope": budget.scope_ref,
                "project_id": budget.project_id,
                "limits": budget.limits or {},
                "enabled": bool(budget.enabled),
                "window_seconds": budget.window_seconds,
                "window_start": usage.window_start,
                "metrics": metrics,
                "runs_started": usage.runs_started,
                "active_runs": usage.active_runs,
                "exhausted_at": usage.exhausted_at,
                "exhausted_reason": usage.exhausted_reason,
            }
        )
    return {"items": items, "hard_caps": dict(HARD_CAPS)}


# ---------------------------------------------------------------------------
# 运行预算：启动时建立（重试沿用，不重置）
# ---------------------------------------------------------------------------


def dump_reservation(reservation: BudgetReservation) -> Dict[str, Any]:
    """把在途预留序列化进运行行（`budget_reservation` 列）。

    为什么要落库：执行线程与 API 线程不是同一个；取消/超时可能由另一个请求收口，
    进程重启后也要能把上次没结算的预留结掉，不能"占着额度不还"。
    """
    return {
        "run_ref": reservation.run_ref,
        "scope_kind": reservation.scope_kind,
        "scope_ref": reservation.scope_ref,
        "project_id": reservation.project_id,
        "requested": dict(reservation.requested),
        "rows": [list(item) for item in reservation.rows],
        "active": list(reservation.active_reserved),
    }


def settle_recorded(
    db: Session,
    *,
    record: Optional[Dict[str, Any]],
    actual: Dict[str, int],
    note: Optional[str] = None,
) -> bool:
    """按运行行里保存的预留记录结算（幂等：结算后调用方应清空该列）。"""
    if not record:
        return False
    rows = [(str(item[0]), str(item[1]), int(item[2])) for item in record.get("rows") or []]
    active = [str(item) for item in record.get("active") or []]
    run_ref = str(record.get("run_ref") or "")
    project_id = record.get("project_id")
    reservation = BudgetReservation(
        run_ref=run_ref,
        scope_kind=str(record.get("scope_kind") or LEVEL_RUN),
        scope_ref=str(record.get("scope_ref") or run_ref),
        project_id=project_id,
        requested={k: int(v) for k, v in (record.get("requested") or {}).items()},
        rows=rows,
        active_reserved=active,
    )
    reservation.settle(db, actual=actual)
    if note:
        record_event(
            db,
            BUDGET_CONSUMED,
            project_id=project_id,
            run_ref=run_ref or None,
            detail={"settled": True, "actual": dict(actual), "note": note},
        )
    return True


def release_recorded(db: Session, *, record: Optional[Dict[str, Any]]) -> bool:
    if not record:
        return False
    return settle_recorded(db, record=record, actual={}, note="release")


def ensure_run_budget(
    db: Session,
    *,
    run_ref: str,
    project_id: Optional[str],
    limits: Optional[Dict[str, Any]] = None,
    window_seconds: int = 86400,
    actor: Any = None,
) -> ExecutionBudgets:
    existing = find_budget(db, LEVEL_RUN, run_ref)
    if existing is not None:
        return existing
    merged: Dict[str, Any] = dict(limits or {})
    merged.setdefault("max_runtime_ms", HARD_CAPS["max_runtime_ms"])
    merged.setdefault("max_output_bytes", HARD_CAPS["max_output_bytes"])
    merged.setdefault("max_operations", HARD_CAPS["max_operations"])
    return upsert_budget(
        db,
        scope_kind=LEVEL_RUN,
        scope_ref=run_ref,
        limits=merged,
        project_id=project_id,
        window_seconds=window_seconds,
        note=f"运行 {run_ref} 的运行级预算（重试沿用，不重置）",
        actor=actor,
    )


def run_deadline_ms(db: Session, *, run_ref: str, project_id: Optional[str]) -> Optional[int]:
    """运行级剩余毫秒（取各层最小值）；无预算时返回 None（表示不额外限制）。"""
    remaining = remaining_budget(db, run_ref=run_ref, project_id=project_id)
    return remaining["metrics"].get(METRIC_RUNTIME)


# ---------------------------------------------------------------------------
# 进程记录
# ---------------------------------------------------------------------------


def record_process(db: Session, snapshot: pc.ProcessSnapshot, *, project_id: Optional[str]) -> ExecutionProcesses:
    row = db.scalar(
        select(ExecutionProcesses).where(ExecutionProcesses.process_ref == snapshot.process_ref)
    )
    if row is None:
        row = ExecutionProcesses(
            process_ref=snapshot.process_ref,
            target_kind=snapshot.target_kind,
            target_ref=snapshot.target_ref,
            project_id=project_id,
            command_key=snapshot.command_key,
            started_at=snapshot.started_at or utcnow(),
        )
        db.add(row)
    elif row.state == pc.STATE_EXITED and snapshot.state != pc.STATE_EXITED:
        # 退出后又被一条"运行中"的快照覆盖会丢掉 kill_reason / tree_killed / exited_at，
        # 让终态看起来像还在跑（或像没被杀过）。后到的旧快照直接忽略。
        return row
    row.pid = snapshot.pid
    row.job_name = f"exec-{snapshot.process_ref}"
    row.process_group = f"job-{snapshot.process_ref}" if snapshot.tree_killed else row.process_group
    row.argv = (snapshot.detail or {}).get("argv")
    row.state = snapshot.state
    row.kill_reason = snapshot.kill_reason
    row.tree_killed = bool(snapshot.tree_killed)
    row.child_pids = list(snapshot.child_pids or [])
    row.exit_code = snapshot.exit_code
    row.stdout_bytes = snapshot.stdout_bytes
    row.stderr_bytes = snapshot.stderr_bytes
    row.exited_at = snapshot.exited_at
    row.elapsed_ms = snapshot.elapsed_ms
    row.deadline_at = (
        datetime.fromisoformat((snapshot.detail or {})["deadline_at"])
        if (snapshot.detail or {}).get("deadline_at")
        else None
    )
    row.detail = dict(snapshot.detail or {})
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def process_to_dict(row: ExecutionProcesses) -> Dict[str, Any]:
    return {
        "process_ref": row.process_ref,
        "target_kind": row.target_kind,
        "target_ref": row.target_ref,
        "project_id": row.project_id,
        "pid": row.pid,
        "parent_pid": row.parent_pid,
        "job_name": row.job_name,
        "command_key": row.command_key,
        "argv": row.argv or [],
        "state": row.state,
        "kill_reason": row.kill_reason,
        "tree_killed": bool(row.tree_killed),
        "child_pids": row.child_pids or [],
        "exit_code": row.exit_code,
        "stdout_bytes": row.stdout_bytes,
        "stderr_bytes": row.stderr_bytes,
        "started_at": row.started_at,
        "deadline_at": row.deadline_at,
        "exited_at": row.exited_at,
        "elapsed_ms": row.elapsed_ms,
        "detail": row.detail or {},
    }


def list_processes(
    db: Session, *, project_ids: Optional[List[str]] = None, target_ref: Optional[str] = None, limit: int = 100
) -> List[ExecutionProcesses]:
    query = select(ExecutionProcesses).order_by(ExecutionProcesses.started_at.desc())
    if project_ids is not None:
        if not project_ids:
            return []
        query = query.where(ExecutionProcesses.project_id.in_(project_ids))
    if target_ref:
        query = query.where(ExecutionProcesses.target_ref == target_ref)
    return list(db.scalars(query.limit(max(1, min(int(limit), 500)))).all())


def make_process_hook(
    db_factory: Callable[[], Session],
    *,
    target_kind: str,
    target_ref: str,
    project_id: Optional[str],
    timeout_seconds: Optional[float],
):
    """给适配器用的钩子：启动受监督进程，并把生命周期写进 `execution_processes` + 事件。"""

    def _hook(command_key: str, params: Dict[str, Any]) -> pc.SupervisedProcess:
        argv = pc.build_trusted_argv(command_key, params)
        holder: Dict[str, Optional[pc.ProcessSnapshot]] = {"snap": None}

        def _on_exit(snapshot: pc.ProcessSnapshot) -> None:
            holder["snap"] = snapshot
            db = db_factory()
            try:
                row = record_process(db, snapshot, project_id=project_id)
                record_event(
                    db,
                    PROC_EXIT,
                    project_id=project_id,
                    run_ref=target_ref if target_kind == "tool_run" else None,
                    execution_ref=row.process_ref,
                    detail={
                        "pid": snapshot.pid,
                        "exit_code": snapshot.exit_code,
                        "kill_reason": snapshot.kill_reason,
                        "elapsed_ms": snapshot.elapsed_ms,
                        "child_pids": snapshot.child_pids,
                    },
                )
            finally:
                db.close()

        def _on_update(snapshot: pc.ProcessSnapshot) -> None:
            """运行期间刷新台账（父进程拉起子进程后立刻可见，取消时才有据可查）。"""
            db = db_factory()
            try:
                record_process(db, snapshot, project_id=project_id)
            finally:
                db.close()

        proc = pc.SupervisedProcess(
            target_kind=target_kind,
            target_ref=target_ref,
            command_key=command_key,
            argv=argv,
            on_exit=_on_exit,
            on_update=_on_update,
        )
        proc.start(timeout_seconds=timeout_seconds)
        # 启动即留痕（不必等退出，否则运行中查不到 PID）
        db = db_factory()
        try:
            record_process(db, proc.snapshot(), project_id=project_id)
        finally:
            db.close()
        return proc

    return _hook


# ---------------------------------------------------------------------------
# 取消：请求 → 真实终止 → 终态
# ---------------------------------------------------------------------------


def _resolve_target(db: Session, kind: str, ref: str):
    if kind == "task":
        return db.scalar(select(TestTasks).where(TestTasks.task_id == ref))
    if kind == "tool_run":
        return db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == ref))
    if kind == "workflow_run":
        return db.scalar(select(WorkflowRuns).where(WorkflowRuns.run_ref == ref))
    raise ExecutionControlError(f"未知取消目标类型：{kind}")


def _target_project_id(kind: str, target: Any) -> Optional[str]:
    if kind == "task":
        return target.campaign_id
    if kind == "tool_run":
        return target.project_id
    return target.project_id


def _target_status(kind: str, target: Any) -> str:
    return str(getattr(target, "status", "") or "")


def _is_terminal(kind: str, status: str) -> bool:
    if kind == "task":
        return status in TASK_TERMINAL
    if kind == "tool_run":
        return status in TOOL_RUN_TERMINAL
    return status in WORKFLOW_TERMINAL


def open_cancel_request(db: Session, kind: str, ref: str) -> Optional[ExecutionCancelRequests]:
    return db.scalar(
        select(ExecutionCancelRequests)
        .where(
            ExecutionCancelRequests.target_kind == kind,
            ExecutionCancelRequests.target_ref == ref,
            ExecutionCancelRequests.status == CANCEL_PENDING,
        )
        .order_by(ExecutionCancelRequests.requested_at.desc())
    )


def request_cancel(
    db: Session,
    *,
    target_kind: str,
    target_ref: str,
    actor: Any = None,
    reason: Optional[str] = None,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    """取消主流程（api 层已做权限/项目校验，这里再做一次真实状态校验）。"""
    target = _resolve_target(db, target_kind, target_ref)
    if target is None:
        raise TargetNotFound(f"取消目标不存在：{target_kind} {target_ref}")
    owner_project = _target_project_id(target_kind, target)
    if project_id and owner_project and str(owner_project) != str(project_id):
        raise TargetNotFound(f"取消目标不存在于当前项目：{target_kind} {target_ref}")

    status = _target_status(target_kind, target)
    now = utcnow()
    existing = open_cancel_request(db, target_kind, target_ref)
    if existing is not None:
        # 重复取消：幂等返回原请求，不再写第二行
        return {
            "request": existing,
            "target_kind": target_kind,
            "target_ref": target_ref,
            "status": status,
            "effective": bool(existing.effective),
            "replay": True,
            "detail": "重复取消请求，返回首次请求结果",
        }

    if status in (STATUS_CANCELLED,):
        # 已经是取消态：如果此前确实有一条已生效的取消请求，重复请求按幂等回放，
        # 不能把"我刚刚取消了它，再点一次"变成 409 报错。
        prior = db.scalar(
            select(ExecutionCancelRequests)
            .where(
                ExecutionCancelRequests.target_kind == target_kind,
                ExecutionCancelRequests.target_ref == target_ref,
                ExecutionCancelRequests.status == CANCEL_APPLIED,
            )
            .order_by(ExecutionCancelRequests.requested_at.desc())
        )
        if prior is not None:
            return {
                "request": prior,
                "target_kind": target_kind,
                "target_ref": target_ref,
                "status": status,
                "effective": bool(prior.effective),
                "replay": True,
                "detail": "目标已是取消态，返回首次取消结果",
            }
        raise TargetNotCancellable(f"{target_kind} {target_ref} 已经是取消状态，无需重复取消")
    if _is_terminal(target_kind, status):
        raise TargetNotCancellable(
            f"{target_kind} {target_ref} 已是终态 {status}，已完成的执行不能被标记为取消成功"
        )

    request = ExecutionCancelRequests(
        request_ref=_new_ref("CXL"),
        target_kind=target_kind,
        target_ref=target_ref,
        project_id=owner_project,
        status=CANCEL_PENDING,
        reason=reason or "用户请求取消",
        requested_by=getattr(actor, "id", None) if actor is not None else None,
        actor_name=_actor_name(actor),
        requested_at=now,
        effective=False,
        detail={"status_at_request": status},
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    record_event(
        db,
        CANCEL_REQUESTED,
        project_id=owner_project,
        run_ref=target_ref if target_kind != "task" else None,
        actor=actor,
        detail={"target_kind": target_kind, "target_ref": target_ref, "status": status, "reason": request.reason},
    )

    # 1) 排队中：直接取消，没有进程要杀
    queued = False
    if target_kind == "tool_run":
        queued = status == "QUEUED"
    elif target_kind == "workflow_run":
        queued = status in ("QUEUED", "PENDING")
    else:
        job = db.scalar(
            select(TaskQueue).where(TaskQueue.task_id == target.id, TaskQueue.status == "QUEUED")
        )
        queued = status in ("QUEUED", "APPROVED") and job is not None
    if queued:
        detail = finalize_cancel(db, target_kind=target_kind, target=target, request=request, actor=actor)
        return {
            "request": request,
            "target_kind": target_kind,
            "target_ref": target_ref,
            "status": _target_status(target_kind, db.get(type(target), target.id)),
            "effective": True,
            "replay": False,
            "detail": f"排队阶段已立即取消；{detail}",
        }

    # 2) 运行中：先尝试真实终止受监督进程
    cancel_result = pc.request_cancel(
        target_kind, target_ref, reason=pc.KILL_CANCEL, note=request.reason
    )
    request.detail = {**(request.detail or {}), "process_control": cancel_result}
    db.add(request)
    db.commit()

    if cancel_result.get("supervised"):
        alive = [item for item in cancel_result["terminated"] if item.get("pid_alive")]
        if alive:
            request.status = CANCEL_FAILED
            request.detail = {
                **(request.detail or {}),
                "error": "进程终止后仍存活",
                "alive": alive,
            }
            db.add(request)
            db.commit()
            record_event(
                db,
                CANCEL_FAILED,
                project_id=owner_project,
                run_ref=target_ref,
                actor=actor,
                detail={"target_kind": target_kind, "target_ref": target_ref, "alive": alive},
            )
            raise TargetNotCancellable(
                f"进程终止失败：仍有 {len(alive)} 个进程存活（已如实记录，不标记取消成功）"
            )
        for item in cancel_result["terminated"]:
            record_event(
                db,
                PROC_TERMINATED,
                project_id=owner_project,
                run_ref=target_ref if target_kind != "task" else None,
                execution_ref=item.get("process_ref"),
                actor=actor,
                detail=item,
            )
        finalize_cancel(db, target_kind=target_kind, target=target, request=request, actor=actor)
        db.refresh(request)
        return {
            "request": request,
            "target_kind": target_kind,
            "target_ref": target_ref,
            "status": _target_status(target_kind, db.get(type(target), target.id)),
            "effective": True,
            "replay": False,
            "detail": "受监督进程已被终止，终态已收敛为 CANCELLED",
        }

    # 3) 无受监督进程：进程内执行只能协作式取消，绝不提前报 CANCELLED
    pc.mark_cancel_pending(target_kind, target_ref, reason=pc.KILL_CANCEL)
    request.status = CANCEL_PENDING
    request.effective = False
    request.detail = {
        **(request.detail or {}),
        "note": "当前执行是进程内 Python 调用，无法硬终止；已登记协作式取消，将在步骤边界生效",
    }
    db.add(request)
    db.commit()
    if target_kind == "task":
        job = db.scalar(
            select(TaskQueue).where(TaskQueue.task_id == target.id, TaskQueue.status.in_(("LEASED", "RUNNING")))
        )
        if job is not None:
            job.cancel_requested = True
            job.last_error = request.reason
            job.updated_at = now
            db.add(job)
            db.commit()
    record_event(
        db,
        CANCEL_REQUESTED,
        project_id=owner_project,
        run_ref=target_ref if target_kind != "task" else None,
        actor=actor,
        detail={
            "target_kind": target_kind,
            "target_ref": target_ref,
            "cooperative": True,
            "note": "无受监督子进程；协作式取消已登记，未报 CANCELLED",
        },
    )
    return {
        "request": request,
        "target_kind": target_kind,
        "target_ref": target_ref,
        "status": status,
        "effective": False,
        "cooperative": True,
        "replay": False,
        "detail": "已登记取消请求；当前执行是进程内 Python 调用，无法硬终止，将在步骤边界生效",
    }


def finalize_cancel(
    db: Session,
    *,
    target_kind: str,
    target: Any,
    request: ExecutionCancelRequests,
    actor: Any = None,
    error_suffix: Optional[str] = None,
) -> str:
    """把目标收敛到 CANCELLED，并同步队列/工作流节点；返回中文说明。"""
    now = utcnow()
    detail = ""
    if target_kind == "tool_run":
        from backend.services import tool_run as tool_run_service

        detail = tool_run_service.finalize_cancelled(
            db, target, reason=request.reason, actor=actor, error_suffix=error_suffix
        )
    elif target_kind == "workflow_run":
        from backend.services import workflow_engine as engine

        detail = engine.finalize_run_cancelled(
            db, target, reason=request.reason, actor=actor, error_suffix=error_suffix
        )
    else:
        detail = _finalize_task_cancelled(db, target, request=request, actor=actor)
    request.status = CANCEL_APPLIED
    request.applied_at = now
    request.effective = True
    db.add(request)
    db.commit()
    record_event(
        db,
        CANCEL_COMPLETED,
        project_id=request.project_id,
        run_ref=request.target_ref if target_kind != "task" else None,
        actor=actor,
        detail={"target_kind": target_kind, "target_ref": request.target_ref, "detail": detail},
    )
    return detail


def _finalize_task_cancelled(
    db: Session, task: TestTasks, *, request: ExecutionCancelRequests, actor: Any = None
) -> str:
    now = utcnow()
    task.status = STATUS_CANCELLED
    task.completed_at = now
    task.updated_at = now
    db.add(task)
    jobs = db.scalars(
        select(TaskQueue).where(TaskQueue.task_id == task.id, TaskQueue.status.in_(("QUEUED", "LEASED", "RUNNING")))
    ).all()
    closed = 0
    for job in jobs:
        job.status = STATUS_CANCELLED
        job.finished_at = now
        job.last_error = request.reason or "任务被取消"
        job.cancel_requested = True
        job.lease_token = None
        job.updated_at = now
        db.add(job)
        closed += 1
    db.commit()
    return f"任务已取消（关闭队列条目 {closed} 个）"


def finish_cancel_request(
    db: Session,
    *,
    target_kind: str,
    target_ref: str,
    applied: bool,
    detail: str,
    error: Optional[str] = None,
) -> None:
    """执行线程在步骤边界应用协作式取消后，把请求从 PENDING 收敛。"""
    request = open_cancel_request(db, target_kind, target_ref)
    if request is None:
        return
    request.status = CANCEL_APPLIED if applied else CANCEL_FAILED
    request.applied_at = utcnow()
    request.effective = bool(applied)
    request.detail = {**(request.detail or {}), "final": detail, "error": error}
    db.add(request)
    db.commit()
    record_event(
        db,
        CANCEL_COMPLETED if applied else CANCEL_FAILED,
        project_id=request.project_id,
        run_ref=target_ref if target_kind != "task" else None,
        detail={"target_kind": target_kind, "target_ref": target_ref, "detail": detail, "error": error},
    )


def cancel_requested(db: Session, target_kind: str, target_ref: str) -> bool:
    """执行线程用的协作式取消检查（数据库 + 进程控制 pending 双通道）。"""
    if open_cancel_request(db, target_kind, target_ref) is not None:
        return True
    return pc.cancel_pending(target_kind, target_ref)


def record_timeout(
    db: Session,
    *,
    project_id: Optional[str],
    run_ref: Optional[str],
    node_ref: Optional[str] = None,
    limit_ms: Optional[int] = None,
    elapsed_ms: Optional[int] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> None:
    record_event(
        db,
        EXEC_TIMEOUT,
        project_id=project_id,
        run_ref=run_ref,
        node_ref=node_ref,
        detail={
            "limit_ms": limit_ms,
            "elapsed_ms": elapsed_ms,
            **(detail or {}),
        },
    )


def recover_interrupted(db: Session) -> Dict[str, int]:
    """服务异常退出后收敛（启动时调用）。

    重启后本进程内已不存在任何受监督子进程，所以"还在 RUNNING"的执行一定是被中断的：
    不能继续挂着，也不能假装成功——改成 FAILED 并写清原因，同时把预留额度还回去，
    否则额度会被永久占死（下一批运行会因"预算不足"被莫名拒绝）。
    """
    from backend.services import tool_run as tool_run_service
    from backend.services import workflow_engine as engine

    stats = {"tool_runs": 0, "workflow_runs": 0, "released": 0}
    now = utcnow()
    for run in db.scalars(
        select(ToolExecutionRuns).where(ToolExecutionRuns.status.in_(("QUEUED", "RUNNING")))
    ).all():
        run.status = tool_run_service.STATUS_FAILED
        run.error = (run.error or "") + "服务重启，执行被中断（进程已不存在）"
        run.finished_at = now
        db.add(run)
        db.commit()
        if release_recorded(db, record=run.budget_reservation if isinstance(run.budget_reservation, dict) else None):
            stats["released"] += 1
        run.budget_reservation = None
        db.add(run)
        db.commit()
        record_event(
            db,
            "execution.recovered",
            project_id=run.project_id,
            run_ref=run.run_ref,
            detail={"target_kind": "tool_run", "reason": "service_restart"},
        )
        stats["tool_runs"] += 1

    for run in db.scalars(
        select(WorkflowRuns).where(WorkflowRuns.status.in_(("QUEUED", "RUNNING")))
    ).all():
        try:
            engine.finalize_run_cancelled(
                db, run, reason="服务重启，运行被中断（进程已不存在）", run_status=engine.RUN_FAILED
            )
        except Exception:  # noqa: BLE001 - 收口失败也不能阻塞启动，但要留痕
            run.status = engine.RUN_FAILED
            run.error = (run.error or "") + "服务重启，运行被中断"
            run.finished_at = now
            db.add(run)
            db.commit()
        record_event(
            db,
            "execution.recovered",
            project_id=run.project_id,
            workflow_ref=run.workflow_ref,
            run_ref=run.run_ref,
            detail={"target_kind": "workflow_run", "reason": "service_restart"},
        )
        stats["workflow_runs"] += 1

    try:
        pc.shutdown_all(pc.KILL_SHUTDOWN)
    except Exception:  # noqa: BLE001
        pass
    return stats


__all__ = [
    "BUDGET_CONSUMED",
    "BUDGET_EXHAUSTED",
    "BUDGET_REJECTED",
    "BudgetRejected",
    "BudgetReservation",
    "CANCEL_APPLIED",
    "CANCEL_FAILED",
    "CANCEL_PENDING",
    "ExecutionControlError",
    "HARD_CAPS",
    "LEVEL_NODE",
    "LEVEL_PROJECT",
    "LEVEL_RUN",
    "METRIC_OPERATIONS",
    "METRIC_OUTPUT",
    "METRIC_RUNTIME",
    "STATUS_CANCELLED",
    "STATUS_TIMEOUT",
    "TargetNotCancellable",
    "TargetNotFound",
    "budget_overview",
    "cancel_requested",
    "consume_budget",
    "ensure_run_budget",
    "event_to_dict",
    "finalize_cancel",
    "find_budget",
    "finish_cancel_request",
    "list_events",
    "list_processes",
    "make_process_hook",
    "mark_exhausted",
    "open_cancel_request",
    "process_to_dict",
    "record_event",
    "record_process",
    "record_timeout",
    "remaining_budget",
    "request_cancel",
    "recover_interrupted",
    "reserve_budget",
    "run_deadline_ms",
    "upsert_budget",
]
