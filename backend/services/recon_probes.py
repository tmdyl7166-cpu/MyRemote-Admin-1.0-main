"""进程内侦察探针（真实执行，不依赖任何外部二进制）

设计约束：
1. 每条探针都真实发起网络动作（DNS 解析 / TLS 握手 / HTTP 请求 / TCP 连接），
   失败就把失败原因原样返回，绝不编造“未发现异常”；
2. 请求类探针一律走 `HttpBudget`（次数预算、DNS 固定、对端 IP 校验、响应字节上限）；
3. 端口探针只按固定小端口表逐个 TCP 连接，单次 0.4s 超时，最多 16 个端口，
   不端口全扫、不做 SYN 半开、不识别服务版本——它是“轻量连通面”，不是 Nmap；
4. 返回值结构与 `capabilities.unified_result` 的字段一致，便于上层统一消费。
"""

from __future__ import annotations

import ipaddress
import socket
import ssl
import time
from typing import Any, Dict, List, Optional, Tuple

STATUS_OK = "executed"
STATUS_BLOCKED = "blocked"
STATUS_ERROR = "error"

# 轻量端口面：只查这些常见端口，且单目标最多 16 个
PORT_SURFACE_PORTS: Tuple[int, ...] = (
    21, 22, 23, 25, 53, 80, 110, 143, 443, 445,
    3306, 3389, 5432, 6379, 8080, 8443,
)
PORT_CONNECT_TIMEOUT = 0.4
MAX_TCP_CANDIDATES = 16

SECURITY_HEADERS = (
    ("strict-transport-security", "强制 HTTPS（HSTS）"),
    ("content-security-policy", "内容安全策略（CSP）"),
    ("x-content-type-options", "禁止内容类型嗅探"),
    ("x-frame-options", "防点击劫持"),
    ("referrer-policy", "来源信息控制"),
    ("permissions-policy", "浏览器能力限制"),
)


def _result(
    *,
    status: str,
    summary: str,
    findings: Optional[List[Dict[str, Any]]] = None,
    evidence: Optional[List[Dict[str, Any]]] = None,
    metrics: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "summary": summary,
        "findings": findings or [],
        "evidence": evidence or [],
        "metrics": metrics or {},
        "error": error,
    }


# --------------------------------------------------------------------------- DNS


def dns_profile(host: str, timeout: float = 3.0) -> Dict[str, Any]:
    """解析域名：A/AAAA 地址 + 反向解析。真实走系统解析器。"""
    started = time.monotonic()
    host = (host or "").strip()
    if not host:
        return _result(status=STATUS_ERROR, summary="没有可解析的主机名", error="empty host")
    ips: List[str] = []
    families: Dict[str, List[str]] = {"ipv4": [], "ipv6": []}
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return _result(
            status=STATUS_ERROR,
            summary=f"域名 {host} 解析失败：{exc}",
            error=f"{type(exc).__name__}: {exc}",
            metrics={"elapsed_ms": int((time.monotonic() - started) * 1000)},
        )
    for info in infos:
        ip = info[4][0]
        if ip in ips:
            continue
        ips.append(ip)
        families["ipv6" if ":" in ip else "ipv4"].append(ip)

    ptr: Dict[str, Optional[str]] = {}
    for ip in ips[:8]:
        try:
            ptr[ip] = socket.gethostbyaddr(ip)[0]
        except (socket.herror, socket.gaierror, OSError):
            ptr[ip] = None

    findings = [
        {"kind": "dns_address", "detail": f"{host} → {ip}", "severity": "info"} for ip in ips
    ]
    if not families["ipv4"] and families["ipv6"]:
        findings.append(
            {"kind": "ipv6_only", "detail": "该域名只有 IPv6 地址，IPv4 侧不可达", "severity": "low"}
        )
    return _result(
        status=STATUS_OK,
        summary=f"{host} 解析到 {len(ips)} 个地址（IPv4 {len(families['ipv4'])} / IPv6 {len(families['ipv6'])}）",
        findings=findings,
        evidence=[
            {
                "type": "dns_resolution",
                "content": {"host": host, "ips": ips, "ptr": ptr},
                "note": "系统解析器真实返回，未经过任何伪造",
            }
        ],
        metrics={"elapsed_ms": int((time.monotonic() - started) * 1000), "addresses": len(ips)},
    )


