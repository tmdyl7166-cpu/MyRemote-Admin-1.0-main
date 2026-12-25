"""Nmap 适配器（TASK-TOOL-001）

能力：对**已登记并明确授权**的目标做有限 TCP connect 端口可达性检查（`-sT`）。
安全约束：
- 固定参数白名单：`-Pn -n -T3 -sT --max-retries 1 --host-timeout <t>s -p <ports> -oX - <host>`；
- 端口范围由服务端校验（只允许 ``n`` / ``a-b`` 逗号列表，最多 128 个端口），不接受任意字符串；
- 主机只取自环境中已登记目标的地址（过授权网段 + 固定解析地址校验），并再次做主机名字符校验；
- 不做服务版本探测（-sV）、脚本引擎（-sC / --script）、OS 识别、UDP 扫描或规避检测。
"""

from __future__ import annotations

import ipaddress
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from backend.services.environment_service import extract_host, target_base_url
from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    ToolAdapter,
    authorization_gate,
    environment_isolation_reasons,
    target_scope_reasons,
)

DEFAULT_PORTS = "1-100"
MAX_PORTS = 128

_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)


def validate_port_spec(raw: Optional[str]) -> str:
    """校验端口表达式；返回规范化字符串，不合法抛 ValueError。"""
    text = (raw or "").strip() or DEFAULT_PORTS
    if len(text) > 256:
        raise ValueError("端口表达式过长")
    total = 0
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"端口表达式含空段: {text!r}")
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not all(b.isdigit() for b in bounds):
                raise ValueError(f"非法端口范围: {part!r}")
            start, end = int(bounds[0]), int(bounds[1])
            if not (1 <= start <= end <= 65535):
                raise ValueError(f"端口范围越界: {part!r}")
            total += end - start + 1
        else:
            if not part.isdigit():
                raise ValueError(f"非法端口: {part!r}")
            value = int(part)
            if not (1 <= value <= 65535):
                raise ValueError(f"端口越界: {part!r}")
            total += 1
        if total > MAX_PORTS:
            raise ValueError(f"端口数量超过上限 {MAX_PORTS}")
    return text


def validate_host(host: Optional[str]) -> str:
    """主机校验：只接受 IPv4 / IPv6 字面量或合法主机名，拒绝以 '-' 开头的选项注入。"""
    text = (host or "").strip()
    if not text:
        raise ValueError("目标主机为空")
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        pass
    if text.startswith("-") or not _HOSTNAME_RE.match(text):
        raise ValueError(f"非法目标主机: {text!r}")
    return text.lower()


