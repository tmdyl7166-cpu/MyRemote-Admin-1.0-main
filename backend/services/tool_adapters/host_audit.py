"""本机安全基线审计适配器（TASK-TOOL-001 第一批 / Windows + Linux，只读）

做什么：读取**本机**真实配置做基线检查——系统版本、是否为管理员运行、防火墙状态、
IP 转发、SSH 关键配置（Linux）、共享/远程桌面状态（Windows 只读查询）。

不做什么：
- 不修改任何系统设置（不开关防火墙、不改注册表、不写 sysctl）；
- 不执行扫描、不访问网络目标，只读本机；
- 查不到就写"查不到"和原因，不给"默认安全"的结论。
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import sys
import time
from typing import Any, Dict, List, Optional

from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    PythonAdapter,
    authorization_gate,
    environment_isolation_reasons,
    run_subprocess,
)

_WINDOWS = os.name == "nt"


def _is_admin() -> Optional[bool]:
    try:
        if _WINDOWS:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
        return os.geteuid() == 0  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - 判定失败就返回 None，不猜
        return None


class HostAuditAdapter(PythonAdapter):
    tool_key = "host_audit"
    name = "本机安全基线审计"
    adapter_version = "1.0.0"
    capabilities = ["host_audit"]
    requires_target = False
    limitations = [
        "只读本机基线，不改任何系统配置",
        "检查项是通用基线子集（防火墙 / 转发 / SSH / 共享 / 远程桌面），不是完整等保测评",
    ]

    def compatibility(self, ctx: AdapterContext) -> AdapterCheck:
        reasons = environment_isolation_reasons(ctx.environment) if ctx.environment is not None else []
        return AdapterCheck(ok=not reasons, reasons=reasons)

    def authorization(self, ctx: AdapterContext) -> AdapterCheck:
        return authorization_gate(ctx.environment, ctx.project)

    # ---- 各平台真实读取 ----

    @staticmethod
    def _parse_firewall_profiles(text: str) -> Dict[str, str]:
        """从 `netsh advfirewall show allprofiles state` 输出解析每个配置档的 ON/OFF。"""
        profiles: Dict[str, str] = {}
        current: Optional[str] = None
        for raw_line in (text or "").splitlines():
            line = raw_line.strip()
            lower = line.lower()
            if lower.endswith("profile settings:"):
                current = line.split(" Profile")[0].strip().lower() or None
                continue
            if current and lower.startswith("state"):
                parts = line.split()
                if len(parts) >= 2 and parts[-1].upper() in ("ON", "OFF"):
                    profiles[current] = parts[-1].upper()
                current = None
        return profiles

    def _windows_checks(self) -> Dict[str, Any]:
        checks: Dict[str, Any] = {}
        netsh = shutil.which("netsh")
        if netsh:
            proc = run_subprocess([netsh, "advfirewall", "show", "allprofiles", "state"], timeout=15, max_output_bytes=8192)
            text = (proc["stdout"] + proc["stderr"]).decode("utf-8", errors="replace")
            checks["firewall_raw"] = text.strip()[:2000]
            checks["firewall_profiles"] = self._parse_firewall_profiles(text)
            states = list(checks["firewall_profiles"].values())
            checks["firewall_on"] = (all(state == "ON" for state in states) if states else None)
        else:
            checks["firewall_raw"] = None
            checks["firewall_profiles"] = {}
            checks["firewall_on"] = None
            checks["firewall_error"] = "本机未找到 netsh"
        reg = shutil.which("reg")
        if reg:
            proc = run_subprocess(
                [reg, "query", r"HKLM\SYSTEM\CurrentControlSet\Control\Terminal Server", "/v", "fDenyTSConnections"],
                timeout=10,
                max_output_bytes=4096,
            )
            text = (proc["stdout"] + proc["stderr"]).decode("utf-8", errors="replace")
            checks["rdp_raw"] = text.strip()[:1000]
            checks["rdp_enabled"] = ("0x0" in text) if proc["ok"] else None
        else:
            checks["rdp_enabled"] = None
        shares = shutil.which("net")
        if shares:
            proc = run_subprocess([shares, "share"], timeout=10, max_output_bytes=8192)
            text = (proc["stdout"] + proc["stderr"]).decode("utf-8", errors="replace")
            checks["shares_raw"] = text.strip()[:2000]
        return checks

    def _linux_checks(self) -> Dict[str, Any]:
        checks: Dict[str, Any] = {}
        try:
            with open("/etc/os-release", "r", encoding="utf-8", errors="replace") as handle:
                checks["os_release"] = handle.read()[:1000].strip()
        except OSError as exc:
            checks["os_release"] = None
            checks["os_release_error"] = str(exc)
        ip_forward_path = "/proc/sys/net/ipv4/ip_forward"
        try:
            with open(ip_forward_path, "r", encoding="utf-8") as handle:
                checks["ip_forward"] = handle.read().strip()
        except OSError as exc:
            checks["ip_forward"] = None
            checks["ip_forward_error"] = str(exc)
        sshd_path = "/etc/ssh/sshd_config"
        if os.path.exists(sshd_path):
            try:
                with open(sshd_path, "r", encoding="utf-8", errors="replace") as handle:
                    lines = [line.strip() for line in handle if line.strip() and not line.strip().startswith("#")]
                relevant = [line for line in lines if line.lower().split()[0] in ("permitrootlogin", "passwordauthentication", "permitemptypasswords")]
                checks["sshd_relevant"] = relevant[:20]
            except OSError as exc:
                checks["sshd_relevant"] = None
                checks["sshd_error"] = str(exc)
        else:
            checks["sshd_relevant"] = None
            checks["sshd_absent"] = True
        return checks

    def observe(self, ctx: AdapterContext) -> AdapterOutcome:
        started = time.monotonic()
        platform_name = "windows" if _WINDOWS else platform.system().lower()
        checks: Dict[str, Any] = {
            "platform": platform_name,
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "machine": platform.machine(),
            "hostname": socket.gethostname(),
            "python": sys.version.split()[0],
            "is_admin": _is_admin(),
            "cwd": os.getcwd(),
        }
        if _WINDOWS:
            checks.update(self._windows_checks())
        else:
            checks.update(self._linux_checks())
        elapsed_ms = int((time.monotonic() - started) * 1000)

        findings: List[Dict[str, Any]] = []
        if checks.get("firewall_on") is False:
            findings.append(
                {
                    "kind": "host_firewall_disabled",
                    "severity": "high",
                    "summary": "本机防火墙存在 OFF 的配置档（真实查询 netsh 结果）",
                    "detail": {"raw": (checks.get("firewall_raw") or "")[:600]},
                }
            )
        if str(checks.get("ip_forward") or "") == "1":
            findings.append(
                {
                    "kind": "host_ip_forward_enabled",
                    "severity": "medium",
                    "summary": "本机开启了 IPv4 转发（/proc/sys/net/ipv4/ip_forward = 1）",
                    "detail": {"path": "/proc/sys/net/ipv4/ip_forward"},
                }
            )
        for line in checks.get("sshd_relevant") or []:
            lowered = line.lower()
            if lowered.startswith("permitrootlogin yes"):
                findings.append(
                    {
                        "kind": "host_ssh_root_login",
                        "severity": "high",
                        "summary": "sshd 允许 root 直接登录（PermitRootLogin yes）",
                        "detail": {"line": line},
                    }
                )
            if lowered.startswith("passwordauthentication yes"):
                findings.append(
                    {
                        "kind": "host_ssh_password_auth",
                        "severity": "medium",
                        "summary": "sshd 允许密码认证（PasswordAuthentication yes）",
                        "detail": {"line": line},
                    }
                )
            if lowered.startswith("permitemptypasswords yes"):
                findings.append(
                    {
                        "kind": "host_ssh_empty_password",
                        "severity": "high",
                        "summary": "sshd 允许空密码（PermitEmptyPasswords yes）",
                        "detail": {"line": line},
                    }
                )
        if checks.get("is_admin") is True:
            findings.append(
                {
                    "kind": "host_running_privileged",
                    "severity": "info",
                    "summary": "控制面进程以管理员/root 身份运行（基线建议降权运行）",
                    "detail": {"platform": platform_name},
                }
            )
        if checks.get("rdp_enabled") is True:
            findings.append(
                {
                    "kind": "host_rdp_enabled",
                    "severity": "medium",
                    "summary": "远程桌面已启用（fDenyTSConnections = 0）",
                    "detail": {},
                }
            )

        summary = (
            f"本机基线：{checks['platform']} {checks['platform_release']} / "
            f"管理员={checks['is_admin']} / 防火墙={checks.get('firewall_on')} / "
            f"发现 {len(findings)} 项"
        )
        limitations = list(self.limitations)
        if checks.get("firewall_on") is None:
            limitations.append("防火墙状态未能解析（命令不可用或输出格式变化），不能据此认为已开启")
        evidence_text = "\n".join(f"{key}={value}" for key, value in checks.items() if not key.endswith("_raw"))
        return AdapterOutcome(
            status="executed",
            summary=summary,
            findings=findings,
            metrics={k: v for k, v in checks.items() if not k.endswith("_raw")},
            evidence=[{"data_type": "host_baseline", "content": evidence_text.encode("utf-8"), "source": f"host_audit:{checks['hostname']}"}],
            limitations=limitations,
        )
