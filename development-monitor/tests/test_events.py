"""事件写入、去重、按游标补拉、跨重启持久化。"""

from fastapi.testclient import TestClient

from server.main import create_app


def test_post_event_and_read_back(client):
    resp = client.post(
        "/api/events",
        json={
            "category": "file",
            "type": "file_modified",
            "title": "修改 backend/main.py",
            "message": "backend/main.py",
            "payload": {"path": "backend/main.py", "size": 120},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True and body["duplicate"] is False
    event = body["event"]
    assert event["category"] == "file"
    assert event["payload"]["path"] == "backend/main.py"
    assert event["id"] >= 1

    listed = client.get("/api/events?limit=10").json()
    assert listed["count"] == 1
    assert listed["events"][0]["event_id"] == event["event_id"]
    assert listed["last_id"] == event["id"]


def test_duplicate_event_id_is_idempotent(client):
    payload = {
        "event_id": "FIXED-ID-001",
        "category": "test",
        "type": "test_passed",
        "title": "pytest 140 passed",
    }
    first = client.post("/api/events", json=payload).json()
    second = client.post("/api/events", json=payload).json()
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert client.get("/api/events").json()["count"] == 1


def test_after_id_cursor(client):
    ids = []
    for i in range(5):
        ids.append(client.post("/api/events", json={"category": "api", "type": "api_call", "title": f"e{i}"}).json()["event"]["id"])
    after = client.get(f"/api/events?after_id={ids[2]}").json()
    assert [e["id"] for e in after["events"]] == [ids[4], ids[3]]


def test_batch_events(client):
    events = [
        {"event_id": f"B-{i}", "category": "file", "type": "file_created", "title": f"f{i}"} for i in range(3)
    ]
    resp = client.post("/api/events/batch", json={"events": events}).json()
    assert resp["ok"] is True
    assert len(resp["accepted"]) == 3
    again = client.post("/api/events/batch", json={"events": events}).json()
    assert again["duplicates"] == 3
    assert client.get("/api/events").json()["count"] == 3


def test_history_survives_restart(tmp_path, matrix_file):
    from fastapi.testclient import TestClient as Client

    db_file = str(tmp_path / "restart.db")
    app1 = create_app(db_file=db_file, matrix_path=str(matrix_file))
    with Client(app1) as c1:
        c1.post("/api/events", json={"category": "git", "type": "commit", "title": "commit abc", "message": "init"})
        last = c1.get("/api/events").json()["last_id"]
    app2 = create_app(db_file=db_file, matrix_path=str(matrix_file))
    with Client(app2) as c2:
        listed = c2.get("/api/events").json()
        assert listed["count"] == 1
        assert listed["last_id"] == last
        assert listed["events"][0]["title"] == "commit abc"


def test_service_down_does_not_break_agent(tmp_path):
    from agent.client import MonitorClient

    client = MonitorClient(base_url="http://127.0.0.1:9", timeout=0.3, quiet=True)
    assert client.event(category="file", type="file_modified", title="x") is None
    assert client.failures == 1


def test_severity_filter(client):
    client.post("/api/events", json={"category": "test", "type": "test_failed", "title": "失败", "severity": "error"})
    client.post("/api/events", json={"category": "test", "type": "test_passed", "title": "通过", "severity": "success"})
    errors = client.get("/api/events?severity=error").json()
    assert errors["count"] == 1
    assert errors["events"][0]["title"] == "失败"
