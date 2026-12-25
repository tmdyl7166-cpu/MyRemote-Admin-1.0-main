"""统一发现项服务（TASK-FIND-001 / 迁移 0028）

职责：把"一次执行里的 findings JSON"变成**可去重、可追踪、可处置**的业务对象。

三条硬约束（都由本模块保证，不由调用方自觉）：

1. **必须有项目归属**：`findings.project_id` NOT NULL。任务没有关联项目时，
   不写库，并把原因作为限制返回给调用方（不静默丢弃）。
2. **项目内去重**：`fingerprint = sha256(project_id|tool_key|kind|subject)`，
   同一项目同一工具同一对象同一类型只保留一行，重复出现只累加 `occurrences`
   与 `last_seen_at`，并追加 `reproduced` 事件。
3. **状态只能按白名单流转**：`ALLOWED_TRANSITIONS`，非法流转直接抛
   `InvalidTransition`，不允许前端随便写一个 status 就落库。

与执行状态的关系：执行 `failed` / `blocked` **不产生**发现项；只有执行结果里
真实存在的 findings 才会入库。反过来，发现项状态变化不修改执行记录。
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import FindingEvents, Findings, TestCampaigns, TestEnvironments, TestTasks, Users
from backend.services.tool_result import normalize_finding, normalize_severity

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")

STATUS_VALUES = ("open", "triaged", "accepted", "fixed", "verified", "ignored", "false_positive")

#: 仍被视为"未关闭"的状态
OPEN_STATUSES = ("open", "triaged", "accepted")

STATUS_LABELS = {
    "open": "待确认",
    "triaged": "已确认",
    "accepted": "已接受风险",
    "fixed": "已修复待复测",
    "verified": "复测通过",
    "ignored": "已忽略",
    "false_positive": "误报",
}

ALLOWED_TRANSITIONS: Dict[str, Tuple[str, ...]] = {
    "open": ("triaged", "accepted", "fixed", "ignored", "false_positive"),
    "triaged": ("accepted", "fixed", "ignored", "false_positive", "open"),
    "accepted": ("triaged", "fixed", "ignored"),
    "fixed": ("verified", "open"),
    "verified": ("open",),
    "ignored": ("open",),
    "false_positive": ("open",),
}

MAX_TITLE = 200
MAX_SUBJECT = 300
MAX_DETAIL = 4000
MAX_RECOMMENDATION = 2000
MAX_EVIDENCE_REFS = 20

EVENT_CREATED = "created"
EVENT_REPRODUCED = "reproduced"
EVENT_STATUS_CHANGED = "status_changed"
EVENT_ASSIGNED = "assigned"
EVENT_EVIDENCE_LINKED = "evidence_linked"


class InvalidTransition(ValueError):
    """发现项状态流转不在白名单内。"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _clip(value: Any, limit: int) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:limit]


