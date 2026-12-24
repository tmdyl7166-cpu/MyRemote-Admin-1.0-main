"""AI 任务事件：当前任务、阻塞、完成、状态投影、事件联动。"""


def test_task_lifecycle(client):
    start = client.post(
        "/api/ai/task",
        json={"name": "Phase 1.4 E2E", "phase": "Monitor Phase 1", "description": "跑 Playwright"},
    ).json()
    task_id = start["task"]["task_id"]
    assert start["event"]["type"] == "task_started"

    status = client.get("/api/ai/status").json()
    assert status["status"] == "RUNNING"
    assert status["current"]["name"] == "Phase 1.4 E2E"
    assert status["current"]["phase"] == "Monitor Phase 1"

    blocked = client.post(
        "/api/ai/task",
        json={"task_id": task_id, "name": "Phase 1.4 E2E", "status": "blocked", "blocked_reason": "8787 端口被占用"},
    ).json()
    assert blocked["event"]["type"] == "task_blocked"
    assert blocked["event"]["severity"] == "warning"
    assert client.get("/api/ai/status").json()["status"] == "BLOCKED"
    open_issues = client.get("/api/issues?status=open").json()["issues"]
    assert any(i["fingerprint"] == f"task:{task_id}" for i in open_issues)

    done = client.post(
        "/api/ai/task",
        json={"task_id": task_id, "name": "Phase 1.4 E2E", "status": "completed", "verification": "11 项验收通过"},
    ).json()
    assert done["event"]["type"] == "task_completed"
    assert done["event"]["message"] == "11 项验收通过"
    status2 = client.get("/api/ai/status").json()
    assert status2["status"] == "IDLE"
    assert status2["current"] is None

    issues = client.get("/api/issues").json()["issues"]
    assert all(i["status"] != "open" for i in issues if i["fingerprint"] == f"task:{task_id}")

    tasks = client.get("/api/tasks").json()
    assert tasks["stats"]["completed"] == 1
    assert len(tasks["tasks"]) == 1


def test_overview_reflects_development_state(client):
    overview = client.get("/api/overview").json()
    assert overview["development"]["status"] == "IDLE"
    assert overview["progress"]["overall"] > 0
    assert len(overview["subsystems"]) == 9
    assert overview["git"] is None

    client.post("/api/ai/task", json={"name": "写监控前端", "status": "running"})
    overview2 = client.get("/api/overview").json()
    assert overview2["development"]["status"] == "RUNNING"
    assert overview2["development"]["current_task"]["name"] == "写监控前端"
    assert overview2["events"]["counts"]["task"] == 1


def test_ai_task_secrets_are_masked(client):
    body = client.post(
        "/api/ai/task",
        json={"name": "调试", "status": "blocked", "blocked_reason": "token=abc123 失效，password=root"},
    ).json()
    assert "abc123" not in body["task"]["blocked_reason"]
    assert "root" not in body["task"]["blocked_reason"]
