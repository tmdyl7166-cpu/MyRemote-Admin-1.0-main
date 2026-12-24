"""真实服务端到端冒烟：启动 uvicorn（临时库）后，按真实 API 页面的调用顺序走一遍核心链路。

这不是 pytest 测试（pytest 不会自动收集），仅作为前端回归的接口契约冒烟脚本，输出 PAGE_CHECK 行。
覆盖页面：LoginPage / ProjectsPage / EnvironmentsPage / ToolRegistryPage / AttackSimulationPage /
TasksPage / EvidenceCenterPage / DashboardPage。

复现方式（仓库根目录）::

    export DATABASE_URL=sqlite:////tmp/smoke_db_phase12.db
    export EVIDENCE_STORAGE_PATH=/tmp/smoke_evidence_phase12
    export ENVIRONMENT=test
    export SECRET_KEY=<48+ 位随机字符串>
    export FIRST_SUPERUSER_USERNAME=smokeadmin
    export FIRST_SUPERUSER_PASSWORD=Smoke@123456789
    export EXECUTION_REQUEST_TIMEOUT=5
    python3 -m backend.db.migrate
    python3 -m backend.scripts.create_initial_admin
    # 目标回环 HTTP 服务（必须独立于 uvicorn 端口，否则环境检查的阻塞探测会卡住同一事件循环）
    python3 -m http.server 8138 --bind 127.0.0.1 --directory /tmp/smoke_static &
    python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8137 &
    python3 -m backend.scripts.smoke_live_api

脚本假设目标服务监听 127.0.0.1:8138，API 监听 127.0.0.1:8137。
"""

import hashlib
import sys
import uuid

import httpx

BASE = "http://127.0.0.1:8137/api/v1"
USERNAME = "smokeadmin"
PASSWORD = "Smoke@123456789"

results = []


