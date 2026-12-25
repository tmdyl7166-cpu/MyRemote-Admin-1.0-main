"""图片相似度检索 / 名称匹配（真实抓取，不伪造结果）。

口径：
1. **只抓已登记的目标**：范围里的主机必须在该环境的 `environment_targets` 里登记，
   环境必须 authorized + isolated/strict + 隔离已验证，否则任务直接 BLOCKED；
2. 一次任务最多抓 3 个页面、24 张图片，单页 512 KiB、单图 2 MiB，超出即停并如实记录；
3. 图片相似度用感知哈希（dHash 64 位）+ 16×16 灰度结构相似度加权，阈值由用户指定，
   相似度是**算出来的**，不是模型打分；
4. **地区维度需要外部测绘/搜索数据源**（FOFA/Shodan/图片搜索引擎等）。没有配置就
   直接 BLOCKED 并写明原因，绝不编造"该地区的图片清单"；
5. 走代理时无法做对端 IP 固定校验，任务结果里记录 `pinning_waived=true`。
"""

from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import ContentJobs, ContentMatches, EnvironmentTargets, TestEnvironments
from backend.services import egress
from backend.services.environment_service import extract_host

MODES = ("image", "keyword")
DEFAULT_THRESHOLD = 0.85
MAX_PAGES = 3
MAX_IMAGES = 24
MAX_PAGE_BYTES = 512 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024
IMAGE_TIMEOUT = 8.0
USER_AGENT = "MyRemote-Admin/1.0 (authorized-content-check)"

REGION_BLOCKER = (
    "地区级检索需要外部测绘/搜索数据源（FOFA / Shodan / 图片搜索引擎一类），"
    "当前未接入，平台不会凭空生成「该地区有哪些图片」"
)
PROVIDER_NOTE = "接入数据源后，地区维度可直接复用本任务的比对与留痕逻辑"

_IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r'([a-zA-Z-]+)\s*=\s*"([^"]*)"|([a-zA-Z-]+)\s*=\s*\'([^\']*)\'')
_TAG_STRIP = re.compile(r"<[^>]+>")


# --------------------------------------------------------------------------- 图片指纹


def _pixel_values(image: Image.Image) -> List[int]:
    """取像素值；Pillow 13 起 `getdata` 已弃用，有替代接口就用替代接口。"""
    getter = getattr(image, "get_flattened_data", None)
    values = getter() if callable(getter) else image.getdata()
    return [int(v) for v in values]


