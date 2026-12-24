"""项目授权登记（scope.authorization）与创建前策略联动测试

全部使用真实数据库（临时库 + Alembic head）与真实回环 HTTP 目标，不 mock 策略引擎。
"""

from backend.tests.factories import (
    auth_headers,
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_target,
)


def _create_task(client, db, user, project, env, target):
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    payload = {
        "name": "授权登记联动任务",
        "campaign_id": project.id,
        "environment_id": env.id,
        "scenario_id": scenario.id,
        "tool_id": tool.id,
        "target": target.target_id,
    }
    return client.post("/api/v1/tasks", json=payload, headers=auth_headers(user))


def _failed_checks(response) -> dict:
    assert response.status_code == 403, response.text
    detail = response.json()["detail"]
    policy = detail.get("policy") if isinstance(detail, dict) else None
    assert policy is not None, detail
    return {c["name"]: c for c in policy["checks"] if not c["passed"]}


def test_authorization_unlocks_task_creation(db, client, superuser, http_target):
    project = make_project(db, superuser, authorized=False)
    env = make_environment(db, project, superuser, env_type="container")
    target = make_target(db, env, superuser, port=http_target["port"])

    denied = _create_task(client, db, superuser, project, env, target)
    failed = _failed_checks(denied)
    assert "project_authorization" in failed
    assert "未登记授权信息" in failed["project_authorization"]["detail"]

    res = client.post(
        f"/api/v1/projects/{project.id}/authorization",
        json={
            "authorized_by": "验收授权人",
            "authorization_reference": "AUTH-TEST-0001",
            "expires_at": "2099-12-31",
            "note": "pytest 授权登记",
        },
        headers=auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    scope = res.json()["scope"]
    assert scope["authorization"]["status"] == "authorized"
    assert scope["authorization"]["reference"] == "AUTH-TEST-0001"
    assert scope["targets"] == ["127.0.0.1"], "原有 scope 键必须保留"

    read_back = client.get(
        f"/api/v1/projects/{project.id}/authorization", headers=auth_headers(superuser)
    )
    assert read_back.status_code == 200
    assert read_back.json()["status"] == "authorized"
    assert read_back.json()["authorization"]["registered_by"] == superuser.username

    created = _create_task(client, db, superuser, project, env, target)
    assert created.status_code == 201, created.text


def test_expired_authorization_rejected_at_registration(db, client, superuser):
    project = make_project(db, superuser, authorized=False)
    res = client.post(
        f"/api/v1/projects/{project.id}/authorization",
        json={
            "authorized_by": "验收授权人",
            "authorization_reference": "AUTH-TEST-EXPIRED",
            "expires_at": "2020-01-01",
        },
        headers=auth_headers(superuser),
    )
    assert res.status_code == 422
    assert "必须晚于当前时间" in res.json()["detail"]


def test_observer_cannot_register_authorization(db, client, superuser, operator):
    project = make_project(db, superuser, authorized=False)
    res = client.post(
        f"/api/v1/projects/{project.id}/authorization",
        json={
            "authorized_by": "越权用户",
            "authorization_reference": "AUTH-TEST-403",
            "expires_at": "2099-12-31",
        },
        headers=auth_headers(operator),
    )
    assert res.status_code == 403


def test_revoke_blocks_task_creation_again(db, client, superuser, http_target):
    project = make_project(db, superuser, authorized=True)
    env = make_environment(db, project, superuser, env_type="container")
    target = make_target(db, env, superuser, port=http_target["port"])

    revoke = client.post(
        f"/api/v1/projects/{project.id}/authorization/revoke",
        json={"reason": "pytest 撤销授权"},
        headers=auth_headers(superuser),
    )
    assert revoke.status_code == 200, revoke.text
    auth = revoke.json()["scope"]["authorization"]
    assert auth["status"] == "revoked"
    assert auth["revoke_reason"] == "pytest 撤销授权"

    denied = _create_task(client, db, superuser, project, env, target)
    failed = _failed_checks(denied)
    assert "project_authorization" in failed
    assert "revoked" in failed["project_authorization"]["detail"]
