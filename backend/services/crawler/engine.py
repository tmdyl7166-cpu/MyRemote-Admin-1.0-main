"""采集引擎：按策略逐页抓取，产出可复核的清单（页面 / 图片 / 链接 / 关键词命中）。

硬边界（全部是常量，不从用户输入放宽）：
- 最多 10 个页面、深度最多 3、单页 512 KiB、单任务图片清单最多 200 条；
- 只走同源（scheme+host+port 全同），不跨主机、不跟随重定向；
- robots.txt 说不让抓就不抓，被拦下的 URL 写进 `skipped` 并保留原因；
- 一次任务内的结果做规范化哈希（`results_hash`），同一份输入可复现比对。

不做什么：不执行 JS、不登录、不提交表单、不猜隐藏目录、不伪造页面内容。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.db.models import CrawlRuns, TestEnvironments
from backend.services import content_match

from .extract import parse_page, snippet
from .fetch import HttpFetcher, decode_body, fetch_text
from .policy import (
    MAX_ROBOTS_BYTES,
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

MAX_PAGES = 10
MAX_DEPTH = 3
MAX_PAGE_BYTES = 512 * 1024
MAX_IMAGES = 200
MAX_SKIPPED = 100
MAX_SITEMAP_URLS = 200
DEFAULT_DELAY_MS = 500
MAX_DELAY_MS = 5000
DEFAULT_TIMEOUT = 8.0

REGION_NOTE = (
    "地区字段不参与抓取：平台没有接入地区级测绘/搜索数据源，"
    "不会凭空生成「该地区有哪些站点或图片」"
)


@dataclass
class CrawlLimits:
    max_pages: int = MAX_PAGES
    max_depth: int = 1
    delay_ms: int = DEFAULT_DELAY_MS
    respect_robots: bool = True
    timeout: float = DEFAULT_TIMEOUT
    keyword: str = ""

    def normalized(self) -> "CrawlLimits":
        return CrawlLimits(
            max_pages=max(1, min(int(self.max_pages), MAX_PAGES)),
            max_depth=max(0, min(int(self.max_depth), MAX_DEPTH)),
            delay_ms=max(0, min(int(self.delay_ms), MAX_DELAY_MS)),
            respect_robots=bool(self.respect_robots),
            timeout=max(1.0, min(float(self.timeout), 20.0)),
            keyword=(self.keyword or "").strip()[:200],
        )


def gate(db: Session, environment: Optional[TestEnvironments], scope_host: Optional[str]) -> Dict[str, Any]:
    """复用内容匹配的同一套双闸门：环境 authorized + isolated/strict + 目标已登记。"""
    return content_match.gate(db, environment, scope_host)


def _canonical(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def crawl(
    db: Session,
    *,
    seed_url: str,
    limits: CrawlLimits,
    fetcher: Optional[HttpFetcher] = None,
) -> Dict[str, Any]:
    """执行一次真实采集，返回完整报告（不落库，便于单测直接断言）。"""
    limits = limits.normalized()
    seed = normalize_seed(seed_url)
    _scheme, host, _port = origin_of(seed)
    owned_fetcher = fetcher is None
    client = fetcher or HttpFetcher(db, timeout=limits.timeout)
    limiter = HostRateLimiter(limits.delay_ms)

    pages: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    images: List[Dict[str, Any]] = []
    hits: List[Dict[str, Any]] = []
    coverage: Dict[str, Any] = {
        "pages_requested": 0,
        "pages_ok": 0,
        "pages_failed": 0,
        "bytes_total": 0,
        "links_seen": 0,
        "images_seen": 0,
        "truncated": False,
        "delay_ms": limits.delay_ms,
        "max_pages": limits.max_pages,
        "max_depth": limits.max_depth,
        "pinning_waived": False,
        "user_agent": USER_AGENT,
    }
    robots: RobotsDecision = RobotsDecision(
        url=robots_url(seed),
        mode="ignored",
        reason="未开启 robots 检查",
    )
    sitemap_payload: Optional[Dict[str, Any]] = None

    def skip(url: str, reason: str, depth: int) -> None:
        if len(skipped) < MAX_SKIPPED:
            skipped.append({"url": url, "reason": reason, "depth": depth})

    try:
        if limits.respect_robots:
            robots_target = robots_url(seed)
            text, result = fetch_text(client, robots_target, MAX_ROBOTS_BYTES)
            robots = build_robots(robots_target, result.status if result is not None else None, text)
        else:
            robots = RobotsDecision(
                url=robots_url(seed),
                status=None,
                mode="ignored",
                reason="用户显式关闭 robots 检查（仅限已授权自有站点）",
            )

        if limits.respect_robots and robots.mode == "disallow_all":
            coverage["pinning_waived"] = client.pinning_waived
            return _report(
                seed=seed,
                host=host,
                limits=limits,
                pages=pages,
                skipped=[{"url": seed, "reason": robots.reason, "depth": 0}],
                images=images,
                hits=hits,
                coverage=coverage,
                robots=robots.to_dict(),
                sitemap=None,
                blocked=True,
                blocked_reason=robots.reason,
            )

        sitemap_payload = _probe_sitemap(client, seen_url=seed, robots=robots)
        if sitemap_payload.get("url_count"):
            coverage["sitemap_url_count"] = sitemap_payload["url_count"]

        def allowed(url: str) -> bool:
            return (not limits.respect_robots) or robots.allows(url)

        queue: List[Tuple[str, int]] = []
        if allowed(seed):
            queue.append((seed, 0))
        else:
            skip(seed, "robots.txt 禁止抓取该路径", 0)

        visited = set()
        queued = {seed}
        while queue and coverage["pages_ok"] < limits.max_pages:
            url, depth = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            if _is_asset_url(url):
                skip(url, "指向静态资源（图片/压缩包等），不作为页面抓取", depth)
                continue
            if not allowed(url):
                skip(url, "robots.txt 禁止抓取该路径", depth)
                continue

            limiter.wait(host)
            coverage["pages_requested"] += 1
            result = client.get(url, MAX_PAGE_BYTES)
            coverage["bytes_total"] += result.bytes
            if result.body is None:
                coverage["pages_failed"] += 1
                pages.append(
                    {
                        "url": url,
                        "depth": depth,
                        "status": result.status,
                        "bytes": result.bytes,
                        "elapsed_ms": result.elapsed_ms,
                        "error": result.error or "未取到响应体",
                    }
                )
                continue
            if not result.is_html:
                coverage["pages_failed"] += 1
                pages.append(
                    {
                        "url": url,
                        "depth": depth,
                        "status": result.status,
                        "bytes": result.bytes,
                        "content_type": result.content_type,
                        "error": "不是 HTML（爬虫只解析 HTML 页面）",
                    }
                )
                continue

            parsed = parse_page(decode_body(result.body, result.content_type), url)
            coverage["pages_ok"] += 1
            coverage["links_seen"] += len(parsed.links)
            pages.append(
                {
                    "url": url,
                    "depth": depth,
                    "status": result.status,
                    "bytes": result.bytes,
                    "elapsed_ms": result.elapsed_ms,
                    "title": parsed.title,
                    "description": parsed.description,
                    "text_length": len(parsed.text),
                    "links": len(parsed.links),
                    "images": len(parsed.images),
                }
            )

            for item in parsed.images:
                coverage["images_seen"] += 1
                if len(images) < MAX_IMAGES:
                    images.append(
                        {"url": item["url"], "alt": item["alt"], "page": url, "depth": depth}
                    )
                else:
                    coverage["truncated"] = True

            if limits.keyword:
                needle = limits.keyword
                text_snippet = snippet(parsed.text, needle)
                if text_snippet:
                    hits.append(
                        {
                            "type": "text",
                            "url": url,
                            "title": parsed.title,
                            "snippet": text_snippet,
                        }
                    )
                for item in parsed.images:
                    if needle.lower() in (item["alt"] or "").lower():
                        hits.append(
                            {
                                "type": "image_alt",
                                "url": item["url"],
                                "page": url,
                                "snippet": item["alt"][:200],
                            }
                        )
                for link in parsed.links:
                    if needle.lower() in (link.get("text") or "").lower():
                        hits.append(
                            {
                                "type": "link_text",
                                "url": link["url"],
                                "page": url,
                                "snippet": link["text"][:200],
                            }
                        )

            if depth >= limits.max_depth:
                continue
            for link in parsed.links:
                if not same_origin(link["url"], seed):
                    # 跨源一律跳过（附原因），与页数上限无关，便于事后解释覆盖范围
                    skip(link["url"], "跨源链接（主机/端口不同），不越界抓取", depth + 1)
                    continue
                if coverage["pages_ok"] + len(queue) >= limits.max_pages:
                    coverage["truncated"] = True
                    break
                if link["url"] in visited or link["url"] in queued:
                    continue
                queued.add(link["url"])
                queue.append((link["url"], depth + 1))
    finally:
        if owned_fetcher:
            client.close()

    coverage["pinning_waived"] = client.pinning_waived
    coverage["waited_ms"] = limiter.waited_ms
    return _report(
        seed=seed,
        host=host,
        limits=limits,
        pages=pages,
        skipped=skipped,
        images=images,
        hits=hits,
        coverage=coverage,
        robots=robots.to_dict(),
        sitemap=sitemap_payload,
        blocked=False,
        blocked_reason=None,
    )


def _is_asset_url(url: str) -> bool:
    lowered = url.lower().split("?", 1)[0]
    return lowered.endswith(
        (
            ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".zip",
            ".gz", ".tar", ".mp4", ".mp3", ".css", ".js", ".ico", ".woff", ".woff2",
        )
    )


def _probe_sitemap(client: HttpFetcher, *, seen_url: str, robots: RobotsDecision) -> Dict[str, Any]:
    """试取 sitemap.xml，只统计 <loc> 数量，不逐个抓取。"""
    target = sitemap_url(seen_url)
    payload: Dict[str, Any] = {
        "url": target,
        "status": None,
        "url_count": 0,
        "declared_in_robots": bool(robots.sitemaps),
        "skipped_by_robots": False,
        "error": None,
    }
    if robots.mode not in ("ignored", "allow_all") and not robots.allows(target):
        payload["skipped_by_robots"] = True
        payload["error"] = "robots.txt 不允许抓取 sitemap"
        return payload
    try:
        text, result = fetch_text(client, target, MAX_ROBOTS_BYTES)
    except Exception as exc:  # noqa: BLE001
        payload["error"] = f"{type(exc).__name__}: {exc}"
        return payload
    payload["status"] = result.status if result is not None else None
    if text is None:
        payload["error"] = result.error if result is not None else "未取到 sitemap"
        return payload
    payload["url_count"] = min(text.count("<loc>"), MAX_SITEMAP_URLS)
    return payload


def _report(
    *,
    seed: str,
    host: str,
    limits: CrawlLimits,
    pages: List[Dict[str, Any]],
    skipped: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    hits: List[Dict[str, Any]],
    coverage: Dict[str, Any],
    robots: Dict[str, Any],
    sitemap: Optional[Dict[str, Any]],
    blocked: bool,
    blocked_reason: Optional[str],
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "seed_url": seed,
        "scope_host": host,
        "origin": origin_url(seed),
        "keyword": limits.keyword or None,
        "limits": {
            "max_pages": limits.max_pages,
            "max_depth": limits.max_depth,
            "delay_ms": limits.delay_ms,
            "respect_robots": limits.respect_robots,
            "max_page_bytes": MAX_PAGE_BYTES,
            "max_images": MAX_IMAGES,
        },
        "robots": robots,
        "sitemap": sitemap,
        "pages": pages,
        "skipped": skipped,
        "images": images,
        "hits": hits,
        "coverage": coverage,
        "blocked": blocked,
        "blocked_reason": blocked_reason,
    }
    payload["results_hash"] = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    return payload


def summarize(report: Dict[str, Any]) -> str:
    coverage = report.get("coverage") or {}
    if report.get("blocked"):
        return f"未抓取：{report.get('blocked_reason')}"
    ok = coverage.get("pages_ok") or 0
    failed = coverage.get("pages_failed") or 0
    images = len(report.get("images") or [])
    hits = len(report.get("hits") or [])
    parts = [
        f"真实抓取 {ok} 个页面（失败 {failed}），整理出 {images} 张图片、"
        f"{coverage.get('links_seen', 0)} 条链接"
    ]
    if report.get("keyword"):
        parts.append(f"关键词「{report['keyword']}」命中 {hits} 处")
    if coverage.get("truncated"):
        parts.append("已触达页数/清单上限，结果被截断")
    parts.append(f"结果指纹 {str(report.get('results_hash'))[:16]}")
    return "；".join(parts)


def status_of(report: Dict[str, Any]) -> str:
    if report.get("blocked"):
        return "BLOCKED"
    coverage = report.get("coverage") or {}
    if coverage.get("pages_ok"):
        return "EXECUTED"
    return "ERROR"


def run_crawl(db: Session, run: CrawlRuns, *, environment: Optional[TestEnvironments]) -> CrawlRuns:
    """执行并落库；任何分支都把真实原因写进 summary / error，绝不留空。"""
    limits = CrawlLimits(
        max_pages=run.max_pages or MAX_PAGES,
        max_depth=run.max_depth or 0,
        delay_ms=run.delay_ms if run.delay_ms is not None else DEFAULT_DELAY_MS,
        respect_robots=bool(run.respect_robots),
        keyword=run.keyword or "",
    ).normalized()
    seed = normalize_seed(run.seed_url)
    host = origin_of(seed)[1]

    verdict = gate(db, environment, host)
    if not verdict["ok"]:
        run.status = "BLOCKED"
        run.summary = verdict["reason"]
        run.error = "gate_blocked"
        run.finished_at = datetime.now(timezone.utc)
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    report = crawl(db, seed_url=seed, limits=limits)
    run.status = status_of(report)
    run.summary = summarize(report)
    run.results_hash = report["results_hash"]
    run.robots = report["robots"]
    run.pages = report["pages"]
    run.skipped = report["skipped"]
    run.assets = report["images"]
    run.hits = report["hits"]
    run.coverage = {**report["coverage"], "sitemap": report["sitemap"]}
    run.error = report.get("blocked_reason")
    run.finished_at = datetime.now(timezone.utc)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def run_to_dict(row: CrawlRuns) -> Dict[str, Any]:
    return {
        "run_id": row.run_id,
        "project_id": getattr(row, "project_id", None),
        "seed_url": row.seed_url,
        "keyword": row.keyword,
        "environment_ref": row.environment_ref,
        "status": row.status,
        "summary": row.summary,
        "limits": {
            "max_pages": row.max_pages,
            "max_depth": row.max_depth,
            "delay_ms": row.delay_ms,
            "respect_robots": row.respect_robots,
        },
        "robots": row.robots,
        "pages": row.pages,
        "skipped": row.skipped,
        "images": row.assets,
        "hits": row.hits,
        "coverage": row.coverage,
        "results_hash": row.results_hash,
        "error": row.error,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }
