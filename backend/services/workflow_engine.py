"""工作流引擎（TASK-WORKFLOW-001 / 迁移 0034）

一条链路，不复制执行能力：

    工作流定义（项目内） → 版本快照（DRAFT → FROZEN，含 content_hash）
      → 运行（绑定冻结版本 + 幂等键）→ 逐节点推进
      → `tool` 节点直接调用 `services/tool_run.py` 的统一执行引擎（状态机/隔离/证据哈希沿用）
      → `approval` 节点落审批单并暂停，`task.approve` 的人决定后继续
      → 上游失败按节点 `on_failure` 策略处理（block / skip_downstream / continue）
      → run 终态 + node 明细 + 只追加账本 `workflow_events`

边界（本批不做，任务书已列）：

- 不做硬取消（打断正在跑的工具线程归 TASK-EXECUTION-004）；
- 不做并行分支并发执行，节点按拓扑序串行推进（确定性优先）；
- 不新建队列、不新建执行器、不新增权限码（复用 task.read / task.create / task.update / task.approve）。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.base import SessionLocal
from backend.db.models import (
    AttackTools,
    EnvironmentTargets,
    ExecutionBudgets,
    TestCampaigns,
    TestEnvironments,
    ToolExecutionRuns,
    Users,
    WorkflowApprovals,
    WorkflowDefinitions,
    WorkflowEvents,
    WorkflowNodeRuns,
    WorkflowRuns,
    WorkflowVersions,
)
from backend.services import execution_control as ec
from backend.services import process_control as pc
from backend.services import tool_run as tool_run_service

# --- 状态常量 ---

RUN_QUEUED = "QUEUED"
RUN_RUNNING = "RUNNING"
RUN_WAITING = "WAITING_APPROVAL"
RUN_SUCCEEDED = "SUCCEEDED"
RUN_PARTIAL = "PARTIAL"
RUN_FAILED = "FAILED"
RUN_CANCELLED = "CANCELLED"
RUN_TIMEOUT = "TIMEOUT"
RUN_TERMINAL = (RUN_SUCCEEDED, RUN_PARTIAL, RUN_FAILED, RUN_CANCELLED, RUN_TIMEOUT)

NODE_PENDING = "PENDING"
NODE_RUNNING = "RUNNING"
NODE_WAITING = "WAITING_APPROVAL"
NODE_SUCCEEDED = "SUCCEEDED"
NODE_FAILED = "FAILED"
NODE_SKIPPED = "SKIPPED"
NODE_CANCELLED = "CANCELLED"
NODE_TIMEOUT = "TIMEOUT"
NODE_TERMINAL = (
    NODE_SUCCEEDED,
    NODE_FAILED,
    NODE_SKIPPED,
    NODE_CANCELLED,
    NODE_TIMEOUT,
)

APPROVAL_PENDING = "PENDING"
APPROVAL_APPROVED = "APPROVED"
APPROVAL_REJECTED = "REJECTED"

NODE_TYPES = ("start", "tool", "approval", "end")
FAILURE_POLICIES = ("block", "skip_downstream", "continue")
DEFAULT_FAILURE_POLICY = "block"

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workflow-run")


class WorkflowError(Exception):
    """工作流基础异常。"""


class WorkflowValidation(WorkflowError):
    """图校验失败（节点重名、成环、工具未登记等），对外 422。"""


class WorkflowConflict(WorkflowError):
    """状态冲突（草案版本执行、冻结版本再改、审批已决定等），对外 409。"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ref(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def new_workflow_ref() -> str:
    return _ref("WF")


def new_run_ref() -> str:
    return _ref("WFR")


def new_node_run_ref() -> str:
    return _ref("WFN")


def new_approval_ref() -> str:
    return _ref("WFA")


def new_event_ref() -> str:
    return _ref("WFE")


# --- 图校验 ---

def canonical_graph(graph: Any) -> Dict[str, Any]:
    """把图归一成可哈希结构：节点按 key 排序、边按 (from,to) 排序。"""
    if not isinstance(graph, dict):
        raise WorkflowValidation("图必须是对象：{\"nodes\": [...], \"edges\": [...]}")
    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges") or []
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise WorkflowValidation("nodes 必须是非空数组")
    if not isinstance(raw_edges, list):
        raise WorkflowValidation("edges 必须是数组")

    nodes: List[Dict[str, Any]] = []
    for item in raw_nodes:
        if not isinstance(item, dict):
            raise WorkflowValidation("每个节点必须是对象")
        key = str(item.get("key") or "").strip()
        if not key:
            raise WorkflowValidation("节点缺少 key")
        node_type = str(item.get("type") or "").strip()
        if node_type not in NODE_TYPES:
            raise WorkflowValidation(f"节点 {key} 的类型必须是 {'/'.join(NODE_TYPES)}，收到 {node_type!r}")
        node: Dict[str, Any] = {
            "key": key,
            "type": node_type,
            "title": (str(item.get("title")).strip() if item.get("title") else None),
        }
        if node_type == "tool":
            tool_key = str(item.get("tool_key") or "").strip()
            if not tool_key:
                raise WorkflowValidation(f"工具节点 {key} 必须提供 tool_key")
            node["tool_key"] = tool_key
            params = item.get("params") or {}
            if not isinstance(params, dict):
                raise WorkflowValidation(f"工具节点 {key} 的 params 必须是对象")
            node["params"] = params
            timeout = item.get("timeout_seconds")
            if timeout is not None:
                if not isinstance(timeout, int) or timeout <= 0 or timeout > 3600:
                    raise WorkflowValidation(f"工具节点 {key} 的 timeout_seconds 必须是 1..3600 的整数")
                node["timeout_seconds"] = timeout
            declared = item.get("budget")
            if declared is not None:
                if not isinstance(declared, dict):
                    raise WorkflowValidation(f"工具节点 {key} 的 budget 必须是对象")
                node_budget: Dict[str, int] = {}
                for budget_key in ("max_runtime_ms", "max_output_bytes", "max_operations"):
                    if declared.get(budget_key) is None:
                        continue
                    amount = declared[budget_key]
                    if not isinstance(amount, int) or amount <= 0:
                        raise WorkflowValidation(
                            f"工具节点 {key} 的 budget.{budget_key} 必须是正整数"
                        )
                    node_budget[budget_key] = amount
                node["budget"] = node_budget
        if node_type == "approval":
            instruction = item.get("instruction")
            node["instruction"] = str(instruction).strip() if instruction else None
        policy = str(item.get("on_failure") or DEFAULT_FAILURE_POLICY).strip()
        if policy not in FAILURE_POLICIES:
            raise WorkflowValidation(
                f"节点 {key} 的 on_failure 必须是 {'/'.join(FAILURE_POLICIES)}，收到 {policy!r}"
            )
        node["on_failure"] = policy
        nodes.append(node)

    keys = [n["key"] for n in nodes]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        raise WorkflowValidation(f"节点 key 重复：{sorted(dup)}")
    key_set = set(keys)

    edges: List[Dict[str, str]] = []
    seen_edges = set()
    for item in raw_edges:
        if not isinstance(item, dict):
            raise WorkflowValidation("每条边必须是对象 {from, to}")
        src = str(item.get("from") or "").strip()
        dst = str(item.get("to") or "").strip()
        if src not in key_set or dst not in key_set:
            raise WorkflowValidation(f"边引用了不存在的节点：{src} -> {dst}")
        if src == dst:
            raise WorkflowValidation(f"节点 {src} 不能连到自己")
        if (src, dst) in seen_edges:
            continue
        seen_edges.add((src, dst))
        edges.append({"from": src, "to": dst})

    if not any(n["type"] == "start" for n in nodes):
        raise WorkflowValidation("图里必须有一个 start 节点")
    if not any(n["type"] == "end" for n in nodes):
        raise WorkflowValidation("图里必须有一个 end 节点")

    nodes.sort(key=lambda n: n["key"])
    edges.sort(key=lambda e: (e["from"], e["to"]))
    _topo_order({n["key"]: n for n in nodes}, _deps_from_edges(keys, edges))
    return {"nodes": nodes, "edges": edges}


