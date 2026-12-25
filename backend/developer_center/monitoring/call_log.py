"""请求级观测（P1-E）：把每个业务请求的状态/耗时/来源写进 `api_calls`。

实现要点（与"记录失败不能改变业务结果"这条硬约束直接相关）：
- 中间件只做 `enqueue()`：入内存有界队列，**不在请求线程里碰数据库**，
  既不加业务延迟，也不会和业务事务抢 SQLite 写锁；
- 单条后台写线程攒批 `bulk_insert_mappings` 落库（每 200 条或 0.5s 一次），失败只计数 + ERROR 日志；
- 队列满时丢弃并计数（可观测，不静默），`stats()` 暴露成功/失败/丢弃数量；
- `flush()` 供测试与进程退出前使用；进程被强杀时最多丢失最后一批（观测数据的可接受损失，已写入文档）。

只记元数据，**不读、不存请求体**，也不落 Authorization / Cookie。
"""

from __future__ import annotations

import atexit
import logging
import queue
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from starlette.requests import Request

from backend.core.config import settings
from backend.core.security import decode_token
from backend.db.base import SessionLocal
from backend.db.models import ApiCalls, ApiEndpoints

logger = logging.getLogger(__name__)

SKIP_EXACT = {
    "/health",
    "/api/v1/health",
    "/api/v1/status",
    "/openapi.json",
    "/docs",
    "/redoc",
    "/docs/oauth2-redirect",
    "/favicon.ico",
}
SKIP_PREFIXES = ("/api/v1/developer-center",)

QUEUE_MAX = 5000
BATCH_MAX = 200
FLUSH_INTERVAL = 0.5

_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=QUEUE_MAX)
_lock = threading.Lock()
_writer_thread: Optional[threading.Thread] = None
_stats: Dict[str, int] = {"written": 0, "failed": 0, "dropped": 0}
_pending = 0  # 已入队或已出队但尚未确认落库的条数，供 flush() 判断


STATIC_PREFIXES = ("/assets/", "/static/", "/favicon", "/docs", "/redoc", "/openapi.json")
HEALTH_PATHS = {"/health", "/api/v1/health", "/api/v1/status"}


def classify_path(path: str) -> str:
    """路由分类：api / health / static。

    健康检查与静态资源单独分类，避免把探活和静态文件混进业务调用统计（也不参与错误率）。
    """
    clean = (path or "").split("?")[0]
    if clean in HEALTH_PATHS:
        return "health"
    if any(clean.startswith(prefix) for prefix in STATIC_PREFIXES):
        return "static"
    return "api"


def should_record(method: str, path: str) -> bool:
    if not settings.OBSERVABILITY_ENABLED:
        return False
    if method.upper() == "OPTIONS":
        return False
    if path in SKIP_EXACT:
        return False
    if any(path.startswith(prefix) for prefix in SKIP_PREFIXES):
        return False
    return path.startswith("/api/") or path in ("/health",)


def correlation_id_for(request: Request) -> str:
    incoming = (request.headers.get("x-request-id") or "").strip()
    if incoming and len(incoming) <= 64 and all(ch.isalnum() or ch in "-_" for ch in incoming):
        return incoming
    return uuid.uuid4().hex


def actor_from_request(request: Request) -> Optional[str]:
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith("bearer "):
        return None
    payload = decode_token(header[7:].strip())
    subject = payload.get("sub")
    return str(subject) if subject else None


def actor_type_of(request: Request, actor_id: Optional[str]) -> str:
    """操作者类型：user（JWT 用户）/ device（设备令牌）/ anonymous。"""
    if actor_id:
        return "user"
    if (request.headers.get("x-device-token") or "").strip():
        return "device"
    return "anonymous"


def header_int(request: Request, name: str) -> Optional[int]:
    raw = request.headers.get(name)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


_endpoint_id_cache: Dict[str, Optional[str]] = {}


