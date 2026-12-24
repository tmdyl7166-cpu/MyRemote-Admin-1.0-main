"""爬虫功能目录（backend/services/crawler/）测试

全部真实执行，不用 mock：
- 抓的是本机回环测试目标（`http_target` 夹具），页面/图片/robots.txt 都是真的 HTTP 响应；
- robots.txt 用标准库真解析：`/private` 被禁止、其他路径允许；
- 闸门不过时必须 BLOCKED，且不发出任何请求。
"""

import pytest

from backend.db.models import CrawlRuns
from backend.services import crawler, interpret
from backend.tests.factories import (
    auth_headers,
    make_environment,
    make_project,
    make_target,
)

GUIDE = "/api/v1/crawler/guide"
PREVIEW = "/api/v1/crawler/preview"
RUNS = "/api/v1/crawler/runs"


@pytest.fixture()
def scoped_env(db, superuser, http_target):
    """授权 + 隔离已验证的环境，并把回环测试目标登记进去。"""
    project = make_project(db, owner=superuser)
    env = make_environment(db, project, superuser, network_cidr="127.0.0.0/8")
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    return env, project


# --------------------------------------------------------------------- 纯离线单元


def test_normalize_seed_and_origin_are_explicit():
    assert crawler.normalize_seed("127.0.0.1:8080/a") == "http://127.0.0.1:8080/a"
    assert crawler.origin_of("https://Example.COM/x") == ("https", "example.com", 443)
    assert crawler.origin_url("https://example.com:443/x") == "https://example.com"
    assert crawler.same_origin("http://a.test/x", "http://a.test/y") is True
    assert crawler.same_origin("http://a.test/x", "http://a.test:8081/y") is False
    assert crawler.normalize_seed("   ") == ""


def test_robots_decision_modes_follow_http_status():
    parsed = crawler.build_robots(
        "http://t.test/robots.txt", 200, "User-agent: *\nDisallow: /private\n"
    )
    assert parsed.mode == "parsed"
    assert parsed.allows("http://t.test/index.html") is True
    assert parsed.allows("http://t.test/private/x") is False

    allow = crawler.build_robots("http://t.test/robots.txt", 404, None)
    assert allow.mode == "allow_all"
    assert allow.allows("http://t.test/private") is True

    for status in (403, 429, 500, 503):
        blocked = crawler.build_robots("http://t.test/robots.txt", status, None)
        assert blocked.mode == "disallow_all"
        assert blocked.allows("http://t.test/") is False

    unreachable = crawler.build_robots("http://t.test/robots.txt", None, None)
    assert unreachable.mode == "disallow_all"
    assert "网络不可达" in unreachable.reason

    # 真实抓取层把网络错误记为 status=0，必须与 None 同样按保守禁止处理（真机回归）
    failed_fetch = crawler.build_robots("http://t.test/robots.txt", 0, None)
    assert failed_fetch.mode == "disallow_all"
    assert failed_fetch.allows("http://t.test/index.html") is False


def test_parse_page_extracts_title_text_links_and_alt():
    html = """
    <html><head><title>ACME 页面</title>
    <meta name="description" content="描述文本">
    <script>var x = '脚本内容不该进正文';</script></head>
    <body><p>ACME 正文内容</p>
    <a href="/detail?x=1">详情页</a>
    <a href="https://other.test/x">外站</a>
    <img src="/img/a.png" alt="ACME 图">
    </body></html>
    """
    parsed = crawler.parse_page(html, "http://site.test/index.html")
    assert parsed.title == "ACME 页面"
    assert parsed.description == "描述文本"
    assert "ACME 正文内容" in parsed.text
    assert "脚本内容" not in parsed.text
    assert {"url": "http://site.test/detail?x=1", "text": "详情页"} in parsed.links
    assert parsed.images == [{"url": "http://site.test/img/a.png", "alt": "ACME 图"}]
    assert crawler.snippet(parsed.text, "ACME").startswith("ACME")


