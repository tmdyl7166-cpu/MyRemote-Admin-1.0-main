"""敏感信息过滤：事件入库前的最后一道闸。

原则：
- 只看"键名像凭据"和"值像凭据"两类，命中即替换为 ***REDACTED***；
- 不读取 .env / 私钥文件内容（Agent 层面也不监听这些文件）；
- 过滤发生在写库之前，因此历史补拉、WebSocket 推送、前端展示都不会泄露原文。
"""

import re
from typing import Any, Dict, Tuple

PLACEHOLDER = "***REDACTED***"

_SECRET_KEY_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|authorization|cookie|api[_-]?key|"
    r"private[_-]?key|credential|session[_-]?id|access[_-]?key|refresh[_-]?token|"
    r"client[_-]?secret|passphrase)"
)
_BEARER_RE = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._\-+/=]{8,}")
_SK_RE = re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}")
_URL_CRED_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://[^/\s:@]+):([^/\s@]+)@")
_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_AWS_RE = re.compile(r"\bAKIA[0-9A-Z]{12,}\b")
_KV_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|access[_-]?key|"
    r"client[_-]?secret|authorization|private[_-]?key)\b\s*[=:]\s*"
    r"(\"[^\"]{1,200}\"|'[^']{1,200}'|[^\s,;]{1,200})"
)

MAX_TEXT = 2000
MAX_DEPTH = 6


def _scrub_text(text: str) -> str:
    out = _BEARER_RE.sub(lambda m: f"{m.group(1)} {PLACEHOLDER}", text)
    out = _SK_RE.sub(PLACEHOLDER, out)
    out = _AWS_RE.sub(PLACEHOLDER, out)
    out = _URL_CRED_RE.sub(lambda m: f"{m.group(1)}:{PLACEHOLDER}@", out)
    out = _KV_RE.sub(lambda m: f"{m.group(1)}={PLACEHOLDER}", out)
    out = _LONG_HEX_RE.sub(PLACEHOLDER, out)
    if len(out) > MAX_TEXT:
        out = out[:MAX_TEXT] + "…(truncated)"
    return out


def sanitize_text(text: Any) -> Any:
    if text is None or not isinstance(text, str):
        return text
    return _scrub_text(text)


def sanitize_value(value: Any, depth: int = 0) -> Tuple[Any, int]:
    """递归清洗，返回 (清洗后值, 替换次数)。"""
    if depth > MAX_DEPTH:
        return "…", 1
    if isinstance(value, str):
        cleaned = _scrub_text(value)
        return cleaned, (1 if cleaned != value else 0)
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        hits = 0
        for k, v in value.items():
            key = str(k)
            if _SECRET_KEY_RE.search(key):
                out[key] = PLACEHOLDER
                hits += 1
            else:
                cleaned, sub = sanitize_value(v, depth + 1)
                out[key] = cleaned
                hits += sub
        return out, hits
    if isinstance(value, (list, tuple, set)):
        items = []
        hits = 0
        for v in value:
            cleaned, sub = sanitize_value(v, depth + 1)
            items.append(cleaned)
            hits += sub
        return items, hits
    return value, 0


def sanitize_payload(payload: Any) -> Tuple[Dict[str, Any], int]:
    if not isinstance(payload, dict):
        cleaned, hits = sanitize_value(payload)
        return ({"value": cleaned} if cleaned is not None else {}), hits
    cleaned, hits = sanitize_value(payload)
    return cleaned, hits
