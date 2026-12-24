"""Agent -> 监控服务 的上报客户端。

规则：上报失败绝不影响开发进程（打印一行告警后继续）。监控服务宕机时，
本地 AI 的编译、测试、Git 操作必须照常进行。
"""

import os
from typing import Any, Dict, List, Optional

import httpx

DEFAULT_URL = "http://127.0.0.1:8787"


class MonitorClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 5.0, quiet: bool = False):
        self.base_url = (base_url or os.environ.get("MONITOR_URL") or DEFAULT_URL).rstrip("/")
        self.timeout = timeout
        self.quiet = quiet
        self.failures = 0
        self.sent = 0

    # ------------------------------------------------------------- 基础请求
    def _post(self, path: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(f"{self.base_url}{path}", json=payload)
                resp.raise_for_status()
                self.sent += 1
                return resp.json()
        except Exception as exc:  # noqa: BLE001 - 监控不可用不应中断开发
            self.failures += 1
            if not self.quiet:
                print(f"[monitor] 上报失败 {path}: {exc}")
            return None

    def health(self) -> Optional[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/api/health")
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:  # noqa: BLE001
            if not self.quiet:
                print(f"[monitor] 无法连接 {self.base_url}: {exc}")
            return None

    # ---------------------------------------------------------------- 事件
    def event(
        self,
        category: str,
        type: str,
        title: str,
        message: str = "",
        severity: str = "info",
        source: str = "agent",
        payload: Optional[Dict[str, Any]] = None,
        task_id: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        body: Dict[str, Any] = {
            "category": category,
            "type": type,
            "title": title,
            "message": message,
            "severity": severity,
            "source": source,
            "payload": payload or {},
        }
        if task_id:
            body["task_id"] = task_id
        if event_id:
            body["event_id"] = event_id
        return self._post("/api/events", body)

    def events(self, items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self._post("/api/events/batch", {"events": items})

    # -------------------------------------------------------------- AI 任务
    def ai_task(
        self,
        name: str,
        status: str = "running",
        phase: str = "",
        description: str = "",
        blocked_reason: str = "",
        verification: str = "",
        task_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        body: Dict[str, Any] = {
            "name": name,
            "status": status,
            "phase": phase,
            "description": description,
            "blocked_reason": blocked_reason,
            "verification": verification,
            "payload": payload or {},
        }
        if task_id:
            body["task_id"] = task_id
        return self._post("/api/ai/task", body)

    # ------------------------------------------------------------------ 测试
    def test_run(
        self,
        suite: str,
        passed: int,
        failed: int = 0,
        skipped: int = 0,
        duration_s: Optional[float] = None,
        command: str = "",
        report_path: str = "",
        failures: Optional[List[Dict[str, str]]] = None,
        status: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        body: Dict[str, Any] = {
            "suite": suite,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "duration_s": duration_s,
            "command": command,
            "report_path": report_path,
            "failures": failures or [],
        }
        if status:
            body["status"] = status
        if run_id:
            body["run_id"] = run_id
        return self._post("/api/tests/run", body)

    # -------------------------------------------------------------------- Git
    def git(self, snapshot: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self._post("/api/git", snapshot)