def check(page: str, name: str, condition: bool, detail: str = "") -> None:
    status = "OK" if condition else "FAIL"
    results.append((page, name, condition))
    print(f"PAGE_CHECK [{page}] {name}: {status} {detail}")


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=15, trust_env=False)

    # --- LoginPage ---
    login = client.post("/auth/login", json={"username": USERNAME, "password": PASSWORD})
    check("LoginPage", "login", login.status_code == 200, f"status={login.status_code}")
    if login.status_code != 200:
        print(login.text)
        return 1
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/auth/me", headers=headers)
    check("LoginPage", "auth/me has user id", me.status_code == 200 and bool(me.json().get("id")))

    # --- ProjectsPage ---
    code = f"SMOKE-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/projects",
        json={
            "name": f"冒烟项目 {code}",
            "campaign_id": code,
            "scope": {
                "targets": ["127.0.0.1"],
                "authorization": {
                    "status": "authorized",
                    "authorized_by": USERNAME,
                    "reference": f"AUTH-{code}",
                    "expires_at": "2099-12-31",
                },
            },
        },
        headers=headers,
    )
    check("ProjectsPage", "create project", created.status_code == 201, f"status={created.status_code}")
    project = created.json()
    listed = client.get("/projects", headers=headers)
    check(
        "ProjectsPage",
        "list projects shape",
        listed.status_code == 200
        and any(p["id"] == project["id"] for p in listed.json())
        and {"id", "campaign_id", "name", "scope", "status"} <= set(project),
    )
    detail = client.get(f"/projects/{project['id']}", headers=headers)
    check("ProjectsPage", "get project detail", detail.status_code == 200)

    # --- EnvironmentsPage ---
    env_resp = client.post(
        "/environments",
        json={
            "name": "冒烟隔离环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": USERNAME,
            "authorization_reference": "SMOKE-ENV-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=headers,
    )
    check("EnvironmentsPage", "create env", env_resp.status_code == 201, f"status={env_resp.status_code}")
    env = env_resp.json()
    check("EnvironmentsPage", "env isolation_verified false", env["isolation_verified"] is False)
    target_resp = client.post(
        f"/environments/{env['id']}/targets",
        json={
            "name": "冒烟回环目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": 8138,
            "protocol": "http",
        },
        headers=headers,
    )
    check("EnvironmentsPage", "add target", target_resp.status_code == 201, f"status={target_resp.status_code}")
    check("EnvironmentsPage", "target has verified_ips=[]", target_resp.json().get("verified_ips") == [])
    check_resp = client.post(f"/environments/{env['id']}/check", headers=headers)
    check("EnvironmentsPage", "env check", check_resp.status_code == 200, f"status={check_resp.status_code}")
    env_detail = client.get(f"/environments/{env['id']}", headers=headers).json()
    check(
        "EnvironmentsPage",
        "env detail has evidence+pins+latest_check",
        env_detail["isolation_evidence"]["passed"] is True
        and env_detail["targets"][0]["verified_ips"] == ["127.0.0.1"]
        and env_detail.get("latest_check") is not None,
    )

    # --- ToolRegistryPage ---
    tools = client.get("/tools", headers=headers)
    runners = client.get("/tools/runners", headers=headers)
    check(
        "ToolRegistryPage",
        "tools+runners",
        tools.status_code == 200 and len(tools.json()) >= 3 and runners.status_code == 200 and bool(runners.json()),
        f"tools={len(tools.json()) if tools.status_code == 200 else 'ERR'}",
    )
    check(
        "ToolRegistryPage",
        "tool fields",
        {"plugin_key", "environment_requirements", "resource_limits", "enabled"} <= set(tools.json()[0]),
    )

    # --- AttackSimulationPage ---
    scenarios = client.get("/scenarios", headers=headers)
    check(
        "AttackSimulationPage",
        "scenarios list",
        scenarios.status_code == 200
        and len(scenarios.json()) >= 3
        and {"scenario_id", "execution_conditions", "allowed_tools"} <= set(scenarios.json()[0]),
    )

    # --- TasksPage + EvidenceCenterPage ---
    task_resp = client.post(
        "/tasks",
        json={
            "name": "冒烟任务",
            "description": "前端接口契约冒烟",
            "campaign_id": project["id"],
            "environment_id": env["id"],
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": env_detail["targets"][0]["target_id"],
            "priority": 5,
        },
        headers=headers,
    )
    check("TasksPage", "create task", task_resp.status_code == 201, f"status={task_resp.status_code} {task_resp.text[:160]}")
    if task_resp.status_code != 201:
        return 1
    task = task_resp.json()
    ref = task["id"]
    check("TasksPage", "create policy requires_approval", task["policy"]["decision"] == "requires_approval")
    client.post(f"/tasks/{ref}/submit", json={"comment": "冒烟提交"}, headers=headers)
    client.post(f"/tasks/{ref}/approve", json={"comment": "冒烟批准"}, headers=headers)
    executed = client.post(f"/tasks/{ref}/execute", headers=headers)
    check("TasksPage", "execute task", executed.status_code == 200, f"status={executed.status_code} {executed.text[:160]}")
    execution = executed.json()["execution"] if executed.status_code == 200 else {}
    check(
        "TasksPage",
        "execution has isolation + requests_sent",
        execution.get("status") == "executed"
        and execution.get("output", {}).get("requests_sent", 0) >= 1
        and execution.get("output", {}).get("isolation", {}).get("target_verified_ips") == ["127.0.0.1"],
        f"status={execution.get('status')}",
    )

    status_body = client.get(f"/tasks/{ref}/status", headers=headers).json()
    check("TasksPage", "status timeline", status_body["status"] == "EXECUTED" and len(status_body["timeline"]) >= 5)
    for suffix in ("result", "executions", "evidence", "policy-evaluations", "approvals"):
        resp = client.get(f"/tasks/{ref}/{suffix}", headers=headers)
        check("TasksPage", f"GET /tasks/{{ref}}/{suffix}", resp.status_code == 200, f"status={resp.status_code}")

    evidence_rows = client.get(f"/tasks/{ref}/evidence", headers=headers).json()
    check("EvidenceCenterPage", "task evidence count", len(evidence_rows) == 2, f"count={len(evidence_rows)}")
    all_evidence = client.get("/evidence", params={"task_id": task["task_id"]}, headers=headers)
    check("EvidenceCenterPage", "evidence list filter by task", all_evidence.status_code == 200)
    for item in evidence_rows:
        check("EvidenceCenterPage", "evidence execution_id linked", item["execution_id"] == execution["execution_id"])
        verify = client.get(f"/evidence/{item['evidence_id']}/verify", headers=headers).json()
        check("EvidenceCenterPage", "evidence verify", verify["verification"]["match"] is True and verify["read_only"] is True)
        download = client.get(f"/evidence/{item['evidence_id']}/download", headers=headers)
        check(
            "EvidenceCenterPage",
            "evidence download sha256",
            download.status_code == 200
            and hashlib.sha256(download.content).hexdigest() == item["original_hash_at_capture"],
        )

    # --- DashboardPage ---
    events = client.get("/events", params={"task_id": task["task_id"]}, headers=headers)
    check("DashboardPage", "events list", events.status_code == 200 and len(events.json()) >= 5)
    health = client.get("/health")
    check("DashboardPage", "health", health.status_code == 200)

    failed = [r for r in results if not r[2]]
    print(f"SMOKE_SUMMARY total={len(results)} failed={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
