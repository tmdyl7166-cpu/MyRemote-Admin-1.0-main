"""攻方能力统一接口（Capability Runtime）

设计约束：
1. 每条能力都必须来自 `capability_catalog`，`status=planned` 的能力一律拒绝执行，
   返回统一结果 `status="not_implemented"`，绝不假装成功；
2. `status=available` 的能力必须绑定一个**真实注册**的 runner_key，否则视为配置错误；
3. 统一输入：environment（授权状态、隔离等级、已登记目标）+ target + 参数；
4. 统一输出：status / summary / findings / evidence / metrics / constraints，
   供任务调度、日志、证据与报告复用同一结构。

本模块不执行任何上传脚本，也不做通用端口扫描；它只调度已注册的受限 Runner。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import CapabilityCatalog, TestEnvironments
from backend.services import recon_probes
from backend.services.runners import has_runner, list_runners

VALID_KINDS = {"static_check", "behavior_sim", "isolated_validation"}
VALID_STATUS = {"available", "planned"}

# 统一的执行结果状态
RESULT_OK = "executed"
RESULT_BLOCKED = "blocked"
RESULT_NOT_IMPLEMENTED = "not_implemented"
RESULT_ERROR = "error"


def capability_to_dict(cap: CapabilityCatalog) -> Dict[str, Any]:
    runner_available = has_runner(cap.runner_key)
    probe_available = recon_probes.has_probe(getattr(cap, "probe_key", None))
    executable = bool(cap.status == "available" and (runner_available or probe_available))
    return {
        "capability_key": cap.capability_key,
        "name": cap.name,
        "category": cap.category,
        "attack_stage": cap.attack_stage,
        "kind": cap.kind,
        "risk_level": cap.risk_level,
        "runner_key": cap.runner_key,
        "runner_available": runner_available,
        "probe_key": getattr(cap, "probe_key", None),
        "probe_available": probe_available,
        "status": cap.status,
        "executable": executable,
        "plain_purpose": getattr(cap, "plain_purpose", None) or cap.description,
        "plain_results": getattr(cap, "plain_results", None) or "",
        "requires_tools": getattr(cap, "requires_tools", None) or [],
        "plan_hint": getattr(cap, "plan_hint", None) or "",
        "description": cap.description,
        "input_contract": cap.input_contract or {},
        "output_contract": cap.output_contract or {},
        "evidence_types": cap.evidence_types or [],
        "requires_authorization": bool(cap.requires_authorization),
        "updated_at": cap.updated_at,
    }


def list_capabilities(db: Session, category: Optional[str] = None, status: Optional[str] = None) -> List[CapabilityCatalog]:
    query = select(CapabilityCatalog).order_by(CapabilityCatalog.category.asc(), CapabilityCatalog.capability_key.asc())
    if category:
        query = query.where(CapabilityCatalog.category == category)
    if status:
        query = query.where(CapabilityCatalog.status == status)
    return list(db.scalars(query).all())


def get_capability(db: Session, key: str) -> Optional[CapabilityCatalog]:
    return db.scalar(select(CapabilityCatalog).where(CapabilityCatalog.capability_key == key))


def unified_result(
    *,
    capability_key: str,
    status: str,
    summary: str,
    findings: Optional[List[Dict[str, Any]]] = None,
    evidence: Optional[List[Dict[str, Any]]] = None,
    metrics: Optional[Dict[str, Any]] = None,
    constraints: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """所有能力（含未实现能力）都返回这一结构，调度与报告只认它。"""
    return {
        "capability_key": capability_key,
        "status": status,
        "summary": summary,
        "findings": findings or [],
        "evidence": evidence or [],
        "metrics": metrics or {},
        "constraints": constraints or {},
        "error": error,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }


class CapabilityBlocked(Exception):
    """能力调用被策略/授权/环境条件拒绝"""


def validate_invocation(cap: CapabilityCatalog, environment: TestEnvironments) -> None:
    """执行前统一校验：能力状态、runner 注册、环境授权与隔离等级。"""
    if cap.kind not in VALID_KINDS:
        raise CapabilityBlocked(f"能力执行方式非法：{cap.kind}")
    if cap.status != "available":
        # 由调用方转成 not_implemented 结果，不在这里抛错
        return
    if not (has_runner(cap.runner_key) or recon_probes.has_probe(getattr(cap, "probe_key", None))):
        raise CapabilityBlocked(
            f"能力 {cap.capability_key} 声明使用 runner={cap.runner_key} / probe={getattr(cap, 'probe_key', None)}，但后端没有对应执行体"
        )
    if cap.requires_authorization:
        if (environment.authorization_status or "").lower() != "authorized":
            raise CapabilityBlocked(
                f"环境 {environment.environment_id} 授权状态为 {environment.authorization_status}，不允许执行"
            )
        if (environment.isolation_level or "") not in ("isolated", "strict"):
            raise CapabilityBlocked(
                f"环境 {environment.environment_id} 隔离等级为 {environment.isolation_level}，不允许执行攻方能力"
            )


@dataclass
class HttpProbePlan:
    """最小可执行能力：受预算约束的 HTTP 基线探测（真实发请求，不看代码猜）"""

    url: str
    max_requests: int = 2
    timeout_seconds: int = 5
    expected_ips: List[str] = field(default_factory=list)


def probe_http_baseline(plan: HttpProbePlan) -> Dict[str, Any]:
    """真实执行一次受限 HTTP GET，返回统一结果（由 capability 层包装）。"""
    from backend.services.runners.base import HttpBudget, RunnerBlocked

    started = time.monotonic()
    requests = 0
    status_code = None
    body_prefix = ""
    blocked: Optional[str] = None
    failure: Optional[str] = None
    try:
        with HttpBudget(
            max_requests=plan.max_requests,
            timeout_seconds=plan.timeout_seconds,
            expected_ips=plan.expected_ips,
        ) as budget:
            response = budget.get(plan.url)
            requests = budget.requests_sent
            status_code = response.status_code
            body_prefix = (response.text or "")[:200]
    except RunnerBlocked as exc:
        blocked = getattr(exc, "reason", str(exc))
    except Exception as exc:  # 网络超时/DNS/连接被拒等真实运行故障，统一收敛为 error 结果
        failure = f"{type(exc).__name__}: {exc}"
    elapsed_ms = int((time.monotonic() - started) * 1000)
    findings: List[Dict[str, Any]] = []
    if status_code is not None:
        findings.append(
            {
                "kind": "http_status",
                "detail": f"目标返回 HTTP {status_code}",
                "severity": "info" if status_code < 400 else "low",
            }
        )
    if blocked:
        status = RESULT_BLOCKED
        summary = blocked
    elif failure:
        status = RESULT_ERROR
        summary = f"HTTP 基线探测执行失败：{failure}"
    else:
        status = RESULT_OK
        summary = f"HTTP 基线探测完成，状态码 {status_code}"
    return {
        "status": status,
        "summary": summary,
        "findings": findings,
        "evidence": [
            {
                "type": "http_response_excerpt",
                "content": body_prefix,
                "note": "仅保留前 200 字符，完整证据由执行器归档",
            }
        ]
        if body_prefix
        else [],
        "metrics": {"requests_sent": requests, "elapsed_ms": elapsed_ms},
        "error": blocked or failure,
    }


def capability_inventory(db: Session) -> Dict[str, Any]:
    """能力盘点：available / planned 分别计数，并按类别汇总（给控制台用）。"""
    caps = list_capabilities(db)
    by_category: Dict[str, Dict[str, int]] = {}
    available = planned = 0
    unexecutable = []
    for cap in caps:
        bucket = by_category.setdefault(cap.category, {"available": 0, "planned": 0})
        if cap.status == "available":
            available += 1
            bucket["available"] += 1
            if not (has_runner(cap.runner_key) or recon_probes.has_probe(getattr(cap, "probe_key", None))):
                unexecutable.append(cap.capability_key)
        else:
            planned += 1
            bucket["planned"] += 1
    return {
        "total": len(caps),
        "available": available,
        "planned": planned,
        "by_category": by_category,
        "runners_registered": [m.runner_key for m in list_runners()],
        "probes_registered": sorted(recon_probes.PROBES),
        "misconfigured_available_capabilities": unexecutable,
    }
