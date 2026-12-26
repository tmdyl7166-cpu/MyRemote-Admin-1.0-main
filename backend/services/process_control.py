"""真实进程控制（TASK-EXECUTION-004 / 0035）

本模块解决的唯一问题：**把"取消/超时"从改状态字段变成真正终止操作系统进程**。
Python 线程不能被安全强杀，所以"线程取消"永远不算硬取消；只有受监督的子进程才能被真正终止。

实现要点：

1. **Windows**：每个受监督进程放进独立 **Job Object**（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`），
   取消/超时用 `TerminateJobObject` 终止 **整个 Job**；子进程默认继承 Job，
   所以"父进程再开子进程"的整棵树一起被杀，不留孤儿。
2. **POSIX**：`start_new_session=True` 建独立进程组，取消/超时先 `SIGTERM` 整组，
   宽限期后 `SIGKILL`，并 `wait()` 回收，避免僵尸。
3. **可信命令白名单**：只允许 `TRUSTED_COMMANDS` 里的键，argv 由本模块用
   `sys.executable` + 仓库内固定 helper（`backend/services/probes/*.py`）拼成，
   参数只接受有范围校验的数值。**不存在**任意命令/任意 shell 入口。
4. **并发竞态**：启动与取消都可能先到。取消先到 → 记 pending，`spawn()` 直接拒绝启动；
   启动后到 → 终止 Job/进程组。同一句柄的 terminate 幂等（锁 + 状态机）。
5. 终止后一定 `wait()` 拿退出码，并把 PID / 退出码 / 终止原因 / 是否连子树一起杀
   写进 `execution_processes`（调用方给 `record` 回调，避免本模块依赖数据库）。

没有被本模块托管的执行（内置 Python 的 httpx 调用）只能是**协作式取消**：
`request_cancel` 找不到进程时如实返回 `supervised=False`，绝不谎称已终止。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

PROBE_DIR = Path(__file__).resolve().parent / "probes"

# 状态机：SPAWNED → RUNNING → TERMINATING → EXITED
STATE_SPAWNED = "SPAWNED"
STATE_RUNNING = "RUNNING"
STATE_TERMINATING = "TERMINATING"
STATE_EXITED = "EXITED"

KILL_CANCEL = "CANCEL"
KILL_TIMEOUT = "TIMEOUT"
KILL_BUDGET = "BUDGET"
KILL_SHUTDOWN = "SHUTDOWN"


class ProcessControlError(RuntimeError):
    """进程控制失败（命令不可信 / helper 缺失 / 终止后仍存活）。"""


class ProcessControlCancelled(ProcessControlError):
    """取消请求先于进程启动到达：启动被拒绝（不是执行失败，是取消生效）。"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _new_ref(prefix: str = "PROC") -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


# ---------------------------------------------------------------------------
# 可信命令白名单：键 → (helper 文件, 参数规格)
# ---------------------------------------------------------------------------

# params: [(name, kind, min, max)]，kind ∈ {"int", "float"}
TRUSTED_COMMANDS: Dict[str, Dict[str, Any]] = {
    "sleep_probe": {
        "script": "sleep_probe.py",
        "params": [("seconds", "float", 0.0, 600.0)],
        "purpose": "单进程受控休眠 + 心跳输出（验证取消/超时的硬终止）",
    },
    "tree_probe": {
        "script": "tree_probe.py",
        "params": [("seconds", "float", 0.0, 600.0), ("child_seconds", "float", 0.0, 600.0)],
        "purpose": "父进程再拉起一个子进程（验证 Job/进程组整棵树终止）",
    },
}


def trusted_command_keys() -> List[str]:
    return sorted(TRUSTED_COMMANDS)


