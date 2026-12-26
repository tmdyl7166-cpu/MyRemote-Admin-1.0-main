"""HTTP 客户端适配器（TASK-TOOL-001 第一批 / 内置 Python，无外部二进制）

做什么：对一个**已授权目标**发起一次真实 HTTP(S) 请求，记录状态码、响应头、正文长度与
SHA-256，并按安全基线检查常见缺失的安全响应头。

不做什么：
- 不跟随重定向（`Location` 原样记下来，避免被引到授权范围外）；
- 不发 POST、不带凭据、不做 fuzz / 爆破；
- 不把"请求成功"当成"安全"：结论只描述观测到的事实。

安全边界：请求目标必须与传入的 `ctx.target` 一致（同地址或解析到同一 IP），
环境隔离与项目/环境授权由适配器门禁 + `services/tool_run.py` 双层校验。
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from backend.services.tool_adapters.base import (
    AdapterContext,
    AdapterOutcome,
    PythonAdapter,
    authorization_gate,
    environment_isolation_reasons,
)

SECURITY_HEADERS = {
    "strict-transport-security": ("info", "缺少 HSTS（Strict-Transport-Security）"),
    "x-content-type-options": ("low", "缺少 X-Content-Type-Options"),
    "content-security-policy": ("info", "缺少 Content-Security-Policy"),
    "x-frame-options": ("low", "缺少 X-Frame-Options（且无 CSP frame-ancestors）"),
    "referrer-policy": ("info", "缺少 Referrer-Policy"),
}


def _resolve_ips(host: str) -> List[str]:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return []
    ips: List[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in ips:
            ips.append(addr)
    return ips


class HttpProbeAdapter(PythonAdapter):
    tool_key = "http_probe"
    name = "HTTP 客户端适配器"
    adapter_version = "1.0.0"
    capabilities = ["http"]
    requires_target = True
    limitations = [
        "只发一次 GET/HEAD 请求，不跟随重定向，不代表整站安全状况",
        "安全响应头检查是基线提示，不等于存在可利用漏洞",
    ]

    # ---- 参数 ----

    def build_request_spec(self, ctx: AdapterContext) -> Dict[str, Any]:
        params = dict(ctx.params or {})
        target = ctx.target
        url = (params.get("url") or "").strip()
        method = str(params.get("method") or "GET").upper()
        if method not in ("GET", "HEAD"):
            raise ValueError("method 只允许 GET / HEAD（本适配器不发写请求）")
        if not url:
            if target is None:
                raise ValueError("未提供 url，且没有已登记的 target 上下文")
            scheme = (getattr(target, "protocol", None) or "http").lower()
            if scheme not in ("http", "https"):
                scheme = "http"
            host = getattr(target, "address", "") or ""
            port = getattr(target, "port", None)
            path = getattr(target, "path", None) or "/"
            if not path.startswith("/"):
                path = "/" + path
            default_port = 443 if scheme == "https" else 80
            host_part = host if port in (None, default_port) else f"{host}:{port}"
            url = f"{scheme}://{host_part}{path}"
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"只允许 http/https，收到 {parsed.scheme or '空'}")
        if not parsed.hostname:
            raise ValueError("URL 缺少主机名")
        if target is not None:
            target_host = (getattr(target, "address", "") or "").strip()
            same_host = parsed.hostname == target_host
            if not same_host:
                target_ips = set(_resolve_ips(target_host)) if target_host else set()
                req_ips = set(_resolve_ips(parsed.hostname))
                if not target_ips or not req_ips or not (target_ips & req_ips):
                    raise ValueError(
                        f"请求主机 {parsed.hostname} 与已登记目标 {target_host or '(空)'} 不一致，拒绝越界请求"
                    )
        return {"url": url, "method": method, "host": parsed.hostname, "scheme": parsed.scheme}

    def compatibility(self, ctx: AdapterContext) -> Any:
        reasons = environment_isolation_reasons(ctx.environment) if ctx.environment is not None else []
        if ctx.environment is None:
            reasons.append("未提供环境上下文，无法判定兼容性")
        if ctx.target is None:
            reasons.append("未提供已登记目标（target）")
        from backend.services.tool_adapters.base import AdapterCheck

        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> Any:
        return authorization_gate(ctx.environment, ctx.project)

    # ---- 真实请求 ----

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:
        spec = self.build_request_spec(ctx)
        budget = int(getattr(ctx, "max_output_bytes", 0) or 262144)
        budget = max(4096, min(budget, 2 * 1024 * 1024))
        timeout = max(3, min(int(ctx.timeout_seconds or 30), 120))
        started = time.monotonic()
        request = urllib.request.Request(spec["url"], method=spec["method"], headers={"User-Agent": "MyRemote-ToolAdapter/1.0"})

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
                return None  # 不跟随，交给 HTTPError 分支读取 3xx 响应

        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=timeout) as response:
                status_code = int(response.status)
                headers = {k.lower(): v for k, v in response.headers.items()}
                raw = response.read(budget + 1) if spec["method"] == "GET" else b""
        except urllib.error.HTTPError as exc:
            status_code = int(exc.code)
            headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
            try:
                raw = exc.read(budget + 1) if spec["method"] == "GET" else b""
            except Exception:  # noqa: BLE001 - 读取错误响应体失败不影响结论
                raw = b""
        except (urllib.error.URLError, OSError, socket.timeout) as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            reason = getattr(exc, "reason", exc)
            return AdapterOutcome(
                status="failed",
                summary=f"HTTP 请求失败：{reason}",
                error=f"{exc.__class__.__name__}: {reason}",
                metrics={"elapsed_ms": elapsed_ms, "url": spec["url"]},
                limitations=list(self.limitations),
            )
        elapsed_ms = int((time.monotonic() - started) * 1000)
        truncated = len(raw) > budget
        body = raw[:budget]
        digest = hashlib.sha256(body).hexdigest()
        header_text = "\n".join(f"{k}: {v}" for k, v in sorted(headers.items()))

        findings: List[Dict[str, Any]] = []
        missing_headers: List[str] = []
        for header, (severity, message) in SECURITY_HEADERS.items():
            if header not in headers:
                if header == "x-frame-options" and "content-security-policy" in headers:
                    continue
                missing_headers.append(header)
                findings.append(
                    {
                        "kind": "http_header_missing",
                        "severity": severity,
                        "summary": f"{message}（{spec['url']}）",
                        "detail": {"header": header, "status_code": status_code},
                    }
                )
        if spec["scheme"] == "http":
            findings.append(
                {
                    "kind": "http_plaintext",
                    "severity": "medium",
                    "summary": f"目标使用明文 HTTP：{spec['url']}",
                    "detail": {"url": spec["url"]},
                }
            )
        if headers.get("server"):
            findings.append(
                {
                    "kind": "server_banner",
                    "severity": "info",
                    "summary": f"响应头暴露 Server 版本信息：{headers['server']}",
                    "detail": {"server": headers["server"]},
                }
            )
        summary_bits = [f"{spec['method']} {spec['url']} → {status_code}", f"正文 {len(body)} 字节"]
        if truncated:
            summary_bits.append("正文已按预算截断")
        if headers.get("location"):
            summary_bits.append(f"重定向到 {headers['location']}（未跟随）")
        return AdapterOutcome(
            status="executed",
            summary="；".join(summary_bits),
            findings=findings,
            metrics={
                "status_code": status_code,
                "body_bytes": len(body),
                "body_sha256": digest,
                "missing_security_headers": missing_headers,
                "elapsed_ms": elapsed_ms,
                "truncated": truncated,
                "content_type": headers.get("content-type"),
                "server": headers.get("server"),
                "redirect_location": headers.get("location"),
                "url": spec["url"],
            },
            evidence=[
                {
                    "data_type": "http_response",
                    "content": f"{spec['method']} {spec['url']}\n{header_text}\n\n".encode("utf-8") + body,
                    "source": f"http_probe:{spec['url']}",
                }
            ],
            limitations=list(self.limitations) + ([f"正文截断到 {budget} 字节"] if truncated else []),
        )
