"""统一工具执行引擎（TASK-TOOL-001 / 迁移 0033）

一条强制链路，任何外部工具调用都必须走这里（**不允许**在 API 请求处理线程里直接跑工具）：

    工具台账 → 状态机校验（必须 READY 且 enabled）
      → 环境隔离 / 目标范围 / 项目与环境授权（复用 policy_engine 口径）
      → 参数校验（适配器）
      → 真实执行（CLI: 白名单 subprocess；内置：真实网络 / 本机读取）
      → 原始结果采集（写盘 + SHA-256）
      → 标准结果转换（tool-result/1.0）
      → tool_execution_runs（只追加）
      → 证据 / 报告消费（本批只到 runs，报告中心接线见 TASK-TOOL-002 计划）

为什么要后台线程：`POST /tools/{key}/runs` 只负责落一行 `QUEUED` 并提交到本模块的有界执行池，
立刻返回 202 + `run_ref`。这样：
- API 线程不会被工具执行阻塞；
- 每次调用都有独立、可查询、可复算哈希的 run 记录；
- 失败/拦截也留行，不会出现"页面显示成功但其实没启动程序"。
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.base import SessionLocal
from backend.db.models import (
    AttackTools,
    EnvironmentTargets,
    TestCampaigns,
    TestEnvironments,
    ToolExecutionRuns,
)
from backend.services import execution_control as ec
from backend.services import process_control as pc
from backend.services import tool_state
from backend.services.tool_adapters import get_adapter
from backend.services.tool_adapters.base import AdapterContext
from backend.services.tool_result import build_tool_result, validate_tool_result

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_SUCCEEDED = "SUCCEEDED"
STATUS_FAILED = "FAILED"
STATUS_BLOCKED = "BLOCKED"
STATUS_CANCELLED = "CANCELLED"
STATUS_TIMEOUT = "TIMEOUT"
TERMINAL = (STATUS_SUCCEEDED, STATUS_FAILED, STATUS_BLOCKED, STATUS_CANCELLED, STATUS_TIMEOUT)

MAX_RAW_CHARS = 200_000
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tool-run")


class ToolRunError(Exception):
    """执行前拦截（对应 API 4xx）。"""

    status_code = 400


class ToolNotReady(ToolRunError):
    status_code = 409


class ToolRunBlocked(ToolRunError):
    status_code = 409


class ToolRunNotFound(ToolRunError):
    status_code = 404


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_run_ref() -> str:
    return f"TRUN-{secrets.token_hex(4).upper()}"


def tool_run_root() -> Path:
    root = Path(settings.EVIDENCE_STORAGE_PATH) / "tool_runs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _artifact_dir(run_ref: str) -> Path:
    path = tool_run_root() / run_ref
    path.mkdir(parents=True, exist_ok=True)
    return path


def _build_context(
    tool: AttackTools,
    run: ToolExecutionRuns,
    db: Session,
    params: Dict[str, Any],
    *,
    deadline_seconds: Optional[float] = None,
    process_hook: Optional[Any] = None,
) -> AdapterContext:
    environment = db.get(TestEnvironments, run.environment_id) if run.environment_id else None
    target = db.scalar(select(EnvironmentTargets).where(EnvironmentTargets.target_id == run.target_id)) if run.target_id else None
    project = db.get(TestCampaigns, run.project_id) if run.project_id else None
    budget = tool.resource_budget if isinstance(tool.resource_budget, dict) else {}
    max_output = int(budget.get("max_output_bytes") or 262144)
    tool_timeout = int(tool.timeout_seconds or 120)
    return AdapterContext(
        environment=environment,
        target=target,
        project=project,
        timeout_seconds=tool_timeout,
        max_output_bytes=max(4096, min(max_output, 4 * 1024 * 1024)),
        params=dict(params or {}),
        deadline_seconds=deadline_seconds if deadline_seconds is not None else float(tool_timeout),
        process_hook=process_hook,
    )


def _budget_limits(tool: AttackTools) -> Dict[str, int]:
    """把工具台账的资源声明翻译成运行级预算（只收紧硬顶，不放大）。"""
    budget = tool.resource_budget if isinstance(tool.resource_budget, dict) else {}
    max_seconds = int(budget.get("max_seconds") or tool.timeout_seconds or 120)
    max_requests = int(budget.get("max_requests") or settings.EXECUTION_MAX_REQUESTS or 10)
    max_output = int(budget.get("max_output_bytes") or 262144)
    return {
        "max_runtime_ms": min(max(1000, max_seconds * 1000), ec.HARD_CAPS["max_runtime_ms"]),
        "max_operations": min(max(1, max_requests), ec.HARD_CAPS["max_operations"]),
        "max_output_bytes": min(max(4096, max_output), ec.HARD_CAPS["max_output_bytes"]),
        "max_concurrent_runs": 4,
        "max_runs_per_window": 200,
    }


def precheck(
    db: Session,
    tool: AttackTools,
    *,
    environment: Optional[TestEnvironments],
    target: Optional[EnvironmentTargets],
    project: Optional[TestCampaigns],
    params: Dict[str, Any],
) -> None:
    """入队前的硬门禁：状态可执行、适配器存在、环境隔离与授权通过。

    参数级的深度校验在适配器里做（CLI 适配器需要先找到可执行文件才能构造命令），
    这里只保证"不该跑的东西一定不会入队"。
    """
    ok, reason = tool_state.can_execute(tool)
    if not ok:
        raise ToolNotReady(reason or "工具不可执行")
    adapter = get_adapter(tool.tool_key)
    if adapter is None:
        raise ToolRunBlocked(
            f"工具 {tool.tool_key} 没有注册适配器，无法通过统一执行引擎调用"
        )
    if project is None:
        raise ToolRunBlocked("未提供项目上下文，无法校验项目授权")
    ctx = AdapterContext(
        environment=environment,
        target=target,
        project=project,
        timeout_seconds=int(tool.timeout_seconds or 120),
        max_output_bytes=int((tool.resource_budget or {}).get("max_output_bytes") or 262144),
        params=dict(params or {}),
        precheck=True,
    )
    compat = adapter.compatibility(ctx)
    if not compat.ok:
        raise ToolRunBlocked(f"环境检测未通过：{'；'.join(compat.reasons)}")
    authz = adapter.authorization(ctx)
    if not authz.ok:
        raise ToolRunBlocked(f"授权检查未通过：{'；'.join(authz.reasons)}")


def enqueue_run(
    db: Session,
    tool: AttackTools,
    *,
    environment: Optional[TestEnvironments],
    target: Optional[EnvironmentTargets],
    project: Optional[TestCampaigns],
    params: Optional[Dict[str, Any]] = None,
    actor: Any = None,
    deadline_seconds: Optional[float] = None,
) -> ToolExecutionRuns:
    """落一行 QUEUED 并提交到有界执行池（API 只调这个）。

    TASK-EXECUTION-004：入队即建运行级预算并**原子预留**额度。任何一层（run / project）
    不够就直接 409 拒绝，不落 QUEUED、不进执行池；预留记录随运行行走，取消/超时也能结清。
    """
    params = dict(params or {})
    precheck(db, tool, environment=environment, target=target, project=project, params=params)
    run = ToolExecutionRuns(
        run_ref=new_run_ref(),
        tool_pk=tool.id,
        tool_key=tool.tool_key,
        tool_version=tool.installed_version or tool.detected_version,
        project_id=project.id if project is not None else None,
        environment_id=environment.id if environment is not None else None,
        target_id=getattr(target, "target_id", None) if target is not None else None,
        status=STATUS_QUEUED,
        state_at_start=tool_state.current_state(tool),
        params=params,
        requested_by=getattr(actor, "id", None),
        created_at=utcnow(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    limits = _budget_limits(tool)
    if deadline_seconds is not None:
        # 上游（工作流节点）给的真实期限只能收紧，不能放宽
        limits["max_runtime_ms"] = min(
            limits["max_runtime_ms"], max(1000, int(float(deadline_seconds) * 1000))
        )
    ec.ensure_run_budget(
        db,
        run_ref=run.run_ref,
        project_id=run.project_id,
        limits=limits,
        window_seconds=max(3600, int(limits["max_runtime_ms"] / 1000) * 10),
        actor=actor,
    )
    # 运行时长的真实值要等执行完才知道：这里只做"还剩多少"的前置判断，不预先占满
    remaining_runtime = ec.run_deadline_ms(db, run_ref=run.run_ref, project_id=run.project_id)
    if remaining_runtime is not None and remaining_runtime < 1000:
        run.status = STATUS_BLOCKED
        run.error = f"运行级时间预算已耗尽（剩余 {remaining_runtime} ms），未启动执行"
        run.finished_at = utcnow()
        run.duration_ms = 0
        db.add(run)
        db.commit()
        ec.mark_exhausted(
            db,
            run_ref=run.run_ref,
            project_id=run.project_id,
            level=ec.LEVEL_RUN,
            scope_ref=run.run_ref,
            reason=run.error,
            metric=ec.METRIC_RUNTIME,
        )
        ec.record_event(
            db,
            ec.BUDGET_REJECTED,
            project_id=run.project_id,
            run_ref=run.run_ref,
            actor=actor,
            detail={
                "level": ec.LEVEL_RUN,
                "metric": ec.METRIC_RUNTIME,
                "remaining_ms": remaining_runtime,
                "reason": run.error,
                "requested": dict(limits),
            },
        )
        raise ToolRunBlocked(run.error)
    try:
        reservation = ec.reserve_budget(
            db,
            run_ref=run.run_ref,
            project_id=run.project_id,
            requested={
                ec.METRIC_RUNTIME: 0,
                ec.METRIC_OUTPUT: limits["max_output_bytes"],
                # 一次工具运行按 1 个"操作"单位计（与工作流节点一致）；
                # 若把 max_operations（请求次数上限）全额预留，项目额度会被单次运行吃满。
                ec.METRIC_OPERATIONS: 1,
            },
            runs_delta=1,
            actor=actor,
        )
    except ec.BudgetRejected as rejected:
        run.status = STATUS_BLOCKED
        run.error = f"预算不足，已阻止执行：{rejected}"
        run.result = {
            "schema": "tool-result/1.0",
            "status": "blocked",
            "summary": f"预算不足，未启动任何程序：{rejected}",
            "budget_rejection": rejected.to_dict(),
        }
        run.finished_at = utcnow()
        run.duration_ms = 0
        db.add(run)
        db.commit()
        raise ToolRunBlocked(str(rejected)) from rejected

    run.budget_reservation = ec.dump_reservation(reservation)
    db.add(run)
    db.commit()
    _EXECUTOR.submit(_execute_run_safe, run.id)
    return run


def _execute_run_safe(run_id: str) -> None:
    try:
        execute_run(run_id)
    except Exception:  # noqa: BLE001 - 后台线程不能把异常抛丢
        import logging

        logging.getLogger(__name__).exception("tool run %s crashed", run_id)


def execute_run(run_id: str) -> Optional[ToolExecutionRuns]:
    """真实执行一行 run（供后台线程与测试直接调用）。

    TASK-EXECUTION-004：执行前查取消、按剩余预算算真实期限、给适配器注入受监督进程钩子；
    结束后按实际用量结算预算；取消/超时分别落 CANCELLED / TIMEOUT，与 FAILED 不混。
    """
    db = SessionLocal()
    started = time.monotonic()
    try:
        run = db.get(ToolExecutionRuns, run_id)
        if run is None:
            return None
        if run.status in TERMINAL:
            return run
        tool = db.get(AttackTools, run.tool_pk)
        if tool is None:
            run.status = STATUS_FAILED
            run.error = "工具台账记录已被删除"
            run.finished_at = utcnow()
            db.commit()
            return run

        # 排队期间被取消：不启动任何进程，直接收口
        if ec.cancel_requested(db, "tool_run", run.run_ref):
            _finish(
                db,
                run,
                tool,
                status=STATUS_CANCELLED,
                error="排队期间收到取消请求，未启动执行",
                summary="任务在排队阶段被取消，没有启动任何程序",
                started=utcnow(),
                elapsed_ms=0,
            )
            _settle_budget(db, run, actual={})
            ec.finish_cancel_request(
                db, target_kind="tool_run", target_ref=run.run_ref, applied=True, detail="排队期间取消，未启动执行"
            )
            return run

        adapter = get_adapter(tool.tool_key)
        run.status = STATUS_RUNNING
        run.started_at = utcnow()
        db.add(run)
        db.commit()

        started_iso = utcnow()
        if adapter is None:
            _finish(
                db,
                run,
                tool,
                status=STATUS_BLOCKED,
                error=f"工具 {tool.tool_key} 没有注册适配器",
                summary=f"工具 {tool.tool_key} 没有注册适配器，未启动任何程序",
                started=started_iso,
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )
            _settle_budget(db, run, actual={"runtime_ms": 0, "output_bytes": 0, "operations": 0})
            return run

        # 预算 → 真实时限（取运行级剩余毫秒与工具声明超时的最小值）
        remaining_ms = ec.run_deadline_ms(db, run_ref=run.run_ref, project_id=run.project_id)
        tool_timeout = float(tool.timeout_seconds or 120)
        deadline_seconds = tool_timeout if remaining_ms is None else min(tool_timeout, max(1.0, remaining_ms / 1000))
        process_hook = ec.make_process_hook(
            SessionLocal,
            target_kind="tool_run",
            target_ref=run.run_ref,
            project_id=run.project_id,
            timeout_seconds=deadline_seconds,
        )
        ctx = _build_context(
            tool, run, db, run.params or {}, deadline_seconds=deadline_seconds, process_hook=process_hook
        )
        try:
            outcome = adapter.run(ctx)
        except pc.ProcessControlCancelled as exc:
            db.rollback()
            run = db.get(ToolExecutionRuns, run_id)
            tool = db.get(AttackTools, run.tool_pk) if run is not None else None
            if run is None:
                return None
            _finish(
                db,
                run,
                tool,
                status=STATUS_CANCELLED,
                error=str(exc),
                summary="执行在进程启动前被取消（没有启动任何程序）",
                started=started_iso,
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )
            _settle_budget(db, run, actual={"runtime_ms": int((time.monotonic() - started) * 1000)})
            ec.finish_cancel_request(
                db,
                target_kind="tool_run",
                target_ref=run.run_ref,
                applied=True,
                detail="进程启动前收到取消请求，已阻止启动",
            )
            return run
        except Exception as exc:  # noqa: BLE001 - 适配器异常必须落成失败记录
            db.rollback()
            run = db.get(ToolExecutionRuns, run_id)
            tool = db.get(AttackTools, run.tool_pk) if run is not None else None
            if run is None:
                return None
            _finish(
                db,
                run,
                tool,
                status=STATUS_FAILED,
                error=f"{exc.__class__.__name__}: {exc}",
                summary=f"适配器执行异常：{exc.__class__.__name__}",
                started=started_iso,
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )
            _settle_budget(
                db,
                run,
                actual={
                    "runtime_ms": int((time.monotonic() - started) * 1000),
                    # 已经真正进入执行（RUNNING）后异常退出：这次"操作"已经发生，不能退回额度，
                    # 否则"反复失败重试"就能无限次绕过操作次数预算。
                    "operations": 1,
                },
            )
            return run

        finished_iso = utcnow()
        elapsed_ms = int((time.monotonic() - started) * 1000)
        status_map = {
            "executed": STATUS_SUCCEEDED,
            "failed": STATUS_FAILED,
            "blocked": STATUS_BLOCKED,
            "cancelled": STATUS_CANCELLED,
            "timeout": STATUS_TIMEOUT,
        }
        run_status = status_map.get(outcome.status, STATUS_FAILED)
        cancel_note: Optional[str] = None
        if run_status in (STATUS_SUCCEEDED, STATUS_FAILED) and ec.cancel_requested(db, "tool_run", run.run_ref):
            # 进程内执行在步骤边界停下：如实记为取消，不写成成功
            run_status = STATUS_CANCELLED
            cancel_note = "执行中收到取消请求，已在步骤边界停止（进程内执行，无子进程可终止）"
            outcome.error = cancel_note

        artifacts: List[Dict[str, Any]] = []
        artifact_path = _artifact_dir(run.run_ref)
        raw_text_parts: List[str] = []
        for index, item in enumerate(outcome.evidence or []):
            content = item.get("content") or b""
            if isinstance(content, str):
                content = content.encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            filename = f"evidence-{index:02d}.bin"
            target_path = artifact_path / filename
            target_path.write_bytes(content)
            disk_digest = hashlib.sha256(target_path.read_bytes()).hexdigest()
            artifacts.append(
                {
                    "data_type": item.get("data_type"),
                    "source": item.get("source"),
                    "file": filename,
                    "path": str(target_path),
                    "bytes": len(content),
                    "sha256": digest,
                    "sha256_on_disk": disk_digest,
                    "integrity": digest == disk_digest,
                }
            )
            if item.get("data_type") in ("http_response", "dns_query", "tls_handshake", "host_baseline"):
                raw_text_parts.append(content.decode("utf-8", errors="replace"))

        raw_stdout = "\n\n".join(raw_text_parts)[:MAX_RAW_CHARS]
        result = build_tool_result(
            tool_key=tool.tool_key,
            status=outcome.status,
            summary=outcome.summary,
            tool_version=outcome.tool_version,
            adapter_version=getattr(adapter, "adapter_version", None),
            findings=outcome.findings,
            metrics=outcome.metrics,
            evidence=[
                {k: v for k, v in item.items() if k != "content"} for item in artifacts
            ],
            limitations=outcome.limitations,
            started_at=started_iso,
            finished_at=finished_iso,
            error=outcome.error,
        )
        problems = validate_tool_result(result)
        if problems:
            # 契约不合法不许当成功写回
            run_status = STATUS_FAILED
            outcome.error = (outcome.error or "") + f"（结果契约校验失败：{'；'.join(problems)}）"

        # 被拦截且原因指向"没装/没配置"时，把台账状态降级，避免 READY 与实际不符。
        # 必须在写终态之前降级：外部（前端/测试/巡检）看到 run 已 BLOCKED 时，
        # 台账状态必须已经是降级后的值，否则会出现"已拦截但仍显示 READY"的窗口。
        if run_status == STATUS_BLOCKED and tool is not None:
            lowered = (outcome.error or "").lower()
            # 注意 "未找到" 单独成词：CLI 适配器报的是 "执行节点 PATH 中未找到 nmap"，
            # 只匹配 "未找到可执行文件" 会漏掉真实的未安装场景。
            if any(
                keyword in lowered
                for keyword in ("未安装", "not_installed", "not found", "未找到", "缺少配置")
            ):
                state = tool_state.current_state(tool)
                if state in ("READY", "INSTALLED", "DEGRADED"):
                    try:
                        tool_state.transition(
                            db,
                            tool,
                            "require_config",
                            system=True,
                            reason=f"执行被拦截：{outcome.error}",
                            detail={"run_ref": run.run_ref},
                        )
                    except tool_state.IllegalTransition:
                        pass

        # 先结算预算再写终态：终态一旦可见，外部就可能立刻来查预留与额度，
        # 不能出现"已 SUCCEEDED 还占着预留"的窗口。
        _settle_budget(
            db,
            run,
            actual={
                "runtime_ms": elapsed_ms,
                "output_bytes": sum(int(item.get("bytes") or 0) for item in artifacts),
                "operations": 1,
            },
        )
        _finish(
            db,
            run,
            tool,
            status=run_status,
            error=outcome.error,
            summary=outcome.summary,
            started=started_iso,
            elapsed_ms=elapsed_ms,
            finished=finished_iso,
            result=result,
            artifacts=artifacts,
            command=outcome.command,
            raw_stdout=raw_stdout,
            tool_version=outcome.tool_version,
        )
        if run_status == STATUS_TIMEOUT:
            ec.record_timeout(
                db,
                project_id=run.project_id,
                run_ref=run.run_ref,
                limit_ms=int(deadline_seconds * 1000),
                elapsed_ms=elapsed_ms,
                detail={"tool_key": run.tool_key, "status": "TIMEOUT"},
            )
        if cancel_note:
            ec.finish_cancel_request(
                db, target_kind="tool_run", target_ref=run.run_ref, applied=True, detail=cancel_note
            )
        return run
    finally:
        db.close()


def _settle_budget(db: Session, run: ToolExecutionRuns, *, actual: Dict[str, int]) -> None:
    """按实际用量结算本次运行的预留额度，并把预留记录清空（幂等）。"""
    record = run.budget_reservation if isinstance(run.budget_reservation, dict) else None
    if not record:
        return
    ec.settle_recorded(db, record=record, actual=actual, note=f"tool_run {run.run_ref}")
    run.budget_reservation = None
    db.add(run)
    db.commit()


def finalize_cancelled(
    db: Session,
    run: ToolExecutionRuns,
    *,
    reason: Optional[str] = None,
    actor: Any = None,
    error_suffix: Optional[str] = None,
    status: str = STATUS_CANCELLED,
) -> str:
    """取消收口（由 `execution_control.finalize_cancel` 调用）。

    只做"确实停下来了才改状态"：先把受监督进程全部终止并确认 PID 不再存活，
    再把状态写 CANCELLED；预算预留按已发生时长结算并清空。
    """
    if run.status in (STATUS_SUCCEEDED, STATUS_FAILED, STATUS_BLOCKED):
        raise ec.TargetNotCancellable(
            f"工具运行 {run.run_ref} 已结束（{run.status}），不能标记为取消成功"
        )
    terminated = pc.terminate_target("tool_run", run.run_ref, reason=pc.KILL_CANCEL, note=reason)
    alive = [item for item in terminated if item.get("pid_alive")]
    if alive:
        raise ec.TargetNotCancellable(
            f"工具运行 {run.run_ref} 的进程仍存活，不能报告 CANCELLED：{alive}"
        )
    now = utcnow()
    elapsed_ms = (
        int((now - run.started_at).total_seconds() * 1000) if run.started_at else int((run.duration_ms or 0))
    )
    run.status = status
    run.error = (reason or "执行被取消") + (f"；{error_suffix}" if error_suffix else "")
    run.finished_at = now
    run.duration_ms = max(0, elapsed_ms)
    db.add(run)
    db.commit()
    _settle_budget(db, run, actual={"runtime_ms": max(0, elapsed_ms), "operations": 1})
    return f"工具运行 {run.run_ref} 已取消（终止进程 {len(terminated)} 个，已确认无存活）"


def _finish(
    db: Session,
    run: ToolExecutionRuns,
    tool: Optional[AttackTools],
    *,
    status: str,
    error: Optional[str],
    summary: str,
    started: datetime,
    elapsed_ms: int,
    finished: Optional[datetime] = None,
    result: Optional[Dict[str, Any]] = None,
    artifacts: Optional[List[Dict[str, Any]]] = None,
    command: Optional[List[str]] = None,
    raw_stdout: Optional[str] = None,
    tool_version: Optional[str] = None,
) -> None:
    run.status = status
    run.error = error
    run.started_at = started
    run.finished_at = finished or utcnow()
    run.duration_ms = elapsed_ms
    if result is not None:
        run.result = result
    if artifacts is not None:
        run.artifacts = artifacts
    if command is not None:
        run.command = list(command)
    if raw_stdout is not None:
        run.raw_stdout = raw_stdout
    if tool_version:
        run.tool_version = tool_version
    db.add(run)
    if tool is not None:
        tool.last_error = error
        tool.updated_at = utcnow()
        db.add(tool)
    db.commit()


def wait_for_run(run_ref: str, timeout: float = 30.0) -> Optional[ToolExecutionRuns]:
    """轮询到终态（测试与探针用，不在 API 里调用）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        db = SessionLocal()
        try:
            run = db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run_ref))
            if run is not None and run.status in TERMINAL:
                db.expunge(run)
                return run
        finally:
            db.close()
        time.sleep(0.1)
    return None


