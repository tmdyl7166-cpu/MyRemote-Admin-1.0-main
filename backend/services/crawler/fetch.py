"""爬虫的抓取层：一次只取一个 URL，字节有上限、超时明确、结果如实。

- 出网走 `services.egress`：配了代理就走代理、配了证书就用证书；
- 代理模式下无法做对端 IP 固定校验，`pinning_waived=True` 必须一路传到结果里；
- 不跟随重定向（3xx 原样上报），不执行 JS，不解析非 HTML 正文。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from backend.services import egress

from .policy import USER_AGENT


@dataclass
class FetchResult:
    url: str
    status: int = 0
    content_type: str = ""
    body: Optional[bytes] = None
    error: Optional[str] = None
    bytes: int = 0
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.body is not None and self.error is None

    @property
    def is_html(self) -> bool:
        lowered = (self.content_type or "").lower()
        return "text/html" in lowered or "application/xhtml" in lowered


class HttpFetcher:
    """受限 HTTP 抓取器；调用方负责 `close()`。"""

    def __init__(self, db: Session, *, timeout: float = 8.0, user_agent: str = USER_AGENT) -> None:
        proxy = egress.active_proxy(db)
        proxy_ctx = proxy if proxy is not None else egress.active_certificate(db)
        self.client = egress.build_client(proxy_ctx, timeout=timeout)
        self.client.headers["User-Agent"] = user_agent
        self.client.headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5"
        self.pinning_waived = proxy is not None
        self.proxy_configured = proxy is not None

    def get(self, url: str, limit: int) -> FetchResult:
        started = time.monotonic()
        try:
            with self.client.stream("GET", url) as response:
                content_type = response.headers.get("Content-Type") or ""
                if response.status_code >= 400:
                    return FetchResult(
                        url=url,
                        status=response.status_code,
                        content_type=content_type,
                        error=f"HTTP {response.status_code}",
                        elapsed_ms=int((time.monotonic() - started) * 1000),
                    )
                chunks = []
                total = 0
                truncated = False
                for chunk in response.iter_bytes(chunk_size=8192):
                    total += len(chunk)
                    if total > limit:
                        truncated = True
                        break
                    chunks.append(chunk)
                body = b"".join(chunks)
                error = f"超过 {limit} 字节上限，已中止读取" if truncated else None
                return FetchResult(
                    url=url,
                    status=response.status_code,
                    content_type=content_type,
                    body=body if not truncated else None,
                    error=error,
                    bytes=total,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                )
        except Exception as exc:  # noqa: BLE001 - 真实网络故障原样上报，不吞
            return FetchResult(
                url=url,
                status=0,
                error=f"{type(exc).__name__}: {exc}",
                elapsed_ms=int((time.monotonic() - started) * 1000),
            )

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass


def decode_body(raw: bytes, content_type: str = "") -> str:
    """按 Content-Type charset → utf-8 → gbk → latin-1 的顺序解码，永不抛错。"""
    candidates = []
    lowered = (content_type or "").lower()
    if "charset=" in lowered:
        candidates.append(lowered.split("charset=", 1)[1].split(";")[0].strip().strip('"'))
    candidates.extend(["utf-8", "gbk", "latin-1"])
    for encoding in candidates:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def fetch_text(
    fetcher: HttpFetcher, url: str, limit: int
) -> Tuple[Optional[str], Optional[FetchResult]]:
    """取一段文本（robots.txt / sitemap.xml 用）；失败时返回 (None, 结果)。"""
    result = fetcher.get(url, limit)
    if result.body is None:
        return None, result
    return decode_body(result.body, result.content_type), result