def _deps_from_edges(keys: Iterable[str], edges: List[Dict[str, str]]) -> Dict[str, List[str]]:
    deps: Dict[str, List[str]] = {k: [] for k in keys}
    for edge in edges:
        deps[edge["to"]].append(edge["from"])
    for key in deps:
        deps[key].sort()
    return deps


def _topo_order(nodes: Dict[str, Dict[str, Any]], deps: Dict[str, List[str]]) -> List[str]:
    """Kahn 拓扑排序；成环直接报错（不静默截断）。"""
    remaining = {k: set(v) for k, v in deps.items()}
    order: List[str] = []
    ready = sorted([k for k, v in remaining.items() if not v])
    while ready:
        key = ready.pop(0)
        order.append(key)
        for other in list(remaining):
            if key in remaining[other]:
                remaining[other].discard(key)
                if not remaining[other] and other not in order and other not in ready:
                    ready.append(other)
        ready.sort()
    if len(order) != len(nodes):
        stuck = sorted(set(nodes) - set(order))
        raise WorkflowValidation(f"图里存在环，无法确定执行顺序：{stuck}")
    return order


def graph_hash(graph: Dict[str, Any]) -> str:
    payload = json.dumps(graph, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_against_catalog(db: Session, graph: Dict[str, Any]) -> None:
    """工具节点必须引用已登记工具；未登记直接拒绝（不等到执行时才炸）。"""
    tool_keys = sorted({n["tool_key"] for n in graph["nodes"] if n["type"] == "tool"})
    if not tool_keys:
        return
    rows = {
        row.tool_key
        for row in db.scalars(select(AttackTools).where(AttackTools.tool_key.in_(tool_keys))).all()
    }
    missing = [k for k in tool_keys if k not in rows]
    if missing:
        raise WorkflowValidation(f"工具节点引用了未登记的工具：{missing}")


def validate_graph(db: Session, graph: Any) -> Dict[str, Any]:
    normalized = canonical_graph(graph)
    validate_against_catalog(db, normalized)
    return normalized


# --- 定义 / 版本 ---

def get_definition(db: Session, workflow_ref: str) -> Optional[WorkflowDefinitions]:
    return db.scalar(select(WorkflowDefinitions).where(WorkflowDefinitions.workflow_ref == workflow_ref))


def list_definitions(
    db: Session, *, project_ids: Optional[Iterable[str]] = None, limit: int = 100
) -> List[WorkflowDefinitions]:
    query = select(WorkflowDefinitions).order_by(WorkflowDefinitions.created_at.desc()).limit(max(1, min(limit, 500)))
    if project_ids is not None:
        ids = list(project_ids)
        if not ids:
            return []
        query = query.where(WorkflowDefinitions.project_id.in_(ids))
    return list(db.scalars(query).all())


def create_definition(
    db: Session,
    *,
    project: TestCampaigns,
    name: str,
    description: Optional[str],
    graph: Any,
    actor: Optional[Users],
) -> Tuple[WorkflowDefinitions, WorkflowVersions]:
    normalized = validate_graph(db, graph)
    definition = WorkflowDefinitions(
        workflow_ref=new_workflow_ref(),
        project_id=project.id,
        name=name.strip(),
        description=(description or "").strip() or None,
        status="DRAFT",
        current_version=0,
        enabled=True,
        created_by=getattr(actor, "id", None),
        created_at=utcnow(),
    )
    db.add(definition)
    db.flush()
    version = WorkflowVersions(
        definition_id=definition.id,
        version=1,
        status="DRAFT",
        graph=normalized,
        content_hash=graph_hash(normalized),
        node_count=len(normalized["nodes"]),
        created_by=getattr(actor, "id", None),
        created_at=utcnow(),
    )
    db.add(version)
    db.commit()
    db.refresh(definition)
    db.refresh(version)
    return definition, version


def list_versions(db: Session, definition: WorkflowDefinitions) -> List[WorkflowVersions]:
    return list(
        db.scalars(
            select(WorkflowVersions)
            .where(WorkflowVersions.definition_id == definition.id)
            .order_by(WorkflowVersions.version.asc())
        ).all()
    )


def get_version(db: Session, definition: WorkflowDefinitions, version_no: int) -> Optional[WorkflowVersions]:
    return db.scalar(
        select(WorkflowVersions).where(
            WorkflowVersions.definition_id == definition.id, WorkflowVersions.version == version_no
        )
    )


def add_version(
    db: Session, definition: WorkflowDefinitions, graph: Any, actor: Optional[Users]
) -> WorkflowVersions:
    normalized = validate_graph(db, graph)
    latest = db.scalar(
        select(WorkflowVersions.version)
        .where(WorkflowVersions.definition_id == definition.id)
        .order_by(WorkflowVersions.version.desc())
        .limit(1)
    )
    version = WorkflowVersions(
        definition_id=definition.id,
        version=int(latest or 0) + 1,
        status="DRAFT",
        graph=normalized,
        content_hash=graph_hash(normalized),
        node_count=len(normalized["nodes"]),
        created_by=getattr(actor, "id", None),
        created_at=utcnow(),
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def freeze_version(
    db: Session, definition: WorkflowDefinitions, version: WorkflowVersions, actor: Optional[Users]
) -> WorkflowVersions:
    if version.status == "FROZEN":
        raise WorkflowConflict(f"版本 v{version.version} 已冻结，不可重复冻结或修改")
    # 冻结前再校验一次：定义里引用的工具必须仍然登记（防止台账被删后冻结出不可执行的版本）
    normalized = validate_graph(db, version.graph)
    version.graph = normalized
    version.content_hash = graph_hash(normalized)
    version.node_count = len(normalized["nodes"])
    version.status = "FROZEN"
    version.frozen_at = utcnow()
    version.frozen_by = getattr(actor, "id", None)
    definition.updated_at = utcnow()
    db.add(version)
    db.add(definition)
    db.commit()
    db.refresh(version)
    return version


def publish(db: Session, definition: WorkflowDefinitions, version: WorkflowVersions) -> WorkflowDefinitions:
    if version.status != "FROZEN":
        raise WorkflowConflict(f"版本 v{version.version} 尚未冻结，不能发布")
    if not definition.enabled:
        raise WorkflowConflict("工作流已停用，先启用再发布")
    definition.current_version = version.version
    definition.status = "PUBLISHED"
    definition.updated_at = utcnow()
    db.add(definition)
    db.commit()
    db.refresh(definition)
    return definition


# --- 运行 ---

def node_runs_of(db: Session, run: WorkflowRuns) -> List[WorkflowNodeRuns]:
    return list(
        db.scalars(
            select(WorkflowNodeRuns)
            .where(WorkflowNodeRuns.run_id == run.id)
            .order_by(WorkflowNodeRuns.created_at.asc(), WorkflowNodeRuns.node_key.asc())
        ).all()
    )


def approvals_of(db: Session, run: WorkflowRuns) -> List[WorkflowApprovals]:
    return list(
        db.scalars(
            select(WorkflowApprovals)
            .where(WorkflowApprovals.run_id == run.id)
            .order_by(WorkflowApprovals.requested_at.asc())
        ).all()
    )


def events_of(db: Session, run: WorkflowRuns, limit: int = 200) -> List[WorkflowEvents]:
    return list(
        db.scalars(
            select(WorkflowEvents)
            .where(WorkflowEvents.run_id == run.id)
            .order_by(WorkflowEvents.created_at.asc())
            .limit(limit)
        ).all()
    )


def get_run(db: Session, run_ref: str) -> Optional[WorkflowRuns]:
    return db.scalar(select(WorkflowRuns).where(WorkflowRuns.run_ref == run_ref))


def list_runs(
    db: Session,
    *,
    project_ids: Optional[Iterable[str]] = None,
    workflow_ref: Optional[str] = None,
    limit: int = 100,
) -> List[WorkflowRuns]:
    query = select(WorkflowRuns).order_by(WorkflowRuns.created_at.desc()).limit(max(1, min(limit, 500)))
    if workflow_ref:
        query = query.where(WorkflowRuns.workflow_ref == workflow_ref)
    if project_ids is not None:
        ids = list(project_ids)
        if not ids:
            return []
        query = query.where(WorkflowRuns.project_id.in_(ids))
    return list(db.scalars(query).all())


def create_run(
    db: Session,
    definition: WorkflowDefinitions,
    *,
    version: Optional[WorkflowVersions],
    environment: TestEnvironments,
    project: TestCampaigns,
    payload: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str],
    actor: Optional[Users],
) -> Tuple[WorkflowRuns, bool]:
    """落一行 QUEUED 并提交执行；幂等键命中时返回已有 run（replay=True，不再执行）。"""
    if not definition.enabled:
        raise WorkflowConflict("工作流已停用")
    target_version = version
    if target_version is None:
        if not definition.current_version:
            raise WorkflowConflict("工作流还没有发布版本，先冻结并发布")
        target_version = get_version(db, definition, definition.current_version)
    if target_version is None:
        raise WorkflowError("版本不存在")
    if target_version.status != "FROZEN":
        raise WorkflowConflict(f"版本 v{target_version.version} 尚未冻结，不能执行")
    if definition.project_id != project.id:
        raise WorkflowValidation("工作流与执行环境不属于同一项目")

    key = (idempotency_key or "").strip() or None
    if key:
        existing = db.scalar(
            select(WorkflowRuns).where(
                WorkflowRuns.definition_id == definition.id, WorkflowRuns.idempotency_key == key
            )
        )
        if existing is not None:
            existing.idempotent_replay = True
            db.add(existing)
            _event(
                db,
                existing,
                event_type="run.idempotent_hit",
                actor=actor,
                detail={"idempotency_key": key},
            )
            db.commit()
            return existing, True

    graph = target_version.graph
    run_ref = new_run_ref()
    # TASK-EXECUTION-004：运行级预算在落库前就要扣到位，额度不够直接拒绝
    #（不留"已创建但注定跑不动"的 run）。重试沿用同一个 run，不会重置额度。
    limits = _run_budget_limits(graph)
    ec.ensure_run_budget(
        db,
        run_ref=run_ref,
        project_id=project.id,
        limits=limits,
        window_seconds=max(3600, int(limits["max_runtime_ms"] / 1000) * 10),
        actor=actor,
    )
    try:
        reservation = ec.reserve_budget(
            db,
            run_ref=run_ref,
            project_id=project.id,
            requested={
                ec.METRIC_RUNTIME: 0,
                ec.METRIC_OUTPUT: 0,
                ec.METRIC_OPERATIONS: 0,
            },
            runs_delta=1,
            actor=actor,
        )
    except ec.BudgetRejected as rejected:
        raise WorkflowConflict(f"预算不足，已阻止执行：{rejected}") from rejected

    run = WorkflowRuns(
        run_ref=run_ref,
        definition_id=definition.id,
        workflow_ref=definition.workflow_ref,
        version_id=target_version.id,
        version_no=target_version.version,
        project_id=project.id,
        environment_id=environment.id,
        status=RUN_QUEUED,
        idempotency_key=key,
        idempotent_replay=False,
        input=dict(payload or {}),
        node_total=len(graph["nodes"]),
        triggered_by=getattr(actor, "id", None),
        budget_reservation=ec.dump_reservation(reservation),
        created_at=utcnow(),
    )
    db.add(run)
    db.flush()
    deps = _deps_from_edges([n["key"] for n in graph["nodes"]], graph["edges"])
    now = utcnow()
    for node in graph["nodes"]:
        db.add(
            WorkflowNodeRuns(
                node_run_ref=new_node_run_ref(),
                run_id=run.id,
                node_key=node["key"],
                node_type=node["type"],
                title=node.get("title"),
                status=NODE_PENDING,
                attempt=0,
                depends_on=deps.get(node["key"], []),
                on_failure=node.get("on_failure") or DEFAULT_FAILURE_POLICY,
                tool_key=node.get("tool_key"),
                params=node.get("params"),
                requires_approval=node["type"] == "approval",
                created_at=now,
            )
        )
    _event(db, run, event_type="run.created", to_status=RUN_QUEUED, actor=actor,
           detail={"version_no": run.version_no, "nodes": run.node_total, "idempotency_key": key})
    db.commit()
    db.refresh(run)
    _EXECUTOR.submit(_execute_safe, run.id)
    return run, False


def _run_budget_limits(graph: Dict[str, Any]) -> Dict[str, int]:
    """按图推导运行级预算（只收紧硬顶）。

    时间 = 各工具节点声明超时之和 + 60s 余量（至少 60s）；操作数 = 工具节点数
    （节点不会重试绕过，重试沿用同一 run 预算）。
    """
    tool_nodes = [n for n in graph.get("nodes") or [] if n.get("type") == "tool"]
    total_seconds = sum(int(n.get("timeout_seconds") or 120) for n in tool_nodes) or 120
    return {
        "max_runtime_ms": min(max(60_000, total_seconds * 1000 + 60_000), ec.HARD_CAPS["max_runtime_ms"]),
        "max_output_bytes": min(1024 * 1024, ec.HARD_CAPS["max_output_bytes"]),
        "max_operations": min(max(1, len(tool_nodes)), ec.HARD_CAPS["max_operations"]),
        "max_concurrent_runs": 4,
        "max_runs_per_window": 100,
    }


def _run_budget_remaining(db: Session, run: WorkflowRuns) -> Dict[str, Optional[int]]:
    data = ec.remaining_budget(db, run_ref=run.run_ref, project_id=run.project_id)
    return dict(data.get("metrics") or {})


def _settle_run_budget(db: Session, run: WorkflowRuns, actual: Dict[str, int]) -> None:
    """结算运行级预留。

    运行级"操作数"在节点启动前已预留、节点结束时按真实用量结算；这里只负责把
    运行级剩余预留（含并发计数）还回去，避免同一段消耗被记两次。
    """
    record = run.budget_reservation if isinstance(run.budget_reservation, dict) else None
    if not record:
        return
    ec.settle_recorded(db, record=record, actual={}, note=f"workflow_run {run.run_ref} release")
    run.budget_reservation = None
    db.add(run)
    db.commit()


def _ensure_node_budget(db: Session, run: WorkflowRuns, key: str, node: Dict[str, Any]) -> ExecutionBudgets:
    """给节点建一条节点级预算（证据 + 独立上限），执行期按该上限算真实期限。

    节点可以在图里用 `budget` 收紧自己的额度（只能比节点超时更严，不能放宽）：
    `{"max_runtime_ms": 800, "max_output_bytes": 65536, "max_operations": 1}`。
    """
    timeout = int(node.get("timeout_seconds") or 120)
    declared = node.get("budget") if isinstance(node.get("budget"), dict) else {}
    limits: Dict[str, int] = {
        # 未显式声明节点预算时，按节点期限 + 1s 余量：正常跑满期限应体现为 TIMEOUT，
        # 而不是"预算耗尽"；只有真的超过声明额度才算预算打穿。
        "max_runtime_ms": min((timeout + 1) * 1000, ec.HARD_CAPS["max_runtime_ms"]),
        "max_output_bytes": min(256 * 1024, ec.HARD_CAPS["max_output_bytes"]),
        "max_operations": 1,
    }
    if declared.get("max_runtime_ms"):
        limits["max_runtime_ms"] = min(int(declared["max_runtime_ms"]), timeout * 1000, ec.HARD_CAPS["max_runtime_ms"])
    if declared.get("max_output_bytes"):
        limits["max_output_bytes"] = min(int(declared["max_output_bytes"]), limits["max_output_bytes"])
    if declared.get("max_operations"):
        limits["max_operations"] = min(int(declared["max_operations"]), limits["max_operations"])
    return ec.upsert_budget(
        db,
        scope_kind=ec.LEVEL_NODE,
        scope_ref=f"{run.run_ref}:{key}",
        limits=limits,
        project_id=run.project_id,
        window_seconds=max(3600, timeout * 10),
        note=f"节点 {key} 的节点级预算（run {run.run_ref}）",
    )


def _execute_safe(run_id: str) -> None:
    try:
        execute_run(run_id)
    except Exception:  # noqa: BLE001 - 后台线程不能把异常抛丢
        import logging

        logging.getLogger(__name__).exception("workflow run %s crashed", run_id)


def execute_run(run_id: str, resume_actor: Optional[Users] = None) -> Optional[WorkflowRuns]:
    """真实推进一行 run：按拓扑序逐个节点执行，审批节点会暂停整条 run。"""
    db = SessionLocal()
    started = time.monotonic()
    try:
        run = db.get(WorkflowRuns, run_id)
        if run is None:
            return None
        if run.status in RUN_TERMINAL:
            return run
        if run.status == RUN_WAITING:
            return run

        version = db.get(WorkflowVersions, run.version_id) if run.version_id else None
        if version is None:
            run.status = RUN_FAILED
            run.error = "版本快照已被删除，无法执行"
            run.finished_at = utcnow()
            db.commit()
            return run
        graph = version.graph
        nodes_by_key = {n["key"]: n for n in graph["nodes"]}
        deps = _deps_from_edges(list(nodes_by_key), graph["edges"])
        order = _topo_order(nodes_by_key, deps)

        before = run.status
        run.status = RUN_RUNNING
        run.started_at = run.started_at or utcnow()
        run.error = None
        db.add(run)
        _event(db, run, event_type="run.started", from_status=before, to_status=RUN_RUNNING, actor=resume_actor)
        db.commit()

        environment = db.get(TestEnvironments, run.environment_id) if run.environment_id else None
        project = db.get(TestCampaigns, run.project_id) if run.project_id else None
        actor = resume_actor or (
            db.get(Users, run.triggered_by) if run.triggered_by else None
        )

        node_rows = {row.node_key: row for row in node_runs_of(db, run)}

        # 运行级真实期限：用单调时钟，系统时间被调整不会影响执行期限
        remaining_ms = ec.run_deadline_ms(db, run_ref=run.run_ref, project_id=run.project_id)
        run_deadline = None if remaining_ms is None else time.monotonic() + remaining_ms / 1000.0

        for key in order:
            row = node_rows.get(key)
            if row is None:
                continue
            if row.status in NODE_TERMINAL:
                continue

            # 取消（协作式，进程内）：立刻收口，不留半截运行
            if ec.cancel_requested(db, "workflow_run", run.run_ref):
                detail = finalize_run_cancelled(
                    db, run, reason="执行中收到取消请求，已在节点边界停止", actor=actor,
                    keep_nodes=node_rows, deps=deps, order=order,
                )
                _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                return db.get(WorkflowRuns, run.id)

            # 运行级超时：到点即止，后续节点不启动
            if run_deadline is not None and time.monotonic() >= run_deadline:
                ec.record_timeout(
                    db,
                    project_id=run.project_id,
                    run_ref=run.run_ref,
                    limit_ms=int(remaining_ms or 0),
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    detail={"stage": "between_nodes", "node_key": key, "kind": "run_total"},
                )
                _close_run(
                    db, run, status=RUN_TIMEOUT,
                    error="运行总时间超过运行级预算，后续节点未启动",
                    keep_nodes=node_rows, deps=deps, order=order, failed_key=key,
                    actor=actor, elapsed_ms=int((time.monotonic() - started) * 1000),
                )
                _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                return run

            blocked_by = [
                k
                for k in deps.get(key, [])
                if node_rows.get(k) is None or node_rows[k].status != NODE_SUCCEEDED
            ]
            if blocked_by:
                _finish_node(
                    db, run, row, status=NODE_SKIPPED,
                    error=f"上游未成功：{', '.join(sorted(blocked_by))}",
                    detail={"blocked_by": sorted(blocked_by)},
                )
                continue

            node = nodes_by_key[key]
            node_type = node["type"]

            if node_type == "start":
                _finish_node(db, run, row, status=NODE_SUCCEEDED, detail={"type": "start"})
                continue
            if node_type == "end":
                _finish_node(db, run, row, status=NODE_SUCCEEDED, detail={"type": "end"})
                continue

            if node_type == "approval":
                approval = WorkflowApprovals(
                    approval_ref=new_approval_ref(),
                    run_id=run.id,
                    node_run_id=row.id,
                    node_key=key,
                    status=APPROVAL_PENDING,
                    title=node.get("title") or f"节点 {key} 需要审批",
                    instruction=node.get("instruction"),
                    requested_by=getattr(actor, "id", None),
                    requested_at=utcnow(),
                    created_at=utcnow(),
                )
                db.add(approval)
                row.status = NODE_WAITING
                row.approval_ref = approval.approval_ref
                row.started_at = row.started_at or utcnow()
                db.add(row)
                before = run.status
                run.status = RUN_WAITING
                db.add(run)
                _event(
                    db, run, event_type="approval.requested", node_run_ref=row.node_run_ref,
                    from_status=before, to_status=RUN_WAITING, actor=actor,
                    detail={"approval_ref": approval.approval_ref, "node_key": key},
                )
                db.commit()
                return run

            # node_type == "tool"：直接复用统一执行引擎，不自己起进程
            # 运行级预算必须在启动节点"之前"预留：额度不够时节点不能被启动，
            # 更不能跑完再记账（那样"预算耗尽阻止下游"就是假的）。
            try:
                node_reservation = ec.reserve_budget(
                    db,
                    run_ref=run.run_ref,
                    project_id=run.project_id,
                    requested={ec.METRIC_OPERATIONS: 1},
                    actor=actor,
                )
            except ec.BudgetRejected as rejected:
                ec.mark_exhausted(
                    db,
                    run_ref=run.run_ref,
                    project_id=run.project_id,
                    level=ec.LEVEL_RUN,
                    scope_ref=run.run_ref,
                    reason=str(rejected),
                    metric=rejected.metric,
                )
                _close_run(
                    db, run, status=RUN_TIMEOUT,
                    error=f"运行级预算耗尽，节点 {key} 未启动：{rejected}",
                    keep_nodes=node_rows, deps=deps, order=order, failed_key=key,
                    actor=actor, elapsed_ms=int((time.monotonic() - started) * 1000),
                )
                _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                return run
            node_reservation_record = ec.dump_reservation(node_reservation)

            _ensure_node_budget(db, run, key, node)
            # 节点级预算也必须在启动前生效：剩余时间不够 1 秒就不允许启动节点
            node_budget_ms = ec.remaining_budget(
                db, run_ref=run.run_ref, project_id=run.project_id, node_ref=key
            )["metrics"].get(ec.METRIC_RUNTIME)
            if node_budget_ms is not None and node_budget_ms < 1000:
                _finish_node(
                    db, run, row, status=NODE_TIMEOUT,
                    error=f"节点预算耗尽（剩余 {node_budget_ms} ms），未启动执行",
                    detail={"node_budget_ms": node_budget_ms, "budget_exhausted": True},
                )
                ec.mark_exhausted(
                    db,
                    run_ref=run.run_ref,
                    project_id=run.project_id,
                    level=ec.LEVEL_NODE,
                    scope_ref=f"{run.run_ref}:{key}",
                    reason="节点级时间预算耗尽，节点未启动",
                    metric=ec.METRIC_RUNTIME,
                )
                _close_run(
                    db, run, status=RUN_TIMEOUT,
                    error=f"节点 {key} 的节点级预算耗尽，后续节点未启动",
                    keep_nodes=node_rows, deps=deps, order=order, failed_key=key,
                    actor=actor, elapsed_ms=int((time.monotonic() - started) * 1000),
                )
                _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                return run

            row.status = NODE_RUNNING
            row.attempt = int(row.attempt or 0) + 1
            row.started_at = utcnow()
            db.add(row)
            _event(db, run, event_type="node.started", node_run_ref=row.node_run_ref,
                   to_status=NODE_RUNNING, actor=actor, detail={"node_key": key, "tool_key": row.tool_key})
            db.commit()

            node_started = time.monotonic()
            node_timeout = float(node.get("timeout_seconds") or 120)
            if run_deadline is not None:
                node_timeout = max(1.0, min(node_timeout, run_deadline - time.monotonic() + 5.0))
            if node_budget_ms is not None:
                # 节点预算（含上级收紧后的真实剩余）直接决定进程看门狗期限
                node_timeout = max(1.0, min(node_timeout, node_budget_ms / 1000.0))
            ok, result, error, tool_status = _run_tool_node(
                db, run, row, node, environment=environment, project=project, actor=actor,
                node_timeout=node_timeout,
            )
            elapsed_ms = int((time.monotonic() - node_started) * 1000)
            row.duration_ms = elapsed_ms
            node_status = NODE_SUCCEEDED if ok else NODE_FAILED
            if tool_status == tool_run_service.STATUS_CANCELLED:
                node_status = NODE_CANCELLED
            elif tool_status == tool_run_service.STATUS_TIMEOUT:
                node_status = NODE_TIMEOUT
            # 节点级预算按实际用量记账（成功/失败/超时都要记）：打穿就收口
            try:
                ec.consume_budget(
                    db,
                    run_ref=run.run_ref,
                    project_id=run.project_id,
                    actual={"runtime_ms": elapsed_ms, "operations": 1},
                    levels=[(ec.LEVEL_NODE, f"{run.run_ref}:{key}")],
                )
            except ec.BudgetRejected as rejected:
                ec.mark_exhausted(
                    db,
                    run_ref=run.run_ref,
                    project_id=run.project_id,
                    level=ec.LEVEL_NODE,
                    scope_ref=f"{run.run_ref}:{key}",
                    reason=str(rejected),
                    metric=rejected.metric,
                )
                if row.status not in NODE_TERMINAL:
                    _finish_node(db, run, row, status=NODE_TIMEOUT, error=str(rejected),
                                 detail={"budget_rejected": rejected.to_dict()})
                _close_run(
                    db, run, status=RUN_TIMEOUT,
                    error=f"节点级预算耗尽：{rejected}",
                    keep_nodes=node_rows, deps=deps, order=order, failed_key=key,
                    actor=actor, elapsed_ms=int((time.monotonic() - started) * 1000),
                )
                _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                return run
            if node_status == NODE_SUCCEEDED:
                _finish_node(db, run, row, status=NODE_SUCCEEDED, result=result,
                             detail={"tool_run_ref": row.tool_run_ref})
            else:
                _finish_node(db, run, row, status=node_status, result=result, error=error,
                             detail={"tool_run_ref": row.tool_run_ref})
                if node_status in (NODE_CANCELLED, NODE_TIMEOUT):
                    detail = finalize_run_cancelled(
                        db, run, reason=f"节点 {key} {node_status}，运行收口", actor=actor,
                        keep_nodes=node_rows, deps=deps, order=order,
                        run_status=RUN_CANCELLED if node_status == NODE_CANCELLED else RUN_TIMEOUT,
                    )
                    _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                    return db.get(WorkflowRuns, run.id)
                policy = row.on_failure or DEFAULT_FAILURE_POLICY
                if policy == "block":
                    _close_run(
                        db, run, status=RUN_FAILED,
                        error=f"节点 {key} 失败（策略 block）：{error}",
                        keep_nodes=node_rows, deps=deps, order=order, failed_key=key,
                        actor=actor,
                    )
                    _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000)})
                    return run
                # skip_downstream / continue：继续推进，最终按整体结果标 PARTIAL
                if policy == "skip_downstream":
                    _skip_downstream(db, run, node_rows, deps, key, actor=actor)
            # 运行级预留按真实用量结算（不是事后追加扣减，避免重复计一次）
            ec.settle_recorded(
                db,
                record=node_reservation_record,
                actual={"runtime_ms": elapsed_ms, "operations": 1},
                note=f"workflow node {key} 结算",
            )

        _close_run(db, run, status=None, error=None, keep_nodes=node_rows, deps=deps,
                   order=order, failed_key=None, actor=actor, elapsed_ms=int((time.monotonic() - started) * 1000))
        _settle_run_budget(db, run, {"runtime_ms": int((time.monotonic() - started) * 1000),
                                     "operations": 0, "output_bytes": 0})
        return run
    finally:
        db.close()


