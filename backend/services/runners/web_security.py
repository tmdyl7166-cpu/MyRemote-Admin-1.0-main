"""Web 基础安全配置检查执行器（受限 HTTP GET）"""

import hashlib
import json
import re
import time
from typing import Any, Dict, List

from backend.services.environment_service import target_base_url
from backend.services.runners.base import (
    BaseRunner,
    HttpBudget,
    RunnerBlocked,
    RunnerContext,
    RunnerEvidence,
    RunnerMetadata,
    RunnerResult,
)


class WebSecurityRunner(BaseRunner):
    metadata = RunnerMetadata(
        runner_key="web_security_runner",
        name="Web Security Runner",
        version="1.0.0",
        purpose="对登记的自建测试 Web 服务执行基础安全配置检查（HTTPS/安全响应头/信息泄露），仅发送受限 GET 请求。",
        category="web_security",
        default_max_requests=5,
    )

    def execute(self, ctx: RunnerContext) -> RunnerResult:
        url = target_base_url(ctx.target)
        headers_out: Dict[str, str] = {}
        checks: List[Dict[str, Any]] = []
        status_code = None
        body = b""
        elapsed_ms = 0
        error = None
        requests_sent = 0

        try:
            started = time.monotonic()
            with HttpBudget(
                max_requests=ctx.max_requests,
                timeout_seconds=ctx.timeout_seconds,
                expected_ips=list(ctx.target.verified_ips or []),
                max_response_bytes=ctx.max_response_bytes,
                max_file_bytes=ctx.max_file_bytes,
            ) as budget:
                resp = budget.get(url)
                requests_sent = budget.requests_sent
            elapsed_ms = int((time.monotonic() - started) * 1000)
            status_code = resp.status_code
            body = resp.content or b""
            headers_out = {k.lower(): v for k, v in resp.headers.items()}
        except RunnerBlocked:
            raise
        except Exception as exc:  # noqa: BLE001
            error = f"{exc.__class__.__name__}: {exc}"

        if error is None:
            checks = self._evaluate_headers(url, headers_out)

        passed = sum(1 for c in checks if c["passed"])
        failed = sum(1 for c in checks if not c["passed"])
        body_sha256 = hashlib.sha256(body).hexdigest()

        output: Dict[str, Any] = {
            "target_url": url,
            "requests_sent": requests_sent,
            "max_requests": ctx.max_requests,
            "timeout_seconds": ctx.timeout_seconds,
            "status_code": status_code,
            "elapsed_ms": elapsed_ms,
            "response_headers": headers_out,
            "body_size": len(body),
            "body_sha256": body_sha256,
            "findings": checks,
            "checks_passed": passed,
            "checks_failed": failed,
        }
        if error:
            output["error"] = error

        raw_evidence = json.dumps(
            {
                "target_url": url,
                "status_code": status_code,
                "headers": headers_out,
                "body_size": len(body),
                "body_sha256": body_sha256,
                "elapsed_ms": elapsed_ms,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        findings_evidence = json.dumps(
            {"target_url": url, "findings": checks}, ensure_ascii=False, indent=2
        ).encode("utf-8")

        evidence = [
            RunnerEvidence(
                data_type="raw_http_response",
                content=raw_evidence,
                source=f"http_get {url}",
            ),
            RunnerEvidence(
                data_type="web_security_findings",
                content=findings_evidence,
                source=f"analysis {url}",
                access_status="none",
                transfer_status="none",
            ),
        ]

        if error:
            return RunnerResult(
                status="failed",
                summary=f"Web 基础安全配置检查失败：无法完成受限 GET 请求（{error}）",
                output=output,
                evidence=evidence,
                error=error,
            )

        return RunnerResult(
            status="executed",
            summary=f"Web 基础安全配置检查完成：{passed} 项通过，{failed} 项未通过（共 {len(checks)} 项）",
            output=output,
            evidence=evidence,
        )

    @staticmethod
    def _evaluate_headers(url: str, headers: Dict[str, str]) -> List[Dict[str, Any]]:
        def check(name: str, passed: bool, detail: str) -> Dict[str, Any]:
            return {"name": name, "passed": bool(passed), "detail": detail}

        https = url.lower().startswith("https://")
        hsts = headers.get("strict-transport-security")
        csp = headers.get("content-security-policy")
        xcto = headers.get("x-content-type-options", "")
        xfo = headers.get("x-frame-options")
        referrer = headers.get("referrer-policy")
        powered_by = headers.get("x-powered-by")
        server = headers.get("server")

        checks = [
            check("https_enabled", https, "目标使用 HTTPS" if https else "目标未使用 HTTPS"),
            check(
                "hsts_header",
                bool(hsts) and https,
                f"Strict-Transport-Security: {hsts}" if hsts else "缺少 Strict-Transport-Security 响应头",
            ),
            check(
                "csp_header",
                bool(csp),
                "已配置 Content-Security-Policy" if csp else "缺少 Content-Security-Policy 响应头",
            ),
            check(
                "x_content_type_options",
                xcto.lower() == "nosniff",
                f"X-Content-Type-Options: {xcto}" if xcto else "缺少 X-Content-Type-Options 响应头",
            ),
            check(
                "x_frame_options",
                bool(xfo),
                f"X-Frame-Options: {xfo}" if xfo else "缺少 X-Frame-Options 响应头",
            ),
            check(
                "referrer_policy",
                bool(referrer),
                f"Referrer-Policy: {referrer}" if referrer else "缺少 Referrer-Policy 响应头",
            ),
            check(
                "x_powered_by_absent",
                powered_by is None,
                "未暴露 X-Powered-By" if powered_by is None else f"暴露 X-Powered-By: {powered_by}",
            ),
            check(
                "server_version_hidden",
                not (server and re.search(r"\d+\.\d+", server)),
                "Server 头未暴露具体版本" if not (server and re.search(r"\d+\.\d+", server)) else f"Server 头暴露版本: {server}",
            ),
        ]
        return checks