def get_run(db: Session, run_ref: str) -> Optional[ToolExecutionRuns]:
    return db.scalar(select(ToolExecutionRuns).where(ToolExecutionRuns.run_ref == run_ref))


def list_runs(
    db: Session,
    *,
    tool_key: Optional[str] = None,
    project_ids: Optional[List[str]] = None,
    limit: int = 100,
) -> List[ToolExecutionRuns]:
    query = select(ToolExecutionRuns).order_by(ToolExecutionRuns.created_at.desc()).limit(max(1, min(limit, 500)))
    if tool_key:
        query = query.where(ToolExecutionRuns.tool_key == tool_key)
    if project_ids is not None:
        if not project_ids:
            return []
        query = query.where(ToolExecutionRuns.project_id.in_(project_ids))
    return list(db.scalars(query).all())


def verify_artifacts(run: ToolExecutionRuns) -> Dict[str, Any]:
    """从磁盘复算产物哈希（真实校验，不做"已校验"假标记）。"""
    items = run.artifacts or []
    if not items:
        return {"total": 0, "verified": 0, "failed": 0, "items": [], "note": "本次执行没有产物"}
    base = _artifact_dir(run.run_ref)
    checked: List[Dict[str, Any]] = []
    verified = 0
    for item in items:
        path = base / str(item.get("file"))
        if not path.exists():
            checked.append({**item, "status": "missing"})
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        ok = digest == item.get("sha256")
        verified += 1 if ok else 0
        checked.append({**item, "recomputed_sha256": digest, "status": "ok" if ok else "mismatch"})
    return {
        "total": len(items),
        "verified": verified,
        "failed": len(items) - verified,
        "items": checked,
    }


