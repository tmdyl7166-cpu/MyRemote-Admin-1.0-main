"""远程靶场登记与连通检查（真实行为测试）。

- 地址只允许 http/https，其它协议必须拒绝；
- 连通检查必须真的连（测试里起一个本地 HTTP 服务），失败就记失败，不猜测成功；
- 全局只能有一个"当前切换目标"；
- 授权判定分两层：项目授权（approval_policy）与目标范围（authorization_scope）；
- 观察方摘要的句子由真实计数生成。
"""

import http.server
import threading
import uuid
from datetime import datetime, timezone

import pytest

from backend.db.models import TestCampaigns
from backend.range import registry
from backend.tests.factories import auth_headers


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = b"range-check-ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Server", "RangeTestServer/1.0")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # 静音测试输出
        return


@pytest.fixture()
def local_server():
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def _campaign(db, *, targets=None, authorization=None) -> TestCampaigns:
    scope = {"targets": targets if targets is not None else ["127.0.0.1"]}
    if authorization is not None:
        scope["authorization"] = authorization
    campaign = TestCampaigns(
        id=str(uuid.uuid4()),
        campaign_id=f"PRJ-{uuid.uuid4().hex[:6].upper()}",
        name="靶场测试项目",
        scope=scope,
        status="active",
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


def test_parse_address_rejects_other_schemes():
    with pytest.raises(registry.RangeError) as exc:
        registry.parse_address("ftp://lab.example.com/file")
    assert exc.value.code == "address_scheme"

    parsed = registry.parse_address("lab.example.com")
    assert parsed["scheme"] == "https" and parsed["port"] == 443

    ip = registry.parse_address("10.0.0.7:8080")
    assert ip["is_ip"] is True and ip["port"] == 8080

    with pytest.raises(registry.RangeError):
        registry.parse_address("   ")


def test_create_and_list_target(client, superuser, db):
    campaign = _campaign(db)
    resp = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={
            "name": "Web 测试环境",
            "address": "https://lab.example.com",
            "target_type": "website",
            "project_id": campaign.campaign_id,
            "authorization_scope": {"status": "authorized", "targets": ["lab.example.com"]},
        },
    )
    assert resp.status_code == 201, resp.text
    payload = resp.json()
    assert payload["target_ref"].startswith("RNG-")
    assert payload["connection_status"] == "UNCHECKED"
    assert payload["defense_log_status"] == "NOT_CONNECTED"
    assert payload["project_id"] == campaign.id
    assert payload["authorization_scope"]["targets"] == ["lab.example.com"]

    listed = client.get("/api/v1/range/targets", headers=auth_headers(superuser)).json()
    assert any(item["target_ref"] == payload["target_ref"] for item in listed["items"])

    bad = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "非法协议", "address": "ftp://lab.example.com"},
    )
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "address_scheme"

    missing_project = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "悬空项目", "address": "https://a.example.com", "project_id": "NO-SUCH-PROJECT"},
    )
    assert missing_project.status_code == 404


def test_only_one_active_target(client, superuser):
    first = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "靶场 A", "address": "https://a.example.com", "target_type": "website"},
    ).json()
    second = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "靶场 B", "address": "10.0.0.9", "target_type": "ip"},
    ).json()

    assert client.post(f"/api/v1/range/targets/{first['target_ref']}/activate", headers=auth_headers(superuser)).status_code == 200
    client.post(f"/api/v1/range/targets/{second['target_ref']}/activate", headers=auth_headers(superuser))

    overview = client.get("/api/v1/range/overview", headers=auth_headers(superuser)).json()
    assert overview["active_target"]["target_ref"] == second["target_ref"]
    active_count = sum(1 for item in overview["targets"] if item["is_active"])
    assert active_count == 1


def test_check_records_real_success(client, superuser, local_server):
    created = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "本机测试站", "address": f"{local_server}/health", "target_type": "website"},
    ).json()

    resp = client.post(f"/api/v1/range/targets/{created['target_ref']}/check", headers=auth_headers(superuser))
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["check"]["status"] == "REACHABLE"
    assert payload["check"]["dns"]["ok"] is True
    assert payload["check"]["tcp"]["ok"] is True
    assert payload["check"]["http"]["status_code"] == 200
    assert "RangeTestServer/1.0" in payload["check"]["http"]["server"]
    assert payload["target"]["connection_status"] == "REACHABLE"
    assert payload["target"]["last_checked_at"]

    detail = client.get(f"/api/v1/range/targets/{created['target_ref']}", headers=auth_headers(superuser)).json()
    assert len(detail["checks"]) >= 1


