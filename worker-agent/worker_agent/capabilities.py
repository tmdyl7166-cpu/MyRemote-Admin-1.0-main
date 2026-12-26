"""本机能力探测：只报探测得到的事实，探测不到的一律不报。

服务端调度器只按这里上报的字段做匹配，所以宁可少报（任务不会被派过来）
也不能多报（派过来却干不了，等于制造假执行）。
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import sys
from typing import Any, Dict, List, Optional

# 与后端 `worker_runtime.PROBE_TOOLS` 保持同一批可探测工具名
PROBE_TOOLS = (
    "nmap",
    "zap.sh",
    "zaproxy",
    "syft",
    "grype",
    "git",
    "docker",
    "curl",
    "dig",
    "nslookup",
    "openssl",
)


def detect_memory_mb() -> Optional[int]:
    try:  # Windows
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return int(status.ullTotalPhys // (1024 * 1024))
    except Exception:  # noqa: BLE001
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(int(line.split()[1]) // 1024)
    except Exception:  # noqa: BLE001
        return None
    return None


def detect_capabilities(
    *,
    extra_tools: Optional[List[str]] = None,
    environments: Optional[List[str]] = None,
    capability_tags: Optional[List[str]] = None,
    version: str = "1.0.0",
) -> Dict[str, Any]:
    tools: List[str] = [name for name in PROBE_TOOLS if shutil.which(name)]
    if extra_tools:
        # extra_tools 也必须在 PATH 里真的存在，否则不报
        for name in extra_tools:
            if shutil.which(name) and name not in tools:
                tools.append(name)

    payload: Dict[str, Any] = {
        "os_name": (platform.system() or "unknown").lower(),
        "arch": (platform.machine() or "unknown").lower(),
        "network_caps": ["ipv4", "ipv6"] if socket.has_ipv6 else ["ipv4"],
        "environments": list(environments or ["external-process"]),
        "capability_tags": list(capability_tags or ["external"]),
        "version": version,
        "host": socket.gethostname(),
    }
    cores = os.cpu_count()
    if cores:
        payload["cpu_cores"] = int(cores)
    memory = detect_memory_mb()
    if memory:
        payload["memory_mb"] = int(memory)
    if tools:
        payload["declared_tools"] = tools
    payload["runtime_versions"] = {"python": platform.python_version()}
    return payload


def main() -> int:
    """`python -m worker_agent.capabilities` —— 打印本机探测结果，便于上线前核对。"""
    import json

    print(json.dumps(detect_capabilities(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
