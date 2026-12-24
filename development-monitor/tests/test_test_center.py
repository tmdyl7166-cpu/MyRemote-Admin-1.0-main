"""测试中心：真实结果入库、失败生成问题、修复后自动关闭、按套件取最新。"""


def test_failed_run_creates_issue_and_fix_resolves(client):
    bad = client.post(
        "/api/tests/run",
        json={
            "suite": "pytest",
            "passed": 139,
            "failed": 1,
            "skipped": 2,
            "duration_s": 118.4,
            "command": "python -m pytest -q",
            "failures": [{"name": "tests/test_policy_engine.py::test_deny", "detail": "AssertionError: expected DENY"}],
        },
    ).json()
    assert bad["run"]["status"] == "failed"
    assert bad["event"]["type"] == "test_failed"
    assert bad["event"]["severity"] == "error"

    open_issues = client.get("/api/issues?status=open").json()["issues"]
    assert len(open_issues) == 1
    assert "test_deny" in open_issues[0]["title"]

    summary = client.get("/api/tests").json()["summary"]
    assert summary == {"suites": 1, "passed": 139, "failed": 1, "skipped": 2}

    good = client.post(
        "/api/tests/run",
        json={"suite": "pytest", "passed": 140, "failed": 0, "skipped": 2, "duration_s": 113.6, "command": "python -m pytest -q"},
    ).json()
    assert good["event"]["type"] == "test_passed"
    assert client.get("/api/issues?status=open").json()["issues"] == []
    assert client.get("/api/issues").json()["summary"]["fixed"] == 1

    latest = client.get("/api/tests").json()["latest"]
    assert len(latest) == 1
    assert latest[0]["passed"] == 140
    assert latest[0]["failed"] == 0


def test_latest_per_suite(client):
    client.post("/api/tests/run", json={"suite": "pytest", "passed": 140, "failed": 0})
    client.post("/api/tests/run", json={"suite": "vitest", "passed": 15, "failed": 0})
    client.post("/api/tests/run", json={"suite": "playwright", "passed": 0, "failed": 1, "failures": [{"name": "e2e/create-task"}]})
    data = client.get("/api/tests").json()
    assert {r["suite"] for r in data["latest"]} == {"pytest", "vitest", "playwright"}
    assert data["summary"]["passed"] == 155
    assert data["summary"]["failed"] == 1