def test_check_records_real_failure(client, superuser):
    created = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "关着的端口", "address": "http://127.0.0.1:1", "target_type": "ip"},
    ).json()

    resp = client.post(f"/api/v1/range/targets/{created['target_ref']}/check", headers=auth_headers(superuser))
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["check"]["status"] == "UNREACHABLE"
    assert payload["check"]["tcp"]["ok"] is False
    assert "TCP 连接失败" in payload["check"]["tcp"]["error"]
    assert payload["check"]["http"]["skipped"]
    assert payload["target"]["connection_status"] == "UNREACHABLE"


def test_authorize_requires_both_project_and_target_scope(client, superuser, db):
    campaign = _campaign(
        db,
        targets=["127.0.0.1"],
        authorization={
            "status": "authorized",
            "authorized_by": "业务负责人",
            "reference": "AUTH-RANGE-1",
            "expires_at": "2099-12-31",
        },
    )
    in_scope = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={
            "name": "范围内目标",
            "address": "http://127.0.0.1:8011",
            "target_type": "api",
            "project_id": campaign.campaign_id,
            "authorization_scope": {"status": "authorized", "targets": ["127.0.0.1"]},
        },
    ).json()
    out_scope = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={
            "name": "范围外目标",
            "address": "http://203.0.113.9",
            "target_type": "ip",
            "project_id": campaign.campaign_id,
            "authorization_scope": {"status": "authorized", "targets": ["127.0.0.1"]},
        },
    ).json()

    ok = client.post(f"/api/v1/range/targets/{in_scope['target_ref']}/authorize", headers=auth_headers(superuser)).json()
    assert ok["target_level"] == "IN_SCOPE"
    assert ok["policy_decision"] == "AUTO_APPROVE"
    assert ok["conclusion"].startswith("可执行")
    assert ok["writes_performed"] is False

    blocked = client.post(f"/api/v1/range/targets/{out_scope['target_ref']}/authorize", headers=auth_headers(superuser)).json()
    assert blocked["target_level"] == "OUT_OF_SCOPE"
    assert blocked["policy_decision"] == "MANUAL_REVIEW"
    assert blocked["conclusion"] == "需人工审核"


def test_observer_summary_is_generated_from_records(client, superuser, local_server):
    client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "摘要目标", "address": local_server, "target_type": "website"},
    )
    summary = client.get("/api/v1/range/observer-summary", headers=auth_headers(superuser)).json()
    assert summary["counts"]["targets"] >= 1
    assert any("登记" in sentence for sentence in summary["sentences"])
    assert summary["sentences"][-1].startswith("本摘要由后端按真实记录生成")


def test_range_endpoints_require_authentication(client):
    assert client.get("/api/v1/range/overview").status_code == 401
    assert client.get("/api/v1/range/targets").status_code == 401
    assert client.post("/api/v1/range/targets", json={"name": "x", "address": "https://x.example.com"}).status_code == 401
    assert client.get("/api/v1/range/observer-summary").status_code == 401


def test_update_address_resets_connection_status(client, superuser, local_server):
    created = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={"name": "改地址", "address": local_server, "target_type": "website"},
    ).json()
    client.post(f"/api/v1/range/targets/{created['target_ref']}/check", headers=auth_headers(superuser))

    patched = client.patch(
        f"/api/v1/range/targets/{created['target_ref']}",
        headers=auth_headers(superuser),
        json={"address": "http://127.0.0.1:2"},
    ).json()
    assert patched["connection_status"] == "UNCHECKED"
    assert patched["last_checked_at"] is None
    assert patched["address"] == "http://127.0.0.1:2"


def test_target_dict_is_json_serialisable(client, superuser):
    created = client.post(
        "/api/v1/range/targets",
        headers=auth_headers(superuser),
        json={
            "name": "序列化",
            "address": "https://serialize.example.com",
            "target_type": "domain",
            "expires_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["expires_at"]
    assert payload["latest_check"] is None
