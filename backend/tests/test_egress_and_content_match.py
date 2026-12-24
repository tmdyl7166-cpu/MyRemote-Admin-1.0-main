"""出口网络配置 + 图片/名称匹配 + 自然语言解读 测试

全部真实执行，不使用 mock：
- 代理走本机真实正向代理（`tiny_proxy`），断言代理确实收到请求；
- 图片相似度用本机生成的合成图算感知哈希，近似图命中、无关图不命中；
- 地区维度没有数据源时任务必须 BLOCKED，不允许编造结果。
"""

import base64

import pytest
from sqlalchemy import select

from backend.db.models import EgressProfiles
from backend.services import content_match, egress, interpret, plan_analysis
from backend.tests.factories import (
    auth_headers,
    make_environment,
    make_project,
    make_target,
)

PROFILES = "/api/v1/egress/profiles"
CONTENT_JOBS = "/api/v1/content/jobs"


@pytest.fixture(autouse=True)
def _reset_active_egress(db):
    """每个用例结束后停用所有出口配置，避免上一个用例的代理（已关闭）影响下一个用例。"""
    yield
    changed = False
    for row in db.scalars(select(EgressProfiles)).all():
        if row.is_active:
            row.is_active = False
            db.add(row)
            changed = True
    if changed:
        db.commit()