class NmapAdapter(ToolAdapter):
    tool_key = "nmap"
    name = "Nmap"
    adapter_version = "0.1.0"
    kind = "cli"
    requires_target = True
    binary_candidates = ["nmap"]
    version_args = ["--version"]
    capabilities = ["network.port_check"]
    limitations = [
        "仅 TCP connect 端口扫描（-sT），不做服务版本探测、脚本扫描、操作系统识别或 UDP 扫描",
        "只扫描环境中已登记且通过授权网段 / 固定解析地址校验的目标主机",
        "开放端口本身不等于漏洞；只说明该端口可达",
    ]

    # ---- 阶段 4：环境检测 ----

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons: List[str] = []
        details: Dict[str, Any] = {}
        env, target = ctx.environment, ctx.target
        if env is None:
            reasons.append("未提供环境上下文，无法判定兼容性")
        if target is None:
            reasons.append("未提供已登记目标（target）")
        if env is not None and target is not None:
            isolation = environment_isolation_reasons(env)
            scope = target_scope_reasons(env, target)
            reasons.extend(isolation)
            reasons.extend(scope)
            details["isolation_reasons"] = isolation
            details["scope_reasons"] = scope
            details["target_address"] = target.address
        return AdapterCheck(ok=not reasons, reasons=reasons, details=details)

    # ---- 阶段 5：授权检查 ----

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project)

    # ---- 命令构造 ----

    def build_command(self, ctx: AdapterContext, binary: str) -> List[str]:
        if ctx.target is None:
            raise ValueError("缺少目标，无法构造 nmap 命令")
        host = validate_host(extract_host(target_base_url(ctx.target)) or extract_host(ctx.target.address))
        port_spec = validate_port_spec(ctx.ports)
        timeout = max(5, min(int(ctx.timeout_seconds or 30), 300))
        host_timeout = max(3, timeout - 2)
        return [
            binary,
            "-Pn",
            "-n",
            "-T3",
            "-sT",
            "--max-retries",
            "1",
            "--host-timeout",
            f"{host_timeout}s",
            "-p",
            port_spec,
            "-oX",
            "-",
            host,
        ]

    # ---- 输出解析 ----

    def parse_output(self, proc: Dict[str, Any], ctx: AdapterContext) -> AdapterOutcome:
        limitations = list(self.limitations)
        raw: bytes = proc.get("stdout") or b""
        elapsed_ms = proc.get("elapsed_ms")
        if proc.get("timed_out") or proc.get("error"):
            return AdapterOutcome(
                status="failed",
                summary=f"Nmap 端口检查失败：{proc.get('error') or '执行超时'}",
                error=proc.get("error") or "执行超时",
                metrics={"elapsed_ms": elapsed_ms},
                evidence=[],
                limitations=limitations,
            )
        if not raw.strip():
            return AdapterOutcome(
                status="failed",
                summary="Nmap 端口检查失败：没有输出 XML",
                error="nmap 输出为空",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            return AdapterOutcome(
                status="failed",
                summary=f"Nmap 输出解析失败：{exc}",
                error=f"XML 解析失败: {exc}",
                metrics={"elapsed_ms": elapsed_ms},
                limitations=limitations,
            )

        findings: List[Dict[str, Any]] = []
        ports_scanned = 0
        hosts = root.findall("host")
        for host_el in hosts:
            addr_el = host_el.find("address")
            addr = addr_el.get("addr") if addr_el is not None else (ctx.target.address if ctx.target is not None else "")
            for port_el in host_el.findall("./ports/port"):
                ports_scanned += 1
                portid = port_el.get("portid") or ""
                proto = port_el.get("protocol") or "tcp"
                state_el = port_el.find("state")
                state = state_el.get("state") if state_el is not None else "unknown"
                svc_el = port_el.find("service")
                svc_name = svc_el.get("name") if svc_el is not None else None
                if state == "open":
                    findings.append(
                        {
                            "kind": "open_port",
                            "severity": "info",
                            "summary": f"{addr} {proto}/{portid} 开放"
                            + (f"（{svc_name}）" if svc_name else ""),
                            "detail": f"nmap state=open reason={state_el.get('reason') if state_el is not None else ''}",
                            "location": f"{addr}:{portid}/{proto}",
                            "port": int(portid) if portid.isdigit() else portid,
                            "protocol": proto,
                            "service": svc_name,
                        }
                    )

        metrics = {
            "hosts": len(hosts),
            "ports_scanned": ports_scanned,
            "open_ports": len(findings),
            "elapsed_ms": elapsed_ms,
        }
        evidence = [
            {
                "data_type": "nmap_xml",
                "content": raw,
                "source": f"nmap -sT {' '.join(cmd_tail(ctx))}",
            }
        ]
        return AdapterOutcome(
            status="executed",
            summary=f"Nmap 端口检查完成：检查 {ports_scanned} 个端口，发现 {len(findings)} 个开放端口",
            findings=findings,
            metrics=metrics,
            evidence=evidence,
            limitations=limitations,
            tool_version=None,
        )


def cmd_tail(ctx: AdapterContext) -> List[str]:
    """仅用于证据来源描述（不含可执行文件路径）。"""
    host = ctx.target.address if ctx.target is not None else ""
    return [f"ports={ctx.ports or DEFAULT_PORTS}", f"host={host}"]