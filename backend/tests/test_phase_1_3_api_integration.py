"""Phase 1.3 前端集成所需 API 回归测试（权限边界 / 环境证据 / 非法状态 / 错误结构）"""

import uuid

from backend.tests.factories import auth_headers


def _create_project(client, headers, *, code=None):
    campaign_code = code or f"P13-{uuid.uuid4().hex[:8].upper()}"
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"Phase 1.3 项目 {campaign_code}",
            "campaign_id": campaign_code,
            "scope": {
                "targets": ["127.0.0.1"],
                "authorization": {
                    "status": "authorized",
                    "authorized_by": "pytest",
                    "reference": f"AUTH-{campaign_code}",
                    "expires_at": "2099-12-31",
                },
            },
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_unauthorized_error_structure(client):
    resp = client.get("/api/v1/projects")
    assert resp.status_code == 401
    assert "detail" in resp.json()

    bad_login = client.post("/api/v1/auth/login", json={"username": "nobody", "password": "wrong"})
    assert bad_login.status_code == 401
    assert isinstance(bad_login.json().get("detail"), str)


def test_not_found_and_validation_error_structure(client, superuser):
    headers = auth_headers(superuser)
    missing = client.get("/api/v1/projects/PROJECT-NOT-EXIST", headers=headers)
    assert missing.status_code == 404
    assert "detail" in missing.json()

    invalid = client.post("/api/v1/environments", json={"name": "x"}, headers=headers)
    assert invalid.status_code == 422
    assert isinstance(invalid.json().get("detail"), list) and len(invalid.json()["detail"]) > 0


def test_operator_cannot_access_others_project_or_create(client, superuser, operator):
    admin = auth_headers(superuser)
    op = auth_headers(operator)
    project = _create_project(client, admin)

    # 普通用户看不到他人项目，也不能读取或修改
    # TASK-AUTH-001：没有项目成员关系的账号不再拥有项目列表读权限（旧模型是"所有登录用户可读"）
    listed = client.get("/api/v1/projects", headers=op)
    assert listed.status_code == 403, listed.text

    assert client.get(f"/api/v1/projects/{project['id']}", headers=op).status_code in (403, 404)
    assert client.put(f"/api/v1/projects/{project['id']}", json={"name": "越权"}, headers=op).status_code in (403, 404)

    # 普通用户不能创建项目（403 权限不足）
    denied = client.post(
        "/api/v1/projects",
        json={"name": "越权创建", "campaign_id": f"DENY-{uuid.uuid4().hex[:6]}"},
        headers=op,
    )
    assert denied.status_code == 403
    assert "detail" in denied.json()


def test_environment_isolation_evidence_and_verified_ips(client, superuser, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)

    created = client.post(
        "/api/v1/environments",
        json={
            "name": "Phase 1.3 隔离环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "ENV-P13-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    env = created.json()
    # 登记 != 已隔离：创建后尚未验证
    assert env["status"] == "pending_check"
    assert env["isolation_verified"] is False
    assert env["isolation_evidence"] is None

    target = client.post(
        f"/api/v1/environments/{env['id']}/targets",
        json={
            "name": "本机测试目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=admin,
    )
    assert target.status_code == 201, target.text
    assert target.json()["verified_ips"] == []

    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert checked.status_code == 200, checked.text
    payload = checked.json()
    assert payload["check"]["status"] == "passed"
    env_after = payload["environment"]
    assert env_after["isolation_verified"] is True
    assert env_after["isolation_evidence"]
    assert env_after["isolation_verified_at"]
    assert env_after["latest_check"]["checks"]

    targets = env_after["targets"]
    assert len(targets) == 1
    assert "127.0.0.1" in targets[0]["verified_ips"]
    assert targets[0]["verified_at"]

    # 目标变更后验证状态与环境证据必须被重置
    toggled = client.put(
        f"/api/v1/environments/{env['id']}/targets/{targets[0]['target_id']}",
        json={"enabled": False},
        headers=admin,
    )
    assert toggled.status_code == 200, toggled.text
    refreshed = client.get(f"/api/v1/environments/{env['id']}", headers=admin).json()
    assert refreshed["isolation_verified"] is False
    assert refreshed["isolation_evidence"] is None


def test_illegal_task_transition_returns_error(client, superuser, db):
    from backend.db.models import AttackScenarios, TestTools
    from backend.tests.factories import make_environment, make_project, make_target, make_task

    admin = auth_headers(superuser)
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    target = make_target(db, env, superuser, port=8000)
    scenario = db.query(AttackScenarios).filter(AttackScenarios.scenario_id == "SCN-WEB-001").first()
    tool = db.query(TestTools).filter(TestTools.plugin_key == "web_security_runner").first()
    task = make_task(db, project, env, scenario, tool, target, superuser, status="PLANNED")

    # PLANNED 任务不能直接批准或执行
    approve = client.post(f"/api/v1/tasks/{task.task_id}/approve", json={}, headers=admin)
    assert approve.status_code in (400, 409)
    assert "detail" in approve.json()

    execute = client.post(f"/api/v1/tasks/{task.task_id}/execute", headers=admin)
    assert execute.status_code in (400, 409)
    assert "detail" in execute.json()

    # 未执行任务的 result 必须明确 executed=false
    result = client.get(f"/api/v1/tasks/{task.task_id}/result", headers=admin)
    assert result.status_code == 200
    assert result.json()["executed"] is False
    assert result.json()["execution"] is None