def _run_tool_node(
    db: Session,
    run: WorkflowRuns,
    row: WorkflowNodeRuns,
    node: Dict[str, Any],
    *,
    environment: Optional[TestEnvironments],
    project: Optional[TestCampaigns],
    actor: Optional[Users],
    node_timeout: Optional[float] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], str]:
    """执行工具节点。返回 (ok, result, error, tool_run_status)。

    第四个值让调用方区分 SUCCEEDED / FAILED / CANCELLED / TIMEOUT —— 取消和超时
    不能混进普通失败，否则审计上看不出到底是"被终止"还是"跑挂了"。
    """
    tool_key = node.get("tool_key")
    tool = db.scalar(select(AttackTools).where(AttackTools.tool_key == tool_key))
    if tool is None:
        return False, None, f"工具 {tool_key} 未登记", "MISSING"
    if environment is None:
        return False, None, "运行没有可用的执行环境", "MISSING"

    params = dict(node.get("params") or {})
    target_id = params.pop("target_id", None) or (run.input or {}).get("target_id")
    target = None
    if target_id:
        target = db.scalar(select(EnvironmentTargets).where(EnvironmentTargets.target_id == target_id))
        if target is None or target.environment_id != environment.id:
            return False, None, f"目标 {target_id} 不在本次执行环境内", "MISSING"

    timeout = float(node_timeout if node_timeout is not None else node.get("timeout_seconds") or 120)
    try:
        tool_run = tool_run_service.enqueue_run(
            db, tool, environment=environment, target=target, project=project, params=params,
            actor=actor, deadline_seconds=timeout,
        )
    except tool_run_service.ToolRunError as exc:
        return False, None, f"工具预检未通过：{exc}", "BLOCKED"

    row.tool_run_ref = tool_run.run_ref
    db.add(row)
    db.commit()

    # 等终态：真实期限由子运行内的看门狗终止进程，这里只多留一点收尾余量
    finished = tool_run_service.wait_for_run(tool_run.run_ref, timeout=timeout + 30.0)
    if finished is None:
        return False, {"tool_run_ref": tool_run.run_ref}, "工具执行等待终态超时", tool_run_service.STATUS_TIMEOUT
    result = {"tool_run_ref": finished.run_ref, "status": finished.status}
    if finished.exit_code is not None:
        result["exit_code"] = finished.exit_code
    if isinstance(finished.result, dict) and finished.result.get("summary"):
        result["summary"] = finished.result.get("summary")
    if finished.status == tool_run_service.STATUS_SUCCEEDED:
        return True, result, None, finished.status
    return False, result, finished.error or f"工具执行结果为 {finished.status}", finished.status