def image_fingerprint(data: bytes) -> Dict[str, Any]:
    """算感知哈希与结构签名；输入不是图片就抛 ValueError（由调用方收敛）。"""
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("L")
        width, height = img.size
        small = img.resize((9, 8), Image.Resampling.LANCZOS)
        pixels = _pixel_values(small)
        bits = []
        for row in range(8):
            for col in range(8):
                left = pixels[row * 9 + col]
                right = pixels[row * 9 + col + 1]
                bits.append("1" if left > right else "0")
        dhash = f"{int(''.join(bits), 2):016x}"
        grid_img = img.resize((16, 16), Image.Resampling.LANCZOS)
        grid = _pixel_values(grid_img)
    return {
        "width": width,
        "height": height,
        "dhash": dhash,
        "grid": grid,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def similarity(left: Dict[str, Any], right: Dict[str, Any]) -> float:
    """0–1 的相似度：64 位 dHash 汉明距离（权重 0.6）+ 16×16 灰度平均差（权重 0.4）。"""
    a = int(left["dhash"], 16)
    b = int(right["dhash"], 16)
    distance = bin(a ^ b).count("1")
    hash_sim = 1.0 - distance / 64.0
    grid_a = left.get("grid") or []
    grid_b = right.get("grid") or []
    if len(grid_a) == len(grid_b) and grid_a:
        mad = sum(abs(x - y) for x, y in zip(grid_a, grid_b)) / len(grid_a)
        tonal_sim = max(0.0, 1.0 - mad / 96.0)
    else:
        tonal_sim = 0.0
    return round(max(0.0, min(1.0, 0.6 * hash_sim + 0.4 * tonal_sim)), 4)


# --------------------------------------------------------------------------- 抓取


def _client(db: Session):
    proxy = egress.active_proxy(db)
    proxy_ctx = proxy if proxy is not None else egress.active_certificate(db)
    client = egress.build_client(proxy_ctx, timeout=IMAGE_TIMEOUT)
    client.headers["User-Agent"] = USER_AGENT
    return client, bool(proxy is not None)


def _get_bytes(client, url: str, limit: int) -> Tuple[Optional[bytes], Optional[str], int]:
    try:
        with client.stream("GET", url) as response:
            if response.status_code >= 400:
                return None, f"HTTP {response.status_code}", response.status_code
            chunks: List[bytes] = []
            total = 0
            for chunk in response.iter_bytes(chunk_size=8192):
                total += len(chunk)
                if total > limit:
                    return None, f"超过 {limit} 字节上限，已中止", response.status_code
                chunks.append(chunk)
            return b"".join(chunks), None, response.status_code
    except Exception as exc:  # noqa: BLE001 - 真实网络故障原样上报
        return None, f"{type(exc).__name__}: {exc}", 0


def _decode_page(raw: bytes) -> str:
    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def extract_images(html: str, base_url: str) -> List[Dict[str, Any]]:
    """从 HTML 里抽图片（src/alt），只保留 http(s) 绝对地址。"""
    found: List[Dict[str, Any]] = []
    seen = set()
    for tag in _IMG_TAG.findall(html):
        attrs: Dict[str, str] = {}
        for match in _ATTR.finditer(tag):
            name = (match.group(1) or match.group(3) or "").lower()
            value = match.group(2) or match.group(4) or ""
            attrs[name] = value
        src = attrs.get("src") or attrs.get("data-src") or ""
        if not src or src.startswith("data:"):
            continue
        absolute = urljoin(base_url, src)
        if urlparse(absolute).scheme not in ("http", "https"):
            continue
        if absolute in seen:
            continue
        seen.add(absolute)
        found.append({"url": absolute, "alt": attrs.get("alt", ""), "page": base_url})
        if len(found) >= MAX_IMAGES:
            break
    return found


def _same_origin_links(html: str, base_url: str) -> List[str]:
    links = re.findall(r'href\s*=\s*"([^"]+)"', html, re.IGNORECASE)
    base_host = (urlparse(base_url).hostname or "").lower()
    result: List[str] = []
    for href in links:
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        if (parsed.hostname or "").lower() != base_host:
            continue
        if absolute.rstrip("/") == base_url.rstrip("/"):
            continue
        if any(absolute.endswith(suffix) for suffix in (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip")):
            continue
        if absolute not in result:
            result.append(absolute)
    return result[: MAX_PAGES - 1]


def page_text(html: str) -> str:
    text = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = _TAG_STRIP.sub(" ", text)
    text = re.sub(r"&nbsp;?", " ", text)
    text = re.sub(r"&amp;?", "&", text)
    return re.sub(r"\s+", " ", text).strip()


def _snippet(text: str, needle: str, span: int = 60) -> str:
    index = text.lower().find(needle.lower())
    if index < 0:
        return ""
    start = max(0, index - span)
    end = min(len(text), index + len(needle) + span)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{text[start:end].strip()}{suffix}"


# --------------------------------------------------------------------------- 闸门


def resolve_scope_host(scope: Optional[str]) -> Optional[str]:
    if not scope:
        return None
    value = scope.strip()
    host = extract_host(value)
    if not host:
        return None
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        return host.lower()


def gate(
    db: Session, environment: Optional[TestEnvironments], scope_host: Optional[str]
) -> Dict[str, Any]:
    """环境 + 目标双闸门；返回是否放行与具体原因。"""
    if environment is None:
        return {"ok": False, "reason": "必须选择已授权的测试环境", "target_registered": None}
    reasons: List[str] = []
    if (environment.authorization_status or "").lower() != "authorized":
        reasons.append(f"环境授权状态为 {environment.authorization_status}")
    if (environment.isolation_level or "") not in ("isolated", "strict"):
        reasons.append(f"隔离等级为 {environment.isolation_level}，需 isolated / strict")
    if not environment.isolation_verified:
        reasons.append("环境尚未通过隔离验证")
    if reasons:
        return {"ok": False, "reason": "；".join(reasons), "target_registered": None}
    if not scope_host:
        return {"ok": False, "reason": "请填写要检索的域名或网址（地区维度需要外部数据源）", "target_registered": None}
    rows = db.scalars(
        select(EnvironmentTargets).where(EnvironmentTargets.environment_id == environment.id)
    ).all()
    for row in rows:
        candidate = extract_host(row.address or "")
        if candidate and candidate.lower() == scope_host.lower():
            return {"ok": True, "reason": "环境与目标均已登记", "target_registered": True}
    return {
        "ok": False,
        "reason": f"主机 {scope_host} 未在该环境登记为目标，先去环境里登记再检索",
        "target_registered": False,
    }


# --------------------------------------------------------------------------- 执行


def _store_match(db: Session, job: ContentJobs, payload: Dict[str, Any]) -> Dict[str, Any]:
    match_id = "MAT-" + hashlib.sha256(f"{job.job_id}:{payload.get('source_url')}:{payload.get('image_url')}:{payload.get('snippet')}".encode("utf-8")).hexdigest()[:8].upper()
    row = ContentMatches(
        match_id=match_id,
        job_id=job.job_id,
        match_type=payload["match_type"],
        source_url=payload.get("source_url"),
        image_url=payload.get("image_url"),
        similarity=payload.get("similarity"),
        snippet=payload.get("snippet"),
        width=payload.get("width"),
        height=payload.get("height"),
    )
    db.add(row)
    payload = {**payload, "match_id": match_id}
    return payload


def run_job(
    db: Session,
    job: ContentJobs,
    *,
    environment: Optional[TestEnvironments],
    image_bytes: Optional[bytes] = None,
) -> ContentJobs:
    """执行一次内容匹配任务；所有分支都把真实原因写进 summary/error。"""
    job.status = "PLANNED"
    job.summary = None
    job.error = None
    scope_host = resolve_scope_host(job.scope)

    if not job.scope and job.region:
        job.status = "BLOCKED"
        job.summary = REGION_BLOCKER
        job.error = "region_provider_missing"
        job.finished_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    verdict = gate(db, environment, scope_host)
    if not verdict["ok"]:
        job.status = "BLOCKED"
        job.summary = verdict["reason"]
        job.error = "gate_blocked"
        job.finished_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    if job.mode == "image" and not image_bytes:
        job.status = "ERROR"
        job.summary = "图片检索缺少上传图片"
        job.error = "missing_image"
        job.finished_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    threshold = float(job.threshold if job.threshold is not None else DEFAULT_THRESHOLD)
    base_url = job.scope if "://" in (job.scope or "") else f"http://{scope_host}/"
    client, pinning_waived = _client(db)
    pages: List[Dict[str, Any]] = []
    matches: List[Dict[str, Any]] = []
    images_seen = 0
    images_compared = 0
    query_fp: Optional[Dict[str, Any]] = None
    keyword = (job.query_text or "").strip()

    try:
        if job.mode == "image":
            query_fp = image_fingerprint(image_bytes)
            job.image_sha256 = query_fp["sha256"]
            job.image_hash = query_fp["dhash"]

        queue = [base_url]
        visited = set()
        raw_pages: List[Tuple[str, str]] = []
        while queue and len(raw_pages) < MAX_PAGES:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            raw, failure, status_code = _get_bytes(client, url, MAX_PAGE_BYTES)
            if raw is None:
                pages.append({"url": url, "status": status_code, "error": failure, "images": 0})
                continue
            html = _decode_page(raw)
            pages.append(
                {
                    "url": url,
                    "status": status_code,
                    "bytes": len(raw),
                    "images": len(extract_images(html, url)),
                }
            )
            raw_pages.append((url, html))
            for link in _same_origin_links(html, url):
                if link not in visited and len(queue) < MAX_PAGES:
                    queue.append(link)

        for page_url, html in raw_pages:
            images = extract_images(html, page_url)
            images_seen += len(images)
            if job.mode == "image" and query_fp is not None:
                for item in images:
                    data, failure, _status = _get_bytes(client, item["url"], MAX_IMAGE_BYTES)
                    if data is None:
                        continue
                    try:
                        fp = image_fingerprint(data)
                    except Exception:  # noqa: BLE001 - 非图片/损坏图片直接跳过
                        continue
                    images_compared += 1
                    score = similarity(query_fp, fp)
                    if score >= threshold:
                        matches.append(
                            _store_match(
                                db,
                                job,
                                {
                                    "match_type": "image",
                                    "source_url": page_url,
                                    "image_url": item["url"],
                                    "similarity": score,
                                    "snippet": f"相似度 {score:.2%}（阈值 {threshold:.0%}），图片 {fp['width']}×{fp['height']}",
                                    "width": fp["width"],
                                    "height": fp["height"],
                                },
                            )
                        )
            if job.mode == "keyword" and keyword:
                text = page_text(html)
                if keyword.lower() in text.lower():
                    matches.append(
                        _store_match(
                            db,
                            job,
                            {
                                "match_type": "text",
                                "source_url": page_url,
                                "snippet": _snippet(text, keyword),
                            },
                        )
                    )
                for item in images:
                    if keyword.lower() in (item.get("alt") or "").lower():
                        matches.append(
                            _store_match(
                                db,
                                job,
                                {
                                    "match_type": "text",
                                    "source_url": page_url,
                                    "image_url": item["url"],
                                    "snippet": f"图片说明匹配：{item['alt'][:120]}",
                                },
                            )
                        )
    finally:
        client.close()

    coverage = {
        "pages_requested": len(pages),
        "pages_with_content": len([p for p in pages if not p.get("error")]),
        "images_seen": images_seen,
        "images_compared": images_compared,
        "threshold": threshold,
        "pinning_waived": pinning_waived,
        "max_pages": MAX_PAGES,
        "max_images": MAX_IMAGES,
    }
    payload = {
        "mode": job.mode,
        "scope": job.scope,
        "region": job.region,
        "threshold": threshold if job.mode == "image" else None,
        "pages": pages,
        "matches": matches,
        "coverage": coverage,
        "query_image_hash": job.image_hash,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    job.results = payload
    job.coverage = coverage
    job.results_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    if job.mode == "image":
        job.status = "EXECUTED" if images_compared else ("PARTIAL" if coverage["pages_with_content"] else "ERROR")
        job.summary = (
            f"在 {coverage['pages_with_content']} 个页面上比对了 {images_compared} 张图片，"
            f"相似度 ≥ {threshold:.0%} 的命中 {len(matches)} 张（结果指纹 {job.results_hash[:16]}）"
            if images_compared
            else f"页面没有可取到的图片（{coverage['pages_with_content']} 个页面成功），无法比对"
        )
    else:
        job.status = "EXECUTED" if matches else "PARTIAL"
        job.summary = (
            f"在 {coverage['pages_with_content']} 个页面上匹配「{keyword}」：命中 {len(matches)} 处（结果指纹 {job.results_hash[:16]}）"
            if matches
            else f"在 {coverage['pages_with_content']} 个页面上未匹配到「{keyword}」"
        )
    if job.region:
        job.summary = f"{job.summary}；地区字段仅作记录，未参与检索（{PROVIDER_NOTE}）"
    job.finished_at = datetime.now(timezone.utc)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def job_to_dict(row: ContentJobs) -> Dict[str, Any]:
    return {
        "job_id": row.job_id,
        "project_id": getattr(row, "project_id", None),
        "mode": row.mode,
        "query_text": row.query_text,
        "scope": row.scope,
        "region": row.region,
        "threshold": row.threshold,
        "environment_ref": row.environment_ref,
        "image_sha256": row.image_sha256,
        "image_hash": row.image_hash,
        "status": row.status,
        "summary": row.summary,
        "coverage": row.coverage,
        "results": row.results,
        "results_hash": row.results_hash,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }
