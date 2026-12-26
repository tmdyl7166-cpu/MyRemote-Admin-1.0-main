"""受控模型子进程管理（P3A-05 / P3A-06）。

安全要点：
- 仅由适配器传入固定可执行文件 + 白名单参数数组；`shell=False`，不接受任意命令字符串；
- 默认回环地址 + 受控端口范围；启动前检查端口占用；
- Windows 使用 Job Object（KILL_ON_JOB_CLOSE）与 PID+创建时间身份令牌；
- 停止前必须验证身份；身份不匹配时拒绝终止，绝不误杀其他进程；
- 后端重启后无内存句柄，只接受数据库保存的 PID + 身份令牌 + 实时核验。
"""
from __future__ import annotations

import os
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from backend.domains.model_runtimes.process import process_monitor
from backend.domains.model_runtimes.process.process_registry import ProcessHandle, ProcessRegistry
from backend.domains.model_runtimes.schemas.runtime_schemas import (
    ProcessInspection,
    ResourceMetrics,
    RuntimeStartError,
    RuntimeStopError,
    StopResult,
)

try:  # 复用既有 Windows Job Object 实现，不复制第二套底层控制
    from backend.services.process_control import WindowsJob
except Exception:  # pragma: no cover - 非 Windows 或不支持时安全降级
    WindowsJob = None  # type: ignore[assignment]