# --------------------------------------------------------------------------- TLS


def tls_certificate(host: str, port: int = 443, timeout: float = 5.0) -> Dict[str, Any]:
    """与目标做一次真实 TLS 握手，读取证书主体/签发者/有效期/SAN 与协商版本。"""
    started = time.monotonic()
    host = (host or "").strip()
    if not host:
        return _result(status=STATUS_ERROR, summary="没有可握手的主机名", error="empty host")
    context = ssl.create_default_context()
    context.check_hostname = False  # 只读取证书信息，不把"证书不受信"当成执行失败
    context.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, int(port)), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert() or {}
                version = tls.version()
                cipher = tls.cipher()
    except (socket.timeout, socket.gaierror, ConnectionRefusedError, OSError, ssl.SSLError) as exc:
        return _result(
            status=STATUS_ERROR,
            summary=f"{host}:{port} TLS 握手失败：{exc}",
            error=f"{type(exc).__name__}: {exc}",
            metrics={"elapsed_ms": int((time.monotonic() - started) * 1000)},
        )

    subject = {k: v for item in cert.get("subject", ()) for k, v in item}
    issuer = {k: v for item in cert.get("issuer", ()) for k, v in item}
    san = [value for kind, value in cert.get("subjectAltName", ()) if kind.lower() == "dns"]
    not_after = cert.get("notAfter")
    findings: List[Dict[str, Any]] = []
    if subject.get("commonName"):
        findings.append(
            {"kind": "tls_subject", "detail": f"证书主体 {subject.get('commonName')}", "severity": "info"}
        )
    if not_after:
        findings.append(
            {"kind": "tls_expiry", "detail": f"证书到期时间 {not_after}", "severity": "info"}
        )
    if version and version not in ("TLSv1.2", "TLSv1.3"):
        findings.append(
            {"kind": "tls_weak_version", "detail": f"协商到较旧协议版本 {version}", "severity": "medium"}
        )
    if not cert:
        findings.append(
            {
                "kind": "tls_no_peer_cert",
                "detail": "握手成功但未取到证书（目标可能不是标准 TLS 服务）",
                "severity": "low",
            }
        )
    return _result(
        status=STATUS_OK,
        summary=f"{host}:{port} TLS 握手成功，协议 {version or '未知'}，证书主体 {subject.get('commonName') or '未提供'}",
        findings=findings,
        evidence=[
            {
                "type": "tls_certificate",
                "content": {
                    "host": host,
                    "port": port,
                    "subject": subject,
                    "issuer": issuer,
                    "not_after": not_after,
                    "san": san[:20],
                    "tls_version": version,
                    "cipher": cipher[0] if cipher else None,
                },
            }
        ],
        metrics={"elapsed_ms": int((time.monotonic() - started) * 1000)},
    )


# --------------------------------------------------------------------------- HTTP


def _http_get(
    url: str, *, expected_ips: Optional[List[str]], max_requests: int = 1, timeout: float = 5.0
) -> Tuple[Optional[Any], Optional[str], Optional[str], int]:
    """受预算约束的 GET；返回 (response, blocked_reason, failure, requests_used)。"""
    from backend.services.runners.base import HttpBudget, RunnerBlocked

    try:
        with HttpBudget(
            max_requests=max_requests, timeout_seconds=timeout, expected_ips=expected_ips
        ) as budget:
            response = budget.get(url)
            return response, None, None, budget.requests_sent
    except RunnerBlocked as exc:
        return None, getattr(exc, "reason", str(exc)), None, 0
    except Exception as exc:  # noqa: BLE001 - 真实网络故障统一收敛
        return None, None, f"{type(exc).__name__}: {exc}", 0