def build_trusted_argv(command_key: str, params: Optional[Dict[str, Any]] = None) -> List[str]:
    """拼出受信 argv：只接受白名单键与有范围的数值参数（越界/未知参数直接拒绝）。"""
    spec = TRUSTED_COMMANDS.get(str(command_key or ""))
    if spec is None:
        raise ProcessControlError(f"未登记的可信命令：{command_key!r}")
    params = dict(params or {})
    allowed = {name for name, *_ in spec["params"]}
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise ProcessControlError(f"命令 {command_key} 不接受参数：{unknown}")
    script = PROBE_DIR / spec["script"]
    if not script.exists():
        raise ProcessControlError(f"可信 helper 缺失：{script}")
    argv: List[str] = [sys.executable, "-I", "-B", str(script)]
    for name, kind, low, high in spec["params"]:
        raw = params.get(name, low)
        try:
            value = float(raw) if kind == "float" else int(raw)
        except (TypeError, ValueError) as exc:
            raise ProcessControlError(f"参数 {name} 不是合法数值：{raw!r}") from exc
        if value < low or value > high:
            raise ProcessControlError(f"参数 {name}={value} 超出允许范围 [{low}, {high}]")
        argv.append(f"{value:.3f}" if kind == "float" else str(value))
    return argv


# ---------------------------------------------------------------------------
# PID 存活探测（测试与收尾都用它，不依赖 psutil）
# ---------------------------------------------------------------------------


def pid_alive(pid: Optional[int]) -> bool:
    if not pid or int(pid) <= 0:
        return False
    if os.name == "nt":
        kernel32 = _win_kernel32()
        PROCESS_QUERY_LIMITED = 0x1000
        SYNCHRONIZE = 0x00100000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED | SYNCHRONIZE, False, int(pid))
        if not handle:
            return False
        try:
            # WAIT_TIMEOUT(258) = 还活着；WAIT_OBJECT_0(0) = 已退出
            return kernel32.WaitForSingleObject(handle, 0) == 258
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ---------------------------------------------------------------------------
# Windows Job Object 绑定
# ---------------------------------------------------------------------------

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_kernel32_cache: Any = None


def _win_kernel32():
    global _kernel32_cache
    if _kernel32_cache is not None:
        return _kernel32_cache
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.restype = wintypes.BOOL
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.TerminateJobObject.restype = wintypes.BOOL
    kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]

    kernel32._IO_COUNTERS = IO_COUNTERS
    kernel32._EXTENDED = JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _kernel32_cache = kernel32
    return kernel32


class WindowsJob:
    """一个受监督进程独占的 Job Object（KILL_ON_JOB_CLOSE 兜底，防孤儿）。"""

    def __init__(self, name: str) -> None:
        kernel32 = _win_kernel32()
        self.name = name
        self.handle = kernel32.CreateJobObjectW(None, name)
        if not self.handle:
            raise ProcessControlError(f"创建 Job Object 失败：{ctypes.get_last_error()}")
        info = kernel32._EXTENDED()
        info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            self.handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(self.handle)
            self.handle = None
            raise ProcessControlError(f"配置 Job Object 失败：{ctypes.get_last_error()}")

    def assign(self, pid: int) -> None:
        kernel32 = _win_kernel32()
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_TERMINATE = 0x0001
        handle = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, int(pid))
        if not handle:
            raise ProcessControlError(f"无法打开进程 {pid} 以加入 Job：{ctypes.get_last_error()}")
        try:
            if not kernel32.AssignProcessToJobObject(self.handle, handle):
                raise ProcessControlError(
                    f"把进程 {pid} 加入 Job 失败：{ctypes.get_last_error()}"
                )
        finally:
            kernel32.CloseHandle(handle)

    def terminate(self, exit_code: int = 1) -> bool:
        if not self.handle:
            return False
        return bool(_win_kernel32().TerminateJobObject(self.handle, int(exit_code)))

    def close(self) -> None:
        if self.handle:
            _win_kernel32().CloseHandle(self.handle)
            self.handle = None


# ---------------------------------------------------------------------------
# 受监督进程句柄
# ---------------------------------------------------------------------------


