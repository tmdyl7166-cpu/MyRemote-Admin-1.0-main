"""AI Red Team - 任务执行编排服务

执行前强制通过 Policy Engine（execute 阶段），记录统一事件与实际执行历史，
并将 Runner 产生的原始输出写入防覆盖证据存储并立即复核 SHA-256。
"""

import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import (
    AttackScenarios,
    EnvironmentTargets,
    EvidenceRecords,
    TaskEvents,
    TaskExecutions,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    TestTools,
)
from backend.services.environment_service import check_target_pinning, target_base_url
from backend.services.events import record_task_event, utcnow
from backend.services.evidence_service import store_evidence, verify_evidence_record
from backend.services.findings import record_findings
from backend.services.policy_engine import PolicyResult, evaluate_task_policy
from backend.services.steps import (
    STEP_BLOCKED,
    STEP_EXECUTED,
    STEP_FAILED,
    finish_step,
    start_step,
)
from backend.services.runners import (
    RunnerBlocked,
    RunnerContext,
    RunnerResult,
    get_runner,
)
from backend.services.tool_result import (
    build_tool_result,
    extract_findings,
    extract_limitations,
    extract_metrics,
)

EXECUTABLE_TASK_STATUS = "APPROVED"
# Phase 1.4：后台执行时任务会先进入 QUEUED/RUNNING，再交给执行器
EXECUTABLE_TASK_STATUSES = {"APPROVED", "QUEUED", "RUNNING"}


class PolicyDenied(Exception):
    def __init__(self, result: PolicyResult):
        self.result = result
        super().__init__("; ".join(result.reasons) or "策略拒绝执行")


class InvalidTaskState(Exception):
    pass


def _limits(tool: TestTools, meta) -> Dict[str, int]:
    limits = tool.resource_limits if isinstance(tool.resource_limits, dict) else {}
    max_requests = int(limits.get("max_requests") or meta.default_max_requests)
    max_file_bytes = int(limits.get("max_file_bytes") or meta.default_max_file_bytes)
    timeout = int(tool.timeout_seconds or settings.EXECUTION_REQUEST_TIMEOUT)
    timeout = max(1, min(timeout, settings.EXECUTION_REQUEST_TIMEOUT, settings.EXECUTION_MAX_TIMEOUT))
    return {
        "max_requests": max(1, min(max_requests, settings.EXECUTION_MAX_REQUESTS)),
        "max_file_bytes": max(256, min(max_file_bytes, settings.EXECUTION_MAX_FILE_BYTES)),
        "timeout_seconds": timeout,
    }


def _response_limit(tool: TestTools) -> int:
    """计算单次响应大小限制：工具可收紧，但不能突破系统硬上限。"""
    limits = tool.resource_limits if isinstance(tool.resource_limits, dict) else {}
    try:
        requested = int(limits.get("max_response_bytes") or settings.EXECUTION_MAX_RESPONSE_BYTES)
    except (TypeError, ValueError):
        requested = settings.EXECUTION_MAX_RESPONSE_BYTES
    return max(1, min(requested, settings.EXECUTION_MAX_RESPONSE_BYTES))


def _preflight_block_reason(env: TestEnvironments, target: EnvironmentTargets) -> Optional[str]:
    """执行前纵深校验：隔离验证证据必须存在且有效，目标固定解析地址不得漂移。"""
    evidence = env.isolation_evidence if isinstance(env.isolation_evidence, dict) else None
    if not env.isolation_verified or not evidence or evidence.get("passed") is not True:
        return "环境缺少有效的隔离验证证据（需重新执行环境检查）"
    pinned_ok, pinned_detail, _ = check_target_pinning(target, env.network_cidr)
    if not pinned_ok:
        return f"目标固定解析地址校验失败: {pinned_detail}"
    return None


