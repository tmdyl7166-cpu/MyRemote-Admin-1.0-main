"""执行器：把"任务描述"变成一次真实的动作，并如实返回结果。

本轮只内置 `http_probe`（真实 HTTP GET，记录状态码/耗时/响应头摘要）；
`echo` 只用于协议自检（明确不算安全测试结果）。其它工具适配器在
TASK-TOOL-001 里接入，本文件保持同样的 `ExecutorResult` 契约：

    ExecutorResult(ok: bool, exit_code: int, summary: str, detail: dict)

`ok=False` 时 Worker 上报 FAILED，绝不把 0 结果当成功。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ExecutorResult:
    ok: bool
    exit_code: int
    summary: str
    detail: Dict[str, Any] = field(default_factory=dict)


def _target_url(task: Dict[str, Any]) -> Optional[str]:
    raw = task.get("target") or ""
    if not raw:
        return None
    if "://" in raw:
        return raw
    return f"http://{raw}"


def run_http_probe(task: Dict[str, Any], *, timeout: float = 30.0) -> ExecutorResult:
    url = _target_url(task)
    if not url:
        return ExecutorResult(False, 2, "任务没有可用目标地址（target 为空）", {"task_id": task.get("task_id")})
    started = time.monotonic()
    req = urllib.request.Request(url, method="GET")
    req.add_header("User-Agent", "MyRemote-Admin-Worker/1.0")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(4096)
            elapsed = time.monotonic() - started
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return ExecutorResult(
                ok=True,
                exit_code=0,
                summary=f"HTTP {resp.status} from {url} in {elapsed:.2f}s",
                detail={
                    "url": url,
                    "status": resp.status,
                    "elapsed_seconds": round(elapsed, 3),
                    "content_length_sample": len(body),
                    "server": headers.get("server"),
                    "content_type": headers.get("content-type"),
                    "strict_transport_security": headers.get("strict-transport-security"),
                    "content_security_policy": headers.get("content-security-policy"),
                    "x_frame_options": headers.get("x-frame-options"),
                },
            )
    except urllib.error.HTTPError as exc:
        elapsed = time.monotonic() - started
        # 4xx/5xx 是"目标真实响应"，不是 Worker 故障：如实记录并按失败上报
        return ExecutorResult(
            ok=False,
            exit_code=1,
            summary=f"HTTP {exc.code} from {url} in {elapsed:.2f}s",
            detail={"url": url, "status": exc.code, "elapsed_seconds": round(elapsed, 3)},
        )
    except Exception as exc:  # noqa: BLE001 - 连接失败必须如实上报
        return ExecutorResult(False, 3, f"连接失败：{exc.__class__.__name__}: {exc}", {"url": url})


def run_echo(task: Dict[str, Any], *, timeout: float = 5.0) -> ExecutorResult:
    """协议自检用：不做任何网络动作，结果里明确标注不是安全测试结果。"""
    return ExecutorResult(
        ok=True,
        exit_code=0,
        summary="echo executor：仅协议自检，未对目标执行任何测试",
        detail={"task_id": task.get("task_id"), "self_check": True, "payload": json.dumps(task, ensure_ascii=False)[:512]},
    )


EXECUTORS = {
    "http_probe": run_http_probe,
    "echo": run_echo,
}


def run_task(executor: str, task: Dict[str, Any], *, timeout: float = 30.0) -> ExecutorResult:
    func = EXECUTORS.get(executor)
    if func is None:
        return ExecutorResult(False, 2, f"未知执行器：{executor}（可用：{', '.join(sorted(EXECUTORS))}）", {})
    return func(task, timeout=timeout)
