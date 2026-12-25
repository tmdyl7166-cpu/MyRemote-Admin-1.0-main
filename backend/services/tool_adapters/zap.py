"""OWASP ZAP 适配器（TASK-TOOL-001，服务型）

能力：通过 ZAP daemon 的 HTTP API 做受限的被动基线检查闭环：
1. `GET /JSON/version/` 确认 ZAP 服务可达；
2. `POST /JSON/spider/action/start/` 对**已登记授权目标**启动抓取并轮询状态；
3. `GET /JSON/alert/view/alerts/` 读取被动规则告警，转成统一 findings。

安全约束：
- 服务地址与 API Key 只从环境变量 / .env 读取（`ZAP_API_BASE_URL` / `ZAP_API_KEY`），
  不写入数据库、不在 API 响应中回显；
- 目标 URL 只来自环境中已登记目标（`target_base_url`），并先过隔离 / 授权网段 / 固定解析地址校验；
- 不调用主动攻击扫描（ascan）与任何会修改目标状态的接口。
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from backend.core.config import settings
from backend.services.environment_service import target_base_url
from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    ToolAdapter,
    authorization_gate,
    environment_isolation_reasons,
    target_scope_reasons,
)
from backend.services.tool_result import normalize_severity

WEB_TARGET_TYPES = {"web_service"}


class ZapAdapter(ToolAdapter):
    tool_key = "zaproxy"
    name = "OWASP ZAP"
    adapter_version = "0.1.0"
    kind = "service"
    requires_target = True
    binary_candidates = ["zaproxy", "zap.bat", "zap.sh", "zap"]
    version_args = ["-version"]
    capabilities = ["web.passive_baseline"]
    limitations = [
        "通过 ZAP daemon 的 HTTP API 执行：连通性检查 + spider 抓取 + 读取被动规则告警",
        "未调用主动攻击扫描（ascan）；告警只覆盖 ZAP 被动规则与 spider 触达的页面",
        "ZAP_API_BASE_URL / ZAP_API_KEY 只从环境变量 / .env 读取，不落库、不回显",
    ]

    # ---- 配置读取（不落库、不回显） ----

    @staticmethod
    def base_url() -> str:
        return (settings.ZAP_API_BASE_URL or "").strip().rstrip("/")

    @staticmethod
    def api_key() -> str:
        return (settings.ZAP_API_KEY or "").strip()

    # ---- 安装检测：二进制 或 已配置服务地址 ----

    def detect_installation(self) -> Dict[str, Any]:
        base = self.base_url()
        if base:
            return {
                "status": "installed",
                "path": base,
                "version": None,
                "probe_command": None,
                "detail": f"已配置 ZAP 服务地址 {base}（服务型，不依赖本机二进制）",
            }
        return super().detect_installation()

    # ---- 阶段 4：环境检测 ----

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons: List[str] = []
        details: Dict[str, Any] = {}
        base = self.base_url()
        if not base:
            reasons.append("未配置 ZAP_API_BASE_URL（服务型工具需要 ZAP daemon 地址）")
        else:
            parsed = urlparse(base)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                reasons.append(f"ZAP_API_BASE_URL 不是合法 http(s) 地址: {base!r}")
        env, target = ctx.environment, ctx.target
        if env is None:
            reasons.append("未提供环境上下文，无法判定兼容性")
        if target is None:
            reasons.append("未提供已登记目标（target）")
        if env is not None and target is not None:
            if (target.target_type or "") not in WEB_TARGET_TYPES:
                reasons.append(f"目标类型 {target.target_type!r} 不是 Web 服务，ZAP 适配器只支持 web_service")
            isolation = environment_isolation_reasons(env)
            scope = target_scope_reasons(env, target)
            reasons.extend(isolation)
            reasons.extend(scope)
            details["isolation_reasons"] = isolation
            details["scope_reasons"] = scope
            details["target_url"] = target_base_url(target)
        return AdapterCheck(ok=not reasons, reasons=reasons, details=details)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project)

    # ---- 解析（纯函数，可单测） ----

    @staticmethod
    def parse_alerts(alerts: Any) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []
        if not isinstance(alerts, list):
            return findings
        for alert in alerts:
            if not isinstance(alert, dict):
                continue
            risk = str(alert.get("risk") or alert.get("riskdesc") or "Informational")
            severity = normalize_severity(risk.split(" ")[0])
            name = str(alert.get("name") or alert.get("alert") or "ZAP 告警")
            findings.append(
                {
                    "kind": "zap_alert",
                    "severity": severity,
                    "summary": f"{name}（{risk}）",
                    "detail": str(alert.get("description") or "")[:600],
                    "location": alert.get("url"),
                    "cweid": alert.get("cweid"),
                    "confidence": alert.get("confidence"),
                    "pluginid": alert.get("pluginId"),
                }
            )
        return findings

    # ---- 执行：ZAP HTTP API 受限流程 ----

    def run(self, ctx: AdapterContext) -> AdapterOutcome:
        base = self.base_url()
        if not base:
            return AdapterOutcome(
                status="blocked",
                summary="OWASP ZAP 不可用：未配置 ZAP_API_BASE_URL",
                error="ZAP_API_BASE_URL 未配置",
                limitations=list(self.limitations),
            )
        compat = self.compatibility(ctx)
        if not compat.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"OWASP ZAP 环境检测未通过：{'；'.join(compat.reasons)}",
                error="；".join(compat.reasons),
                limitations=list(self.limitations),
            )
        authz = self.authorization(ctx)
        if not authz.ok:
            return AdapterOutcome(
                status="blocked",
                summary=f"OWASP ZAP 授权检查未通过：{'；'.join(authz.reasons)}",
                error="；".join(authz.reasons),
                limitations=list(self.limitations),
            )

        target_url = target_base_url(ctx.target)
        key = self.api_key()
        auth_params = {"apikey": key} if key else {}
        timeout = max(5, min(int(ctx.timeout_seconds or 30), 300))
        limitations = list(self.limitations)
        elapsed_ms: Optional[int] = None
        started = time.monotonic()
        zap_version = None
        spider_status = 0
        try:
            with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
                ver = client.get(f"{base}/JSON/version/")
                if ver.status_code != 200:
                    return AdapterOutcome(
                        status="failed",
                        summary=f"OWASP ZAP 服务不可达：HTTP {ver.status_code}",
                        error=f"ZAP /JSON/version/ 返回 HTTP {ver.status_code}",
                        limitations=limitations,
                    )
                try:
                    zap_version = (ver.json() or {}).get("version") or (ver.json() or {}).get("Version")
                except ValueError:
                    zap_version = None

                start = client.post(
                    f"{base}/JSON/spider/action/start/", params={"url": target_url, **auth_params}
                )
                try:
                    start_body = start.json() if start.status_code == 200 else {}
                except ValueError:
                    start_body = {}
                scan_id = start_body.get("scan") if isinstance(start_body, dict) else None
                if start.status_code != 200 or not scan_id:
                    return AdapterOutcome(
                        status="failed",
                        summary=f"OWASP ZAP 未接受 spider 扫描（HTTP {start.status_code}）",
                        error=f"ZAP spider start 失败: {str(start_body)[:200]}",
                        limitations=limitations,
                    )

                # 轮询 spider 状态：只读，不发送任何修改目标的请求
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    st = client.get(
                        f"{base}/JSON/spider/view/status/", params={"scanId": scan_id, **auth_params}
                    )
                    try:
                        spider_status = int((st.json() or {}).get("status") or 0)
                    except (ValueError, TypeError):
                        spider_status = 0
                    if spider_status >= 100:
                        break
                    time.sleep(min(1.0, max(0.1, deadline - time.monotonic())))

                alerts_resp = client.get(
                    f"{base}/JSON/alert/view/alerts/", params={"baseurl": target_url, **auth_params}
                )
                if alerts_resp.status_code != 200:
                    return AdapterOutcome(
                        status="failed",
                        summary=f"OWASP ZAP 告警读取失败：HTTP {alerts_resp.status_code}",
                        error=f"ZAP alert/view/alerts HTTP {alerts_resp.status_code}",
                        limitations=limitations,
                    )
                alerts = (alerts_resp.json() or {}).get("alerts") or []
        except httpx.HTTPError as exc:
            return AdapterOutcome(
                status="failed",
                summary=f"OWASP ZAP 调用失败：{exc.__class__.__name__}",
                error=f"{exc.__class__.__name__}: {exc}",
                metrics={"elapsed_ms": int((time.monotonic() - started) * 1000)},
                limitations=limitations,
            )
        elapsed_ms = int((time.monotonic() - started) * 1000)

        findings = self.parse_alerts(alerts)
        by_risk = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for item in findings:
            by_risk[item["severity"]] = by_risk.get(item["severity"], 0) + 1
        metrics = {
            "alerts": len(findings),
            "by_severity": by_risk,
            "spider_status": spider_status,
            "elapsed_ms": elapsed_ms,
        }
        evidence = [
            {
                "data_type": "zap_alerts",
                "content": json.dumps(
                    {"target_url": target_url, "spider_status": spider_status, "alerts": alerts},
                    ensure_ascii=False,
                ).encode("utf-8"),
                "source": f"zap api {base} spider scan {scan_id}",
            }
        ]
        return AdapterOutcome(
            status="executed",
            summary=(
                f"OWASP ZAP 被动基线检查完成：spider {spider_status}%，"
                f"读取 {len(findings)} 条告警（high {by_risk['high']} / medium {by_risk['medium']} / low {by_risk['low']}）"
            ),
            findings=findings,
            metrics=metrics,
            evidence=evidence,
            limitations=limitations,
            tool_version=zap_version,
        )