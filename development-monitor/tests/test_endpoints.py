"""接口与安全边界：健康检查、时间线、Host 限制、静态页缺失时的降级。"""


def test_health(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert data["project"] == "MyRemote-Admin-1.0"
    assert data["host"] == "127.0.0.1"
    assert data["port"] == 8787
    assert data["ws_clients"] == 0
    assert "monitor.db" in data["db_path"]


def test_timeline_only_keeps_dev_milestones(client):
    client.post("/api/events", json={"category": "file", "type": "file_modified", "title": "改 executor.py"})
    client.post("/api/events", json={"category": "system", "type": "agent_heartbeat", "title": "心跳"})
    client.post("/api/events", json={"category": "test", "type": "test_passed", "title": "pytest 通过"})
    data = client.get("/api/timeline").json()
    assert [e["category"] for e in data["events"]] == ["test", "file"]


def test_untrusted_host_is_rejected(client):
    resp = client.get("/api/health", headers={"host": "evil.example.com"})
    assert resp.status_code == 400


def test_openapi_available(client):
    spec = client.get("/api/openapi.json").json()
    assert "/api/events" in spec["paths"]
    assert "/api/ai/task" in spec["paths"]
    assert "/api/tests/run" in spec["paths"]


def test_root_serves_ui_or_hint(client):
    resp = client.get("/")
    assert resp.status_code == 200
    ctype = resp.headers.get("content-type", "")
    assert "json" in ctype or "html" in ctype