def _finish_node(
    db: Session,
    run: WorkflowRuns,
    row: WorkflowNodeRuns,
    *,
    status: str,
    result: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> None:
    row.status = status
    if result is not None:
        row.result = result
    if error is not None:
        row.error = error
    row.finished_at = utcnow()
    db.add(row)
    _event(db, run, event_type=f"node.{status.lower()}", node_run_ref=row.node_run_ref,
           to_status=status, detail={**(detail or {}), "node_key": row.node_key})
    db.commit()


def _skip_downstream(
    db: Session,
    run: WorkflowRuns,
    node_rows: Dict[str, WorkflowNodeRuns],
    deps: Dict[str, List[str]],
    failed_key: str,
    *,
    actor: Optional[Users],
) -> None:
    """把失败节点的所有传递下游标 SKIPPED（本节点之后的 PENDING 才动）。"""
    downstream = _reachable(failed_key, deps)
    for key in sorted(downstream):
        row = node_rows.get(key)
        if row is None or row.status in NODE_TERMINAL:
            continue
        _finish_node(
            db, run, row, status=NODE_SKIPPED,
            error=f"上游 {failed_key} 失败（策略 skip_downstream）",
            detail={"failed_key": failed_key},
        )


def _reachable(start_key: str, deps: Dict[str, List[str]]) -> List[str]:
    downstream: List[str] = []
    frontier = [start_key]
    while frontier:
        current = frontier.pop()
        for key, parents in deps.items():
            if current in parents and key not in downstream and key != start_key:
                downstream.append(key)
                frontier.append(key)
    return downstream


def _close_run(
    db: Session,
    run: WorkflowRuns,
    *,
    status: Optional[str],
    error: Optional[str],
    keep_nodes: Dict[str, WorkflowNodeRuns],
    deps: Dict[str, List[str]],
    order: List[str],
    failed_key: Optional[str],
    actor: Optional[Users],
    elapsed_ms: Optional[int] = None,
) -> WorkflowRuns:
    """收口：block/超时/取消策略把剩余节点标 SKIPPED，再按节点结果计算 run 终态。"""
    if status in (RUN_FAILED, RUN_TIMEOUT, RUN_CANCELLED):
        reason = {
            RUN_FAILED: f"上游 {failed_key} 失败（策略 block），本节点未执行",
            RUN_TIMEOUT: f"运行已超时/预算耗尽（{failed_key}），本节点未启动",
            RUN_CANCELLED: "运行已取消，本节点未执行",
        }[status]
        for key in order:
            row = keep_nodes.get(key)
            if row is None or row.status in NODE_TERMINAL:
                continue
            _finish_node(db, run, row, status=NODE_SKIPPED,
                         error=reason,
                         detail={"blocked_by": failed_key})

    rows = list(keep_nodes.values())
    # 重新读一遍，保证统计的是最终状态（_finish_node 里改的是同一批对象的属性）
    fresh = node_runs_of(db, run)
    counts = {
        "succeeded": sum(1 for r in fresh if r.status == NODE_SUCCEEDED),
        "failed": sum(1 for r in fresh if r.status == NODE_FAILED),
        "skipped": sum(1 for r in fresh if r.status == NODE_SKIPPED),
    }
    run.node_total = len(fresh)
    run.node_succeeded = counts["succeeded"]
    run.node_failed = counts["failed"]
    run.node_skipped = counts["skipped"]

    if status is None:
        if counts["failed"] and run.status != RUN_FAILED:
            # 有失败但策略不是 block：整体 PARTIAL（绝不是 SUCCEEDED）
            status = RUN_PARTIAL if counts["succeeded"] or counts["skipped"] else RUN_FAILED
        elif counts["skipped"]:
            status = RUN_PARTIAL
        else:
            status = RUN_SUCCEEDED
    run.status = status
    if error:
        run.error = error
    run.finished_at = utcnow()
    if elapsed_ms is None and run.started_at is not None:
        started_at = run.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        elapsed_ms = int((utcnow() - started_at).total_seconds() * 1000)
    run.duration_ms = elapsed_ms
    run.output = {
        "nodes": {
            r.node_key: {"status": r.status, "tool_run_ref": r.tool_run_ref,
                         "error": r.error}
            for r in fresh
        },
        "counts": counts,
    }
    db.add(run)
    _event(db, run, event_type="run.finished", to_status=status, actor=actor,
           detail={"counts": counts, "error": error})
    db.commit()
    db.refresh(run)
    return run


def finalize_run_cancelled(
    db: Session,
    run: WorkflowRuns,
    *,
    reason: str,
    actor: Optional[Users] = None,
    error_suffix: Optional[str] = None,
    run_status: str = RUN_CANCELLED,
    keep_nodes: Optional[Dict[str, WorkflowNodeRuns]] = None,
    deps: Optional[Dict[str, List[str]]] = None,
    order: Optional[List[str]] = None,
) -> str:
    """把运行收敛到 CANCELLED / TIMEOUT：先停子工具运行，再逐节点落状态。

    只有子进程确认不存活时才把节点写成 CANCELLED，否则如实抛错（不虚报）。
    """
    if run.status in (RUN_SUCCEEDED, RUN_PARTIAL, RUN_FAILED):
        raise ec.TargetNotCancellable(f"运行 {run.run_ref} 已结束（{run.status}），不能标记为取消成功")
    rows = node_runs_of(db, run)
    node_rows = keep_nodes if keep_nodes is not None else {row.node_key: row for row in rows}
    terminated_total = 0
    survivors: List[Dict[str, Any]] = []
    for row in rows:
        if not row.tool_run_ref:
            continue
        if row.status not in (NODE_RUNNING, NODE_WAITING, NODE_PENDING):
            continue
        child = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == row.tool_run_ref))
        if child is None:
            continue
        if child.status in tool_run_service.TERMINAL:
            continue
        terminated = pc.terminate_target("tool_run", child.run_ref, reason=pc.KILL_CANCEL, note=reason)
        terminated_total += len(terminated)
        survivors.extend([item for item in terminated if item.get("pid_alive")])
        if survivors:
            raise ec.TargetNotCancellable(
                f"子工具运行 {child.run_ref} 的进程仍存活，不能报告 {run_status}：{survivors}"
            )
        try:
            tool_run_service.finalize_cancelled(db, child, reason=reason, actor=actor)
        except ec.TargetNotCancellable:
            raise

    now = utcnow()
    node_status = NODE_CANCELLED if run_status == RUN_CANCELLED else NODE_TIMEOUT
    for row in rows:
        if row.status in NODE_TERMINAL:
            continue
        if row.status in (NODE_RUNNING, NODE_WAITING):
            _finish_node(db, run, row, status=node_status,
                         error=reason, detail={"finalized_by": run_status})
        else:
            _finish_node(db, run, row, status=NODE_SKIPPED,
                         error=f"运行已 {run_status}，本节点未执行",
                         detail={"blocked_by": run_status})

    fresh = node_runs_of(db, run)
    counts = {
        "succeeded": sum(1 for r in fresh if r.status == NODE_SUCCEEDED),
        "failed": sum(1 for r in fresh if r.status == NODE_FAILED),
        "skipped": sum(1 for r in fresh if r.status == NODE_SKIPPED),
        "cancelled": sum(1 for r in fresh if r.status == NODE_CANCELLED),
        "timeout": sum(1 for r in fresh if r.status == NODE_TIMEOUT),
    }
    run.node_total = len(fresh)
    run.node_succeeded = counts["succeeded"]
    run.node_failed = counts["failed"]
    run.node_skipped = counts["skipped"]
    run.status = run_status
    run.error = reason + (f"；{error_suffix}" if error_suffix else "")
    run.finished_at = now
    if run.started_at is not None:
        started_at = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
        run.duration_ms = int((now.replace(tzinfo=timezone.utc) - started_at).total_seconds() * 1000)
    run.output = {
        "nodes": {
            r.node_key: {"status": r.status, "tool_run_ref": r.tool_run_ref, "error": r.error}
            for r in fresh
        },
        "counts": counts,
    }
    db.add(run)
    _event(db, run, event_type="run.finished", to_status=run_status, actor=actor,
           detail={"counts": counts, "reason": reason, "error_suffix": error_suffix})
    db.commit()
    _settle_run_budget(db, run, {"runtime_ms": int(run.duration_ms or 0)})
    return (
        f"运行 {run.run_ref} 已收口为 {run_status}"
        f"（节点：成功 {counts['succeeded']} / 失败 {counts['failed']} / 跳过 {counts['skipped']}"
        f" / 取消 {counts['cancelled']} / 超时 {counts['timeout']}；终止子进程 {terminated_total} 个）"
    )