def http_security_headers(
    url: str, *, expected_ips: Optional[List[str]] = None, timeout: float = 5.0
) -> Dict[str, Any]:
    """抓一次响应头，检查基础安全设置是否到位。"""
    started = time.monotonic()
    response, blocked, failure, used = _http_get(
        url, expected_ips=expected_ips, max_requests=1, timeout=timeout
    )
    if blocked:
        return _result(status=STATUS_BLOCKED, summary=blocked, error=blocked)
    if failure or response is None:
        return _result(
            status=STATUS_ERROR,
            summary=f"读取响应头失败：{failure}",
            error=failure,
            metrics={"requests_sent": used, "elapsed_ms": int((time.monotonic() - started) * 1000)},
        )
    headers = {k.lower(): v for k, v in response.headers.items()}
    present: List[Dict[str, str]] = []
    missing: List[Dict[str, str]] = []
    for name, label in SECURITY_HEADERS:
        if name in headers:
            present.append({"header": name, "label": label, "value": headers[name][:120]})
        else:
            missing.append({"header": name, "label": label})
    findings = [
        {
            "kind": "missing_security_header",
            "detail": f"缺少 {item['label']}（{item['header']}）",
            "severity": "low",
        }
        for item in missing
    ]
    if headers.get("server"):
        findings.append(
            {"kind": "server_banner", "detail": f"服务器标识 {headers['server'][:80]}", "severity": "info"}
        )
    return _result(
        status=STATUS_OK,
        summary=f"{url} 返回 {response.status_code}；安全响应头命中 {len(present)}/{len(SECURITY_HEADERS)}，缺 {len(missing)} 项",
        findings=findings,
        evidence=[
            {
                "type": "http_headers",
                "content": {
                    "url": url,
                    "status_code": response.status_code,
                    "present": present,
                    "missing": [item["header"] for item in missing],
                    "server": headers.get("server"),
                },
            }
        ],
        metrics={
            "requests_sent": used,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "headers_present": len(present),
            "headers_missing": len(missing),
        },
    )


def policy_files(
    url: str, *, expected_ips: Optional[List[str]] = None, timeout: float = 5.0
) -> Dict[str, Any]:
    """读 robots.txt 与 /.well-known/security.txt（两个公开文件，共 2 次请求）。"""
    from urllib.parse import urljoin, urlparse

    started = time.monotonic()
    parsed = urlparse(url if "://" in url else f"http://{url}")
    root = f"{parsed.scheme}://{parsed.netloc}/"
    targets = [("robots.txt", urljoin(root, "robots.txt")), ("security.txt", urljoin(root, ".well-known/security.txt"))]
    entries: List[Dict[str, Any]] = []
    requests_used = 0
    blocked: Optional[str] = None
    for label, target_url in targets:
        response, block, failure, used = _http_get(
            target_url, expected_ips=expected_ips, max_requests=1, timeout=timeout
        )
        requests_used += used
        if block:
            blocked = block
            break
        if failure or response is None:
            entries.append({"name": label, "url": target_url, "exists": False, "note": failure or "请求失败"})
            continue
        body = (response.text or "")[:400]
        entries.append(
            {
                "name": label,
                "url": target_url,
                "exists": response.status_code == 200,
                "status_code": response.status_code,
                "size": len(body),
                "preview": body[:160],
            }
        )
    if blocked:
        return _result(status=STATUS_BLOCKED, summary=blocked, error=blocked)
    found = [item["name"] for item in entries if item.get("exists")]
    findings = [
        {
            "kind": "policy_file_missing",
            "detail": f"未找到 {item['name']}（状态 {item.get('status_code', '无响应')}）",
            "severity": "info",
        }
        for item in entries
        if not item.get("exists")
    ]
    return _result(
        status=STATUS_OK,
        summary=f"公开策略文件命中 {len(found)}/{len(targets)}" + (f"（{', '.join(found)}）" if found else ""),
        findings=findings,
        evidence=[{"type": "policy_files", "content": {"root": root, "entries": entries}}],
        metrics={
            "requests_sent": requests_used,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "found": len(found),
        },
    )