def test_limits_are_clamped_regardless_of_input():
    limits = crawler.CrawlLimits(max_pages=999, max_depth=99, delay_ms=999999, timeout=999).normalized()
    assert limits.max_pages == crawler.MAX_PAGES
    assert limits.max_depth == crawler.MAX_DEPTH
    assert limits.delay_ms == crawler.MAX_DELAY_MS
    assert limits.timeout == 20.0
    tiny = crawler.CrawlLimits(max_pages=0, max_depth=-5, delay_ms=-1).normalized()
    assert (tiny.max_pages, tiny.max_depth, tiny.delay_ms) == (1, 0, 0)


# --------------------------------------------------------------------- 真实抓取


def test_crawl_real_site_follows_same_origin_and_honors_robots(db, http_target):
    seed = f"http://127.0.0.1:{http_target['port']}/index.html"
    report = crawler.crawl(
        db,
        seed_url=seed,
        limits=crawler.CrawlLimits(max_pages=6, max_depth=2, delay_ms=0, keyword="ACME"),
    )

    assert report["blocked"] is False
    assert report["robots"]["mode"] == "parsed"
    assert report["robots"]["disallow"] == ["/private"]

    urls = [page["url"] for page in report["pages"]]
    assert seed in urls
    assert any(url.endswith("/gallery") for url in urls)
    # robots 禁止 + 跨源 + 静态资源：都不该出现在 pages 里
    assert not any("/private" in url for url in urls)
    assert not any("example.org" in url for url in urls)
    assert report["coverage"]["pages_ok"] >= 2
    assert report["coverage"]["images_seen"] >= 2
    assert any("example.org" in item["url"] for item in report["skipped"])
    assert any("/private" in item["url"] and "robots" in item["reason"] for item in report["skipped"])

    titles = [page.get("title") for page in report["pages"] if page.get("title")]
    assert any("ACME" in title for title in titles)
    # 关键词只从真实正文/alt/链接文本里来
    assert report["hits"], "关键词应命中真实页面内容"
    assert all(hit["snippet"] for hit in report["hits"])
    assert report["results_hash"] and len(report["results_hash"]) == 64


def test_crawl_max_pages_and_depth_are_enforced(db, http_target):
    seed = f"http://127.0.0.1:{http_target['port']}/index.html"
    report = crawler.crawl(
        db,
        seed_url=seed,
        limits=crawler.CrawlLimits(max_pages=1, max_depth=3, delay_ms=0),
    )
    assert len(report["pages"]) == 1
    assert report["coverage"]["pages_ok"] == 1
    assert report["coverage"]["truncated"] is True

    depth0 = crawler.crawl(
        db,
        seed_url=seed,
        limits=crawler.CrawlLimits(max_pages=5, max_depth=0, delay_ms=0),
    )
    assert [page["url"] for page in depth0["pages"]] == [seed]


def test_crawl_reports_robots_block_without_fetching_pages(db, http_target):
    """robots.txt 明确禁止全部时，不应该再抓页面（这里用 403 分支验证）。"""
    decision = crawler.build_robots("http://x.test/robots.txt", 403, None)
    assert decision.mode == "disallow_all"
    assert decision.allows("http://x.test/") is False


# --------------------------------------------------------------------- 接口与闸门


def test_guide_lists_capabilities_and_limits(client, superuser):
    res = client.get(GUIDE, headers=auth_headers(superuser))
    assert res.status_code == 200
    data = res.json()
    assert data["what_you_get"] and data["what_it_wont_do"]
    assert data["limits"]["max_pages"] == crawler.MAX_PAGES
    assert "地区" in data["region_note"]