def decide_approval(
    db: Session,
    run: WorkflowRuns,
    approval: WorkflowApprovals,
    *,
    decision: str,
    reason: Optional[str],
    actor: Optional[Users],
) -> WorkflowRuns:
    """审批决定：通过则继续推进，驳回则本节点失败并收口 run。"""
    if approval.status != APPROVAL_PENDING:
        raise WorkflowConflict(f"审批单已是 {approval.status}，不能重复决定")
    if run.status != RUN_WAITING:
        raise WorkflowConflict(f"运行当前状态是 {run.status}，不在等待审批")
    if decision not in ("approve", "reject"):
        raise WorkflowValidation("decision 必须是 approve 或 reject")

    approval.decided_by = getattr(actor, "id", None)
    approval.decision_reason = (reason or "").strip() or None
    approval.decided_at = utcnow()
    approval.status = APPROVAL_APPROVED if decision == "approve" else APPROVAL_REJECTED
    db.add(approval)

    rows = {row.node_key: row for row in node_runs_of(db, run)}
    row = rows.get(approval.node_key)
    if row is not None:
        if decision == "approve":
            _finish_node(db, run, row, status=NODE_SUCCEEDED,
                         result={"approval_ref": approval.approval_ref, "decision": "approve"},
                         detail={"approval_ref": approval.approval_ref})
        else:
            _finish_node(db, run, row, status=NODE_FAILED,
                         result={"approval_ref": approval.approval_ref, "decision": "reject"},
                         error=f"审批被驳回：{approval.decision_reason or '未填写原因'}",
                         detail={"approval_ref": approval.approval_ref})
    _event(db, run, event_type="approval.decided", actor=actor,
           detail={"approval_ref": approval.approval_ref, "decision": decision,
                   "node_key": approval.node_key})
    db.commit()

    if decision == "approve":
        run.status = RUN_RUNNING
        db.add(run)
        db.commit()
        _EXECUTOR.submit(_execute_safe_resume, run.id, getattr(actor, "id", None))
        db.refresh(run)
        return run

    version = db.get(WorkflowVersions, run.version_id) if run.version_id else None
    graph = version.graph if version is not None else {"nodes": [], "edges": []}
    deps = _deps_from_edges([n["key"] for n in graph["nodes"]], graph["edges"])
    order = _topo_order({n["key"]: n for n in graph["nodes"]}, deps) if graph["nodes"] else []
    return _close_run(
        db, run, status=RUN_FAILED, error=f"审批 {approval.approval_ref} 被驳回",
        keep_nodes=rows, deps=deps, order=order, failed_key=approval.node_key, actor=actor,
    )