@dataclass
class ProcessSnapshot:
    process_ref: str
    target_kind: str
    target_ref: str
    command_key: str
    pid: Optional[int]
    state: str
    kill_reason: Optional[str]
    tree_killed: bool
    exit_code: Optional[int]
    child_pids: List[int] = field(default_factory=list)
    started_at: Optional[datetime] = None
    exited_at: Optional[datetime] = None
    elapsed_ms: Optional[int] = None
    stdout_bytes: int = 0
    stderr_bytes: int = 0
    detail: Dict[str, Any] = field(default_factory=dict)


class SupervisedProcess:
    """一次真实子进程执行：可被任意线程取消/超时终止，终止后一定回收。"""

    def __init__(
        self,
        *,
        target_kind: str,
        target_ref: str,
        command_key: str,
        argv: List[str],
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        output_dir: Optional[Path] = None,
        on_exit: Optional[Callable[[ProcessSnapshot], None]] = None,
        on_update: Optional[Callable[[ProcessSnapshot], None]] = None,
    ) -> None:
        self.process_ref = _new_ref()
        self.target_kind = target_kind
        self.target_ref = target_ref
        self.command_key = command_key
        self.argv = list(argv)
        self.cwd = cwd
        self.env = env
        self.output_dir = Path(output_dir) if output_dir else Path.cwd() / "var" / "tmp" / "process_runs"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.on_exit = on_exit
        self.on_update = on_update
        self.stdout_path = self.output_dir / f"{self.process_ref}.stdout.log"
        self.stderr_path = self.output_dir / f"{self.process_ref}.stderr.log"

        self.started_at: Optional[datetime] = None
        self.started_monotonic: Optional[float] = None
        self.exited_at: Optional[datetime] = None
        self.elapsed_ms: Optional[int] = None
        self.deadline_monotonic: Optional[float] = None
        self.deadline_at: Optional[datetime] = None

        self.pid: Optional[int] = None
        self.exit_code: Optional[int] = None
        self.state = STATE_SPAWNED
        self.kill_reason: Optional[str] = None
        self.tree_killed = False
        self.child_pids: List[int] = []
        self.error: Optional[str] = None

        self._proc: Optional[subprocess.Popen] = None
        self._job: Optional[WindowsJob] = None
        self._lock = threading.RLock()
        self._done = threading.Event()
        self._watchdog: Optional[threading.Thread] = None

    # ---- 启动 ----

    def start(self, *, timeout_seconds: Optional[float] = None) -> "SupervisedProcess":
        if consume_cancel_pending(self.target_kind, self.target_ref):
            raise ProcessControlCancelled("取消请求在进程启动前到达，已阻止启动")
        gate_path = self.output_dir / f"{self.process_ref}.gate"
        try:
            if gate_path.exists():
                gate_path.unlink()
        except OSError:
            pass
        env = dict(self.env or os.environ)
        env["EXEC_PROC_GATE"] = str(gate_path)
        out = open(self.stdout_path, "wb")
        err = open(self.stderr_path, "wb")
        popen_kwargs: Dict[str, Any] = {
            "args": self.argv,
            "stdin": subprocess.DEVNULL,
            "stdout": out,
            "stderr": err,
            "shell": False,
            "cwd": self.cwd,
            "env": env,
            "close_fds": True,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True
        try:
            self._proc = subprocess.Popen(**popen_kwargs)  # noqa: S603 - argv 来自可信白名单
        finally:
            out.close()
            err.close()
        self.pid = self._proc.pid
        self.started_at = utcnow()
        self.started_monotonic = time.monotonic()
        self.state = STATE_RUNNING
        if os.name == "nt":
            self._job = WindowsJob(f"exec-{self.process_ref}")
            self._job.assign(self.pid)
        # 先完成隔离归属（Job / 独立进程组），再放开 gate 允许 helper 拉子进程：
        # 否则子进程可能在父进程被加入 Job 之前就创建出来，强杀父进程后会变孤儿。
        try:
            gate_path.write_text("go", encoding="utf-8")
        except OSError as exc:
            self.error = f"gate 写入失败：{exc}"
        if timeout_seconds is not None and float(timeout_seconds) > 0:
            self.deadline_monotonic = self.started_monotonic + float(timeout_seconds)
            self.deadline_at = self.started_at + _timedelta_ms(int(float(timeout_seconds) * 1000))
        self._start_watchdog()
        register(self)
        return self

    def _start_watchdog(self) -> None:
        """监控线程：到期即终止（单调时钟），同时把运行期间新出现的子进程 PID 记下来。

        子进程 PID 不能等到退出时才解析：运行中就要能查、取消时才有据可依，
        否则"父进程拉起子进程后取消"这条路线上，台账里根本看不到子进程。
        """

        def _loop() -> None:
            while not self._done.is_set():
                self._refresh_children()
                wait_for = 0.2
                if self.deadline_monotonic is not None:
                    remaining = self.deadline_monotonic - time.monotonic()  # 单调时钟
                    if remaining <= 0:
                        self.terminate(KILL_TIMEOUT, note="超过执行期限，看门狗终止")
                        return
                    wait_for = min(remaining, 0.2)
                if self._done.wait(wait_for):
                    return

        self._watchdog = threading.Thread(
            target=_loop, name=f"proc-watchdog-{self.process_ref}", daemon=True
        )
        self._watchdog.start()

    def _refresh_children(self) -> None:
        pids = _parse_child_pids(self.stdout_path)
        if not pids:
            return
        with self._lock:
            if self.state != STATE_RUNNING:
                return
            known = set(self.child_pids)
            fresh = [pid for pid in pids if pid not in known]
            if not fresh:
                return
            self.child_pids = sorted(known | set(pids))
            snapshot = self.snapshot()
        if self.on_update is not None:
            try:
                self.on_update(snapshot)
            except Exception:  # noqa: BLE001 - 台账刷新失败不能影响执行
                pass

    # ---- 等待 / 终止 ----

    def poll(self) -> Optional[int]:
        if self._proc is None:
            return self.exit_code
        return self._proc.poll()

    def wait(self, timeout: Optional[float] = None) -> Optional[int]:
        if self._proc is None:
            return self.exit_code
        try:
            code = self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        self._finalize(code)
        return code

    def terminate(self, reason: str = KILL_CANCEL, *, note: Optional[str] = None, grace: float = 2.0) -> Dict[str, Any]:
        """真终止整棵进程树；幂等，可被多个线程同时调用。"""
        with self._lock:
            if self.state == STATE_EXITED:
                return self.snapshot().__dict__
            already = self.state == STATE_TERMINATING
            if not already:
                self.state = STATE_TERMINATING
                self.kill_reason = reason
        if already:
            self._done.wait(timeout=10)
            return self.snapshot().__dict__

        killed = False
        if os.name == "nt" and self._job is not None:
            killed = self._job.terminate(1)
            if not killed and self.pid:
                killed = _win_terminate_pid(self.pid)
        elif os.name != "nt" and self.pid:
            killed = _posix_kill_group(self.pid, grace=grace)
        self.tree_killed = bool(killed)

        code = None
        if self._proc is not None:
            try:
                code = self._proc.wait(timeout=max(3.0, grace + 3.0))
            except subprocess.TimeoutExpired:
                if os.name == "nt" and self.pid:
                    _win_terminate_pid(self.pid)
                elif os.name != "nt" and self.pid:
                    _posix_kill_group(self.pid, grace=0.0, force=True)
                try:
                    code = self._proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    code = None
                    self.error = (self.error or "") + "；终止后进程仍未退出"
        self._finalize(code, note=note)
        return self.snapshot().__dict__

    def _finalize(self, code: Optional[int], note: Optional[str] = None) -> None:
        with self._lock:
            if self.state == STATE_EXITED:
                return
            self.exit_code = code
            self.exited_at = utcnow()
            if self.started_monotonic is not None:
                self.elapsed_ms = int((time.monotonic() - self.started_monotonic) * 1000)
            self.state = STATE_EXITED
            if self._job is not None:
                self._job.close()
                self._job = None
            self.child_pids = sorted(set(self.child_pids) | set(_parse_child_pids(self.stdout_path)))
            self._done.set()
        snapshot = self.snapshot()
        if self.on_exit is not None:
            try:
                self.on_exit(snapshot)
            except Exception:  # noqa: BLE001 - 记录失败不能影响执行线程
                pass

    # ---- 输出 ----

    def read_stdout(self, limit: int = 65536) -> bytes:
        return _read_bounded(self.stdout_path, limit)

    def read_stderr(self, limit: int = 16384) -> bytes:
        return _read_bounded(self.stderr_path, limit)

    def snapshot(self) -> ProcessSnapshot:
        return ProcessSnapshot(
            process_ref=self.process_ref,
            target_kind=self.target_kind,
            target_ref=self.target_ref,
            command_key=self.command_key,
            pid=self.pid,
            state=self.state,
            kill_reason=self.kill_reason,
            tree_killed=self.tree_killed,
            exit_code=self.exit_code,
            child_pids=list(self.child_pids),
            started_at=self.started_at,
            exited_at=self.exited_at,
            elapsed_ms=self.elapsed_ms,
            stdout_bytes=_size(self.stdout_path),
            stderr_bytes=_size(self.stderr_path),
            detail={
                "argv": self.argv,
                "error": self.error,
                "deadline_at": self.deadline_at.isoformat() if self.deadline_at else None,
                "supervised": True,
            },
        )

    def remaining_seconds(self) -> Optional[float]:
        if self.deadline_monotonic is None:
            return None
        return max(0.0, self.deadline_monotonic - time.monotonic())


def _timedelta_ms(ms: int):
    from datetime import timedelta

    return timedelta(milliseconds=ms)


def _read_bounded(path: Path, limit: int) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read(max(0, int(limit)))
    except OSError:
        return b""


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _parse_child_pids(path: Path) -> List[int]:
    text = _read_bounded(path, 200_000).decode("utf-8", errors="replace")
    return sorted({int(m) for m in re.findall(r"child_pid=(\d+)", text)})


def _win_terminate_pid(pid: int) -> bool:
    kernel32 = _win_kernel32()
    PROCESS_TERMINATE = 0x0001
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
    if not handle:
        return False
    try:
        return bool(kernel32.TerminateProcess(handle, 1))
    finally:
        kernel32.CloseHandle(handle)


def _posix_kill_group(pid: int, *, grace: float = 2.0, force: bool = False) -> bool:
    import signal

    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        return False
    try:
        os.killpg(pgid, signal.SIGKILL if force else signal.SIGTERM)
    except ProcessLookupError:
        return False
    if force:
        return True
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.05)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    return True


# ---------------------------------------------------------------------------
# 注册表：按目标聚合 + 取消请求（含"启动前到达"的竞态）
# ---------------------------------------------------------------------------

_registry_lock = threading.RLock()
_by_ref: Dict[str, SupervisedProcess] = {}
_by_target: Dict[tuple, List[str]] = {}
_pending_cancel: Dict[tuple, Dict[str, Any]] = {}


def register(proc: SupervisedProcess) -> None:
    with _registry_lock:
        _by_ref[proc.process_ref] = proc
        _by_target.setdefault((proc.target_kind, proc.target_ref), []).append(proc.process_ref)


def unregister(process_ref: str) -> None:
    with _registry_lock:
        proc = _by_ref.pop(process_ref, None)
        if proc is None:
            return
        key = (proc.target_kind, proc.target_ref)
        refs = _by_target.get(key) or []
        if process_ref in refs:
            refs.remove(process_ref)
        if not refs:
            _by_target.pop(key, None)


def get_process(process_ref: str) -> Optional[SupervisedProcess]:
    with _registry_lock:
        return _by_ref.get(process_ref)


def processes_for(target_kind: str, target_ref: str) -> List[SupervisedProcess]:
    with _registry_lock:
        refs = list(_by_target.get((target_kind, target_ref)) or [])
        return [_by_ref[ref] for ref in refs if ref in _by_ref]


