"""红方测试活动全链路台账（只读聚合，不写库、不新增表）。

用户要求：每一条测试活动都要能回答七件事——
1. 用了哪一类测试手段（technique_category）；
2. 涉及哪些设备（device）；
3. 设备出现什么影响（device_impact，未上报就如实写“未上报”）；
4. 当前测试状态（status，并把“计划 / 获批 / 已下发 / 已执行 / 已获得结果 / 已保存证据”六态分开）；
5. 产生了什么数据（data_produced，来自 evidence_records 真实行）；
6. 保留了什么缓存（retention，来自证据的 storage_location / storage_path / 哈希校验状态）；
7. 每项活动的授权依据（authorization，来自项目授权 JSON 与设备逐项同意 history）。

数据来源只限现有表：`test_tasks` / `task_approvals` / `evidence_records` / `lab_tasks` /
`lab_devices` / `lab_consents` / `lab_events`。字段在库里不存在时返回 `None` 并登记到
`missing_dimensions`，不用示例值填充。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from backend.db.models import (
    EvidenceRecords,
    LabConsents,
    LabDevices,
    LabEvents,
    LabTasks,
    TaskApprovals,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
)

# 设备合成样本任务类别 → 自然语言
KIND_LABEL = {
    "photo_sample": "合成样本 · 图片",
    "contact_sample": "合成样本 · 联系人",
    "file_sample": "合成样本 · 文件",
}

# 六态：一个活动可以同时处于更靠后的状态，这里按“最高已达状态”给出主状态，并把每一态单独标出
SIX_STATES = [
    ("planned", "计划执行"),
    ("approved", "申请获批"),
    ("dispatched", "已下发"),
    ("executed", "已执行"),
    ("result_received", "已获得结果"),
    ("evidence_saved", "已保存证据"),
]

# 已获批 / 已执行类的任务状态集合（来自现有任务状态机，不新造状态）
APPROVED_STATES = {"APPROVED", "ATTEMPTED", "EXECUTED", "DETECTED", "BLOCKED", "RECEIVED", "COMPLETED"}
EXECUTED_STATES = {"EXECUTED", "DETECTED", "BLOCKED", "RECEIVED", "COMPLETED"}
DISPATCHED_STATES = {"QUEUED", "RUNNING", "APPROVED", "ATTEMPTED", "EXECUTED", "DETECTED", "BLOCKED", "RECEIVED", "COMPLETED"}


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _project_authorization(campaign: Optional[TestCampaigns]) -> Dict[str, Any]:
    """项目授权 JSON → 可读授权依据（不猜测：字段缺失就是未登记）。"""
    if campaign is None:
        return {"basis": "none", "summary": "活动没有关联项目，无法给出项目级授权依据"}
    scope = campaign.scope or {}
    auth = scope.get("authorization") if isinstance(scope, dict) else None
    if not isinstance(auth, dict):
        return {
            "basis": "none",
            "summary": f"项目 {campaign.campaign_id} 未登记授权信息",
            "project_code": campaign.campaign_id,
            "project_name": campaign.name,
        }
    targets = scope.get("targets") if isinstance(scope, dict) else None
    return {
        "basis": "project_authorization",
        "summary": f"项目 {campaign.campaign_id} 授权状态 {auth.get('status', '未登记')}，授权人 {auth.get('authorized_by', '未登记')}，凭证 {auth.get('reference', '未登记')}，到期 {auth.get('expires_at', '未登记')}",
        "project_code": campaign.campaign_id,
        "project_name": campaign.name,
        "status": auth.get("status"),
        "authorized_by": auth.get("authorized_by"),
        "reference": auth.get("reference"),
        "expires_at": auth.get("expires_at"),
        "authorized_targets": targets,
    }


def _device_consents(db: Session, device: LabDevices) -> Dict[str, Any]:
    """设备授权依据：当前生效 scopes + revoke 后的历史（lab_consents 真实行）。"""
    history = (
        db.query(LabConsents)
        .filter(LabConsents.device_id == device.id)
        .order_by(LabConsents.created_at.asc())
        .all()
    )
    active: List[str] = [str(s) for s in (device.scopes or [])]
    revoked = {row.scope for row in history if row.action == "revoke"}
    last_grant = next((row for row in reversed(history) if row.action == "grant"), None)
    return {
        "basis": "device_consent" if active else "none",
        "device_ref": device.device_ref,
        "active_scopes": active,
        "revoked_scopes": sorted(revoked),
        "summary": (
            f"设备 {device.device_ref} 当前生效授权 {('、'.join(active) if active else '无')}"
            + (f"；已撤销 {('、'.join(sorted(revoked)))}" if revoked else "")
        ),
        "last_granted_at": _iso(last_grant.created_at) if last_grant else None,
        "last_granted_by": last_grant.actor if last_grant else None,
        "history": [
            {
                "scope": row.scope,
                "action": row.action,
                "actor": row.actor,
                "reason": row.reason,
                "at": _iso(row.created_at),
            }
            for row in history
        ],
    }


def _evidence_for_task(db: Session, task_pk: Optional[str]) -> List[EvidenceRecords]:
    if not task_pk:
        return []
    return db.query(EvidenceRecords).filter(EvidenceRecords.task_id == task_pk).all()


def _six_state(
    *, approved: bool, dispatched: bool, executed: bool, has_result: bool, has_evidence: bool
) -> Dict[str, Any]:
    reached = {
        "planned": True,
        "approved": approved,
        "dispatched": dispatched,
        "executed": executed,
        "result_received": has_result,
        "evidence_saved": has_evidence,
    }
    label = "计划执行"
    for key, text in SIX_STATES:
        if reached[key]:
            label = text
    return {"label": label, "reached": [text for key, text in SIX_STATES if reached[key]], "flags": reached}


def _device_task_row(db: Session, task: LabTasks, device: Optional[LabDevices], events: List[LabEvents]) -> Dict[str, Any]:
    result = task.result or {}
    impact_value = None
    if isinstance(result, dict):
        impact_value = result.get("device_impact") or result.get("impact")
    evidence = _evidence_for_task(db, None)  # 设备合成任务不写 evidence_records，这里如实为 0
    has_evidence = bool(evidence)
    auth = _device_consents(db, device) if device else {"basis": "none", "summary": "任务没有关联设备记录"}
    missing: List[str] = []
    if impact_value is None:
        missing.append("设备影响未上报（result 中没有 device_impact/impact 字段）")
    if not evidence:
        missing.append("未保存到 evidence_records（设备任务只在 lab_tasks.result 存结果）")

    status = _six_state(
        approved=bool(device and auth.get("active_scopes")),
        dispatched=task.status in {"QUEUED", "CLAIMED", "RUNNING", "COMPLETED", "FAILED"},
        executed=task.status in {"COMPLETED", "FAILED"},
        has_result=bool(result),
        has_evidence=has_evidence,
    )
    return {
        "activity_id": f"LAB-{task.task_ref}",
        "source": "device_task",
        "source_label": "设备合成样本任务",
        "technique_category": KIND_LABEL.get(task.kind, f"未登记类别（{task.kind}）"),
        "project": {"code": None, "name": None, "authorization": {"basis": "none", "summary": "设备任务不绑定项目"}},
        "device": {
            "ref": device.device_ref if device else None,
            "os_family": device.os_family if device else None,
            "model": device.model if device else None,
            "status": device.status if device else None,
            "last_heartbeat": _iso(device.last_heartbeat) if device else None,
            "online_rule": "以最后一次心跳 + 在线判定为准，不把‘已登记’当成在线",
        },
        "device_impact": {
            "recorded": impact_value is not None,
            "summary": str(impact_value) if impact_value is not None else "未上报",
        },
        "status": {"code": task.status, **status},
        "data_produced": {"evidence_count": len(evidence), "data_types": [], "result_present": bool(result)},
        "retention": {
            "evidence_stored": len(evidence),
            "storage_locations": [],
            "hash_status": None,
            "summary": "结果只保存在 lab_tasks.result，未进入证据库",
        },
        "authorization": auth,
        "timeline": [
            {"event_type": e.event_type, "message": e.message, "at": _iso(e.created_at)} for e in events
        ],
        "missing_dimensions": missing,
    }


def _project_task_row(db: Session, task: TestTasks, campaign: Optional[TestCampaigns]) -> Dict[str, Any]:
    approvals = db.query(TaskApprovals).filter(TaskApprovals.task_id == task.id).all()
    approved = task.status in APPROVED_STATES or bool(task.approved_at)
    evidence = _evidence_for_task(db, task.id)
    data_types = sorted({e.data_type for e in evidence if e.data_type})
    storage = sorted({e.storage_location for e in evidence if e.storage_location})
    hash_status = sorted({e.hash_verification_status for e in evidence if e.hash_verification_status})
    result = (task.scope or {}).get("result") if isinstance(task.scope, dict) else None
    missing: List[str] = []
    if not evidence:
        missing.append("没有 evidence_records 记录")
    if not task.technique:
        missing.append("未登记测试手段类别（technique 为空）")

    status = _six_state(
        approved=approved,
        dispatched=task.status in DISPATCHED_STATES,
        executed=task.status in EXECUTED_STATES,
        has_result=bool(result) or task.status in EXECUTED_STATES,
        has_evidence=bool(evidence),
    )
    auth = _project_authorization(campaign)
    return {
        "activity_id": task.task_id,
        "source": "project_task",
        "source_label": "项目测试任务",
        "technique_category": task.technique or "未登记",
        "project": {
            "code": campaign.campaign_id if campaign else None,
            "name": campaign.name if campaign else None,
            "authorization": auth,
        },
        "device": {
            "ref": None,
            "target": task.target,
            "platform": task.platform,
            "environment_id": task.environment_id,
        },
        "device_impact": {
            "recorded": False,
            "summary": "项目任务未登记设备影响字段（设备级影响见设备合成任务）",
        },
        "status": {"code": task.status, **status},
        "data_produced": {"evidence_count": len(evidence), "data_types": data_types, "result_present": bool(result)},
        "retention": {
            "evidence_stored": len(evidence),
            "storage_locations": storage,
            "hash_status": hash_status,
            "summary": (
                f"已保存 {len(evidence)} 条证据，哈希校验状态 {('、'.join(hash_status) if hash_status else '未校验')}"
                if evidence
                else "没有证据入库，未保存任何缓存"
            ),
        },
        "authorization": {
            **auth,
            "approvals": [
                {"action": a.action, "actor_id": a.actor_id, "comment": a.comment, "at": _iso(a.created_at)}
                for a in approvals
            ],
        },
        "timeline": [],
        "missing_dimensions": missing,
    }


def build_ledger(
    db: Session,
    *,
    limit: int = 50,
    offset: int = 0,
    source: Optional[str] = None,
    campaign_ids: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """把现有表聚合成统一活动台账。只读：不写库、不推断不存在的字段。

    `campaign_ids=None` 表示全局（超级管理员）；否则只聚合这些项目下的活动：
    - 项目任务按 `test_tasks.campaign_id` 过滤；
    - 设备任务按"设备 → 环境 → 项目"链路过滤（`lab_devices.environment_id`）。
    统计口径与列表同源，避免只隐藏明细却通过计数泄漏。
    """
    rows: List[Dict[str, Any]] = []

    if source in (None, "", "device_task"):
        device_query = db.query(LabDevices)
        if campaign_ids is not None:
            env_ids = [
                row[0]
                for row in db.query(TestEnvironments.id)
                .filter(TestEnvironments.project_id.in_(campaign_ids))
                .all()
            ]
            device_query = device_query.filter(LabDevices.environment_id.in_(env_ids))
        scoped_devices = device_query.all()
        device_ids = {d.id for d in scoped_devices}
        lab_task_query = db.query(LabTasks)
        if campaign_ids is not None:
            lab_task_query = lab_task_query.filter(LabTasks.device_id.in_(device_ids))
        lab_tasks = lab_task_query.order_by(LabTasks.created_at.desc()).all()
        device_ids = {t.device_id for t in lab_tasks if t.device_id}
        devices = {d.id: d for d in db.query(LabDevices).filter(LabDevices.id.in_(device_ids)).all()} if device_ids else {}
        events = (
            db.query(LabEvents).filter(LabEvents.device_id.in_(device_ids)).order_by(LabEvents.created_at.asc()).all()
            if device_ids
            else []
        )
        for task in lab_tasks:
            device = devices.get(task.device_id)
            task_events = [e for e in events if e.device_id == task.device_id]
            rows.append(_device_task_row(db, task, device, task_events))

    if source in (None, "", "project_task"):
        task_query = db.query(TestTasks)
        if campaign_ids is not None:
            task_query = task_query.filter(TestTasks.campaign_id.in_(campaign_ids))
        tasks = task_query.order_by(TestTasks.created_at.desc()).all()
        campaign_ids = {t.campaign_id for t in tasks if t.campaign_id}
        campaigns = (
            {c.id: c for c in db.query(TestCampaigns).filter(TestCampaigns.id.in_(campaign_ids)).all()}
            if campaign_ids
            else {}
        )
        for task in tasks:
            rows.append(_project_task_row(db, task, campaigns.get(task.campaign_id)))

    total = len(rows)
    window = rows[offset : offset + limit]

    by_source: Dict[str, int] = {}
    by_status: Dict[str, int] = {}
    with_evidence = 0
    with_authorization = 0
    stage_counts = {text: 0 for _, text in SIX_STATES}
    for row in rows:
        by_source[row["source"]] = by_source.get(row["source"], 0) + 1
        by_status[row["status"]["code"]] = by_status.get(row["status"]["code"], 0) + 1
        if row["data_produced"]["evidence_count"]:
            with_evidence += 1
        if row["authorization"].get("basis") not in (None, "none"):
            with_authorization += 1
        for text in row["status"]["reached"]:
            stage_counts[text] += 1

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": window,
        "summary": {
            "by_source": by_source,
            "by_status": by_status,
            "with_evidence": with_evidence,
            "with_authorization_basis": with_authorization,
            "stage_counts": stage_counts,
        },
        "dimension_gaps": [
            "设备影响：只有设备侧上报 result.device_impact 才会显示，未上报显示“未上报”",
            "留存缓存：项目任务读 evidence_records 的 storage_location / 哈希校验；设备任务不进证据库",
            "数据类别：只读 evidence_records.data_type，未登记就为空",
        ],
        "note": "六态严格分开：计划执行 / 申请获批 / 已下发 / 已执行 / 已获得结果 / 已保存证据；本接口只读，不修改任何状态",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
