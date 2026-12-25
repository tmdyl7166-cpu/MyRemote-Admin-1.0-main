"""管理操作审计（P1-D）。

- 每次写审计都用**独立会话**：业务事务失败不应把审计一起回滚，审计失败也不该把业务打挂；
- before/after 统一过 `sanitize()`：密码 / token / secret / key / cookie 一律替换为 `[REDACTED]`，
  长字符串截断，整体限制在 4KB 内；
- 写失败只计数 + ERROR 日志，并在总览接口把失败计数暴露出来（不静默丢弃）。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from backend.db.base import SessionLocal
from backend.db.models import AuditLog, Users

logger = logging.getLogger(__name__)

# 敏感字段判定：整名命中、或以"凭据后缀"结尾、或以"凭据前缀"开头才脱敏。
# 不做任意子串匹配——`authorization_requirement`（值仅为 none/task-approval）不能被误判成凭据。
SENSITIVE_SUFFIXES = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "credential",
    "credentials",
    "cookie",
    "authorization",
)
SENSITIVE_PREFIXES = ("password", "passwd", "secret", "token", "api_key", "apikey", "private_key")
MAX_STR = 200
MAX_JSON_CHARS = 4000

_failures = 0


def failures() -> int:
    return _failures

def _is_sensitive(key: str) -> bool:
    low = key.strip().lower().replace("-", "_").replace(" ", "_")
    if not low:
        return False
    if low.endswith(SENSITIVE_SUFFIXES):
        return True
    return low.startswith(SENSITIVE_PREFIXES)


def sanitize(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return "[TRUNCATED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + "…"
    if isinstance(value, dict):
        return {str(k): ("[REDACTED]" if _is_sensitive(str(k)) else sanitize(v, depth + 1)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item, depth + 1) for item in list(value)[:50]]
    return sanitize(str(value), depth + 1)


def _bounded(payload: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if payload is None:
        return None
    try:
        raw = json.dumps(payload, ensure_ascii=False)
    except (TypeError, ValueError):
        return {"_": "[UNSERIALIZABLE]"}
    if len(raw) <= MAX_JSON_CHARS:
        return payload
    return {"_": "[TRUNCATED]", "_chars": len(raw), "_preview": raw[:MAX_JSON_CHARS]}


def write_audit(
    *,
    action: str,
    target_type: str,
    target_ref: Optional[str] = None,
    actor: Optional[Users] = None,
    before: Optional[Dict[str, Any]] = None,
    after: Optional[Dict[str, Any]] = None,
    result: str = "success",
    risk: str = "low",
    correlation_id: Optional[str] = None,
    actor_type: str = "user",
    source_ip: Optional[str] = None,
    request: Any = None,
    campaign_id: Optional[str] = None,
) -> bool:
    """写一条审计。

    `request`（可选 Starlette Request）在场时，自动补齐 `correlation_id` 与 `source_ip`，
    调用方不用自己判空；`source_ip` 只记直连地址，不解析 X-Forwarded-For（避免被伪造值污染）。

    `campaign_id`（TASK-AUTH-002 / 0025）：项目级操作填所属项目内部 id，
    平台级操作留空，便于按项目审阅审计记录。
    """
    global _failures
    if request is not None:
        correlation_id = correlation_id or request_correlation_id(request)
        client = getattr(request, "client", None)
        source_ip = source_ip or getattr(client, "host", None)
    try:
        db = SessionLocal()
        try:
            db.add(
                AuditLog(
                    audit_id=f"AUD-{uuid.uuid4().hex[:16].upper()}",
                    actor_id=getattr(actor, "id", None),
                    actor_name=getattr(actor, "username", None),
                    actor_type=actor_type if getattr(actor, "id", None) else "system",
                    action=action,
                    target_type=target_type,
                    target_ref=(target_ref or "")[:200] or None,
                    before_json=_bounded(sanitize(before)) if before is not None else None,
                    after_json=_bounded(sanitize(after)) if after is not None else None,
                    result=result,
                    risk=risk,
                    source_ip=(source_ip or None),
                    correlation_id=correlation_id,
                    campaign_id=(campaign_id or None),
                    created_at=datetime.now(timezone.utc),
                )
            )
            db.commit()
            return True
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - 审计失败不能把业务打挂，但必须留下痕迹
        _failures += 1
        logger.error("[audit] write failed (#%s) action=%s: %s: %s", _failures, action, type(exc).__name__, exc)
        return False


def request_correlation_id(request: Any) -> Optional[str]:
    state = getattr(request, "state", None)
    return getattr(state, "correlation_id", None) if state is not None else None
