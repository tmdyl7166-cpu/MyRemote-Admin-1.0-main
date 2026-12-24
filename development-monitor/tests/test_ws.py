"""WebSocket：握手 hello、事件实时推送、历史补拉语义、客户端断开后清理。"""

import time

from fastapi.testclient import TestClient


def test_ws_hello_and_event_push(client):
    with client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello"
        assert hello["data"]["last_event_id"] >= 0
        assert "resume_hint" in hello["data"]

        client.post("/api/events", json={"category": "file", "type": "file_modified", "title": "改文件"})
        pushed = ws.receive_json()
        assert pushed["type"] == "event"
        assert pushed["data"]["title"] == "改文件"

        client.post("/api/ai/task", json={"name": "Phase 1", "status": "running"})
        task_msg = ws.receive_json()
        assert task_msg["type"] == "event"
        follow = ws.receive_json()
        assert follow["type"] == "ai_task"
        assert follow["data"]["name"] == "Phase 1"


def test_ws_backfill_after_reconnect(client):
    """断开期间的写入不会推送，但 after_id 补拉能完整取回。"""
    with client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        cursor = hello["data"]["last_event_id"]

    for i in range(3):
        client.post("/api/events", json={"event_id": f"GAP-{i}", "category": "file", "type": "file_created", "title": f"离线事件 {i}"})

    with client.websocket_connect("/ws") as ws:
        hello2 = ws.receive_json()
        assert hello2["data"]["last_event_id"] == cursor + 3

    backfill = client.get(f"/api/events?after_id={cursor}").json()
    assert backfill["count"] == 3
    assert {e["event_id"] for e in backfill["events"]} == {"GAP-0", "GAP-1", "GAP-2"}


def test_ws_client_count_drops_after_disconnect(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert client.get("/api/health").json()["ws_clients"] == 1
    deadline = time.time() + 3
    while time.time() < deadline:
        if client.get("/api/health").json()["ws_clients"] == 0:
            break
        time.sleep(0.05)
    assert client.get("/api/health").json()["ws_clients"] == 0
