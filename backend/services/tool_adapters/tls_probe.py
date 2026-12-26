"""TLS 检查适配器（TASK-TOOL-001 第一批 / 内置 Python ssl，真实握手）

做什么：对已登记目标做真实 TLS 握手，记录协议版本、加密套件、证书主体/签发者/有效期、
SAN 列表，并**分别**做一次校验握手和一次不校验握手：

- 校验握手（默认信任库）失败 = 证书链不被信任（记录原因，不掩盖）；
- 不校验握手成功 = 至少能建立 TLS 会话（用于读取证书细节）。

不做什么：不做漏洞利用、不做证书伪造、不改任何服务端配置。
"""

from __future__ import annotations

import hashlib
import socket
import ssl
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    PythonAdapter,
    authorization_gate,
    environment_isolation_reasons,
)

EXPIRY_WARN_DAYS = 30


def _cert_name(entries) -> Dict[str, List[str]]:  # noqa: ANN001
    result: Dict[str, List[str]] = {}
    for rdn in entries or []:
        for key, value in rdn:
            result.setdefault(key, []).append(value)
    return result


def _parse_der(der: Optional[bytes]) -> Dict[str, Any]:
    """用 cryptography 解析 DER 证书。

    为什么不只用 `tls.getpeercert()`：在 `CERT_NONE` 下 CPython 直接返回 `{}`，
    拿不到 notAfter / subject / SAN。所以必须用 binary_form 自行解析。
    """
    out: Dict[str, Any] = {}
    if not der:
        return out
    try:
        from cryptography import x509

        cert = x509.load_der_x509_certificate(der)
    except Exception as exc:  # noqa: BLE001 - 解析失败不掩盖，交给上层写 limitations
        out["parse_error"] = f"{exc.__class__.__name__}: {exc}"
        return out
    out["subject"] = {"commonName": [cert.subject.rfc4514_string()]}
    out["issuer"] = {"commonName": [cert.issuer.rfc4514_string()]}
    out["not_before"] = cert.not_valid_before_utc
    out["not_after"] = cert.not_valid_after_utc
    try:
        san_ext = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        out["san"] = san_ext.get_values_for_type(x509.DNSName)
    except Exception:  # noqa: BLE001 - 没有 SAN 扩展是正常情况
        out["san"] = []
    out["serial"] = format(cert.serial_number, "x")
    out["signature_algorithm"] = cert.signature_algorithm_oid._name  # noqa: SLF001
    return out