def _execute_safe_resume(run_id: str, actor_id: Optional[str]) -> None:
    try:
        db = SessionLocal()
        try:
            actor = db.get(Users, actor_id) if actor_id else None
        finally:
            db.close()
        execute_run(run_id, resume_actor=actor)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).exception("workflow run %s resume crashed", run_id)


# --- 序列化 ---

def _event(
    db: Session,
    run: WorkflowRuns,
    *,
    event_type: str,
    node_run_ref: Optional[str] = None,
    from_status: Optional[str] = None,
    to_status: Optional[str] = None,
    actor: Optional[Users] = None,
    detail: Optional[Dict[str, Any]] = None,
) -> WorkflowEvents:
    event = WorkflowEvents(
        event_ref=new_event_ref(),
        run_id=run.id,
        node_run_ref=node_run_ref,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        actor_id=getattr(actor, "id", None),
        actor_name=getattr(actor, "username", None) or getattr(actor, "display_name", None),
        detail=detail,
        created_at=utcnow(),
    )
    db.add(event)
    db.flush()
    return event


def event_to_dict(event: WorkflowEvents) -> Dict[str, Any]:
    return {
        "event_ref": event.event_ref,
        "event_type": event.event_type,
        "node_run_ref": event.node_run_ref,
        "node_key": (event.detail or {}).get("node_key") if isinstance(event.detail, dict) else None,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "actor_name": event.actor_name,
        "detail": event.detail,
        "created_at": event.created_at,
    }