def _create_proxy(db, *, endpoint, name="pytest 代理", waiver=True) -> EgressProfiles:
    row = EgressProfiles(
        profile_id="EGR-TEST-" + name.replace(" ", "")[:6],
        name=name,
        kind="proxy",
        endpoint=endpoint,
        waiver_acknowledged=waiver,
        verify_tls=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# --------------------------------------------------------------------- 出口配置


def test_proxy_requires_explicit_pinning_waiver(client, superuser):
    res = client.post(
        PROFILES,
        headers=auth_headers(superuser),
        json={"name": "无豁免代理", "kind": "proxy", "endpoint": "http://127.0.0.1:8080"},
    )
    assert res.status_code == 422
    assert "豁免" in res.json()["detail"]


def test_proxy_kind_rejects_endpoint_without_port(client, superuser):
    res = client.post(
        PROFILES,
        headers=auth_headers(superuser),
        json={
            "name": "缺端口代理",
            "kind": "proxy",
            "endpoint": "http://127.0.0.1",
            "waiver_acknowledged": True,
        },
    )
    assert res.status_code == 422
    assert "端口" in res.json()["detail"]


def test_proxy_endpoint_credentials_are_stripped_from_response(client, superuser):
    res = client.post(
        PROFILES,
        headers=auth_headers(superuser),
        json={
            "name": "带凭据代理",
            "kind": "proxy",
            "endpoint": "http://user:secret@127.0.0.1:3128",
            "auth_ref": "PYTEST_PROXY_CRED",
            "waiver_acknowledged": True,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["endpoint"] == "http://127.0.0.1:3128"
    assert "secret" not in str(body)
    assert body["auth_configured"] is False  # 环境变量未设置时如实为 False


def test_proxy_test_goes_through_real_proxy(client, superuser, db, http_target, tiny_proxy):
    profile = _create_proxy(db, endpoint=tiny_proxy["url"])
    client.post(f"{PROFILES}/{profile.profile_id}/activate", headers=auth_headers(superuser))
    target_url = f"{http_target['url']}/"
    res = client.post(
        f"{PROFILES}/{profile.profile_id}/test",
        headers=auth_headers(superuser),
        json={"target_url": target_url},
    )
    assert res.status_code == 200
    result = res.json()["result"]
    assert result["ok"] is True, result
    assert result["status_code"] == 200
    assert result["pinning_waived"] is True
    assert result["waiver_note"]
    assert target_url in tiny_proxy["hits"], "代理没有收到请求，说明流量没走代理"

    rows = client.get(PROFILES, headers=auth_headers(superuser)).json()
    stored = next(row for row in rows["profiles"] if row["profile_id"] == profile.profile_id)
    assert stored["status"] == "passed"


def test_proxy_to_closed_port_reports_real_failure(client, superuser, db):
    profile = _create_proxy(db, endpoint="http://127.0.0.1:1", name="坏代理")
    res = client.post(
        f"{PROFILES}/{profile.profile_id}/test",
        headers=auth_headers(superuser),
        json={"target_url": "http://127.0.0.1:8020/"},
    )
    result = res.json()["result"]
    assert result["ok"] is False
    assert result["detail"]
    assert res.json()["profile"]["status"] == "failed"


def test_only_one_profile_of_each_kind_can_be_active(client, superuser, db):
    first = _create_proxy(db, endpoint="http://127.0.0.1:3128", name="代理一")
    second = _create_proxy(db, endpoint="http://127.0.0.1:3129", name="代理二")
    client.post(f"{PROFILES}/{first.profile_id}/activate", headers=auth_headers(superuser))
    client.post(f"{PROFILES}/{second.profile_id}/activate", headers=auth_headers(superuser))
    rows = client.get(PROFILES, headers=auth_headers(superuser)).json()
    active = [row for row in rows["profiles"] if row["kind"] == "proxy" and row["is_active"]]
    assert [row["profile_id"] for row in active] == [second.profile_id]
    assert rows["summary"]["active_proxy"]["profile_id"] == second.profile_id


def test_certificate_profile_reports_missing_file_honestly(client, superuser, db):
    row = EgressProfiles(
        profile_id="EGR-TEST-CERT",
        name="自签 CA",
        kind="certificate",
        ca_bundle_path="C:/definitely/not/here/ca.pem",
        verify_tls=True,
    )
    db.add(row)
    db.commit()
    res = client.post(
        f"{PROFILES}/{row.profile_id}/test",
        headers=auth_headers(superuser),
        json={"target_url": "http://127.0.0.1:8020/"},
    )
    result = res.json()["result"]
    assert result["ok"] is False
    assert "不存在" in result["detail"]


def test_exit_ip_lookup_uses_configured_endpoint(client, superuser, db, http_target):
    before = client.get("/api/v1/egress/exit-ip", headers=auth_headers(superuser)).json()
    assert before["configured"] is False

    row = EgressProfiles(
        profile_id="EGR-TEST-IP",
        name="本机 IP 查询",
        kind="ip_lookup",
        endpoint=f"{http_target['url']}/ip",
    )
    db.add(row)
    db.commit()
    client.post(f"{PROFILES}/{row.profile_id}/activate", headers=auth_headers(superuser))

    after = client.get("/api/v1/egress/exit-ip", headers=auth_headers(superuser)).json()
    assert after["configured"] is True
    assert after["ip"] == "203.0.113.7"


def test_operator_cannot_create_egress_profile(client, operator):
    res = client.post(
        PROFILES,
        headers=auth_headers(operator),
        json={
            "name": "观察者代理",
            "kind": "proxy",
            "endpoint": "http://127.0.0.1:3128",
            "waiver_acknowledged": True,
        },
    )
    assert res.status_code == 403


# --------------------------------------------------------------------- 内容匹配


def _prepare_env(db, owner, http_target):
    project = make_project(db, owner)
    env = make_environment(db, project, owner)
    make_target(db, env, owner, address="127.0.0.1", port=http_target["port"])
    return env


def test_image_mode_finds_similar_and_excludes_unrelated(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    reference = base64.b64encode(http_target["image"]("base")).decode("ascii")
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "image",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
            "threshold": 0.9,
            "image_base64": reference,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "EXECUTED"
    image_urls = {row["image_url"] for row in body["results"]["matches"]}
    assert any(url.endswith("/img/base.png") for url in image_urls)
    assert any(url.endswith("/img/near.png") for url in image_urls), "近似图应命中（含同源 /about 页面）"
    assert not any(url.endswith("/img/diff.png") for url in image_urls), "无关图不应命中"
    assert body["coverage"]["images_compared"] >= 3
    assert body["image_sha256"]
    assert body["results_hash"]
    for row in body["results"]["matches"]:
        assert row["similarity"] >= 0.9
        assert row["match_id"].startswith("MAT-")


def test_keyword_mode_matches_page_text_and_image_alt(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "keyword",
            "query_text": "ACME",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "EXECUTED"
    matches = body["results"]["matches"]
    assert matches
    assert all(row["match_type"] == "text" for row in matches)
    assert any("画廊" in (row["snippet"] or "") for row in matches)
    assert any("正面图" in (row["snippet"] or "") for row in matches)


def test_region_only_job_is_blocked_with_reason(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "keyword",
            "query_text": "ACME",
            "region": "菲律宾",
            "environment_id": env.environment_id,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "BLOCKED"
    assert "外部测绘" in body["summary"]
    assert body["results"] is None
    assert body["error"] == "region_provider_missing"


def test_unregistered_host_is_blocked(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "keyword",
            "query_text": "ACME",
            "scope": "http://127.0.0.2:9/",
            "environment_id": env.environment_id,
        },
    )
    body = res.json()
    assert body["status"] == "BLOCKED"
    assert "未在该环境登记" in body["summary"]


def test_image_mode_without_image_is_rejected(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "image",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
        },
    )
    assert res.status_code == 422
    assert "参考图片" in res.json()["detail"]


def test_invalid_base64_image_is_rejected(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "image",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
            "image_base64": base64.b64encode(b"not an image").decode("ascii"),
        },
    )
    assert res.status_code == 422
    assert "图片" in res.json()["detail"]


def test_content_job_through_proxy_records_waiver(client, superuser, db, http_target, tiny_proxy):
    env = _prepare_env(db, superuser, http_target)
    proxy = _create_proxy(db, endpoint=tiny_proxy["url"], name="内容抓取代理")
    client.post(f"{PROFILES}/{proxy.profile_id}/activate", headers=auth_headers(superuser))

    res = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "keyword",
            "query_text": "ACME",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
        },
    )
    body = res.json()
    assert tiny_proxy["hits"], "代理没有收到任何抓取请求"
    assert body["coverage"]["pinning_waived"] is True
    assert body["status"] == "EXECUTED"
    # 收尾：停用代理，避免影响同库后续用例
    client.post(f"{PROFILES}/{proxy.profile_id}/deactivate", headers=auth_headers(superuser))


def test_content_job_detail_and_interpretation(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    created = client.post(
        CONTENT_JOBS,
        headers=auth_headers(superuser),
        json={
            "mode": "keyword",
            "query_text": "ACME",
            "scope": f"{http_target['url']}/gallery",
            "environment_id": env.environment_id,
        },
    ).json()
    job_id = created["job_id"]

    detail = client.get(f"{CONTENT_JOBS}/{job_id}", headers=auth_headers(superuser)).json()
    assert detail["match_rows"]
    assert all(row["source_url"] for row in detail["match_rows"])

    interpretation = client.get(
        f"{CONTENT_JOBS}/{job_id}/interpretation", headers=auth_headers(superuser)
    ).json()
    assert interpretation["what_you_got"]
    assert any("页面" in item for item in interpretation["what_you_got"])
    assert interpretation["what_you_can_do"]
    assert interpretation["next_steps"]


def test_analysis_run_interpretation_reflects_real_evidence(client, superuser, db, http_target):
    env = _prepare_env(db, superuser, http_target)
    run = plan_analysis.execute_plan(
        db, value=f"{http_target['url']}/", environment=env, operator=superuser
    )
    res = client.get(
        f"/api/v1/analysis/runs/{run.run_id}/interpretation", headers=auth_headers(superuser)
    )
    assert res.status_code == 200
    body = res.json()
    assert body["headline"]
    assert body["what_you_got"]
    assert body["what_you_can_do"]
    assert body["evidence_steps"]


def test_interpretation_helper_keeps_limits_when_steps_blocked():
    payload = {
        "run_id": "RUN-TEST",
        "input_type": "url",
        "input_value": "http://127.0.0.1:9/",
        "status": "BLOCKED",
        "summary": "环境未通过隔离验证",
        "results": [
            {"capability": "http_security_headers", "status": "blocked", "reason": "环境未通过隔离验证"}
        ],
    }
    result = interpret.interpret_run(payload)
    assert result["limits"]
    assert "环境未通过隔离验证" in result["limits"][0]
    assert result["next_steps"]


def test_fingerprint_similarity_is_monotonic_and_bounded(http_target):
    base = content_match.image_fingerprint(http_target["image"]("base"))
    near = content_match.image_fingerprint(http_target["image"]("near"))
    diff = content_match.image_fingerprint(http_target["image"]("diff"))
    assert content_match.similarity(base, base) == 1.0
    assert content_match.similarity(base, near) > 0.9
    assert content_match.similarity(base, diff) < 0.6
    assert 0.0 <= content_match.similarity(base, diff) <= 1.0
    assert base["dhash"] and len(base["dhash"]) == 16
