"""统一工具结果契约（TASK-TOOL-001 / tool-result/1.0）

目的：让 **所有** 外部工具适配器（Nmap / OWASP ZAP / Syft / Grype）与内置受限 Runner
（web_security_runner / authz_runner / data_integrity_runner）产出**同一种**结果结构，
后续报告中心、观察方与项目详情页才能消费同一份数据结构，而不是每个工具一套 JSON。

契约字段（required = 必须有；optional = 允许为 None / 空）：

| 字段 | 必需 | 含义 |
| --- | --- | --- |
| contract_version | 是 | 契约版本，当前 ``tool-result/1.0`` |
| tool_key          | 是 | 工具/执行器标识（与 test_tools.plugin_key / attack_tools.tool_key 对齐） |
| tool_version      | 否 | 工具版本文本（未知为 None） |
| adapter_version   | 否 | 适配器版本；内置 Runner 为 None |
| status            | 是 | ``executed`` | ``failed`` | ``blocked`` |
| summary           | 是 | 一句话人类可读结论 |
| findings          | 是 | 统一发现项列表：每项至少含 ``kind`` / ``severity`` / ``summary`` |
| metrics           | 是 | 数值型指标字典 |
| evidence          | 是 | 证据引用列表（evidence_id / data_type / file_hash / hash_verification_status） |
| limitations       | 是 | 本次结果的能力边界（"不能说明什么"） |
| started_at        | 否 | 实际开始时间（ISO8601） |
| finished_at       | 否 | 实际完成时间（ISO8601） |
| error             | 否 | 失败/拦截原因；成功为 None |

约定：``tool_result`` 只是执行输出里的**新增键**（``execution.output["tool_result"]``），
不删除、不改写既有输出键（如 ``runner_key`` / ``findings`` / ``evidence``），保证旧读取方与旧测试不受影响。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

CONTRACT_VERSION = "tool-result/1.0"

STATUS_VALUES = ("executed", "failed", "blocked")

SEVERITY_VALUES = ("critical", "high", "medium", "low", "info")

REQUIRED_FIELDS = (
    "contract_version",
    "tool_key",
    "status",
    "summary",
    "findings",
    "metrics",
    "evidence",
    "limitations",
    "started_at",
    "finished_at",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: Optional[datetime]) -> Optional[str]:
    """datetime → ISO8601 字符串（None 原样返回）。"""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def normalize_severity(value: Any) -> str:
    """把各家工具的严重级别归一到 critical / high / medium / low / info。"""
    text = str(value or "").strip().lower()
    mapping = {
        "critical": "critical",
        "crit": "critical",
        "high": "high",
        "error": "high",
        "medium": "medium",
        "moderate": "medium",
        "warn": "medium",
        "warning": "medium",
        "low": "low",
        "negligible": "low",
        "unknown": "info",
        "informational": "info",
        "information": "info",
        "info": "info",
    }
    return mapping.get(text, "info")


def normalize_finding(item: Any) -> Dict[str, Any]:
    """把不同来源的发现项 / 检查项归一为统一 finding。

    - 已是统一 finding（含 ``kind``）：补全 ``severity`` / ``summary``；
    - 内置 Runner 的 check 风格（``name`` + ``passed`` + ``detail``）：转为 kind=check；
    - 纯字符串：转为 kind=note / severity=info。
    """
    if isinstance(item, dict):
        if "kind" in item:
            finding = dict(item)
            finding["severity"] = normalize_severity(finding.get("severity"))
            finding["summary"] = str(finding.get("summary") or finding.get("detail") or finding.get("name") or finding["kind"])
            finding.setdefault("detail", "")
            return finding
        if "name" in item and "passed" in item:
            passed = bool(item.get("passed"))
            return {
                "kind": "check",
                "severity": "info" if passed else "low",
                "summary": str(item.get("name")),
                "detail": str(item.get("detail") or ""),
                "passed": passed,
            }
        # 其它任意 dict：保留原样并补最小字段
        finding = dict(item)
        finding.setdefault("kind", "finding")
        finding["severity"] = normalize_severity(finding.get("severity"))
        finding["summary"] = str(finding.get("summary") or finding.get("detail") or finding.get("name") or "未命名发现项")
        return finding
    return {"kind": "note", "severity": "info", "summary": str(item)}


def extract_findings(output: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从执行输出提取并归一发现项（优先 ``findings``，其次 ``checks``）。"""
    if not isinstance(output, dict):
        return []
    raw = output.get("findings")
    if not isinstance(raw, list):
        raw = output.get("checks")
    if not isinstance(raw, list):
        return []
    return [normalize_finding(item) for item in raw]