class TlsProbeAdapter(PythonAdapter):
    tool_key = "tls_probe"
    name = "TLS 检查适配器"
    adapter_version = "1.0.0"
    capabilities = ["tls"]
    requires_target = True
    limitations = [
        "只看握手与证书元数据，不做协议漏洞（如 Heartbleed）探测",
        "校验握手失败只说明「本机信任库不认这张证书」，不等于站点一定不可用（可能是自签或内网 CA）",
    ]

    def build_spec(self, ctx: AdapterContext) -> Dict[str, Any]:
        params = dict(ctx.params or {})
        target = ctx.target
        host = str(params.get("host") or "").strip()
        if not host and target is not None:
            host = (getattr(target, "address", "") or "").strip()
        if not host:
            raise ValueError("未提供 host，也没有可用的 target 地址")
        default_port = 443
        if target is not None and (getattr(target, "protocol", "") or "").lower() == "https":
            default_port = int(getattr(target, "port", None) or 443)
        port = int(params.get("port") or default_port)
        if not (1 <= port <= 65535):
            raise ValueError(f"端口越界：{port}")
        server_name = str(params.get("server_name") or "").strip() or host
        return {"host": host, "port": port, "server_name": server_name}

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons = environment_isolation_reasons(ctx.environment) if ctx.environment is not None else []
        if ctx.target is None:
            reasons.append("未提供已登记目标（target）")
        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project)

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:
        spec = self.build_spec(ctx)
        timeout = max(3, min(int(ctx.timeout_seconds or 30), 60))
        started = time.monotonic()

        verify_error: Optional[str] = None
        verify_ctx = ssl.create_default_context()
        try:
            with socket.create_connection((spec["host"], spec["port"]), timeout=timeout) as sock:
                with verify_ctx.wrap_socket(sock, server_hostname=spec["server_name"]) as tls:
                    verified = True
                    _ = tls.version()
        except ssl.SSLCertVerificationError as exc:
            verified = False
            verify_error = f"{exc.__class__.__name__}: {exc.verify_message or exc}"
        except (ssl.SSLError, OSError) as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return AdapterOutcome(
                status="failed",
                summary=f"TLS 握手失败：{spec['host']}:{spec['port']} — {exc}",
                error=f"{exc.__class__.__name__}: {exc}",
                metrics={"host": spec["host"], "port": spec["port"], "elapsed_ms": elapsed_ms},
                limitations=list(self.limitations),
            )

        inspect_ctx = ssl.create_default_context()
        inspect_ctx.check_hostname = False
        inspect_ctx.verify_mode = ssl.CERT_NONE
        try:
            with socket.create_connection((spec["host"], spec["port"]), timeout=timeout) as sock:
                with inspect_ctx.wrap_socket(sock, server_hostname=spec["server_name"]) as tls:
                    protocol = tls.version()
                    cipher = tls.cipher()
                    der = tls.getpeercert(binary_form=True)
                    cert = tls.getpeercert()
        except (ssl.SSLError, OSError) as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return AdapterOutcome(
                status="failed",
                summary=f"TLS 不校验握手也失败：{exc}",
                error=f"{exc.__class__.__name__}: {exc}",
                metrics={"host": spec["host"], "port": spec["port"], "elapsed_ms": elapsed_ms},
                limitations=list(self.limitations),
            )

        elapsed_ms = int((time.monotonic() - started) * 1000)
        cert = cert or {}
        parsed = _parse_der(der)
        not_before_dt = parsed.get("not_before")
        not_after_dt = parsed.get("not_after")
        not_before_raw = (
            not_before_dt.isoformat() if not_before_dt else cert.get("notBefore")
        )
        not_after_raw = not_after_dt.isoformat() if not_after_dt else cert.get("notAfter")
        days_left: Optional[int] = None
        expires_at: Optional[str] = None
        if not_after_dt is not None:
            days_left = (not_after_dt - datetime.now(timezone.utc)).days
            expires_at = not_after_dt.isoformat()
        elif cert.get("notAfter"):
            try:
                expires_epoch = ssl.cert_time_to_seconds(cert["notAfter"])
                expires = datetime.fromtimestamp(expires_epoch, tz=timezone.utc)
                days_left = (expires - datetime.now(timezone.utc)).days
                expires_at = expires.isoformat()
            except (ValueError, OverflowError):
                days_left = None
        subject = parsed.get("subject") or _cert_name(cert.get("subject"))
        issuer = parsed.get("issuer") or _cert_name(cert.get("issuer"))
        san = parsed.get("san")
        if san is None:
            san = [value for kind, value in (cert.get("subjectAltName") or []) if kind == "DNS"]
        fingerprint = hashlib.sha256(der).hexdigest() if der else None
        limitations = list(self.limitations)
        if parsed.get("parse_error"):
            limitations.append(f"证书 DER 解析失败，证书细节可能缺失：{parsed['parse_error']}")

        findings: List[Dict[str, Any]] = []
        if not verified:
            findings.append(
                {
                    "kind": "tls_certificate_untrusted",
                    "severity": "medium",
                    "summary": f"{spec['server_name']}:{spec['port']} 证书链不被本机信任库接受",
                    "detail": {"reason": verify_error},
                }
            )
        if protocol and protocol in ("TLSv1", "TLSv1.1", "SSLv3", "SSLv2"):
            findings.append(
                {
                    "kind": "tls_weak_protocol",
                    "severity": "high",
                    "summary": f"协商到的协议版本过旧：{protocol}",
                    "detail": {"protocol": protocol},
                }
            )
        if days_left is not None and days_left < 0:
            findings.append(
                {
                    "kind": "tls_certificate_expired",
                    "severity": "high",
                    "summary": f"证书已过期 {-days_left} 天（到期 {not_after_raw}）",
                    "detail": {"not_after": not_after_raw},
                }
            )
        elif days_left is not None and days_left <= EXPIRY_WARN_DAYS:
            findings.append(
                {
                    "kind": "tls_certificate_expiring",
                    "severity": "medium",
                    "summary": f"证书将在 {days_left} 天内到期（{not_after_raw}）",
                    "detail": {"not_after": not_after_raw},
                }
            )

        summary = (
            f"{spec['host']}:{spec['port']} TLS {protocol or '未知协议'}，"
            f"套件 {(cipher[0] if cipher else '未知')}，"
            f"证书 {'受信任' if verified else '不受信任'}，"
            f"剩余 {days_left if days_left is not None else '未知'} 天"
        )
        evidence_text = "\n".join(
            [
                f"host={spec['host']}:{spec['port']} sni={spec['server_name']}",
                f"protocol={protocol} cipher={cipher}",
                f"verified={verified} verify_error={verify_error}",
                f"subject={subject} issuer={issuer}",
                f"notBefore={not_before_raw} notAfter={not_after_raw} days_left={days_left}",
                f"san={san}",
                f"sha256={fingerprint}",
            ]
        )
        return AdapterOutcome(
            status="executed",
            summary=summary,
            findings=findings,
            metrics={
                "host": spec["host"],
                "port": spec["port"],
                "server_name": spec["server_name"],
                "protocol": protocol,
                "cipher": cipher[0] if cipher else None,
                "cipher_protocol": cipher[1] if cipher and len(cipher) > 1 else None,
                "cipher_bits": cipher[2] if cipher and len(cipher) > 2 else None,
                "verified": verified,
                "verify_error": verify_error,
                "subject": subject,
                "issuer": issuer,
                "not_before": not_before_raw,
                "not_after": not_after_raw,
                "expires_at": expires_at,
                "days_left": days_left,
                "san": san,
                "serial": parsed.get("serial"),
                "signature_algorithm": parsed.get("signature_algorithm"),
                "sha256_fingerprint": fingerprint,
                "elapsed_ms": elapsed_ms,
            },
            evidence=[
                {"data_type": "tls_handshake", "content": evidence_text.encode("utf-8"), "source": f"tls_probe:{spec['host']}:{spec['port']}"}
            ]
            + ([{"data_type": "tls_certificate_der", "content": der, "source": f"tls_probe:{spec['server_name']}"}] if der else []),
            limitations=limitations,
        )