def live_processes() -> List[SupervisedProcess]:
    with _registry_lock:
        return [proc for proc in _by_ref.values() if proc.state != STATE_EXITED]


def mark_cancel_pending(target_kind: str, target_ref: str, *, reason: str = KILL_CANCEL) -> None:
    """取消请求先到时留标记：`start()` 见到标记会拒绝启动（不留"取消后仍启动"的窗口）。"""
    with _registry_lock:
        _pending_cancel[(target_kind, target_ref)] = {"reason": reason, "at": utcnow()}


def consume_cancel_pending(target_kind: str, target_ref: str) -> bool:
    with _registry_lock:
        return _pending_cancel.pop((target_kind, target_ref), None) is not None


def cancel_pending(target_kind: str, target_ref: str) -> bool:
    with _registry_lock:
        return (target_kind, target_ref) in _pending_cancel


def clear_cancel_pending(target_kind: str, target_ref: str) -> None:
    with _registry_lock:
        _pending_cancel.pop((target_kind, target_ref), None)


def request_cancel(
    target_kind: str,
    target_ref: str,
    *,
    reason: str = KILL_CANCEL,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    """对某目标的所有受监督进程发终止；返回真实结果（不等于 API 成功）。"""
    procs = processes_for(target_kind, target_ref)
    if not procs:
        mark_cancel_pending(target_kind, target_ref, reason=reason)
        return {
            "supervised": False,
            "terminated": [],
            "detail": "当前没有受监督子进程（可能是进程内执行，只能协作式取消）",
        }
    results = []
    for proc in procs:
        info = proc.terminate(reason, note=note)
        results.append(
            {
                "process_ref": proc.process_ref,
                "pid": proc.pid,
                "state": info.get("state"),
                "exit_code": info.get("exit_code"),
                "tree_killed": info.get("tree_killed"),
                "kill_reason": info.get("kill_reason"),
                "pid_alive": pid_alive(proc.pid),
            }
        )
    return {"supervised": True, "terminated": results, "detail": "已终止受监督进程"}


def terminate_target(
    target_kind: str,
    target_ref: str,
    *,
    reason: str = KILL_CANCEL,
    note: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """终止某目标的全部受监督进程，返回逐个进程的真实结果（含 `pid_alive`）。"""
    return list(request_cancel(target_kind, target_ref, reason=reason, note=note)["terminated"])


def shutdown_all(reason: str = KILL_SHUTDOWN) -> int:
    """进程退出前收尾：把还活着的受监督进程全部终止（测试与 lifespan 收尾用）。"""
    count = 0
    for proc in live_processes():
        proc.terminate(reason)
        count += 1
    return count


def reset_for_tests() -> None:
    with _registry_lock:
        _by_ref.clear()
        _by_target.clear()
        _pending_cancel.clear()


__all__ = [
    "KILL_BUDGET",
    "KILL_CANCEL",
    "KILL_SHUTDOWN",
    "KILL_TIMEOUT",
    "ProcessControlCancelled",
    "ProcessControlError",
    "ProcessSnapshot",
    "STATE_EXITED",
    "STATE_RUNNING",
    "STATE_TERMINATING",
    "SupervisedProcess",
    "TRUSTED_COMMANDS",
    "build_trusted_argv",
    "cancel_pending",
    "clear_cancel_pending",
    "get_process",
    "live_processes",
    "mark_cancel_pending",
    "pid_alive",
    "processes_for",
    "register",
    "request_cancel",
    "reset_for_tests",
    "shutdown_all",
    "terminate_target",
    "trusted_command_keys",
    "unregister",
]
