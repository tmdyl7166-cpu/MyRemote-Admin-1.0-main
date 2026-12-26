"""进程存活/身份/资源探测（不依赖 psutil；不误杀 PID 复用的其他进程）。

身份令牌：
- Windows: PID + GetProcessTimes 创建时间（FILETIME 100ns）
- POSIX:   PID + /proc/<pid>/stat starttime

只有“进程存活且身份令牌一致”才允许终止；仅凭数据库保存的 PID 不足以认定或终止进程。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import hmac
import os
import signal
import time
from typing import Any, Optional

from backend.services.process_control import pid_alive

__all__ = [
    "pid_alive",
    "process_identity",
    "verify_process_identity",
    "process_resource_usage",
    "terminate_os_process",
]

_win_api: Any = None


def _win():
    global _win_api
    if _win_api is not None:
        return _win_api
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    psapi = None
    try:
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
    except OSError:
        psapi = None
    _win_api = {
        "kernel32": kernel32,
        "psapi": psapi,
        "PROCESS_MEMORY_COUNTERS": PROCESS_MEMORY_COUNTERS,
    }
    return _win_api


def _filetime_to_int(value: wintypes.FILETIME) -> int:
    return (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)


def process_identity(pid: Optional[int]) -> Optional[str]:
    """返回当前进程的身份令牌；进程不存在/无法读取返回 None。"""
    if not pid or int(pid) <= 0:
        return None
    pid_int = int(pid)
    if os.name == "nt":
        api = _win()
        kernel32 = api["kernel32"]
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_int)
        if not handle:
            return None
        try:
            creation = wintypes.FILETIME()
            exit_t = wintypes.FILETIME()
            kernel_t = wintypes.FILETIME()
            user_t = wintypes.FILETIME()
            if not kernel32.GetProcessTimes(
                handle, ctypes.byref(creation), ctypes.byref(exit_t), ctypes.byref(kernel_t), ctypes.byref(user_t)
            ):
                return None
            return f"win:{_filetime_to_int(creation)}"
        finally:
            kernel32.CloseHandle(handle)
    try:
        stat_text = open(f"/proc/{pid_int}/stat", "r", encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    closing = stat_text.rfind(")")
    if closing < 0:
        return None
    fields = stat_text[closing + 2 :].split()
    # fields[0] = state (field 3)；starttime 为第 22 字段 -> fields[19]
    if len(fields) <= 19:
        return None
    return f"proc:{fields[19]}"


def verify_process_identity(
    pid: Optional[int], expected_identity: Optional[str]
) -> tuple[bool, bool, str]:
    """返回 (alive, identity_matches, detail)。不能仅凭 PID 判断进程归属。"""
    if not pid or int(pid) <= 0:
        return False, False, "未记录有效进程 PID"
    if not pid_alive(pid):
        return False, False, "进程已退出"
    if not expected_identity:
        return True, False, "缺少进程身份令牌，无法确认进程归属"
    actual = process_identity(pid)
    if not actual:
        return True, False, "无法读取进程身份令牌，拒绝按 PID 直接操作"
    if not hmac.compare_digest(str(expected_identity), actual):
        return True, False, "进程身份令牌不匹配（PID 可能已被其他进程复用）"
    return True, True, "进程存活且身份匹配"


def process_resource_usage(pid: Optional[int]) -> dict[str, Any]:
    """读取真实进程内存/累计 CPU 时间；不可获取的指标返回 None（不编造）。"""
    if not pid or int(pid) <= 0 or not pid_alive(pid):
        return {"available": False, "memory_rss_bytes": None, "cpu_time_seconds": None, "gpu_memory_bytes": None}
    pid_int = int(pid)
    memory_rss: Optional[int] = None
    cpu_seconds: Optional[float] = None
    detail: Optional[str] = None
    if os.name == "nt":
        api = _win()
        kernel32 = api["kernel32"]
        handle = kernel32.OpenProcess(0x1000 | 0x0400, False, pid_int)  # QUERY_LIMITED | QUERY_INFORMATION
        if handle:
            try:
                counters = api["PROCESS_MEMORY_COUNTERS"]()
                counters.cb = ctypes.sizeof(counters)
                psapi = api["psapi"]
                if psapi is not None and psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                    memory_rss = int(counters.WorkingSetSize)
                creation = wintypes.FILETIME()
                exit_t = wintypes.FILETIME()
                kernel_t = wintypes.FILETIME()
                user_t = wintypes.FILETIME()
                if kernel32.GetProcessTimes(
                    handle, ctypes.byref(creation), ctypes.byref(exit_t), ctypes.byref(kernel_t), ctypes.byref(user_t)
                ):
                    cpu_seconds = round(
                        (_filetime_to_int(kernel_t) + _filetime_to_int(user_t)) / 10_000_000.0, 4
                    )
            finally:
                kernel32.CloseHandle(handle)
        else:
            detail = "无法打开进程句柄读取资源指标"
    else:
        try:
            statm = open(f"/proc/{pid_int}/statm", "r", encoding="utf-8").read().split()
            if len(statm) >= 2:
                memory_rss = int(statm[1]) * int(os.sysconf("SC_PAGE_SIZE"))
            stat_text = open(f"/proc/{pid_int}/stat", "r", encoding="utf-8").read()
            closing = stat_text.rfind(")")
            fields = stat_text[closing + 2 :].split()
            # utime=fields[11] (field 14), stime=fields[12] (field 15)
            ticks = int(fields[11]) + int(fields[12])
            cpu_seconds = round(ticks / float(os.sysconf("SC_CLK_TCK")), 4)
        except (OSError, ValueError, IndexError):
            detail = "无法读取 /proc 进程资源指标"
    return {
        "available": memory_rss is not None or cpu_seconds is not None,
        "memory_rss_bytes": memory_rss,
        "cpu_time_seconds": cpu_seconds,
        "gpu_memory_bytes": None,
        "detail": detail,
    }


def terminate_os_process(pid: int, expected_identity: str, timeout: float = 5.0) -> tuple[bool, bool]:
    """只终止身份匹配的进程；返回 (stopped, already_exited)。

    身份不匹配时抛出 PermissionError，绝不按 PID 直接误杀。
    """
    alive, matches, detail = verify_process_identity(pid, expected_identity)
    if not alive:
        return True, True
    if not matches:
        raise PermissionError(detail)
    if os.name == "nt":
        api = _win()
        kernel32 = api["kernel32"]
        PROCESS_TERMINATE = 0x0001
        SYNCHRONIZE = 0x00100000
        handle = kernel32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, int(pid))
        if not handle:
            # 重验一次退出，避免“刚好在打开前退出”
            if not pid_alive(pid):
                return True, True
            raise PermissionError("无法打开已验证身份的进程进行终止")
        try:
            kernel32.TerminateProcess(handle, 1)
            kernel32.WaitForSingleObject(handle, int(max(timeout, 0.0) * 1000))
        finally:
            kernel32.CloseHandle(handle)
    else:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            return True, True
        deadline = time.monotonic() + max(timeout, 0.0)
        while time.monotonic() < deadline and pid_alive(pid):
            time.sleep(0.05)
        if pid_alive(pid):
            # 再次验证身份后才 SIGKILL
            _alive, _matches, detail2 = verify_process_identity(pid, expected_identity)
            if not _matches:
                raise PermissionError(detail2)
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + max(timeout, 0.0)
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True, False
        time.sleep(0.05)
    return (not pid_alive(pid)), False