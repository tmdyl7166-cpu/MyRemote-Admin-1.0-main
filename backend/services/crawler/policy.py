"""爬虫的范围与礼貌策略：只看登记过的主机，遵守 robots.txt，限速限深。

为什么单独抽一层：
- "能爬到什么"和"该不该爬"是两件事。策略层负责后者，引擎层只按策略放行的 URL 去抓；
- robots.txt 用标准库 `urllib.robotparser` 真解析，不用正则近似；
- 拿不到 robots.txt 时按 RFC 9309 的保守做法处理：403/429/5xx/网络不可达一律视为
  "全部禁止"，并在结果里如实写明原因，而不是假装"没规则就能随便爬"。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

USER_AGENT = "MyRemote-Admin-Crawler/1.0 (+authorized-isolated-test)"

# robots.txt 取回上限（远超正常体积，只防畸形文件）
MAX_ROBOTS_BYTES = 64 * 1024


def normalize_seed(seed: str) -> str:
    """把用户填的入口整理成绝对 URL；不猜协议之外的东西。"""
    value = (seed or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = f"http://{value}"
    return value


def origin_of(url: str) -> Tuple[str, str, int]:
    """返回 (scheme, host, port)；端口按协议补默认值，便于同源比较。"""
    parsed = urlparse(url)
    scheme = (parsed.scheme or "http").lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return scheme, host, port


def origin_url(url: str) -> str:
    scheme, host, port = origin_of(url)
    default = 443 if scheme == "https" else 80
    netloc = host if port == default else f"{host}:{port}"
    return f"{scheme}://{netloc}"


def same_origin(left: str, right: str) -> bool:
    return origin_of(left) == origin_of(right)


def robots_url(url: str) -> str:
    return f"{origin_url(url)}/robots.txt"


def sitemap_url(url: str) -> str:
    return f"{origin_url(url)}/sitemap.xml"


@dataclass
class RobotsDecision:
    """一次采集对 robots.txt 的判定结果，可原样写进任务记录。"""

    url: str
    status: Optional[int] = None
    mode: str = "unavailable"  # parsed / allow_all / disallow_all / unavailable
    reason: str = ""
    disallow: List[str] = field(default_factory=list)
    allow: List[str] = field(default_factory=list)
    sitemaps: List[str] = field(default_factory=list)
    parser: Optional[RobotFileParser] = None
    user_agent: str = USER_AGENT

    def allows(self, target: str) -> bool:
        if self.mode == "disallow_all":
            return False
        if self.mode in ("allow_all", "unavailable"):
            return True
        if self.parser is None:
            return False
        return self.parser.can_fetch(self.user_agent, target)

    def to_dict(self) -> Dict[str, object]:
        return {
            "url": self.url,
            "status": self.status,
            "mode": self.mode,
            "reason": self.reason,
            "disallow": self.disallow[:40],
            "allow": self.allow[:40],
            "sitemaps": self.sitemaps[:10],
            "user_agent": self.user_agent,
        }


def build_robots(url: str, status: Optional[int], text: Optional[str]) -> RobotsDecision:
    """按 HTTP 状态 + 正文构造判定。状态缺失表示网络层没拿到。"""
    decision = RobotsDecision(url=url, status=status)
    if status is None or status == 0:
        decision.mode = "disallow_all"
        decision.reason = "robots.txt 请求失败（网络不可达），按保守原则视为禁止抓取"
        return decision
    if status in (401, 403, 429):
        decision.mode = "disallow_all"
        decision.reason = f"robots.txt 返回 HTTP {status}，按 RFC 9309 视为禁止抓取"
        return decision
    if status >= 500:
        decision.mode = "disallow_all"
        decision.reason = f"robots.txt 返回 HTTP {status}，服务端异常时按保守原则视为禁止抓取"
        return decision
    if 200 <= status < 300 and text is not None:
        parser = RobotFileParser()
        parser.parse(text.splitlines())
        decision.mode = "parsed"
        decision.parser = parser
        decision.reason = "已按 robots.txt 规则逐条判定"
        decision.disallow = _rules(text, "disallow")
        decision.allow = _rules(text, "allow")
        decision.sitemaps = _sitemaps(text)
        return decision
    if 400 <= status < 500:
        decision.mode = "allow_all"
        decision.reason = f"robots.txt 返回 HTTP {status}（无该文件），按允许抓取处理"
        return decision
    decision.mode = "allow_all"
    decision.reason = f"robots.txt 返回 HTTP {status}，无有效规则，按允许抓取处理"
    return decision


def _rules(text: str, keyword: str) -> List[str]:
    result: List[str] = []
    for line in text.splitlines():
        cleaned = line.split("#", 1)[0].strip()
        if ":" not in cleaned:
            continue
        name, _, value = cleaned.partition(":")
        if name.strip().lower() == keyword and value.strip():
            result.append(value.strip())
    return result


def _sitemaps(text: str) -> List[str]:
    result: List[str] = []
    for line in text.splitlines():
        cleaned = line.split("#", 1)[0].strip()
        if ":" not in cleaned:
            continue
        name, _, value = cleaned.partition(":")
        if name.strip().lower() == "sitemap" and value.strip():
            result.append(value.strip())
    return result


class HostRateLimiter:
    """同一主机两次请求之间强制间隔，避免把对方站点打崩（这也是对自己负责）。"""

    def __init__(self, delay_ms: int) -> None:
        self.delay = max(0, int(delay_ms)) / 1000.0
        self._last: Dict[str, float] = {}
        self.waited_ms = 0

    def wait(self, host: str) -> None:
        now = time.monotonic()
        last = self._last.get(host)
        if last is not None and self.delay > 0:
            remaining = self.delay - (now - last)
            if remaining > 0:
                time.sleep(remaining)
                self.waited_ms += int(remaining * 1000)
        self._last[host] = time.monotonic()