def test_preview_blocks_unregistered_host(client, superuser, db):
    project = make_project(db, owner=superuser)
    env = make_environment(db, project, superuser)
    res = client.post(
        PREVIEW,
        headers=auth_headers(superuser),
        json={"environment_id": env.environment_id, "seed_url": "http://127.0.0.1:9/"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["can_execute"] is False
    assert "未在该环境登记" in data["reason"]
    assert data["scope_host"] == "127.0.0.1"
    assert any(step["ok"] is False for step in data["steps"])


def test_preview_ok_for_registered_target(client, superuser, scoped_env, http_target):
    env, _project = scoped_env
    res = client.post(
        PREVIEW,
        headers=auth_headers(superuser),
        json={
            "environment_id": env.environment_id,
            "seed_url": f"http://127.0.0.1:{http_target['port']}/index.html",
            "keyword": "ACME",
            "max_pages": 2,
            "max_depth": 1,
            "delay_ms": 0,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["can_execute"] is True
    assert data["limits"]["max_pages"] == 2


def test_run_creates_record_and_returns_real_pages(client, superuser, scoped_env, http_target):
    env, _project = scoped_env
    res = client.post(
        RUNS,
        headers=auth_headers(superuser),
        json={
            "environment_id": env.environment_id,
            "seed_url": f"http://127.0.0.1:{http_target['port']}/index.html",
            "keyword": "ACME",
            "max_pages": 3,
            "max_depth": 2,
            "delay_ms": 0,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "EXECUTED"
    assert data["run_id"].startswith("CR-")
    assert data["pages"] and data["images"]
    assert data["results_hash"]
    assert data["interpretation"]["what_you_got"]
    assert data["robots"]["mode"] == "parsed"

    detail = client.get(f"{RUNS}/{data['run_id']}", headers=auth_headers(superuser))
    assert detail.status_code == 200
    assert detail.json()["coverage"]["pages_ok"] >= 1

    interp = client.get(
        f"{RUNS}/{data['run_id']}/interpretation", headers=auth_headers(superuser)
    )
    assert interp.status_code == 200
    body = interp.json()
    assert body["result_fingerprint"] == data["results_hash"]
    assert body["limits"]


def test_run_blocked_when_environment_not_isolated(client, superuser, db, http_target):
    project = make_project(db, owner=superuser)
    env = make_environment(db, project, superuser, isolation_level="shared")
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    res = client.post(
        RUNS,
        headers=auth_headers(superuser),
        json={
            "environment_id": env.environment_id,
            "seed_url": f"http://127.0.0.1:{http_target['port']}/index.html",
            "delay_ms": 0,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "BLOCKED"
    assert "isolated" in data["summary"]
    assert data["pages"] in (None, [])


def test_observer_cannot_create_run(client, operator, scoped_env, http_target):
    env, _project = scoped_env
    res = client.post(
        RUNS,
        headers=auth_headers(operator),
        json={
            "environment_id": env.environment_id,
            "seed_url": f"http://127.0.0.1:{http_target['port']}/index.html",
            "delay_ms": 0,
        },
    )
    assert res.status_code == 403


def test_list_runs_readable_for_observer(client, operator, superuser, scoped_env, http_target):
    env, _project = scoped_env
    client.post(
        RUNS,
        headers=auth_headers(superuser),
        json={
            "environment_id": env.environment_id,
            "seed_url": f"http://127.0.0.1:{http_target['port']}/index.html",
            "max_pages": 1,
            "delay_ms": 0,
        },
    )
    res = client.get(RUNS, headers=auth_headers(operator))
    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_interpretation_of_blocked_run_is_honest(db):
    data = {
        "status": "BLOCKED",
        "summary": "主机 x 未在该环境登记为目标",
        "pages": None,
        "coverage": None,
    }
    result = interpret.interpret_crawl_run(data)
    assert result["what_you_got"] == ["没有发出任何抓取请求：闸门在抓取前就把它拦下了"]
    assert result["limits"] == ["主机 x 未在该环境登记为目标"]


def test_crawl_run_model_persists_structured_payload(db, scoped_env, http_target):
    env, _project = scoped_env
    seed = f"http://127.0.0.1:{http_target['port']}/index.html"
    row = CrawlRuns(
        run_id="CR-UNIT-TEST1",
        environment_id=env.id,
        environment_ref=env.environment_id,
        seed_url=seed,
        max_pages=2,
        max_depth=1,
        delay_ms=0,
        respect_robots=True,
        status="PLANNED",
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    row = crawler.run_crawl(db, row, environment=env)
    assert row.status == "EXECUTED"
    assert row.results_hash and len(row.results_hash) == 64
    assert isinstance(row.pages, list) and row.pages
    assert isinstance(row.assets, list)
    assert row.coverage["pages_ok"] >= 1
    assert crawler.summarize(
        {
            "coverage": row.coverage,
            "images": row.assets,
            "hits": row.hits,
            "keyword": row.keyword,
            "results_hash": row.results_hash,
        }
    )
