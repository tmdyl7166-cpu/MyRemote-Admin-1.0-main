"""工具能力生命周期（TASK-TOOL-001 / 六阶段统一评估）

不能再让"工具已安装"直接等于"工具可以调用"。平台对每个工具按固定顺序评估六个阶段：

| 阶段 | 字段 stage | 通过状态 | 未通过 / 未评估 |
| --- | --- | --- | --- |
| 1 工具登记 | registration | REGISTERED | UNREGISTERED |
| 2 安装检测 | installation | INSTALLED | NOT_INSTALLED |
| 3 适配检测 | adaptation | ADAPTER_READY | MISSING |
| 4 环境检测 | compatibility | COMPATIBLE | INCOMPATIBLE / NOT_EVALUATED |
| 5 授权检查 | authorization | AUTHORIZED | BLOCKED / NOT_EVALUATED |
| 6 真实执行 | execution | EXECUTED | FAILED / NOT_EXECUTED |

只有 1–5 阶段全部通过（`ready_for_execution = true`），工具才能真正进入任务执行链。

原则：
- 安装检测来自真实探测（`shutil.which` + 版本命令，30s 进程内 TTL 缓存，PATH 变化即失效）；
- 未提供 环境 / 目标 上下文时，阶段 4/5 一律为 ``NOT_EVALUATED``，**不猜、不默认通过**；
- 不写数据库（只读评估）；写回台账状态的入口仍是既有 `POST /api/v1/attack-tools/detect`；
- 不在这里创建任何"每工具执行 API"：执行只走任务执行器 + Runner 注册体系。
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import (
    AttackTools,
    EvidenceRecords,
    ProjectProfiles,
    TaskExecutions,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
)
from backend.services import attack_tools as attack_tools_service
from backend.services.evidence_service import evidence_file_path
from backend.services.runners import get_runner, has_runner
from backend.services.tool_adapters import AdapterContext, get_adapter

STAGES = ("registration", "installation", "adaptation", "compatibility", "authorization", "execution")

STAGE_LABELS = {
    "registration": "工具登记",
    "installation": "安装检测",
    "adaptation": "适配检测",
    "compatibility": "环境检测",
    "authorization": "授权检查",
    "execution": "真实执行",
}

PASS_STATUSES = {
    "registration": {"REGISTERED"},
    "installation": {"INSTALLED"},
    "adaptation": {"ADAPTER_READY"},
    "compatibility": {"COMPATIBLE"},
    "authorization": {"AUTHORIZED"},
    "execution": {"EXECUTED"},
}

INSTALL_CACHE_TTL_SECONDS = 30
_INSTALL_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _stage(stage: str, status: str, detail: str, evidence: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "stage": stage,
        "label": STAGE_LABELS[stage],
        "status": status,
        "passed": status in PASS_STATUSES[stage],
        "detail": detail,
        "evidence": evidence or {},
    }


def _finalize(
    *,
    tool_key: str,
    name: str,
    source: str,
    stages: List[Dict[str, Any]],
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    # 是否"能进入任务执行链"只看阶段 1–5（阶段 6「真实执行」是执行之后的事实记录，不是准入门槛）
    gate_stages = [s for s in stages if s["stage"] != "execution"]
    blocked = next((s for s in gate_stages if not s["passed"]), None)
    execution_stage = next((s for s in stages if s["stage"] == "execution"), None)
    payload: Dict[str, Any] = {
        "tool_key": tool_key,
        "name": name,
        "source": source,  # external = attack_tools 台账 / builtin = test_tools 内置 Runner
        "stages": stages,
        "ready_for_execution": blocked is None,
        "blocked_at": blocked["stage"] if blocked else None,
        "blocker": blocked["detail"] if blocked else None,
        "execution_status": execution_stage["status"] if execution_stage else "NOT_EXECUTED",
        "evaluated_at": utcnow().isoformat(),
    }
    if extra:
        payload.update(extra)
    return payload


# ---------------------------------------------------------------------------
# 安装检测（真实探测 + 短 TTL 缓存；PATH 变化立即失效）
# ---------------------------------------------------------------------------


def clear_install_cache() -> None:
    _INSTALL_CACHE.clear()


def _detect_installation(tool_key: str, adapter, attack_tool: Optional[AttackTools]) -> Dict[str, Any]:
    cache_key = (tool_key, os.environ.get("PATH", ""))
    now = time.monotonic()
    hit = _INSTALL_CACHE.get(cache_key)
    if hit and now - hit[0] < INSTALL_CACHE_TTL_SECONDS:
        return dict(hit[1])

    if adapter is not None:
        raw = adapter.detect_installation()
        result = {
            "status": raw.get("status"),
            "path": raw.get("path"),
            "version": raw.get("version"),
            "probe_command": raw.get("probe_command"),
            "detail": raw.get("detail") or "",
        }
    elif attack_tool is not None:
        raw = attack_tools_service.detect_tool(attack_tool)
        installed = raw.get("status") == "installed"
        result = {
            "status": raw.get("status"),
            "path": raw.get("detected_path"),
            "version": raw.get("detected_version"),
            "probe_command": raw.get("probe_command"),
            "detail": f"已找到可执行文件 {raw.get('detected_path')}" if installed else "执行节点 PATH 中未找到该工具的可执行文件",
        }
    else:
        result = {"status": "not_installed", "path": None, "version": None, "probe_command": None, "detail": "未登记"}

    _INSTALL_CACHE[cache_key] = (now, result)
    return dict(result)


# ---------------------------------------------------------------------------
# 上下文（环境 / 目标 / 项目 / 项目档案 / 最近 SBOM）
# ---------------------------------------------------------------------------


def _latest_sbom_path(db: Session, project: Optional[TestCampaigns]) -> Optional[str]:
    """该项目最近一次 Syft 证据（syft_sbom）的磁盘路径；没有则 None。"""
    if project is None:
        return None
    record = db.scalar(
        select(EvidenceRecords)
        .join(TestTasks, EvidenceRecords.task_id == TestTasks.id)
        .where(TestTasks.campaign_id == project.id, EvidenceRecords.data_type == "syft_sbom")
        .order_by(EvidenceRecords.captured_at.desc())
        .limit(1)
    )
    if record is None:
        return None
    path = evidence_file_path(record)
    return str(path) if path.exists() else None


def _build_context(db: Session, environment=None, target=None) -> AdapterContext:
    project = None
    profile = None
    sbom_path = None
    if environment is not None and getattr(environment, "project_id", None):
        project = db.get(TestCampaigns, environment.project_id)
        profile = db.scalar(select(ProjectProfiles).where(ProjectProfiles.project_id == environment.project_id))
        sbom_path = _latest_sbom_path(db, project)
    return AdapterContext(
        environment=environment,
        target=target,
        project=project,
        project_profile=profile,
        repo_path=None,
        sbom_path=sbom_path,
        timeout_seconds=30,
    )


def _latest_execution(db: Session, runner_key: str) -> Optional[TaskExecutions]:
    return db.scalar(
        select(TaskExecutions)
        .where(TaskExecutions.runner_key == runner_key)
        .order_by(TaskExecutions.created_at.desc())
        .limit(1)
    )


def _execution_stage(db: Session, runner_key: str) -> Dict[str, Any]:
    last = _latest_execution(db, runner_key)
    if last is None:
        return _stage("execution", "NOT_EXECUTED", "尚无通过任务执行链的调用记录")
    ok = (last.status or "") == "executed"
    detail = (
        f"最近一次执行 {last.execution_id}：{last.status}（{_iso(last.finished_at) or _iso(last.created_at)}）"
    )
    return _stage(
        "execution",
        "EXECUTED" if ok else "FAILED",
        detail,
        {"execution_id": last.execution_id, "task_id": last.task_id, "status": last.status},
    )


# ---------------------------------------------------------------------------
# 外部工具（attack_tools 台账）
# ---------------------------------------------------------------------------


def _evaluate_external(
    db: Session,
    tool: AttackTools,
    *,
    environment: Optional[TestEnvironments] = None,
    target: Any = None,
) -> Dict[str, Any]:
    adapter = get_adapter(tool.tool_key)
    stages: List[Dict[str, Any]] = []

    # 1) 工具登记
    stages.append(
        _stage(
            "registration",
            "REGISTERED",
            f"已登记到工具台账（分组：{attack_tools_service.GROUP_LABELS.get(tool.group_key, tool.group_key)}）",
            {
                "group_key": tool.group_key,
                "exec_mode": tool.exec_mode,
                "ledger_status": tool.status,
                "last_probe_at": _iso(tool.last_probe_at),
            },
        )
    )

    # 2) 安装检测（真实探测）
    install = _detect_installation(tool.tool_key, adapter, tool)
    installed = install["status"] == "installed"
    stages.append(
        _stage(
            "installation",
            "INSTALLED" if installed else "NOT_INSTALLED",
            install["detail"]
            or (f"已找到可执行文件 {install['path']}" if installed else "执行节点未检测到该工具"),
            {
                "detected_path": install.get("path"),
                "detected_version": install.get("version"),
                "probe_command": install.get("probe_command"),
            },
        )
    )

    # 3) 适配检测
    if adapter is not None:
        stages.append(
            _stage(
                "adaptation",
                "ADAPTER_READY",
                f"适配器 {adapter.tool_key} v{adapter.adapter_version}（{adapter.kind}），支持：{', '.join(adapter.capabilities) or '-'}",
                {
                    "adapter_version": adapter.adapter_version,
                    "kind": adapter.kind,
                    "capabilities": list(adapter.capabilities),
                    "limitations": list(adapter.limitations),
                },
            )
        )
    else:
        stages.append(
            _stage("adaptation", "MISSING", "平台尚无该工具的调用适配器（只登记了台账，不能进入任务执行链）")
        )

    # 4) 环境检测 / 5) 授权检查（需要上下文）
    if environment is None and target is None:
        stages.append(_stage("compatibility", "NOT_EVALUATED", "未提供环境/目标上下文（?environment_id=&target_id=）"))
        stages.append(_stage("authorization", "NOT_EVALUATED", "未提供环境/目标上下文（?environment_id=&target_id=）"))
    elif adapter is None:
        stages.append(_stage("compatibility", "INCOMPATIBLE", "无调用适配器，无法判定兼容性"))
        stages.append(_stage("authorization", "BLOCKED", "无调用适配器，无法进入执行链"))
    else:
        ctx = _build_context(db, environment, target)
        compat = adapter.compatibility(ctx)
        stages.append(
            _stage(
                "compatibility",
                "COMPATIBLE" if compat.ok else "INCOMPATIBLE",
                "环境、目标与适配器要求匹配" if compat.ok else "；".join(compat.reasons),
                compat.details,
            )
        )
        authz = adapter.authorization(ctx)
        stages.append(
            _stage(
                "authorization",
                "AUTHORIZED" if authz.ok else "BLOCKED",
                "项目与环境授权有效" if authz.ok else "；".join(authz.reasons),
                authz.details,
            )
        )

    # 6) 真实执行
    stages.append(_execution_stage(db, tool.tool_key))

    return _finalize(
        tool_key=tool.tool_key,
        name=tool.name,
        source="external",
        stages=stages,
        extra={
            "group_key": tool.group_key,
            "group_label": attack_tools_service.GROUP_LABELS.get(tool.group_key, tool.group_key),
            "exec_mode": tool.exec_mode,
            "adapter_version": adapter.adapter_version if adapter else None,
        },
    )


# ---------------------------------------------------------------------------
# 内置受限 Runner（test_tools 注册表）
# ---------------------------------------------------------------------------


def _evaluate_builtin(
    db: Session,
    tool: TestTools,
    *,
    environment: Optional[TestEnvironments] = None,
    target: Any = None,
) -> Dict[str, Any]:
    stages: List[Dict[str, Any]] = []
    runner = get_runner(tool.plugin_key) if has_runner(tool.plugin_key) else None
    metadata = runner.metadata if runner is not None else None

    # 1) 工具登记
    stages.append(
        _stage(
            "registration",
            "REGISTERED",
            f"已登记到测试工具注册表（{tool.tool_id}）",
            {"tool_id": tool.tool_id, "category": tool.category, "enabled": bool(tool.enabled), "execution_status": tool.execution_status},
        )
    )

    # 2) 安装检测：内置 Runner 随平台发布，在服务进程内执行
    stages.append(
        _stage(
            "installation",
            "INSTALLED",
            "内置受限 Runner 随平台代码发布，在服务进程内执行（python-restricted-http）",
            {"runtime": "python-restricted-http"},
        )
    )

    # 3) 适配检测
    if metadata is not None:
        stages.append(
            _stage(
                "adaptation",
                "ADAPTER_READY",
                f"内置 Runner {metadata.runner_key} v{metadata.version}（{metadata.name}）",
                {
                    "runner_key": metadata.runner_key,
                    "runner_version": metadata.version,
                    "category": metadata.category,
                    "runtime": "python-restricted-http",
                },
            )
        )
    else:
        stages.append(_stage("adaptation", "MISSING", "平台代码中未找到对应的执行器插件"))

    # 4) 环境检测 / 5) 授权检查
    if environment is None:
        stages.append(_stage("compatibility", "NOT_EVALUATED", "未提供环境/目标上下文（?environment_id=&target_id=）"))
        stages.append(_stage("authorization", "NOT_EVALUATED", "未提供环境/目标上下文（?environment_id=&target_id=）"))
    else:
        from backend.services.policy_engine import _tool_environment_requirements_check
        from backend.services.tool_adapters.base import (
            authorization_gate,
            environment_isolation_reasons,
            target_scope_reasons,
        )

        reasons: List[str] = []
        reasons.extend(environment_isolation_reasons(environment))
        if target is not None:
            reasons.extend(target_scope_reasons(environment, target))
        req_check = _tool_environment_requirements_check(tool, environment, target)
        if not req_check.passed:
            reasons.append(req_check.detail)
        stages.append(
            _stage(
                "compatibility",
                "COMPATIBLE" if not reasons else "INCOMPATIBLE",
                "环境与内置 Runner 要求匹配" if not reasons else "；".join(reasons),
                {"requirements_check": req_check.detail},
            )
        )

        project = db.get(TestCampaigns, environment.project_id) if environment.project_id else None
        authz = authorization_gate(environment, project)
        authz_reasons = list(authz.reasons)
        if not (tool.enabled and tool.execution_status == "available" and has_runner(tool.plugin_key)):
            authz_reasons.append("工具未启用、执行状态不是 available，或执行器不可用")
        stages.append(
            _stage(
                "authorization",
                "AUTHORIZED" if not authz_reasons else "BLOCKED",
                "项目与环境授权有效，工具已启用" if not authz_reasons else "；".join(authz_reasons),
                authz.details,
            )
        )

    # 6) 真实执行
    stages.append(_execution_stage(db, tool.plugin_key))

    return _finalize(
        tool_key=tool.plugin_key,
        name=tool.name,
        source="builtin",
        stages=stages,
        extra={
            "tool_id": tool.tool_id,
            "category": tool.category,
            "enabled": bool(tool.enabled),
            # 注意：不要用工具目录行的 execution_status 覆盖阶段 6 计算出的执行状态
            "registry_status": tool.execution_status,
            "adapter_version": metadata.version if metadata else None,
        },
    )


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------


def evaluate_tool(
    db: Session,
    tool_key: str,
    *,
    environment: Optional[TestEnvironments] = None,
    target: Any = None,
) -> Optional[Dict[str, Any]]:
    """评估单个工具的六阶段生命周期；未知 tool_key 返回 None。"""
    key = (tool_key or "").strip()
    if not key:
        return None
    attack = db.scalar(select(AttackTools).where(AttackTools.tool_key == key))
    if attack is not None:
        return _evaluate_external(db, attack, environment=environment, target=target)
    builtin = db.scalar(
        select(TestTools).where(
            (TestTools.plugin_key == key) | (TestTools.tool_id == key) | (TestTools.id == key)
        )
    )
    if builtin is not None:
        return _evaluate_builtin(db, builtin, environment=environment, target=target)
    return None


def list_lifecycles(db: Session) -> Dict[str, Any]:
    """全量工具生命周期（不带环境/目标上下文：阶段 4/5 为 NOT_EVALUATED）。"""
    items: List[Dict[str, Any]] = []
    attack_rows = list(
        db.scalars(
            select(AttackTools).order_by(AttackTools.group_key.asc(), AttackTools.tool_key.asc())
        ).all()
    )
    for tool in attack_rows:
        items.append(_evaluate_external(db, tool))
    builtin_rows = list(db.scalars(select(TestTools).order_by(TestTools.tool_id.asc())).all())
    for tool in builtin_rows:
        items.append(_evaluate_builtin(db, tool))

    def _count(stage: str, passed_status: str) -> int:
        total = 0
        for item in items:
            st = next((s for s in item["stages"] if s["stage"] == stage), None)
            if st is not None and st["status"] == passed_status:
                total += 1
        return total

    counts = {
        "total": len(items),
        "external": len(attack_rows),
        "builtin": len(builtin_rows),
        "registered": _count("registration", "REGISTERED"),
        "installed": _count("installation", "INSTALLED"),
        "adapter_ready": _count("adaptation", "ADAPTER_READY"),
        "ready_for_execution": sum(1 for item in items if item["ready_for_execution"]),
        "waiting_for_context": sum(
            1 for item in items if item["blocked_at"] in ("compatibility", "authorization")
        ),
    }
    return {"total": len(items), "counts": counts, "items": items, "evaluated_at": utcnow().isoformat()}