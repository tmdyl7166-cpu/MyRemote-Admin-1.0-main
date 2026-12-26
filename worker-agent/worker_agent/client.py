"""控制中心 HTTP 客户端（纯标准库，无第三方依赖）。

每个方法都返回 (status_code, payload)；调用方按状态码决定重试还是报错，
不把 4xx/5xx 吞成"看起来成功"。
"""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from typing import Any, Dict, Optional, Tuple


class ApiError(RuntimeError):
    def __init__(self, status: int, detail: Any, path: str) -> None:
        super().__init__(f"{path} -> HTTP {status}: {detail}")
        self.status = status
        self.detail = detail


class ControlPlaneClient:
    def __init__(self, base_url: str, worker_ref: str, token: str, *, verify_tls: bool = True, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.worker_ref = worker_ref
        self.token = token
        self.timeout = timeout
        self._context = None if verify_tls else ssl._create_unverified_context()  # noqa: S323 - 显式受控

    # --- 基础 ---

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("X-Worker-Token", self.token)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._context) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                payload = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                payload = raw.decode("utf-8", "ignore")
            return exc.code, payload

    def _worker_path(self, suffix: str) -> str:
        return f"/api/v1/workers/{self.worker_ref}{suffix}"

    # --- 协议 ---

    def health(self) -> bool:
        status, _ = self._request("GET", "/api/v1/task-queue/summary")
        # 未认证读队列是 401（说明服务活着）；只要能连上就算活着
        return status in (200, 401, 403)

    def report_capabilities(self, payload: Dict[str, Any]) -> Tuple[int, Any]:
        return self._request("POST", self._worker_path("/capabilities"), payload)

    def heartbeat(self, running_tasks: int, max_concurrency: int, version: str) -> Tuple[int, Any]:
        return self._request(
            "POST",
            self._worker_path("/heartbeat"),
            {"running_tasks": running_tasks, "max_concurrency": max_concurrency, "version": version},
        )

    def claim(self) -> Optional[Dict[str, Any]]:
        status, payload = self._request("POST", self._worker_path("/jobs/claim"))
        if status == 204 or status == 200 and payload is None:
            return None
        if status != 200:
            raise ApiError(status, payload, "claim")
        return payload

    def start(self, job_ref: str, lease_token: str, generation: int) -> Dict[str, Any]:
        status, payload = self._request(
            "POST",
            self._worker_path(f"/jobs/{job_ref}/start"),
            {"lease_token": lease_token, "generation": generation},
        )
        if status != 200:
            raise ApiError(status, payload, "start")
        return payload

    def finish(
        self,
        job_ref: str,
        lease_token: str,
        generation: int,
        status_text: str,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        status, payload = self._request(
            "POST",
            self._worker_path(f"/jobs/{job_ref}/finish"),
            {"lease_token": lease_token, "generation": generation, "status": status_text, "error": error},
        )
        if status != 200:
            raise ApiError(status, payload, "finish")
        return payload