def version_to_dict(version: WorkflowVersions, *, include_graph: bool = True) -> Dict[str, Any]:
    payload = {
        "version": version.version,
        "status": version.status,
        "content_hash": version.content_hash,
        "node_count": version.node_count,
        "frozen_at": version.frozen_at,
        "created_at": version.created_at,
    }
    if include_graph:
        payload["graph"] = version.graph
    return payload


def definition_to_dict(
    db: Session, definition: WorkflowDefinitions, *, include_versions: bool = False
) -> Dict[str, Any]:
    payload = {
        "workflow_ref": definition.workflow_ref,
        "project_id": definition.project_id,
        "name": definition.name,
        "description": definition.description,
        "status": definition.status,
        "current_version": definition.current_version,
        "enabled": bool(definition.enabled),
        "created_at": definition.created_at,
        "updated_at": definition.updated_at,
    }
    if include_versions:
        payload["versions"] = [version_to_dict(v) for v in list_versions(db, definition)]
    return payload


def node_to_dict(row: WorkflowNodeRuns) -> Dict[str, Any]:
    return {
        "node_run_ref": row.node_run_ref,
        "node_key": row.node_key,
        "node_type": row.node_type,
        "title": row.title,
        "status": row.status,
        "attempt": row.attempt,
        "depends_on": row.depends_on or [],
        "on_failure": row.on_failure,
        "tool_key": row.tool_key,
        "tool_run_ref": row.tool_run_ref,
        "approval_ref": row.approval_ref,
        "requires_approval": bool(row.requires_approval),
        "result": row.result,
        "error": row.error,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
        "duration_ms": row.duration_ms,
    }


