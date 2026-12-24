"""爬虫功能目录（`backend/services/crawler/`）。

模块划分（每层只做一件事，便于单独验证）：

- `policy.py`   范围与礼貌策略：入口整理、同源判定、robots.txt 判定、同主机限速；
- `fetch.py`    受限抓取：字节上限、超时、走出口代理/证书、真实网络错误原样上报；
- `extract.py`  HTML 结构抽取：标题、正文、链接（含锚文本）、图片（含 alt）；
- `engine.py`   采集引擎：广度优先、深度/页数上限、robots 拦截留痕、结果指纹。

对外只暴露 `crawl` / `run_crawl` / `gate` / `run_to_dict` 等少量符号。
"""

from .engine import (
    DEFAULT_DELAY_MS,
    DEFAULT_TIMEOUT,
    MAX_DELAY_MS,
    MAX_DEPTH,
    MAX_IMAGES,
    MAX_PAGES,
    MAX_PAGE_BYTES,
    REGION_NOTE,
    CrawlLimits,
    crawl,
    gate,
    run_crawl,
    run_to_dict,
    status_of,
    summarize,
)
from .extract import ParsedPage, parse_page, snippet
from .fetch import FetchResult, HttpFetcher, decode_body, fetch_text
from .policy import (
    USER_AGENT,
    HostRateLimiter,
    RobotsDecision,
    build_robots,
    normalize_seed,
    origin_of,
    origin_url,
    robots_url,
    same_origin,
    sitemap_url,
)

__all__ = [
    "CrawlLimits",
    "DEFAULT_DELAY_MS",
    "DEFAULT_TIMEOUT",
    "FetchResult",
    "HostRateLimiter",
    "HttpFetcher",
    "MAX_DELAY_MS",
    "MAX_DEPTH",
    "MAX_IMAGES",
    "MAX_PAGES",
    "MAX_PAGE_BYTES",
    "ParsedPage",
    "REGION_NOTE",
    "RobotsDecision",
    "USER_AGENT",
    "build_robots",
    "crawl",
    "decode_body",
    "fetch_text",
    "gate",
    "normalize_seed",
    "origin_of",
    "origin_url",
    "parse_page",
    "robots_url",
    "run_crawl",
    "run_to_dict",
    "same_origin",
    "sitemap_url",
    "snippet",
    "status_of",
    "summarize",
]