class ManagedProcessManager:
    """真实操作系统进程管理器；进程探测函数可注入以便测试。"""

    def __init__(
        self,
        *,
        registry: Optional[ProcessRegistry] = None,
        popen_factory: Optional[Callable[..., Any]] = None,
        identity_func: Optional[Callable[[Optional[int]], Optional[str]]] = None,
        alive_func: Optional[Callable[[Optional[int]], bool]] = None,
        verify_func: Optional[Callable[[Optional[int], Optional[str]], tuple[bool, bool, str]]] = None,
        usage_func: Optional[Callable[[Optional[int]], dict[str, Any]]] = None,
        os_terminate_func: Optional[Callable[[int, str, float], tuple[bool, bool]]] = None,
        job_factory: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.registry = registry or ProcessRegistry()
        self._popen = popen_factory or subprocess.Popen
        self._identity = identity_func or process_monitor.process_identity
        self._alive = alive_func or process_monitor.pid_alive
        self._verify = verify_func or process_monitor.verify_process_identity
        self._usage = usage_func or process_monitor.process_resource_usage
        self._os_terminate = os_terminate_func or process_monitor.terminate_os_process
        if job_factory is not None:
            self._job_factory = job_factory
        elif os.name == "nt" and WindowsJob is not None:
            self._job_factory = lambda name: WindowsJob(name)
        else:
            self._job_factory = None

    # ------------------------------------------------------------------ ports
    def allocate_port(self, host: str, port_start: int, port_end: int) -> int:
        for port in range(int(port_start), int(port_end) + 1):
            if not self.registry.try_reserve_port(port):
                continue
            family = socket.AF_INET6 if ":" in host else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1 if os.name != "nt" else 0)
                sock.bind((host, port))
                sock.listen(1)
                return port
            except OSError:
                self.registry.release_port(port)
                continue
            finally:
                sock.close()
        raise RuntimeStartError("PORT_RANGE_EXHAUSTED", "配置的模型运行时端口范围内没有可用端口")

    # ------------------------------------------------------------------ spawn
    def spawn(
        self,
        instance_ref: str,
        argv: list[str],
        *,
        cwd: Optional[Path] = None,
        env_extra: Optional[dict[str, str]] = None,
        port: Optional[int] = None,
    ) -> ProcessHandle:
        if not argv or not all(isinstance(item, str) and item for item in argv):
            raise RuntimeStartError("INVALID_COMMAND", "模型运行时启动参数必须是非空字符串数组")
        env = os.environ.copy()
        if env_extra:
            env.update({str(k): str(v) for k, v in env_extra.items()})
        kwargs: dict[str, Any] = {
            "shell": False,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "cwd": str(cwd) if cwd else None,
            "env": env,
        }
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            kwargs["creationflags"] = creationflags
        else:
            kwargs["start_new_session"] = True
        try:
            proc = self._popen(argv, **kwargs)
        except FileNotFoundError as exc:
            self.registry.release_port(port)
            raise RuntimeStartError("RUNTIME_EXECUTABLE_NOT_FOUND", "模型运行时程序不存在或无法执行") from exc
        except OSError as exc:
            self.registry.release_port(port)
            raise RuntimeStartError("PROCESS_SPAWN_FAILED", "模型运行时进程启动失败") from exc
        pid = int(proc.pid)
        identity = self._identity(pid)
        if not identity:
            try:
                proc.terminate()
            except Exception:  # noqa: BLE001
                pass
            self.registry.release_port(port)
            raise RuntimeStartError("PROCESS_IDENTITY_UNAVAILABLE", "无法记录模型进程身份令牌，已拒绝继续运行")
        job = None
        if self._job_factory is not None:
            try:
                job = self._job_factory(f"local-ai-model-{instance_ref}")
                job.assign(pid)
            except Exception as exc:  # noqa: BLE001
                try:
                    proc.terminate()
                except Exception:  # noqa: BLE001
                    pass
                if job is not None:
                    try:
                        job.close()
                    except Exception:  # noqa: BLE001
                        pass
                self.registry.release_port(port)
                raise RuntimeStartError("PROCESS_JOB_BIND_FAILED", "无法将模型进程加入受控作业对象，已终止启动") from exc
        handle = ProcessHandle(
            instance_ref=instance_ref,
            pid=pid,
            identity=identity,
            popen=proc,
            job=job,
            port=port,
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        self.registry.register(handle)
        return handle

    # ------------------------------------------------------------------ inspect
    def inspect(self, pid: Optional[int], process_identity: Optional[str]) -> ProcessInspection:
        alive, matches, detail = self._verify(pid, process_identity)
        error_code = None
        if not alive:
            error_code = "PROCESS_EXITED"
        elif not matches:
            error_code = "PID_IDENTITY_MISMATCH" if process_identity else "PROCESS_IDENTITY_MISSING"
        return ProcessInspection(alive=alive, identity_matches=matches, error_code=error_code, detail=detail)

    # ------------------------------------------------------------------ stop
    def stop(
        self,
        instance_ref: str,
        pid: Optional[int],
        process_identity: Optional[str],
        *,
        timeout: float = 10.0,
    ) -> StopResult:
        handle = self.registry.get(instance_ref)
        if not pid or int(pid) <= 0:
            self._close_handle(instance_ref)
            return StopResult(True, False, True, None, None, "实例未记录运行进程，无需停止")
        inspection = self.inspect(pid, process_identity)
        if not inspection.alive:
            exit_code = self._popen_exit_code(handle)
            self._close_handle(instance_ref)
            return StopResult(True, False, True, exit_code, None, "模型进程已退出")
        if not inspection.identity_matches:
            # 关键安全边界：身份不匹配绝不终止；不关闭/清理句柄以免丢失诊断线索
            raise RuntimeStopError(
                "PID_IDENTITY_MISMATCH",
                "进程身份令牌不匹配或缺失，已拒绝按 PID 终止进程",
            )
        forced = False
        try:
            if handle is not None and handle.job is not None:
                forced = True
                try:
                    handle.job.terminate(1)
                except Exception:  # noqa: BLE001
                    pass
                if handle.popen is not None:
                    try:
                        handle.popen.wait(timeout=max(timeout, 0.1))
                    except Exception:  # noqa: BLE001
                        pass
                if self._alive(pid):
                    self._os_terminate(int(pid), str(process_identity), timeout)
            elif handle is not None and handle.popen is not None:
                try:
                    handle.popen.terminate()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    handle.popen.wait(timeout=max(timeout, 0.1))
                except Exception:  # noqa: BLE001
                    if self._alive(pid):
                        forced = True
                        self._os_terminate(int(pid), str(process_identity), timeout)
            else:
                # 后端重启后的遗留进程：依赖 PID+身份令牌核验后按 OS API 终止
                stopped, _already = self._os_terminate(int(pid), str(process_identity), timeout)
                if not stopped:
                    raise RuntimeStopError("STOP_TIMEOUT", "停止模型进程超时，进程仍在运行")
        except PermissionError as exc:
            raise RuntimeStopError("PID_IDENTITY_MISMATCH", str(exc) or "进程身份核验失败，已拒绝终止") from exc
        deadline = time.monotonic() + max(timeout, 0.1)
        while time.monotonic() < deadline and self._alive(pid):
            time.sleep(0.05)
        if self._alive(pid):
            raise RuntimeStopError("STOP_TIMEOUT", "停止模型进程超时，进程仍在运行")
        exit_code = self._popen_exit_code(handle)
        self._close_handle(instance_ref)
        return StopResult(True, forced, False, exit_code, None, "模型进程已停止")

    # ------------------------------------------------------------------ metrics
    def collect_metrics(self, pid: Optional[int], process_identity: Optional[str]) -> ResourceMetrics:
        inspection = self.inspect(pid, process_identity)
        if not inspection.alive:
            return ResourceMetrics(available=False, detail="进程已退出，无资源指标")
        if not inspection.identity_matches:
            return ResourceMetrics(available=False, detail="进程身份无法确认，已拒绝采集动作")
        usage = self._usage(pid) or {}
        return ResourceMetrics(
            available=bool(usage.get("available")),
            memory_rss_bytes=usage.get("memory_rss_bytes"),
            cpu_time_seconds=usage.get("cpu_time_seconds"),
            gpu_available=None,
            gpu_memory_bytes=None,
            detail=usage.get("detail") or "GPU 显存未采集（当前环境未集成 GPU 指标采集）",
        )

    # ------------------------------------------------------------------ helpers
    def _popen_exit_code(self, handle: Optional[ProcessHandle]) -> Optional[int]:
        if handle is not None and handle.popen is not None:
            try:
                return handle.popen.returncode
            except Exception:  # noqa: BLE001
                return None
        return None

    def _close_handle(self, instance_ref: str) -> None:
        handle = self.registry.pop(instance_ref)
        if handle is None:
            return
        if handle.job is not None:
            try:
                handle.job.close()
            except Exception:  # noqa: BLE001
                pass
        if handle.port is not None:
            self.registry.release_port(handle.port)

    def discard_handle_after_exit(self, instance_ref: str) -> None:
        self._close_handle(instance_ref)

    def release_instance_handle(self, instance_ref: str) -> None:
        self._close_handle(instance_ref)