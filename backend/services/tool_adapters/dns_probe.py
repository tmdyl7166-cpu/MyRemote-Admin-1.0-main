"""DNS 查询适配器（TASK-TOOL-001 第一批 / 内置 Python + 系统 nslookup）

做什么：对已登记目标做真实 DNS 查询——A / AAAA 用 `socket.getaddrinfo` 实解析；
NS / MX / TXT / CNAME / PTR 用本机 `nslookup`（Windows / Linux 均有）真实查询并解析文本输出。

不做什么：
- 不做区域传送（AXFR）、不做子域爆破、不改 DNS 记录；
- 拿不到就如实说拿不到：`nslookup` 不存在时只返回 A/AAAA，并在 limitations 里写明，
  不用猜的记录类型填充结果。
"""

from __future__ import annotations

import ipaddress
import re
import shutil
import socket
import time
from typing import Any, Dict, List, Optional, Tuple

from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    PythonAdapter,
    authorization_gate,
    environment_isolation_reasons,
    run_subprocess,
)

NSLOOKUP_TYPES = ("NS", "MX", "TXT", "CNAME", "PTR")
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9\-\.]*[A-Za-z0-9])?$")


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


class DnsProbeAdapter(PythonAdapter):
    tool_key = "dns_probe"
    name = "DNS 查询适配器"
    adapter_version = "1.0.0"
    capabilities = ["dns"]
    requires_target = False
    limitations = [
        "只做正向/反向解析与常见记录查询，不做区域传送与子域枚举",
        "记录结果取决于递归解析器当时的缓存，不能等同于权威区文件",
    ]

    def build_spec(self, ctx: AdapterContext) -> Dict[str, Any]:
        params = dict(ctx.params or {})
        name = str(params.get("name") or "").strip()
        if not name and ctx.target is not None:
            name = (getattr(ctx.target, "address", "") or "").strip()
        if not name:
            raise ValueError("未提供 name（域名或 IP），也没有可用的 target 地址")
        if not _is_ip(name) and not HOSTNAME_RE.match(name):
            raise ValueError(f"非法的域名/地址：{name}")
        record_types = params.get("record_types") or ["A", "AAAA"]
        if isinstance(record_types, str):
            record_types = [record_types]
        normalized = []
        for item in record_types:
            value = str(item).upper().strip()
            if value not in ("A", "AAAA", *NSLOOKUP_TYPES):
                raise ValueError(f"不支持的记录类型：{item}")
            if value not in normalized:
                normalized.append(value)
        return {"name": name, "record_types": normalized, "is_ip": _is_ip(name)}

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons = environment_isolation_reasons(ctx.environment) if ctx.environment is not None else []
        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project)

    # ---- 真实查询 ----

    def _query_getaddrinfo(self, name: str, family: int) -> Tuple[List[str], Optional[str]]:
        try:
            infos = socket.getaddrinfo(name, None, family=family, proto=socket.IPPROTO_TCP)
        except OSError as exc:
            return [], f"{exc.__class__.__name__}: {exc}"
        values: List[str] = []
        for info in infos:
            addr = info[4][0]
            if addr not in values:
                values.append(addr)
        return values, None

    def _nslookup(self, name: str, record_type: str) -> Dict[str, Any]:
        binary = shutil.which("nslookup")
        if not binary:
            return {"available": False, "records": [], "error": "本机未找到 nslookup"}
        proc = run_subprocess([binary, "-type=" + record_type, name], timeout=15, max_output_bytes=16384)
        text = (proc["stdout"] + proc["stderr"]).decode("utf-8", errors="replace")
        records = self._parse_nslookup(text, record_type)
        return {
            "available": True,
            "records": records,
            "ok": bool(proc["ok"]),
            "error": proc.get("error"),
            "raw": text,
        }

    @staticmethod
    def _parse_nslookup(text: str, record_type: str) -> List[str]:
        records: List[str] = []
        if record_type == "MX":
            for match in re.finditer(r"MX preference\s*=\s*\d+,\s*mail exchanger\s*=\s*(\S+)", text, re.I):
                value = match.group(1).rstrip(".")
                if value not in records:
                    records.append(value)
        elif record_type == "NS":
            for match in re.finditer(r"nameserver\s*=\s*(\S+)", text, re.I):
                value = match.group(1).rstrip(".")
                if value not in records:
                    records.append(value)
        elif record_type == "TXT":
            for match in re.finditer(r'text\s*=\s*"([^"]*)"', text, re.I):
                if match.group(1) not in records:
                    records.append(match.group(1))
        elif record_type == "CNAME":
            for match in re.finditer(r"canonical name\s*=\s*(\S+)", text, re.I):
                value = match.group(1).rstrip(".")
                if value not in records:
                    records.append(value)
        elif record_type == "PTR":
            for match in re.finditer(r"name\s*=\s*(\S+)", text, re.I):
                value = match.group(1).rstrip(".")
                if value not in records:
                    records.append(value)
        return records

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:
        spec = self.build_spec(ctx)
        name = spec["name"]
        started = time.monotonic()
        resolved: Dict[str, Any] = {}
        errors: List[str] = []
        raw_chunks: List[str] = []

        for record_type in spec["record_types"]:
            if record_type == "A" and not spec["is_ip"]:
                values, error = self._query_getaddrinfo(name, socket.AF_INET)
                resolved["A"] = values
                raw_chunks.append(f"A {name} -> {values}")
                if error:
                    errors.append(f"A: {error}")
            elif record_type == "AAAA" and not spec["is_ip"]:
                values, error = self._query_getaddrinfo(name, socket.AF_INET6)
                resolved["AAAA"] = values
                raw_chunks.append(f"AAAA {name} -> {values}")
                if error:
                    errors.append(f"AAAA: {error}")
            elif record_type == "PTR":
                target = name if spec["is_ip"] else name
                try:
                    host, _, _ = socket.gethostbyaddr(target)
                    resolved["PTR"] = [host]
                except OSError as exc:
                    resolved["PTR"] = []
                    errors.append(f"PTR: {exc.__class__.__name__}: {exc}")
                raw_chunks.append(f"PTR {target} -> {resolved.get('PTR')}")
            else:
                if spec["is_ip"] and record_type in ("A", "AAAA"):
                    resolved[record_type] = [name]
                    continue
                result = self._nslookup(name, record_type)
                resolved[record_type] = result["records"]
                if result.get("raw"):
                    raw_chunks.append(f"--- nslookup -type={record_type} {name} ---\n{result['raw']}")
                if not result["available"]:
                    errors.append(f"{record_type}: {result['error']}")
                elif result.get("error"):
                    errors.append(f"{record_type}: {result['error']}")

        elapsed_ms = int((time.monotonic() - started) * 1000)
        total_records = sum(len(v) for v in resolved.values() if isinstance(v, list))
        findings: List[Dict[str, Any]] = []
        if total_records == 0:
            findings.append(
                {
                    "kind": "dns_no_record",
                    "severity": "info",
                    "summary": f"{name} 在查询的 {', '.join(spec['record_types'])} 记录上没有任何返回",
                    "detail": {"name": name, "record_types": spec["record_types"]},
                }
            )
        for mx in resolved.get("MX", []) or []:
            findings.append(
                {
                    "kind": "dns_mx_record",
                    "severity": "info",
                    "summary": f"{name} 的邮件交换记录指向 {mx}",
                    "detail": {"name": name, "mx": mx},
                }
            )
        if resolved.get("TXT"):
            findings.append(
                {
                    "kind": "dns_txt_record",
                    "severity": "info",
                    "summary": f"{name} 存在 {len(resolved['TXT'])} 条 TXT 记录（可能含 SPF/DKIM/验证串）",
                    "detail": {"name": name, "records": resolved["TXT"][:5]},
                }
            )

        status = "executed" if total_records or not errors else "failed"
        summary = f"{name} 解析出 {total_records} 条记录（{', '.join(spec['record_types'])}）"
        if errors:
            summary += f"；{len(errors)} 项查询报错"
        limitations = list(self.limitations)
        if shutil.which("nslookup") is None:
            limitations.append("本机没有 nslookup，NS/MX/TXT/CNAME 记录无法查询，结果中为空不代表不存在")
        return AdapterOutcome(
            status=status,
            summary=summary,
            findings=findings,
            metrics={
                "name": name,
                "records": resolved,
                "total_records": total_records,
                "errors": errors,
                "elapsed_ms": elapsed_ms,
                "record_types": spec["record_types"],
            },
            evidence=[
                {
                    "data_type": "dns_query",
                    "content": "\n".join(raw_chunks).encode("utf-8") or f"{name}: no output".encode("utf-8"),
                    "source": f"dns_probe:{name}",
                }
            ],
            limitations=limitations,
            error=None if status == "executed" else ("；".join(errors) or "DNS 查询无返回"),
        )