def execute_task(db: Session, task: TestTasks, user) -> TaskExecutions:
    """执行已批准任务；策略拒绝抛 PolicyDenied，状态非法抛 InvalidTaskState。"""
    if task.status not in EXECUTABLE_TASK_STATUSES:
        raise InvalidTaskState(
            f"任务状态 {task.status} 不允许执行（需 APPROVED，后台执行允许 QUEUED/RUNNING）"
        )

    policy_step = start_step(db, task=task, step_no=1, name="政策与授权校验")
    policy = evaluate_task_policy(db, user, task, "execute", commit=True)
    if not policy.allowed:
        reasons = list(policy.reasons) or ["策略拒绝执行"]
        finish_step(db, step=policy_step, status=STEP_BLOCKED, error="; ".join(reasons))
        record_task_event(
            db,
            task_id=task.task_id,
            campaign_id=task.campaign_id,
            event_type="policy_denied",
            status="BLOCKED",
            action="policy_denied",
            source="executor",
            message="; ".join(reasons),
            payload={
                "stage": "execute",
                "policy_evaluation_id": policy.evaluation_id,
                "decision": policy.decision,
                "reasons": reasons,
                "checks": [c.to_dict() for c in policy.checks],
            },
        )
        db.commit()
        raise PolicyDenied(policy)

    finish_step(
        db,
        step=policy_step,
        status=STEP_EXECUTED,
        log_ref=f"policy_evaluation_id={policy.evaluation_id}",
        message=f"步骤 1 · 政策与授权校验通过（{policy.decision}）",
    )

    env = db.get(TestEnvironments, task.environment_id) if task.environment_id else None
    scenario = db.get(AttackScenarios, task.scenario_id) if task.scenario_id else None
    tool = db.get(TestTools, task.tool_id) if task.tool_id else None
    target = None
    if env is not None and task.target:
        target = (
            db.query(EnvironmentTargets)
            .filter(EnvironmentTargets.target_id == task.target, EnvironmentTargets.environment_id == env.id)
            .first()
        )
    if not (env and scenario and tool and target):
        raise InvalidTaskState("任务关联的环境 / 场景 / 工具 / 目标记录缺失")

    runner = get_runner(tool.plugin_key)
    if runner is None:
        raise InvalidTaskState(f"未找到执行器插件: {tool.plugin_key}")

    now = utcnow()
    # 统一工具结果契约（tool-result/1.0）的 started_at：默认取执行记录创建时间，
    # 真正调用 runner 前会更新为实际开始时间
    tool_started_at = now
    attempt_number = (
        db.query(func.count(TaskExecutions.id)).filter(TaskExecutions.task_id == task.id).scalar() or 0
    ) + 1
    execution = TaskExecutions(
        id=str(uuid.uuid4()),
        execution_id=f"EXE-{uuid.uuid4().hex[:12].upper()}",
        task_id=task.id,
        runner_key=tool.plugin_key,
        status="running",
        attempt_number=attempt_number,
        started_at=now,
        created_at=now,
    )
    db.add(execution)
    policy_step.execution_id = execution.execution_id
    db.add(policy_step)

    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type="execution_attempt",
        status="ATTEMPTED",
        action="run_runner",
        source="executor",
        message=f"尝试执行 {scenario.scenario_id} / {tool.tool_id} -> {target_base_url(target)}",
        payload={
            "execution_id": execution.execution_id,
            "attempt_number": attempt_number,
            "runner_key": tool.plugin_key,
            "target_id": target.target_id,
            "policy_evaluation_id": policy.evaluation_id,
        },
    )
    task.status = "ATTEMPTED"
    task.started_at = task.started_at or now
    task.updated_at = now
    db.commit()

    limits = _limits(tool, runner.metadata)
    ctx = RunnerContext(
        task=task,
        environment=env,
        target=target,
        scenario=scenario,
        tool=tool,
        operator_id=getattr(user, "id", "unknown"),
        timeout_seconds=limits["timeout_seconds"],
        max_requests=limits["max_requests"],
        max_file_bytes=limits["max_file_bytes"],
        max_response_bytes=_response_limit(tool),
    )

    preflight_step = start_step(
        db,
        task=task,
        step_no=2,
        name="执行前纵深校验",
        execution_id=execution.execution_id,
        message="步骤 2 · 校验隔离证据与目标固定解析地址",
    )
    block_reason = _preflight_block_reason(env, target)
    if block_reason:
        finish_step(db, step=preflight_step, status=STEP_BLOCKED, error=block_reason)
        result = RunnerResult(
            status="blocked",
            summary=f"执行前纵深校验拦截: {block_reason}",
            error=block_reason,
            cleanup={"status": "completed", "actions": ["执行前纵深校验拦截，未发起请求"]},
        )
    else:
        finish_step(
            db,
            step=preflight_step,
            status=STEP_EXECUTED,
            log_ref=f"isolation_verified_at={env.isolation_verified_at.isoformat() if env.isolation_verified_at else None}",
        )
        runner_step = start_step(
            db,
            task=task,
            step_no=3,
            name=f"Runner 执行（{tool.plugin_key}）",
            execution_id=execution.execution_id,
            message=f"步骤 3 · 调用执行器 {tool.plugin_key} → {target_base_url(target)}",
        )
        try:
            tool_started_at = utcnow()
            result = runner.run(ctx)
        except RunnerBlocked as exc:
            result = RunnerResult(
                status="blocked",
                summary=f"执行被拦截: {exc}",
                error=str(exc),
                cleanup=getattr(runner, "last_cleanup", None) or {"status": "unknown", "actions": []},
            )
        except Exception as exc:  # noqa: BLE001
            result = RunnerResult(
                status="failed",
                summary=f"执行异常: {exc.__class__.__name__}: {exc}",
                error=f"{exc.__class__.__name__}: {exc}",
                cleanup=getattr(runner, "last_cleanup", None) or {"status": "unknown", "actions": []},
            )
        runner_step_status = {
            "executed": STEP_EXECUTED,
            "blocked": STEP_BLOCKED,
        }.get(result.status, STEP_FAILED)
        finish_step(
            db,
            step=runner_step,
            status=runner_step_status,
            error=result.error,
            message=f"步骤 3 · Runner 执行结束 → {result.status}",
        )

    finished_at = utcnow()
    evidence_ids: List[str] = []
    evidence_meta: List[Dict[str, Any]] = []
    evidence_errors: List[str] = []
    evidence_step = start_step(
        db,
        task=task,
        step_no=4,
        name="证据归档与完整性复核",
        execution_id=execution.execution_id,
        message="步骤 4 · 保存原始证据并复核 SHA-256",
    )
    for item in (result.evidence or []):
        try:
            with db.begin_nested():
                record = store_evidence(
                    db,
                    task=task,
                    content=item.content,
                    data_type=item.data_type,
                    source=item.source,
                    captured_by=getattr(user, "username", None) or str(getattr(user, "id", "unknown")),
                    execution_id=execution.execution_id,
                    marker_id=item.marker_id,
                    access_status=item.access_status,
                    transfer_status=item.transfer_status,
                    received_at=item.received_at,
                )
                db.flush()
                verification = verify_evidence_record(record)
                record.hash_verification_status = verification["status"]
                ev_id = record.evidence_id
                ev_data_type = record.data_type
                ev_hash = record.file_hash
                ev_status = record.hash_verification_status
            evidence_ids.append(ev_id)
            evidence_meta.append({
                "evidence_id": ev_id,
                "data_type": ev_data_type,
                "file_hash": ev_hash,
                "hash_verification_status": ev_status,
            })
            if ev_status != "verified":
                evidence_errors.append(
                    f"证据 {ev_id} 完整性复核未通过: {verification['status']} ({verification['detail']})"
                )
        except Exception as exc:  # noqa: BLE001
            evidence_errors.append(
                f"证据保存失败（{getattr(item, 'data_type', 'unknown')}）: "
                f"{exc.__class__.__name__}: {exc}"
            )

    # 证据保存 / 复核失败不能被静默忽略：将本次执行降级为 failed 并保留错误
    if evidence_errors:
        if result.status == "executed":
            result.status = "failed"
            result.summary = f"证据保存或复核失败：{result.summary}"
        combined = "; ".join(evidence_errors)
        result.error = f"{result.error}; {combined}" if result.error else combined

    finish_step(
        db,
        step=evidence_step,
        status=STEP_FAILED if evidence_errors else STEP_EXECUTED,
        error="; ".join(evidence_errors) if evidence_errors else None,
        log_ref=f"evidence_count={len(evidence_ids)}",
        message=f"步骤 4 · 证据归档结束 → {len(evidence_ids)} 条证据",
    )

    output = dict(result.output or {})
    output["cleanup"] = getattr(result, "cleanup", None) or {}
    output["policy_evaluation_id"] = policy.evaluation_id
    output["task_id"] = task.task_id
    output["environment_id"] = env.environment_id
    output["target_id"] = target.target_id
    output["runner_key"] = tool.plugin_key
    output["evidence_errors"] = evidence_errors
    env_evidence = env.isolation_evidence if isinstance(env.isolation_evidence, dict) else {}
    output["isolation"] = {
        "execution_node": env_evidence.get("execution_node"),
        "isolation_verified_at": env.isolation_verified_at.isoformat() if env.isolation_verified_at else None,
        "target_verified_ips": list(target.verified_ips or []),
        "target_verified_at": target.verified_at.isoformat() if target.verified_at else None,
    }
    output["evidence"] = evidence_meta

    # 统一工具结果契约（tool-result/1.0）：旧键全部保留，这里只新增 tool_result，
    # 让内置 Runner 与外部工具适配器的结果可以被同一套报告 / 详情页消费。
    output["tool_result"] = build_tool_result(
        tool_key=tool.plugin_key,
        tool_version=getattr(tool, "version", None),
        adapter_version=None,
        status=result.status,
        summary=result.summary,
        findings=extract_findings(result.output),
        metrics=extract_metrics(result.output),
        evidence=evidence_meta,
        limitations=extract_limitations(result.output) + [
            "内置受限 Runner 只做单目标、有限次数的只读请求；结论不能外推到未检查的目标或未检查的路径"
        ],
        started_at=tool_started_at,
        finished_at=finished_at,
        error=result.error,
    )

    # 统一发现项（0028 / TASK-FIND-001）：只把执行结果里**真实存在**的 findings 落库。
    # 项目归属来自任务所属项目；写库失败不静默——原因进 output 与执行事件 payload。
    finding_result = record_findings(
        db,
        project=db.get(TestCampaigns, task.campaign_id) if task.campaign_id else None,
        tool_key=tool.plugin_key,
        raw_findings=output["tool_result"].get("findings") or [],
        task=task,
        execution_id=execution.execution_id,
        environment=env,
        target_id=target.target_id,
        tool_version=getattr(tool, "version", None),
        evidence_ids=evidence_ids,
        actor=user,
    )
    output["findings_persisted"] = finding_result

    execution.status = result.status
    execution.finished_at = finished_at
    execution.output_summary = result.summary
    execution.output = output
    execution.error = result.error
    db.add(execution)

    final_task_status = {"executed": "EXECUTED", "failed": "FAILED", "blocked": "BLOCKED"}.get(result.status, "FAILED")
    task.status = final_task_status
    task.completed_at = finished_at
    task.updated_at = finished_at
    task.policy_decision = policy.decision
    db.add(task)

    if result.status == "executed":
        event_type, event_status = "execution_completed", "EXECUTED"
    elif result.status == "blocked":
        event_type, event_status = "execution_blocked", "BLOCKED"
    else:
        event_type, event_status = "execution_failed", "FAILED"
    record_task_event(
        db,
        task_id=task.task_id,
        campaign_id=task.campaign_id,
        event_type=event_type,
        status=event_status,
        action="runner_executed" if result.status == "executed" else "runner_failed",
        source="executor",
        message=result.summary,
        payload={
            "execution_id": execution.execution_id,
            "runner_key": tool.plugin_key,
            "target_id": target.target_id,
            "error": result.error,
            "evidence_ids": evidence_ids,
            "evidence_errors": evidence_errors,
            "finding_ids": [item["finding_id"] for item in finding_result["persisted"]],
            "finding_errors": finding_result["errors"],
            "finding_skip_reason": finding_result["skipped_reason"],
            "isolation_evidence_passed": bool(env_evidence.get("passed")),
            "isolation_verified_at": output["isolation"]["isolation_verified_at"],
            "target_verified_ips": output["isolation"]["target_verified_ips"],
        },
        evidence_ids=evidence_ids,
    )
    db.commit()
    return execution


def execution_to_dict(execution: TaskExecutions) -> Dict[str, Any]:
    return {
        "id": execution.id,
        "execution_id": execution.execution_id,
        "task_id": execution.task_id,
        "runner_key": execution.runner_key,
        "status": execution.status,
        "attempt_number": execution.attempt_number,
        "started_at": execution.started_at,
        "finished_at": execution.finished_at,
        "output_summary": execution.output_summary,
        "output": execution.output or {},
        "error": execution.error,
        "created_at": execution.created_at,
    }
