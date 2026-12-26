"""Worker 主循环：上报能力 → 心跳 → 领任务 → 执行 → 回写结果。

并发模型：`max_concurrency` 个领取线程 + 1 个心跳/能力刷新线程。
每个线程领取时都重新上报 `running_tasks`，服务端用 `running_tasks >= max_concurrency`
判忙，所以"忙的 Worker 不轮询"天然形成 least-loaded 派发（不额外做推送通道）。

信号：Ctrl+C / SIGTERM 后停止领取，等在跑的任务回写完再退出（不丢结果）。
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from typing import Any, Dict, Optional

from worker_agent import __version__
from worker_agent.capabilities import detect_capabilities
from worker_agent.client import ApiError, ControlPlaneClient
from worker_agent.config import ConfigError, WorkerConfig, load_config
from worker_agent.runner import run_task

logger = logging.getLogger("worker-agent")


class WorkerAgent:
    def __init__(self, config: WorkerConfig) -> None:
        self.config = config
        self.client = ControlPlaneClient(
            config.base_url,
            config.worker_ref,
            config.token,
            verify_tls=config.verify_tls,
            timeout=config.request_timeout,
        )
        self._stop = threading.Event()
        self._running = 0
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []
        self._control: Optional[threading.Thread] = None
        self.stats = {"claimed": 0, "succeeded": 0, "failed": 0, "errors": 0}

    # --- 生命周期 ---

    def start(self) -> None:
        caps = self._capabilities()
        if self.config.report_capabilities:
            self._report_capabilities(caps)
        self._heartbeat()
        logger.info("worker %s 就绪：executor=%s concurrency=%s", self.config.worker_ref, self.config.executor, self.config.max_concurrency)
        self._control = threading.Thread(target=self._control_loop, name="worker-control", daemon=True)
        self._control.start()
        for index in range(self.config.max_concurrency):
            thread = threading.Thread(target=self._loop, name=f"worker-{index}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self, *, timeout: float = 30.0) -> None:
        self._stop.set()
        for thread in [*self._threads, *([self._control] if self._control else [])]:
            thread.join(timeout=timeout)
        logger.info("worker 已停止：%s", self.stats)

    # --- 能力 / 心跳 ---

    def _capabilities(self) -> Dict[str, Any]:
        return detect_capabilities(
            extra_tools=self.config.extra_tools,
            environments=self.config.environments,
            capability_tags=self.config.capability_tags,
            version=__version__,
        )

    def _report_capabilities(self, caps: Dict[str, Any]) -> None:
        status, payload = self.client.report_capabilities(caps)
        if status != 200:
            logger.warning("能力上报失败 HTTP %s: %s", status, payload)
            return
        logger.info(
            "能力已上报：os=%s arch=%s cores=%s tools=%s",
            payload.get("os_name"),
            payload.get("arch"),
            payload.get("cpu_cores"),
            payload.get("declared_tools"),
        )

    def _heartbeat(self) -> None:
        with self._lock:
            running = self._running
        status, payload = self.client.heartbeat(running, self.config.max_concurrency, __version__)
        if status != 200:
            logger.warning("心跳失败 HTTP %s: %s", status, payload)

    def _control_loop(self) -> None:
        last_caps = time.monotonic()
        while not self._stop.wait(self.config.heartbeat_interval):
            try:
                self._heartbeat()
                if self.config.report_capabilities and time.monotonic() - last_caps >= self.config.capabilities_interval:
                    self._report_capabilities(self._capabilities())
                    last_caps = time.monotonic()
            except Exception as exc:  # noqa: BLE001 - 控制线程不能死
                logger.warning("控制循环异常：%s", exc)

    # --- 领取与执行 ---

    def _loop(self) -> None:
        while not self._stop.is_set():
            did_work = False
            try:
                did_work = self._step()
            except ApiError as exc:
                self.stats["errors"] += 1
                logger.warning("协议错误：%s", exc)
            except Exception as exc:  # noqa: BLE001
                self.stats["errors"] += 1
                logger.exception("领取/执行异常：%s", exc)
            if not did_work:
                self._stop.wait(self.config.poll_interval)

    def _step(self) -> bool:
        with self._lock:
            if self._running >= self.config.max_concurrency:
                return False
        job = self.client.claim()
        if job is None:
            return False
        self.stats["claimed"] += 1
        job_ref = job["job_ref"]
        generation = int(job["generation"])
        lease_token = job["lease_token"]
        task = job.get("task") or {}
        with self._lock:
            self._running += 1
        started = time.monotonic()
        try:
            try:
                self.client.start(job_ref, lease_token, generation)
            except ApiError as exc:
                # 代次被拒：这条已经不属于我，直接放弃，不要再执行
                logger.warning("条目 %s 启动被拒（可能已被重新派发）：%s", job_ref, exc)
                return True

            result = run_task(self.config.executor, task, timeout=self.config.executor_timeout)
            status_text = "SUCCEEDED" if result.ok else "FAILED"
            error = None if result.ok else result.summary
            try:
                self.client.finish(job_ref, lease_token, generation, status_text, error)
            except ApiError as exc:
                if exc.status == 409:
                    logger.warning("条目 %s 结果被拒绝（旧代次，已有新执行者）：%s", job_ref, exc)
                else:
                    self.stats["errors"] += 1
                    logger.error("条目 %s 回写失败：%s", job_ref, exc)
                return True
            if result.ok:
                self.stats["succeeded"] += 1
            else:
                self.stats["failed"] += 1
            logger.info(
                "条目 %s 完成 status=%s exit=%s %.1fs :: %s",
                job_ref,
                status_text,
                result.exit_code,
                time.monotonic() - started,
                result.summary,
            )
            return True
        finally:
            with self._lock:
                self._running -= 1


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="MyRemote-Admin 外部执行 Worker")
    parser.add_argument("--config", default="worker.yaml", help="配置文件路径（默认 worker.yaml）")
    parser.add_argument("--once", action="store_true", help="只尝试领取并执行一条，然后退出（部署自检用）")
    parser.add_argument("--print-capabilities", action="store_true", help="打印本机探测到的能力后退出")
    args = parser.parse_args(argv)

    if args.print_capabilities:
        import json

        print(json.dumps(detect_capabilities(), ensure_ascii=False, indent=2))
        return 0

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
    )
    agent = WorkerAgent(config)

    if args.once:
        caps = agent._capabilities()
        if config.report_capabilities:
            agent._report_capabilities(caps)
        agent._heartbeat()
        worked = agent._step()
        print(f"once 模式：{'领取并处理了一条' if worked else '当前没有可领条目'}；统计 {agent.stats}")
        return 0 if worked else 3

    def _handle(signum, _frame):  # noqa: ANN001
        logger.info("收到信号 %s，准备退出", signum)
        agent._stop.set()

    signal.signal(signal.SIGINT, _handle)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle)

    agent.start()
    try:
        while not agent._stop.is_set():
            time.sleep(0.5)
    finally:
        agent.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
