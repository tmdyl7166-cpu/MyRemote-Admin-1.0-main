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
from backend.services import tool_state
from backend.services.tool_adapters import get_adapter
from backend.services.tool_adapters.base import AdapterContext
from backend.services.tool_result import build_tool_result, validate_tool_result

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_SUCCEEDED = "SUCCEEDED"
STATUS_FAILED = "FAILED"
STATUS_BLOCKED = "BLOCKED"
TERMINAL = (STATUS_SUCCEEDED, STATUS_FAILED, STATUS_BLOCKED)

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
) -> AdapterContext:
    environment = db.get(TestEnvironments, run.environment_id) if run.environment_id else None
    target = db.scalar(select(EnvironmentTargets).where(EnvironmentTargets.target_id == run.target_id)) if run.target_id else None
    project = db.get(TestCampaigns, run.project_id) if run.project_id else None
    budget = tool.resource_budget if isinstance(tool.resource_budget, dict) else {}
    max_output = int(budget.get("max_output_bytes") or 262144)
    return AdapterContext(
        environment=environment,
        target=target,
        project=project,
        timeout_seconds=int(tool.timeout_seconds or 120),
        max_output_bytes=max(4096, min(max_output, 4 * 1024 * 1024)),
        params=dict(params or {}),
    )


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
) -> ToolExecutionRuns:
    """落一行 QUEUED 并提交到有界执行池（API 只调这个）。"""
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
    _EXECUTOR.submit(_execute_run_safe, run.id)
    return run


def _execute_run_safe(run_id: str) -> None:
    try:
        execute_run(run_id)
    except Exception:  # noqa: BLE001 - 后台线程不能把异常抛丢
        import logging

        logging.getLogger(__name__).exception("tool run %s crashed", run_id)


def execute_run(run_id: str) -> Optional[ToolExecutionRuns]:
    """真实执行一行 run（供后台线程与测试直接调用）。"""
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
            return run

        ctx = _build_context(tool, run, db, run.params or {})
        try:
            outcome = adapter.run(ctx)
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
            return run

        finished_iso = utcnow()
        elapsed_ms = int((time.monotonic() - started) * 1000)
        status_map = {"executed": STATUS_SUCCEEDED, "failed": STATUS_FAILED, "blocked": STATUS_BLOCKED}
        run_status = status_map.get(outcome.status, STATUS_FAILED)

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
        return run
    finally:
        db.close()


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
    "STATUS_FAILED",
    "STATUS_QUEUED",
    "STATUS_RUNNING",
    "STATUS_SUCCEEDED",
    "TERMINAL",
    "ToolNotReady",
    "ToolRunBlocked",
    "ToolRunError",
    "ToolRunNotFound",
    "enqueue_run",
    "execute_run",
    "get_run",
    "list_runs",
    "precheck",
    "run_to_dict",
    "tool_run_root",
    "verify_artifacts",
    "wait_for_run",
]