def approval_to_dict(row: WorkflowApprovals) -> Dict[str, Any]:
    return {
        "approval_ref": row.approval_ref,
        "node_key": row.node_key,
        "status": row.status,
        "title": row.title,
        "instruction": row.instruction,
        "decision_reason": row.decision_reason,
        "requested_at": row.requested_at,
        "decided_at": row.decided_at,
    }


def run_to_dict(db: Session, run: WorkflowRuns, *, include_detail: bool = True) -> Dict[str, Any]:
    payload = {
        "run_ref": run.run_ref,
        "workflow_ref": run.workflow_ref,
        "version_no": run.version_no,
        "project_id": run.project_id,
        "environment_id": run.environment_id,
        "status": run.status,
        "idempotency_key": run.idempotency_key,
        "idempotent_replay": bool(run.idempotent_replay),
        "node_total": run.node_total,
        "node_succeeded": run.node_succeeded,
        "node_failed": run.node_failed,
        "node_skipped": run.node_skipped,
        "error": run.error,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "duration_ms": run.duration_ms,
        "created_at": run.created_at,
    }
    if include_detail:
        payload["input"] = run.input
        payload["output"] = run.output
        payload["nodes"] = [node_to_dict(row) for row in node_runs_of(db, run)]
        payload["approvals"] = [approval_to_dict(row) for row in approvals_of(db, run)]
        payload["events"] = [event_to_dict(row) for row in events_of(db, run)]
    return payload


NODE_TYPE_GUIDE = [
    {"type": "start", "description": "起点，不做任何动作", "required_fields": ["key", "type"]},
    {
        "type": "tool",
        "description": "调用已登记工具，走统一执行引擎（真实执行，失败原因原样落库）",
        "required_fields": ["key", "type", "tool_key"],
        "optional_fields": ["params", "timeout_seconds", "on_failure", "budget"],
    },
    {
        "type": "approval",
        "description": "暂停整条运行，等 task.approve 的人决定",
        "required_fields": ["key", "type"],
        "optional_fields": ["title", "instruction"],
    },
    {"type": "end", "description": "终点", "required_fields": ["key", "type"]},
]


__all__ = [
    "WorkflowError",
    "WorkflowValidation",
    "WorkflowConflict",
    "RUN_QUEUED",
    "RUN_RUNNING",
    "RUN_WAITING",
    "RUN_SUCCEEDED",
    "RUN_PARTIAL",
    "RUN_FAILED",
    "NODE_TYPES",
    "FAILURE_POLICIES",
    "NODE_TYPE_GUIDE",
    "canonical_graph",
    "validate_graph",
    "graph_hash",
    "create_definition",
    "add_version",
    "freeze_version",
    "publish",
    "create_run",
    "execute_run",
    "decide_approval",
    "get_definition",
    "get_run",
    "get_version",
    "list_definitions",
    "list_versions",
    "list_runs",
    "node_runs_of",
    "approvals_of",
    "events_of",
    "definition_to_dict",
    "version_to_dict",
    "run_to_dict",
    "node_to_dict",
    "approval_to_dict",
    "event_to_dict",
]