def _resolve_endpoint_ids(batch: List[Dict[str, Any]]) -> None:
    """为本批记录补齐 `endpoint_id`：按 identity 查一次库并缓存，查不到就留 NULL（不伪造关联）。"""
    identities = {item.get("endpoint_identity") for item in batch if item.get("endpoint_identity")}
    missing = [identity for identity in identities if identity not in _endpoint_id_cache]
    if missing:
        db = None
        try:
            db = SessionLocal()
            rows = (
                db.query(ApiEndpoints.endpoint_identity, ApiEndpoints.id)
                .filter(ApiEndpoints.endpoint_identity.in_(missing))
                .all()
            )
            found = {row[0]: row[1] for row in rows}
            for identity in missing:
                _endpoint_id_cache[identity] = found.get(identity)
        except Exception as exc:  # noqa: BLE001 - 关联失败不影响落库
            logger.warning("[observability] endpoint id resolve failed: %s: %s", type(exc).__name__, exc)
            return
        finally:
            if db is not None:
                db.close()
    for item in batch:
        identity = item.get("endpoint_identity")
        if identity:
            item["endpoint_id"] = _endpoint_id_cache.get(identity)


def _write_batch(batch: List[Dict[str, Any]]) -> None:
    global _pending
    db = None
    try:
        _resolve_endpoint_ids(batch)
        db = SessionLocal()
        db.bulk_insert_mappings(ApiCalls, batch)
        db.commit()
        with _lock:
            _stats["written"] += len(batch)
    except Exception as exc:  # noqa: BLE001 - 观测失败不能影响业务
        with _lock:
            _stats["failed"] += len(batch)
        logger.error(
            "[observability] api call batch write failed (%s rows): %s: %s",
            len(batch),
            type(exc).__name__,
            exc,
        )
    finally:
        if db is not None:
            db.close()
        with _lock:
            _pending = max(0, _pending - len(batch))


def _writer_loop() -> None:
    while True:
        try:
            first = _queue.get(timeout=FLUSH_INTERVAL)
        except queue.Empty:
            continue
        batch = [first]
        deadline = time.monotonic() + FLUSH_INTERVAL
        while len(batch) < BATCH_MAX and time.monotonic() < deadline:
            try:
                batch.append(_queue.get_nowait())
            except queue.Empty:
                break
        _write_batch(batch)


def _ensure_writer() -> None:
    global _writer_thread
    with _lock:
        if _writer_thread is not None and _writer_thread.is_alive():
            return
        _writer_thread = threading.Thread(target=_writer_loop, name="api-call-writer", daemon=True)
        _writer_thread.start()


def enqueue(
    *,
    correlation_id: str,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    actor_id: Optional[str] = None,
    actor_type: Optional[str] = None,
    endpoint_identity: Optional[str] = None,
    route_class: Optional[str] = None,
    client_ip: Optional[str] = None,
    req_bytes: Optional[int] = None,
    resp_bytes: Optional[int] = None,
    error_type: Optional[str] = None,
) -> bool:
    """入队一条调用记录；队列满时丢弃并计数（不阻塞请求）。"""
    global _pending
    try:
        _ensure_writer()
        item = {
            "call_id": f"CALL-{uuid.uuid4().hex[:16].upper()}",
            "correlation_id": correlation_id,
            "method": method.upper(),
            "path": path,
            "status_code": int(status_code),
            "ok": 200 <= int(status_code) < 400,
            "duration_ms": round(float(duration_ms), 2),
            "actor_id": actor_id,
            "actor_type": actor_type or ("user" if actor_id else "anonymous"),
            "endpoint_identity": endpoint_identity,
            "route_class": route_class or classify_path(path),
            "client_ip": client_ip,
            "req_bytes": req_bytes,
            "resp_bytes": resp_bytes,
            "error_type": error_type,
            "created_at": datetime.now(timezone.utc),
        }
        _queue.put_nowait(item)
        with _lock:
            _pending += 1
        return True
    except queue.Full:
        with _lock:
            _stats["dropped"] += 1
        logger.error("[observability] api call queue full, dropped one record (path=%s)", path)
        return False


def flush(timeout: float = 5.0) -> bool:
    """等待已入队记录落库（测试 / 退出前调用）。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with _lock:
            if _queue.empty() and _pending == 0:
                return True
        time.sleep(0.05)
    return False


def stats() -> Dict[str, int]:
    with _lock:
        data = dict(_stats)
        data["queued"] = _queue.qsize()
    return data


def write_failures() -> int:
    return stats()["failed"]


def reset_stats() -> None:
    with _lock:
        for key in _stats:
            _stats[key] = 0


atexit.register(lambda: flush(2.0))
