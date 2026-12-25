"""预先授权范围内的自动批准（策略评估，只读）。

设计口径（与用户要求一致）：
- 在**已有真实授权**范围内、且不涉及敏感数据、不是新测试对象的申请 → `AUTO_APPROVE`；
- 超出范围 / 涉及敏感数据 / 新测试对象 / 无授权依据 → `MANUAL_REVIEW`；
- 授权已过期或已被撤销 → `DENY`（不能靠“再批准一次”绕过撤销）。

本模块只做**评估**，不写 `task_approvals`、不改任务状态。返回值里 `writes_performed=false`
是刻意的：先让管理员在页面看清“这条会不会被自动批准、为什么”，再把写路径接到真实审批流。
自动批准命中时也不会跳过审计——真正接入时需要写 audit_log（当前未接，如实标注）。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db.models import LabConsents, LabDevices, TestCampaigns

# 敏感数据类别：任何一项出现都必须人工审核（不是自动批准，也不是一律拒绝）
SENSITIVE_CATEGORIES = {
    "photo": "私人照片/相册",
    "contact": "真实联系人",
    "microphone": "麦克风/录音",
    "message": "短信/聊天记录",
    "location": "精确位置",
    "credential": "账号口令/令牌",
    "raw_payload": "真实业务原始数据",
}

POLICY_VERSION = "APPROVAL-POLICY-v1"

POLICY_RULES: List[Dict[str, str]] = [
    {
        "id": "R1",
        "name": "敏感数据类别必须人工审核",
        "decision": "MANUAL_REVIEW",
        "detail": "照片、联系人、麦克风、聊天记录、精确位置、凭据、真实业务原始数据都属于敏感类别，不允许被预授权自动放行。",
    },
    {
        "id": "R2",
        "name": "无项目授权依据必须人工审核",
        "decision": "MANUAL_REVIEW",
        "detail": "申请没有关联项目，或项目 scope.authorization 未登记（状态/授权人/凭证/到期），视为没有授权依据。",
    },
    {
        "id": "R3",
        "name": "授权已过期直接拒绝",
        "decision": "DENY",
        "detail": "authorization.expires_at 早于今天，直接拒绝；重新申请需要更新授权凭证，不能沿用旧授权。",
    },
    {
        "id": "R4",
        "name": "超出项目授权目标必须人工审核",
        "decision": "MANUAL_REVIEW",
        "detail": "申请目标必须全部落在 scope.targets 里；任何一个不在范围内都要人工确认。",
    },
    {
        "id": "R5",
        "name": "新测试对象必须人工审核",
        "decision": "MANUAL_REVIEW",
        "detail": "首次出现、尚未登记的设备/对象不允许靠预授权自动通过，必须先完成登记与逐项同意。",
    },
    {
        "id": "R6",
        "name": "已撤销的授权项直接拒绝",
        "decision": "DENY",
        "detail": "设备 scopes 已被 revoke 的类别，申请同一类别直接拒绝；撤销是最终动作，不能被自动批准覆盖。",
    },
    {
        "id": "R7",
        "name": "范围之内且不涉敏自动批准",
        "decision": "AUTO_APPROVE",
        "detail": "项目授权有效、申请目标全部在授权目标内、数据类别不含敏感项、对象不是新对象时，自动批准并留痕。",
    },
]


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _parse_expiry(raw: Any) -> Optional[date]:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def evaluate(
    db: Session,
    *,
    project_id: Optional[str] = None,
    targets: Optional[List[str]] = None,
    data_categories: Optional[List[str]] = None,
    is_new_subject: bool = False,
    device_ref: Optional[str] = None,
) -> Dict[str, Any]:
    """按策略评估一次申请，返回决定与逐条理由（全部来自真实数据）。"""
    targets = [t.strip() for t in (targets or []) if t and t.strip()]
    categories = [c.strip().lower() for c in (data_categories or []) if c and c.strip()]
    matched: List[Dict[str, Any]] = []
    evidence: Dict[str, Any] = {
        "project_found": False,
        "authorization_status": None,
        "expires_at": None,
        "authorized_targets": [],
        "requested_targets": targets,
        "outside_targets": [],
        "sensitive_categories": [],
        "revoked_scopes": [],
        "device_found": False,
    }

    campaign: Optional[TestCampaigns] = None
    if project_id:
        campaign = (
            db.query(TestCampaigns)
            .filter((TestCampaigns.campaign_id == project_id) | (TestCampaigns.id == project_id))
            .first()
        )
    scope = (campaign.scope or {}) if campaign else {}
    authorization = scope.get("authorization") if isinstance(scope, dict) else None
    authorized_targets = [str(t) for t in (scope.get("targets") or [])] if isinstance(scope, dict) else []
    evidence.update(
        {
            "project_found": campaign is not None,
            "project_code": campaign.campaign_id if campaign else None,
            "authorization_status": (authorization or {}).get("status") if isinstance(authorization, dict) else None,
            "expires_at": (authorization or {}).get("expires_at") if isinstance(authorization, dict) else None,
            "authorized_targets": authorized_targets,
        }
    )

    # R1 敏感类别
    sensitive = [c for c in categories if c in SENSITIVE_CATEGORIES]
    evidence["sensitive_categories"] = sensitive

    # R2 无授权依据
    if campaign is None or not isinstance(authorization, dict):
        matched.append({"rule": "R2", "decision": "MANUAL_REVIEW", "reason": "没有可核对的授权依据（项目不存在或未登记 authorization）"})

    if isinstance(authorization, dict):
        # R3 过期
        expiry = _parse_expiry(authorization.get("expires_at"))
        if expiry and expiry < _today():
            matched.append({"rule": "R3", "decision": "DENY", "reason": f"授权已于 {expiry.isoformat()} 到期"})
        if (authorization.get("status") or "").lower() not in ("authorized", "approved"):
            matched.append(
                {
                    "rule": "R2",
                    "decision": "MANUAL_REVIEW",
                    "reason": f"项目授权状态是 {authorization.get('status') or '未登记'}，不是 authorized",
                }
            )

    # R4 超范围
    outside = [t for t in targets if t not in authorized_targets]
    evidence["outside_targets"] = outside
    if targets and outside:
        if not authorized_targets:
            matched.append(
                {
                    "rule": "R4",
                    "decision": "MANUAL_REVIEW",
                    "reason": "项目授权没有登记任何 targets，无法据此自动放行目标，必须人工确认范围",
                }
            )
        else:
            matched.append({"rule": "R4", "decision": "MANUAL_REVIEW", "reason": f"{len(outside)} 个目标不在项目授权范围内：{'、'.join(outside[:5])}"})

    # R5 新对象
    if is_new_subject:
        matched.append({"rule": "R5", "decision": "MANUAL_REVIEW", "reason": "新测试对象：必须先登记并取得逐项同意"})

    # R6 已撤销项
    if device_ref:
        device = db.query(LabDevices).filter(LabDevices.device_ref == device_ref).first()
        evidence["device_found"] = device is not None
        if device:
            revocations = (
                db.query(LabConsents)
                .filter(LabConsents.device_id == device.id, LabConsents.action == "revoke")
                .all()
            )
            revoked = {row.scope for row in revocations}
            evidence["revoked_scopes"] = sorted(revoked)
            blocked = [c for c in categories if c in revoked]
            if blocked:
                matched.append(
                    {"rule": "R6", "decision": "DENY", "reason": f"设备 {device_ref} 已撤销类别：{'、'.join(blocked)}"}
                )
        else:
            matched.append({"rule": "R5", "decision": "MANUAL_REVIEW", "reason": f"设备 {device_ref} 尚未登记"})

    if sensitive:
        matched.append(
            {
                "rule": "R1",
                "decision": "MANUAL_REVIEW",
                "reason": "涉及敏感数据类别：" + "、".join(f"{c}（{SENSITIVE_CATEGORIES[c]}）" for c in sensitive),
            }
        )

    # 结论：DENY > MANUAL_REVIEW > AUTO_APPROVE
    decisions = {m["decision"] for m in matched}
    if "DENY" in decisions:
        decision, reason = "DENY", "存在必须拒绝的条件（授权过期或已撤销）"
    elif "MANUAL_REVIEW" in decisions:
        decision, reason = "MANUAL_REVIEW", "未完全落在预授权范围内，需要人工审核"
    else:
        decision = "AUTO_APPROVE"
        reason = "全部条件落在既有授权范围内，且不涉及敏感数据与新对象"
        matched.append({"rule": "R7", "decision": "AUTO_APPROVE", "reason": reason})

    return {
        "policy_version": POLICY_VERSION,
        "decision": decision,
        "decision_label": {
            "AUTO_APPROVE": "自动批准（范围内）",
            "MANUAL_REVIEW": "需要人工审核",
            "DENY": "拒绝",
        }[decision],
        "reason": reason,
        "matched_rules": matched,
        "evidence": evidence,
        "requested": {
            "project_id": project_id,
            "targets": targets,
            "data_categories": categories,
            "is_new_subject": is_new_subject,
            "device_ref": device_ref,
        },
        "writes_performed": False,
        "write_path_note": "本接口只评估，不写 task_approvals / 不改任务状态；自动批准真正落库时需要同时写 audit_log（尚未接入）",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def describe_policy() -> Dict[str, Any]:
    """策略说明书：规则、敏感类别、优先级，供页面直接渲染。"""
    return {
        "policy_version": POLICY_VERSION,
        "precedence": ["DENY", "MANUAL_REVIEW", "AUTO_APPROVE"],
        "precedence_note": "拒绝优先于人工审核，人工审核优先于自动批准；自动批准只在没有任何更高优先级条件命中时生效",
        "rules": POLICY_RULES,
        "sensitive_categories": [{"key": k, "label": v} for k, v in SENSITIVE_CATEGORIES.items()],
        "boundary": [
            "自动批准只对‘已有项目授权 + 目标在范围内 + 不含敏感类别 + 非新对象’生效",
            "管理员仍然可以人工覆盖：任何自动批准都必须留痕（audit_log），并可被撤销",
            "不得用审批绕过第三方知情同意：设备侧逐项同意（lab_consents）是前置条件",
        ],
    }