def compute_fingerprint(project_id: str, tool_key: str, kind: str, subject: str) -> str:
    """项目内去重指纹：同项目 + 同工具 + 同类型 + 同对象 = 同一条发现项。"""
    raw = "|".join(
        (
            str(project_id or "").strip(),
            str(tool_key or "").strip().lower(),
            str(kind or "").strip().lower(),
            str(subject or "").strip().lower(),
        )
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def subject_of(finding: Dict[str, Any]) -> str:
    """取发现项"对象"：优先具体地址/对象字段，最后退回摘要。"""
    for key in ("subject", "endpoint", "url", "path", "target", "host", "package", "name"):
        value = finding.get(key)
        if value:
            return str(value).strip()[:MAX_SUBJECT]
    return str(finding.get("summary") or finding.get("kind") or "unknown").strip()[:MAX_SUBJECT]


def _should_persist(finding: Dict[str, Any]) -> bool:
    """通过的内置检查（passed=True 且 info）只算指标，不算发现项，避免刷条目。"""
    if finding.get("passed") is True and normalize_severity(finding.get("severity")) == "info":
        return False
    return True


def _merge_evidence(existing: Optional[Sequence[str]], incoming: Iterable[str]) -> List[str]:
    merged: List[str] = []
    for item in list(existing or []) + [str(i) for i in incoming]:
        if item and item not in merged:
            merged.append(item)
        if len(merged) >= MAX_EVIDENCE_REFS:
            break
    return merged


def _add_event(
    db: Session,
    *,
    finding: Findings,
    event_type: str,
    from_status: Optional[str] = None,
    to_status: Optional[str] = None,
    actor: Optional[Users] = None,
    note: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> FindingEvents:
    event = FindingEvents(
        id=str(uuid.uuid4()),
        finding_pk=finding.id,
        event_id=f"FHE-{uuid.uuid4().hex[:12].upper()}",
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        actor_id=getattr(actor, "id", None),
        actor_name=_clip(getattr(actor, "username", None), 64),
        note=_clip(note, 2000),
        payload=payload or {},
        created_at=utcnow(),
    )
    db.add(event)
    return event


def record_findings(
    db: Session,
    *,
    project: Optional[TestCampaigns],
    tool_key: str,
    raw_findings: Sequence[Any],
    task: Optional[TestTasks] = None,
    execution_id: Optional[str] = None,
    environment: Optional[TestEnvironments] = None,
    target_id: Optional[str] = None,
    tool_version: Optional[str] = None,
    evidence_ids: Optional[Sequence[str]] = None,
    actor: Optional[Users] = None,
) -> Dict[str, Any]:
    """把一次执行的 findings 落库（去重 + 事件），返回统计与失败原因。

    返回结构::

        {
          "persisted": [{"finding_id": "...", "fingerprint": "...", "status": "created|reproduced"}],
          "skipped_checks": 2,
          "errors": ["..."],
          "skipped_reason": None | "任务未关联项目，发现项未入库",
        }
    """
    result: Dict[str, Any] = {
        "persisted": [],
        "skipped_checks": 0,
        "errors": [],
        "skipped_reason": None,
    }
    if not raw_findings:
        return result
    if project is None or not getattr(project, "id", None):
        result["skipped_reason"] = "任务未关联项目，发现项未入库（发现项必须有项目归属）"
        return result

    project_id = project.id
    env_id = getattr(environment, "id", None) if environment is not None else None
    now = utcnow()
    incoming_evidence = [str(item) for item in (evidence_ids or []) if item]

    for raw in raw_findings:
        normalized = normalize_finding(raw)
        if not _should_persist(normalized):
            result["skipped_checks"] += 1
            continue

        kind = _clip(normalized.get("kind") or "finding", 64) or "finding"
        subject = subject_of(normalized)
        fingerprint = compute_fingerprint(project_id, tool_key, kind, subject)
        title = _clip(normalized.get("summary") or normalized.get("title"), MAX_TITLE) or kind
        severity = normalize_severity(normalized.get("severity"))
        detail = _clip(normalized.get("detail"), MAX_DETAIL)
        recommendation = _clip(
            normalized.get("recommendation") or normalized.get("remediation") or normalized.get("fix"),
            MAX_RECOMMENDATION,
        )

        try:
            with db.begin_nested():
                existing = db.scalar(select(Findings).where(Findings.fingerprint == fingerprint))
                if existing is None:
                    finding = Findings(
                        id=str(uuid.uuid4()),
                        finding_id=f"FIND-{uuid.uuid4().hex[:12].upper()}",
                        project_id=project_id,
                        environment_id=env_id,
                        target_id=_clip(target_id, 64),
                        task_id=getattr(task, "id", None),
                        execution_id=_clip(execution_id, 50),
                        tool_key=_clip(tool_key, 64) or "unknown",
                        tool_version=_clip(tool_version, 64),
                        fingerprint=fingerprint,
                        kind=kind,
                        title=title,
                        severity=severity,
                        status="open",
                        subject=subject,
                        detail=detail,
                        recommendation=recommendation,
                        occurrences=1,
                        first_seen_at=now,
                        last_seen_at=now,
                        evidence_ids=_merge_evidence([], incoming_evidence),
                        source="execution",
                        created_at=now,
                        updated_at=now,
                    )
                    db.add(finding)
                    db.flush()
                    _add_event(
                        db,
                        finding=finding,
                        event_type=EVENT_CREATED,
                        to_status="open",
                        actor=actor,
                        note=f"由 {tool_key} 执行结果创建（{execution_id or '无执行编号'}）",
                        payload={
                            "execution_id": execution_id,
                            "task_id": getattr(task, "task_id", None),
                            "tool_key": tool_key,
                            "severity": severity,
                        },
                    )
                    result["persisted"].append(
                        {"finding_id": finding.finding_id, "fingerprint": fingerprint, "status": "created"}
                    )
                else:
                    from_status = existing.status
                    existing.occurrences = int(existing.occurrences or 0) + 1
                    existing.last_seen_at = now
                    existing.updated_at = now
                    existing.execution_id = _clip(execution_id, 50) or existing.execution_id
                    existing.target_id = existing.target_id or _clip(target_id, 64)
                    if detail:
                        existing.detail = detail
                    if recommendation:
                        existing.recommendation = recommendation
                    # 严重级别只允许"变高"，不允许被一次更宽松的解析降级
                    if SEVERITY_ORDER.index(severity) < SEVERITY_ORDER.index(existing.severity):
                        existing.severity = severity
                    existing.evidence_ids = _merge_evidence(existing.evidence_ids, incoming_evidence)
                    _add_event(
                        db,
                        finding=existing,
                        event_type=EVENT_REPRODUCED,
                        from_status=from_status,
                        to_status=from_status,
                        actor=actor,
                        note=f"再次出现（{execution_id or '无执行编号'}），累计 {existing.occurrences} 次",
                        payload={"execution_id": execution_id, "occurrences": existing.occurrences},
                    )
                    if from_status in ("fixed", "verified"):
                        existing.status = "open"
                        existing.resolved_at = None
                        existing.verified_at = None
                        _add_event(
                            db,
                            finding=existing,
                            event_type=EVENT_STATUS_CHANGED,
                            from_status=from_status,
                            to_status="open",
                            actor=actor,
                            note="复现导致重新打开",
                        )
                    result["persisted"].append(
                        {"finding_id": existing.finding_id, "fingerprint": fingerprint, "status": "reproduced"}
                    )
        except Exception as exc:  # noqa: BLE001 - 单条失败不能拖垮整次执行
            result["errors"].append(f"{kind}/{subject}: {exc.__class__.__name__}: {exc}")

    return result


def change_status(
    db: Session,
    *,
    finding: Findings,
    to_status: str,
    actor: Optional[Users] = None,
    note: Optional[str] = None,
    assignee_id: Optional[str] = None,
) -> Findings:
    """按白名单流转状态，并追加事件（非法流转抛 InvalidTransition）。"""
    target = (to_status or "").strip()
    if target not in STATUS_VALUES:
        raise InvalidTransition(f"未知状态：{to_status}")
    current = finding.status or "open"
    if target != current and target not in ALLOWED_TRANSITIONS.get(current, ()):
        raise InvalidTransition(f"不允许从 {current} 变更为 {target}")

    now = utcnow()
    if assignee_id:
        finding.assignee_id = assignee_id
        _add_event(
            db,
            finding=finding,
            event_type=EVENT_ASSIGNED,
            from_status=current,
            to_status=current,
            actor=actor,
            note=note,
            payload={"assignee_id": assignee_id},
        )

    if target != current:
        finding.status = target
        finding.updated_at = now
        if target in ("fixed", "verified"):
            finding.resolved_at = now
        if target == "verified":
            finding.verified_at = now
        if target == "open":
            finding.resolved_at = None
            finding.verified_at = None
        if target in ("ignored", "false_positive"):
            finding.ignored_reason = _clip(note, 2000)
        else:
            finding.ignored_reason = None
        if note and target in ("fixed", "verified", "accepted", "triaged"):
            finding.resolution_note = _clip(note, 2000)
        _add_event(
            db,
            finding=finding,
            event_type=EVENT_STATUS_CHANGED,
            from_status=current,
            to_status=target,
            actor=actor,
            note=note,
        )
    db.add(finding)
    return finding


def finding_to_dict(
    finding: Findings,
    *,
    project_code: Optional[str] = None,
    task_code: Optional[str] = None,
    environment_code: Optional[str] = None,
    assignee_name: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "id": finding.id,
        "finding_id": finding.finding_id,
        "project_id": finding.project_id,
        "project_code": project_code,
        "environment_id": finding.environment_id,
        "environment_code": environment_code,
        "target_id": finding.target_id,
        "task_id": finding.task_id,
        "task_code": task_code,
        "execution_id": finding.execution_id,
        "tool_key": finding.tool_key,
        "tool_version": finding.tool_version,
        "fingerprint": finding.fingerprint,
        "kind": finding.kind,
        "title": finding.title,
        "severity": finding.severity,
        "status": finding.status,
        "status_label": STATUS_LABELS.get(finding.status, finding.status),
        "subject": finding.subject,
        "detail": finding.detail,
        "recommendation": finding.recommendation,
        "occurrences": finding.occurrences,
        "first_seen_at": finding.first_seen_at,
        "last_seen_at": finding.last_seen_at,
        "resolved_at": finding.resolved_at,
        "verified_at": finding.verified_at,
        "assignee_id": finding.assignee_id,
        "assignee_name": assignee_name,
        "resolution_note": finding.resolution_note,
        "ignored_reason": finding.ignored_reason,
        "evidence_ids": list(finding.evidence_ids or []),
        "source": finding.source,
        "created_at": finding.created_at,
        "updated_at": finding.updated_at,
        "allowed_transitions": list(ALLOWED_TRANSITIONS.get(finding.status, ())),
    }


def event_to_dict(event: FindingEvents) -> Dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "actor_name": event.actor_name,
        "note": event.note,
        "payload": event.payload or {},
        "created_at": event.created_at,
    }


def summarize(findings: Sequence[Findings]) -> Dict[str, Any]:
    """按真实数据汇总（不填充默认数字，空集合就是 0）。"""
    by_severity = {key: 0 for key in SEVERITY_ORDER}
    by_status = {key: 0 for key in STATUS_VALUES}
    occurrences_total = 0
    for item in findings:
        if item.severity in by_severity:
            by_severity[item.severity] += 1
        if item.status in by_status:
            by_status[item.status] += 1
        occurrences_total += int(item.occurrences or 0)
    return {
        "total": len(findings),
        "open_total": sum(by_status[s] for s in OPEN_STATUSES),
        "occurrences_total": occurrences_total,
        "by_severity": by_severity,
        "by_status": by_status,
    }