def extract_metrics(output: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """提取数值指标：优先 ``output["metrics"]``，否则收集顶层数值字段。"""
    if not isinstance(output, dict):
        return {}
    explicit = output.get("metrics")
    if isinstance(explicit, dict):
        return dict(explicit)
    metrics: Dict[str, Any] = {}
    for key, value in output.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            metrics[key] = value
    return metrics


def extract_limitations(output: Optional[Dict[str, Any]]) -> List[str]:
    if not isinstance(output, dict):
        return []
    raw = output.get("limitations")
    if isinstance(raw, list):
        return [str(item) for item in raw if str(item).strip()]
    if isinstance(raw, str) and raw.strip():
        return [raw.strip()]
    return []


def build_tool_result(
    *,
    tool_key: str,
    status: str,
    summary: str,
    tool_version: Optional[str] = None,
    adapter_version: Optional[str] = None,
    findings: Optional[List[Dict[str, Any]]] = None,
    metrics: Optional[Dict[str, Any]] = None,
    evidence: Optional[List[Dict[str, Any]]] = None,
    limitations: Optional[List[str]] = None,
    started_at: Any = None,
    finished_at: Any = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """构造统一工具结果（不做隐式截断；调用方负责控制 findings / evidence 规模）。"""
    normalized_status = status if status in STATUS_VALUES else "failed"
    return {
        "contract_version": CONTRACT_VERSION,
        "tool_key": str(tool_key),
        "tool_version": tool_version,
        "adapter_version": adapter_version,
        "status": normalized_status,
        "summary": str(summary or ""),
        "findings": [normalize_finding(item) for item in (findings or [])],
        "metrics": dict(metrics or {}),
        "evidence": list(evidence or []),
        "limitations": [str(item) for item in (limitations or [])],
        "started_at": to_iso(started_at),
        "finished_at": to_iso(finished_at),
        "error": error,
    }


def validate_tool_result(result: Any) -> List[str]:
    """校验统一契约；返回问题列表（空列表 = 合规）。"""
    problems: List[str] = []
    if not isinstance(result, dict):
        return ["tool_result 必须是 dict"]
    for key in REQUIRED_FIELDS:
        if key not in result:
            problems.append(f"缺少字段 {key}")
    if result.get("status") not in STATUS_VALUES:
        problems.append(f"status 非法: {result.get('status')!r}")
    if not isinstance(result.get("findings"), list):
        problems.append("findings 必须是 list")
    if not isinstance(result.get("metrics"), dict):
        problems.append("metrics 必须是 dict")
    if not isinstance(result.get("evidence"), list):
        problems.append("evidence 必须是 list")
    if not isinstance(result.get("limitations"), list):
        problems.append("limitations 必须是 list")
    for idx, item in enumerate(result.get("findings") or []):
        if not isinstance(item, dict):
            problems.append(f"findings[{idx}] 必须是 dict")
            continue
        for field in ("kind", "severity", "summary"):
            if not item.get(field):
                problems.append(f"findings[{idx}] 缺少 {field}")
        if item.get("severity") not in SEVERITY_VALUES:
            problems.append(f"findings[{idx}] severity 非法: {item.get('severity')!r}")
    return problems