def run_to_dict(run: ToolExecutionRuns, *, include_result: bool = True) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "run_ref": run.run_ref,
        "tool_key": run.tool_key,
        "tool_version": run.tool_version,
        "status": run.status,
        "state_at_start": run.state_at_start,
        "project_id": run.project_id,
        "environment_id": run.environment_id,
        "target_id": run.target_id,
        "params": run.params or {},
        "command": run.command or [],
        "exit_code": run.exit_code,
        "duration_ms": run.duration_ms,
        "error": run.error,
        "artifacts": run.artifacts or [],
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "created_at": run.created_at,
        "requested_by": run.requested_by,
    }
    if include_result:
        payload["result"] = run.result
        payload["raw_stdout"] = (run.raw_stdout or "")[:20000]
    return payload


__all__ = [
    "STATUS_BLOCKED",
    "STATUS_CANCELLED",
    "STATUS_FAILED",
    "STATUS_QUEUED",
    "STATUS_RUNNING",
    "STATUS_SUCCEEDED",
    "STATUS_TIMEOUT",
    "TERMINAL",
    "ToolNotReady",
    "ToolRunBlocked",
    "ToolRunError",
    "ToolRunNotFound",
    "enqueue_run",
    "execute_run",
    "finalize_cancelled",
    "get_run",
    "list_runs",
    "precheck",
    "run_to_dict",
    "tool_run_root",
    "verify_artifacts",
    "wait_for_run",
]