# --------------------------------------------------------------------------- TCP


def port_surface(
    host: str, *, ports: Optional[List[int]] = None, timeout: float = PORT_CONNECT_TIMEOUT
) -> Dict[str, Any]:
    """对单个主机做轻量 TCP 连通探测（固定小端口表，逐端口 0.4s 超时）。"""
    started = time.monotonic()
    host = (host or "").strip()
    if not host:
        return _result(status=STATUS_ERROR, summary="没有可探测的主机", error="empty host")
    candidate = list(ports or PORT_SURFACE_PORTS)[:MAX_TCP_CANDIDATES]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return _result(
            status=STATUS_ERROR,
            summary=f"端口探针只接受 IP 地址，收到 {host}（域名请先解析）",
            error="host not an ip literal",
        )
    opened: List[Dict[str, Any]] = []
    closed: List[Dict[str, Any]] = []
    for port in candidate:
        port_started = time.monotonic()
        try:
            with socket.create_connection((host, int(port)), timeout=timeout):
                opened.append({"port": int(port), "elapsed_ms": int((time.monotonic() - port_started) * 1000)})
        except (socket.timeout, ConnectionRefusedError, OSError) as exc:
            closed.append({"port": int(port), "reason": f"{type(exc).__name__}"})
    findings = [
        {"kind": "open_port", "detail": f"{host}:{item['port']} 可连接", "severity": "info"} for item in opened
    ]
    if not opened:
        findings.append(
            {
                "kind": "no_open_port",
                "detail": f"固定端口表内没有可连接端口（{len(candidate)} 个已尝试）",
                "severity": "info",
            }
        )
    return _result(
        status=STATUS_OK,
        summary=f"{host} 固定端口表探测完成：开放 {len(opened)} / 尝试 {len(candidate)}",
        findings=findings,
        evidence=[
            {
                "type": "tcp_surface",
                "content": {"host": host, "open": opened, "closed": closed, "ports_tried": candidate},
                "note": "逐端口 TCP connect，不做 SYN 半开、不识别服务版本",
            }
        ],
        metrics={
            "ports_tried": len(candidate),
            "ports_open": len(opened),
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        },
    )


# --------------------------------------------------------------------------- 会话与跳转

def cookie_attributes(url: str, *, expected_ips: Optional[List[str]] = None, timeout: float = 5.0) -> Dict[str, Any]:
    """读一次响应的 Set-Cookie，检查 Secure / HttpOnly / SameSite 这些基础属性。

    只解析响应头，不发送任何 Cookie，也不登录。
    """
    started = time.monotonic()
    response, blocked, failure, used = _http_get(url, expected_ips=expected_ips, max_requests=1, timeout=timeout)
    if blocked:
        return _result(status=STATUS_BLOCKED, summary=blocked, error=blocked)
    if failure or response is None:
        return _result(
            status=STATUS_ERROR,
            summary=f"读取 Cookie 属性失败：{failure}",
            error=failure,
            metrics={"requests_sent": used},
        )
    raw_cookies = [value for name, value in response.headers.multi_items() if name.lower() == "set-cookie"]
    cookies: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    for raw in raw_cookies:
        parts = [part.strip() for part in raw.split(";")]
        name = parts[0].split("=")[0].strip() if parts else ""
        lowered = raw.lower()
        flags = {
            "secure": "secure" in lowered,
            "httponly": "httponly" in lowered,
            "samesite": next((p.split("=", 1)[1].strip() for p in parts if p.lower().startswith("samesite=")), None),
        }
        cookies.append({"name": name, "flags": flags, "raw_length": len(raw)})
        if not flags["secure"]:
            findings.append({"kind": "cookie_missing_secure", "detail": f"Cookie {name} 没有 Secure", "severity": "medium"})
        if not flags["httponly"]:
            findings.append({"kind": "cookie_missing_httponly", "detail": f"Cookie {name} 没有 HttpOnly", "severity": "medium"})
        if not flags["samesite"]:
            findings.append({"kind": "cookie_missing_samesite", "detail": f"Cookie {name} 没有 SameSite", "severity": "low"})
    if not raw_cookies:
        findings.append({"kind": "no_set_cookie", "detail": "这次响应没有下发 Cookie", "severity": "info"})
    return _result(
        status=STATUS_OK,
        summary=f"{url} 返回 {response.status_code}；Set-Cookie {len(cookies)} 条，属性问题 {len(findings)} 条",
        findings=findings,
        evidence=[{"type": "cookie_attributes", "content": {"url": url, "cookies": cookies}}],
        metrics={
            "requests_sent": used,
            "cookies": len(cookies),
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        },
    )


