"""本地 Worker 运行时（TASK-QUEUE-001 / 迁移 0031）

替换掉 `execution_runner` 里"进程内 ThreadPoolExecutor + 内存 set"作为**唯一**执行来源：
现在执行请求先落 `task_queue`，由本模块注册的 Worker 领任务、续租、跑 `execute_task`、
写回结果。进程重启后未被领走的条目仍在库里，Worker 起来后继续执行——这是"持久化队列"
与"内存队列"的实质差别。

诚实的边界（必须写在代码里，不许含糊）：

1. **取消不能中断已在跑的子进程**：`queue.request_cancel` 对 `LEASED/RUNNING` 只登记
   `cancel_requested`；本运行时在任务结束后读取该标记，把条目如实记为 `CANCELLED`
   并在事件里说明"结果已产生但被标记取消"。接口响应也区分 `effective`。
2. **超时是事后判定**：`execute_task` 在同一个线程里同步执行，Python 无法安全杀死线程，
   所以超过 `timeout_seconds` 只把条目记 `TIMEOUT` 并在 `last_error` 说明"执行耗时超限，
   进程内无法打断"。不假装"已中止"。
3. **单机模式**：本模块提供的是"本地 Worker"，它和 API 同进程；外部节点上的 Worker
   可以用 `POST /api/v1/workers` 注册 + `X-Worker-Token` 心跳后，按同样的
   `claim → start → finish` 契约跑任务（接口已就绪）。本轮验收只覆盖本地 Worker。
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
import uuid
from typing import Any, Dict, Optional

from backend.db.base import SessionLocal
from backend.db.models import TaskExecutions, TaskQueue, TestTasks, Users, Workers
from backend.services import task_queue as queue
from backend.services.events import utcnow
from backend.services.execution_runner import mark_task_state
from backend.services.executor import InvalidTaskState, PolicyDenied, execute_task

logger = logging.getLogger(__name__)

WORKER_NAME_PREFIX = "local-worker"
POLL_INTERVAL_SECONDS = 1.0
HEARTBEAT_INTERVAL_SECONDS = 15
SWEEP_INTERVAL_SECONDS = 20
LEASE_RENEW_RATIO = 3  # 每次续租把租约延长 lease_seconds，间隔 lease_seconds/3

# TASK-QUEUE-002：本机可自检的外部工具（`shutil.which` 命中才上报，缺失就不报，不假装有）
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
PROBE_RUNTIMES = ("python", "node", "npm", "git")

_lock = threading.Lock()
_runtime: Optional["LocalWorkerRuntime"] = None
_sweeper: Optional["QueueSweeper"] = None


def detect_local_capabilities() -> Dict[str, Any]:
    """本机真实自检：系统/架构/核数/内存/已装工具/运行时/网络/环境类型。

    只报**检测得到**的结果；取不到的字段直接不出现，避免用默认值骗调度器。
    """
    import platform
    import shutil

    caps: Dict[str, Any] = {
        "os_name": platform.system().lower() or "unknown",
        "arch": (platform.machine() or "").lower() or "unknown",
        "network_caps": ["ipv4", "ipv6"] if socket.has_ipv6 else ["ipv4"],
        "environments": ["local-process"],
        "capability_tags": ["local", "inline"],
    }
    cores = os.cpu_count()
    if cores:
        caps["cpu_cores"] = int(cores)
    memory_mb = _detect_memory_mb()
    if memory_mb:
        caps["memory_mb"] = int(memory_mb)
    tools = [name for name in PROBE_TOOLS if shutil.which(name)]
    if tools:
        caps["declared_tools"] = tools
    runtimes: Dict[str, str] = {}
    for name in PROBE_RUNTIMES:
        if shutil.which(name):
            runtimes[name] = platform.python_version() if name == "python" else "present"
    if runtimes:
        caps["runtime_versions"] = runtimes
    return caps


def _detect_memory_mb() -> Optional[int]:
    """取本机物理内存（MB）；取不到返回 None，不做估算。"""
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
    except Exception:  # noqa: BLE001 - 非 Windows 或权限受限时回落到 /proc
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return int(kb // 1024)
    except Exception:  # noqa: BLE001
        return None
    return None


class LocalWorkerRuntime:
    """本地 Worker：一个 `workers` 行 + N 个领取线程 + 1 个巡检线程。"""

    def __init__(
        self,
        *,
        name: str,
        concurrency: int = 2,
        worker_ref: Optional[str] = None,
        token: Optional[str] = None,
        node_ref: Optional[str] = None,
        version: Optional[str] = None,
    ) -> None:
        self.name = name
        self.concurrency = max(1, int(concurrency))
        self.version = version or "1.0.0"
        self.node_ref = node_ref
        self.worker_ref: Optional[str] = worker_ref
        self._token: Optional[str] = token  # 明文只存在内存里，不落库也不打日志
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._running = 0
        self._running_lock = threading.Lock()
        self._sweeper: Optional[threading.Thread] = None
        self.started = False
        self.last_error: Optional[str] = None

    # --- 生命周期 ---

    def start(self) -> bool:
        """注册（或复用）Worker 行并启动线程；重复调用无副作用。"""
        if self.started:
            return True
        db = SessionLocal()
        try:
            worker = queue.resolve_worker(db, self.worker_ref) if self.worker_ref else None
            if worker is None:
                worker, plaintext = queue.register_worker(
                    db,
                    name=self.name,
                    host=socket.gethostname(),
                    process_id=os.getpid(),
                    version=self.version,
                    node_ref=self.node_ref,
                    max_concurrency=self.concurrency,
                    capability_tags=["local", "inline"],
                    capabilities=detect_local_capabilities(),
                    notes="API 进程内启动的本地 Worker（TASK-QUEUE-001/002）",
                )
                self.worker_ref = worker.worker_ref
                self._token = plaintext
            elif self._token:
                queue.authenticate_worker(db, worker.worker_ref, self._token)
                # 每次启动重新自检一遍：工具装了/卸了都要反映到调度依据上
                queue.set_worker_capabilities(db, worker, payload=detect_local_capabilities())
        finally:
            db.close()

        self._stop.clear()
        for index in range(self.concurrency):
            thread = threading.Thread(
                target=self._loop,
                name=f"{WORKER_NAME_PREFIX}-{index}",
                daemon=True,
            )
            thread.start()
            self._threads.append(thread)
        self._sweeper = threading.Thread(target=self._sweep_loop, name=f"{WORKER_NAME_PREFIX}-sweep", daemon=True)
        self._sweeper.start()
        self.started = True
        logger.info("local worker started: %s concurrency=%s", self.worker_ref, self.concurrency)
        return True

    def stop(self, *, timeout: float = 5.0) -> None:
        self._stop.set()
        for thread in [*self._threads, *([self._sweeper] if self._sweeper else [])]:
            thread.join(timeout=timeout)
        self._threads.clear()
        self._sweeper = None
        self.started = False

    # --- 心跳 / 巡检 ---

    def heartbeat(self) -> None:
        if not (self.worker_ref and self._token):
            return
        db = SessionLocal()
        try:
            with self._running_lock:
                running = self._running
            queue.worker_heartbeat(
                db,
                worker_ref=self.worker_ref,
                token=self._token,
                running_tasks=running,
                max_concurrency=self.concurrency,
                version=self.version,
            )
        except Exception as exc:  # noqa: BLE001 - 心跳失败不崩线程，但必须可见
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            logger.warning("worker heartbeat failed: %s", self.last_error)
        finally:
            db.close()

    def _sweep_loop(self) -> None:
        """只负责心跳。

        租约巡检原本挂在这里，导致 `LOCAL_WORKER_ENABLED=false`（纯控制面 + 外部 Worker）
        时没有任何进程扫过期租约——外部 Worker 掉线后条目会永久停在 RUNNING。
        TASK-QUEUE-002 起巡检移到进程级 `start_queue_sweeper()`，与本机 Worker 解耦。
        """
        last_beat = 0.0
        while not self._stop.is_set():
            now = time.monotonic()
            if now - last_beat >= HEARTBEAT_INTERVAL_SECONDS:
                self.heartbeat()
                last_beat = now
            self._stop.wait(SWEEP_INTERVAL_SECONDS)

    # --- 领取与执行 ---

    def _loop(self) -> None:
        while not self._stop.is_set():
            worked = False
            try:
                worked = self._tick()
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{exc.__class__.__name__}: {exc}"
                logger.exception("worker loop error")
            if not worked:
                self._stop.wait(POLL_INTERVAL_SECONDS)

    def _tick(self) -> bool:
        if not self.worker_ref:
            return False
        db = SessionLocal()
        try:
            worker = queue.resolve_worker(db, self.worker_ref)
            if worker is None:
                return False
            job = queue.claim_job(db, worker)
            if job is None:
                return False
            lease_token = job.lease_token
            job_ref = job.job_ref
            job_pk = job.id
            job_generation = int(job.generation or 1)
            task_pk = job.task_id
            timeout_seconds = job.timeout_seconds or queue.DEFAULT_TIMEOUT_SECONDS
            task = db.get(TestTasks, task_pk)
            if task is None:
                queue.finish_job(db, job, lease_token=lease_token, status="FAILED", error="任务不存在")
                return True
            user = db.get(Users, job.requested_by) if job.requested_by else None
            if user is None:
                queue.finish_job(
                    db,
                    job,
                    lease_token=lease_token,
                    status="FAILED",
                    error=f"发起人不存在或已删除（{job.requested_by}）",
                )
                return True
        finally:
            db.close()

        with self._running_lock:
            self._running += 1
        started = time.monotonic()
        try:
            self._execute(job_pk, job_ref, lease_token, job_generation, task_pk, timeout_seconds)
        finally:
            with self._running_lock:
                self._running -= 1
            logger.info("job %s handled in %.1fs", job_ref, time.monotonic() - started)
        return True

    def _execute(
        self,
        job_pk: str,
        job_ref: str,
        lease_token: str,
        generation: int,
        task_pk: str,
        timeout_seconds: int,
    ) -> None:
        db = SessionLocal()
        renew_stop = threading.Event()
        renewal: Optional[threading.Thread] = None
        try:
            job = db.get(TaskQueue, job_pk)
            if job is None:
                return
            queue.start_job(db, job, lease_token=lease_token, generation=generation)
            lease_seconds = int(job.lease_seconds or queue.DEFAULT_LEASE_SECONDS)
            renewal = threading.Thread(
                target=self._renew_loop,
                args=(job_pk, lease_token, lease_seconds, renew_stop),
                name=f"{WORKER_NAME_PREFIX}-renew-{job_ref}",
                daemon=True,
            )
            renewal.start()

            task = db.get(TestTasks, task_pk)
            user = db.get(Users, job.requested_by) if job.requested_by else None
            if task is None or user is None:
                queue.finish_job(db, job, lease_token=lease_token, status="FAILED", error="任务或发起人已不存在")
                return

            started = time.monotonic()
            outcome = "SUCCEEDED"
            error: Optional[str] = None
            mark_task_state(db, task, "RUNNING", "execution_running", f"Worker {self.worker_ref} 开始执行 {task.task_id}")
            try:
                execute_task(db, task, user)
            except PolicyDenied as exc:
                outcome = "FAILED"
                error = f"策略拒绝：{exc}"
                task = db.get(TestTasks, task_pk)
                if task is not None:
                    mark_task_state(db, task, "BLOCKED", "execution_blocked", f"策略拒绝执行: {exc}")
            except InvalidTaskState as exc:
                outcome = "FAILED"
                error = f"任务状态非法：{exc}"
                task = db.get(TestTasks, task_pk)
                if task is not None:
                    mark_task_state(db, task, "FAILED", "execution_failed", f"任务状态非法: {exc}")
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                outcome = "FAILED"
                error = f"{exc.__class__.__name__}: {exc}"
                logger.exception("job %s execution failed", job_ref)
                task = db.get(TestTasks, task_pk)
                if task is not None:
                    mark_task_state(db, task, "FAILED", "execution_failed", f"执行异常: {error}")
            finally:
                elapsed = time.monotonic() - started

            task = db.get(TestTasks, task_pk)
            execution_id = None
            if task is not None:
                latest = db.query(TaskExecutions).filter(TaskExecutions.task_id == task_pk).order_by(
                    TaskExecutions.created_at.desc()
                ).first()
                execution_id = latest.execution_id if latest is not None else None
            if task is not None and outcome == "SUCCEEDED" and task.status in ("EXECUTED", "PARTIAL"):
                outcome = "SUCCEEDED"
            elif outcome == "SUCCEEDED":
                outcome = "FAILED"
                error = error or f"任务最终状态为 {getattr(task, 'status', 'unknown')}，不按成功计"

            if elapsed > timeout_seconds:
                outcome = "TIMEOUT"
                error = (
                    f"执行耗时 {elapsed:.0f}s 超过上限 {timeout_seconds}s；"
                    "进程内调用无法打断，结果已产生但按超时登记"
                )

            job = db.get(TaskQueue, job_pk)
            if job is None:
                return
            if job.cancel_requested and outcome == "SUCCEEDED":
                # 结果已产生但用户在跑的过程中要求取消：如实记 CANCELLED，不谎称结果无效
                outcome = "CANCELLED"
                error = "执行期间收到取消请求（结果已产生，无法回滚）"
            queue.finish_job(
                db,
                job,
                lease_token=lease_token,
                generation=generation,
                status=outcome,
                error=error,
                execution_id=execution_id,
            )
        except queue.InvalidLease as exc:
            logger.warning("job %s lease lost before start: %s", job_ref, exc)
        except queue.QueueError as exc:
            logger.warning("job %s queue state error: %s", job_ref, exc)
        finally:
            renew_stop.set()
            if renewal is not None:
                renewal.join(timeout=2)
            db.close()

    def _renew_loop(self, job_pk: str, lease_token: str, lease_seconds: int, stop: threading.Event) -> None:
        interval = max(1.0, lease_seconds / LEASE_RENEW_RATIO)
        while not stop.wait(interval):
            db = SessionLocal()
            try:
                job = db.get(TaskQueue, job_pk)
                if job is None:
                    return
                if not queue.renew_lease(db, job, lease_token=lease_token):
                    return
            except Exception as exc:  # noqa: BLE001
                logger.warning("lease renew failed for %s: %s", job_pk, exc)
            finally:
                db.close()


def start_local_worker(*, concurrency: int = 2) -> Optional["LocalWorkerRuntime"]:
    """启动进程内本地 Worker（幂等）。启动失败不阻塞 API —— 但必须留下可见错误。"""
    global _runtime
    with _lock:
        if _runtime is not None and _runtime.started:
            return _runtime
        runtime = LocalWorkerRuntime(
            name=f"{WORKER_NAME_PREFIX}-{uuid.uuid4().hex[:6]}",
            concurrency=concurrency,
        )
        try:
            runtime.start()
        except Exception as exc:  # noqa: BLE001
            logger.exception("local worker start failed")
            runtime.last_error = f"{exc.__class__.__name__}: {exc}"
            return None
        _runtime = runtime
        return runtime


def stop_local_worker() -> None:
    global _runtime
    with _lock:
        if _runtime is not None:
            _runtime.stop()
            _runtime = None


def local_worker_status() -> Dict[str, Any]:
    runtime = _runtime
    if runtime is None or not runtime.started:
        return {"started": False, "worker_ref": None, "concurrency": 0, "detail": "本地 Worker 未启动"}
    return {
        "started": True,
        "worker_ref": runtime.worker_ref,
        "concurrency": runtime.concurrency,
        "threads_alive": sum(1 for t in runtime._threads if t.is_alive()),
        "last_error": runtime.last_error,
    }


class QueueSweeper:
    """进程级租约巡检（TASK-QUEUE-002）。

    为什么不放在 LocalWorkerRuntime 里：`LOCAL_WORKER_ENABLED=false` 时进程内没有 Worker，
    但控制面仍然必须把"外部 Worker 掉线导致的过期租约"重排——否则条目会永久停在
    RUNNING 再也不会被任何人接走。所以巡检是控制面的职责，与本机 Worker 无关。

    只做 `queue.release_expired`（重排 / 退避 / 死信），不领取、不执行任何工具。
    """

    def __init__(self, *, interval: int = SWEEP_INTERVAL_SECONDS) -> None:
        self.interval = max(1, int(interval))
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.last_result: Dict[str, int] = {"requeued": 0, "dead_lettered": 0}
        self.last_error: Optional[str] = None
        self.sweeps = 0
        self.last_swept_at: Optional[datetime] = None

    @property
    def started(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.started:
            return
        self._thread = threading.Thread(target=self._loop, name="queue-lease-sweeper", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        self._thread = None

    def sweep_once(self) -> Dict[str, int]:
        db = SessionLocal()
        try:
            result = queue.release_expired(db)
            self.last_result = result
            self.last_error = None
            self.sweeps += 1
            self.last_swept_at = utcnow()
            if result["requeued"] or result["dead_lettered"]:
                logger.warning(
                    "queue lease sweep: requeued=%s dead_lettered=%s", result["requeued"], result["dead_lettered"]
                )
            return result
        except Exception as exc:  # noqa: BLE001 - 巡检失败不杀线程，但必须可见
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            logger.warning("queue lease sweep failed: %s", self.last_error)
            return {"requeued": 0, "dead_lettered": 0}
        finally:
            db.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.sweep_once()
            self._stop.wait(self.interval)


def start_queue_sweeper(*, interval: int = SWEEP_INTERVAL_SECONDS) -> QueueSweeper:
    """启动进程级租约巡检（幂等）。"""
    global _sweeper
    with _lock:
        if _sweeper is not None and _sweeper.started:
            return _sweeper
        sweeper = QueueSweeper(interval=interval)
        sweeper.start()
        _sweeper = sweeper
        return sweeper


def stop_queue_sweeper() -> None:
    global _sweeper
    with _lock:
        if _sweeper is not None:
            _sweeper.stop()
            _sweeper = None


def queue_sweeper_status() -> Dict[str, Any]:
    sweeper = _sweeper
    if sweeper is None or not sweeper.started:
        return {"started": False, "interval_seconds": 0, "sweeps": 0, "last_swept_at": None}
    return {
        "started": True,
        "interval_seconds": sweeper.interval,
        "sweeps": sweeper.sweeps,
        "last_swept_at": sweeper.last_swept_at.isoformat() if sweeper.last_swept_at else None,
        "last_result": dict(sweeper.last_result),
        "last_error": sweeper.last_error,
    }


def reconcile_startup() -> Dict[str, int]:
    """启动收敛：先按租约重排，再把"没有队列条目的 QUEUED/RUNNING 任务"标 UNKNOWN。

    与 `execution_runner.reconcile_stale_executions` 的差别：那条路径会把**所有**
    QUEUED/RUNNING 任务一律标 UNKNOWN（等于丢队列）；这里只处理"孤儿"任务——
    即数据库里根本没有未结束队列条目的那些（来自旧版本遗留或异常中断）。
    """
    db = SessionLocal()
    try:
        sweep = queue.release_expired(db)
        open_task_ids = {
            row[0]
            for row in db.query(TaskQueue.task_id)
            .filter(TaskQueue.status.in_(queue.OPEN_STATUSES))
            .all()
        }
        stale = [
            task
            for task in db.query(TestTasks).filter(TestTasks.status.in_(["QUEUED", "RUNNING"])).all()
            if task.id not in open_task_ids
        ]
        now = utcnow()
        for task in stale:
            task.status = "UNKNOWN"
            task.updated_at = now
            db.add(task)
            from backend.services.events import record_task_event

            record_task_event(
                db,
                task_id=task.task_id,
                campaign_id=task.campaign_id,
                event_type="execution_interrupted",
                status="UNKNOWN",
                action="reconcile_startup",
                source="worker_runtime",
                message="启动时任务处于 QUEUED/RUNNING 但队列无对应条目，结果未知，已标记 UNKNOWN",
                payload={"previous_status": "QUEUED/RUNNING"},
            )
        if stale:
            db.commit()
        return {"requeued": sweep["requeued"], "dead_lettered": sweep["dead_lettered"], "unknown": len(stale)}
    finally:
        db.close()


__all__ = [
    "LocalWorkerRuntime",
    "local_worker_status",
    "reconcile_startup",
    "start_local_worker",
    "stop_local_worker",
]