def redirect_behavior(url: str, *, expected_ips: Optional[List[str]] = None, timeout: float = 5.0) -> Dict[str, Any]:
    """不跟随重定向地请求一次，看跳转目标与 HSTS，判断是否强制 HTTPS。"""
    started = time.monotonic()
    response, blocked, failure, used = _http_get(url, expected_ips=expected_ips, max_requests=1, timeout=timeout)
    if blocked:
        return _result(status=STATUS_BLOCKED, summary=blocked, error=blocked)
    if failure or response is None:
        return _result(status=STATUS_ERROR, summary=f"读取跳转行为失败：{failure}", error=failure, metrics={"requests_sent": used})
    location = response.headers.get("location")
    hsts = response.headers.get("strict-transport-security")
    scheme = url.split("://", 1)[0].lower() if "://" in url else "http"
    findings: List[Dict[str, Any]] = []
    if response.status_code in (301, 302, 303, 307, 308):
        target = (location or "").lower()
        findings.append(
            {
                "kind": "redirect",
                "detail": f"{response.status_code} 跳转到 {location or '（无 Location）'}",
                "severity": "info",
            }
        )
        if scheme == "http" and target.startswith("https://"):
            findings.append({"kind": "http_to_https", "detail": "明文入口跳转到 HTTPS，属于正确做法", "severity": "info"})
        if scheme == "http" and target.startswith("http://") and target:
            findings.append({"kind": "plaintext_redirect", "detail": "明文入口仍然跳明文，传输不加密", "severity": "medium"})
    if not hsts:
        findings.append({"kind": "missing_hsts", "detail": "响应没有 HSTS（Strict-Transport-Security）", "severity": "low"})
    return _result(
        status=STATUS_OK,
        summary=f"{url} 返回 {response.status_code}；{'有跳转' if location else '无跳转'}；HSTS {'已设置' if hsts else '未设置'}",
        findings=findings,
        evidence=[
            {
                "type": "redirect_behavior",
                "content": {
                    "url": url,
                    "status_code": response.status_code,
                    "location": location,
                    "hsts": hsts,
                    "follow_redirects": False,
                },
            }
        ],
        metrics={"requests_sent": used, "elapsed_ms": int((time.monotonic() - started) * 1000)},
    )


# --------------------------------------------------------------------------- 注册表

PROBES = {
    "dns_profile": dns_profile,
    "tls_certificate": tls_certificate,
    "http_security_headers": http_security_headers,
    "policy_files": policy_files,
    "port_surface": port_surface,
    "cookie_attributes": cookie_attributes,
    "redirect_behavior": redirect_behavior,
}


def has_probe(probe_key: Optional[str]) -> bool:
    return bool(probe_key) and probe_key in PROBES
