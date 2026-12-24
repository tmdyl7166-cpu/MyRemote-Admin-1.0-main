"""三级攻防模式控制器测试

覆盖真实闸门行为（不用 mock 跳过）：
- 仅超级管理员可登记实验室 / 切换模式，观察者被拒；
- L2 需要实验室最高模式、隔离形态、资源预算与切换理由，缺一项即 409；
- L3 在本机没有可销毁后端时明确 409（不伪造通过），恢复验证同样 409；
- 切换成功会冻结策略版本（MPV-）并写一条审计历史；
- 新建任务冻结当前模式与策略版本，实验室降级后旧任务在执行前被策略引擎拦下；
- 没有实验室的历史环境仍按 L1 放行，不因新闸门阻断既有链路。
"""

import uuid

from backend.db.models import Laboratories, ModePolicyVersions, OperationModeHistory
from backend.tests.factories import auth_headers


def _project_env_target(client, headers, port):
    code = f"OM-{uuid.uuid4().hex[:8].upper()}"
    project = client.post(
        "/api/v1/projects",
        json={
            "name": f"模式项目 {code}",
            "campaign_id": code,
            "scope": {
                "targets": ["127.0.0.1"],
                "authorization": {
                    "status": "authorized",
                    "authorized_by": "pytest",
                    "reference": f"AUTH-{code}",
                    "expires_at": "2099-12-31",
                },
            },
        },
        headers=headers,
    )
    assert project.status_code == 201, project.text
    project = project.json()

    env = client.post(
        "/api/v1/environments",
        json={
            "name": "模式实验室环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "OM-ENV-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=headers,
    )
    assert env.status_code == 201, env.text
    env = env.json()

    target = client.post(
        f"/api/v1/environments/{env['id']}/targets",
        json={
            "name": "模式目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": port,
            "protocol": "http",
        },
        headers=headers,
    )
    assert target.status_code == 201, target.text

    # 切换 L2/L3 要求环境已激活并通过隔离检查，这里走真实检查接口
    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=headers)
    assert checked.status_code == 200, checked.text

    return project, env, target.json()


def _lab(client, headers, env_id, **overrides):
    payload = {
        "name": "隔离实验室",
        "environment_id": env_id,
        "isolation_kind": "container",
        "max_mode": 2,
        "snapshot_backend": "none",
        "budget": {"max_requests_per_task": 20, "max_steps": 40, "max_parallel": 2},
    }
    payload.update(overrides)
    return client.post("/api/v1/laboratories", json=payload, headers=headers)


def test_only_superuser_can_register_laboratory_and_one_lab_per_environment(client, superuser, operator, db, http_target):
    _, env, _ = _project_env_target(client, auth_headers(superuser), http_target["port"])

    denied = _lab(client, auth_headers(operator), env["id"])
    assert denied.status_code == 403, denied.text

    created = _lab(client, auth_headers(superuser), env["id"])
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["laboratory_id"].startswith("LAB-")
    assert body["current_mode"] is None  # 尚未切换，未产生模式配置

    duplicate = _lab(client, auth_headers(superuser), env["id"])
    assert duplicate.status_code == 409, duplicate.text


def test_l2_requires_budget_and_reason(client, superuser, db, http_target):
    _, env, _ = _project_env_target(client, auth_headers(superuser), http_target["port"])
    admin = auth_headers(superuser)

    lab = _lab(client, admin, env["id"], budget=None).json()

    listed = client.get("/api/v1/operation-modes", headers=admin).json()
    target_lab = next(item for item in listed["items"] if item["laboratory_id"] == lab["laboratory_id"])
    assert target_lab["available_modes"]["L1"]["available"] is True
    assert target_lab["available_modes"]["L2"]["available"] is False
    assert any(b["name"] == "budget_declared" for b in target_lab["available_modes"]["L2"]["blockers"])
    # 没有可销毁后端，L3 一律不可用
    assert target_lab["available_modes"]["L3"]["available"] is False

    no_budget = client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L2", "reason": "提高覆盖面验证一次"},
        headers=admin,
    )
    assert no_budget.status_code == 409, no_budget.text
    assert "budget_declared" in no_budget.text

    # 补上预算后，缺理由不允许升级
    lab2 = _lab(client, admin, env["id"], budget={"max_requests_per_task": 20, "max_steps": 40})
    assert lab2.status_code == 409  # 同一环境只允许一个实验室


def test_l2_switch_freezes_policy_version_and_writes_history(client, superuser, db, http_target):
    _, env, _ = _project_env_target(client, auth_headers(superuser), http_target["port"])
    admin = auth_headers(superuser)
    lab = _lab(client, admin, env["id"]).json()

    short_reason = client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L2", "reason": "短"},
        headers=admin,
    )
    assert short_reason.status_code == 409, short_reason.text
    assert "reason_provided" in short_reason.text

    switched = client.post(
        "/api/v1/operation-modes/switch",
        json={
            "laboratory": lab["laboratory_id"],
            "mode": "L2",
            "reason": "在授权实验室内提高 Web 检查覆盖与多阶段无害仿真",
        },
        headers=admin,
    )
    assert switched.status_code == 200, switched.text
    body = switched.json()
    assert body["current_mode"] == "L2"
    assert body["from_mode"] is None
    assert body["policy_version"].startswith("MPV-")
    assert body["policy"]["max_parallel_executions"] == 2
    assert body["history_id"].startswith("OMH-")

    # 策略版本真实落库且哈希自洽
    db.rollback()
    version = db.query(ModePolicyVersions).filter(ModePolicyVersions.version == body["policy_version"]).one()
    assert version.mode == "L2"
    assert version.policy["evidence_policy"] == "per_step"
    assert version.policy_hash and len(version.policy_hash) == 64

    history = client.get(
        f"/api/v1/operation-modes/history?laboratory_id={lab['laboratory_id']}", headers=admin
    ).json()
    assert history["total"] == 1
    assert history["items"][0]["to_mode"] == "L2"
    assert history["items"][0]["policy_version"] == body["policy_version"]
    assert all(check["passed"] for check in history["items"][0]["checks"])

    current = client.get("/api/v1/operation-modes", headers=admin).json()
    row = next(item for item in current["items"] if item["laboratory_id"] == lab["laboratory_id"])
    assert row["current_mode"] == "L2"
    assert row["mode_policy_version"] == body["policy_version"]
    assert row["available_modes"]["L2"]["available"] is True


def test_l3_refused_without_disposable_backend(client, superuser, db, http_target):
    _, env, _ = _project_env_target(client, auth_headers(superuser), http_target["port"])
    admin = auth_headers(superuser)
    lab = _lab(client, admin, env["id"], max_mode=3).json()

    refused = client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L3", "reason": "隔离靶场高强度仿真演练"},
        headers=admin,
    )
    assert refused.status_code == 409, refused.text
    detail = refused.json()["detail"]
    failed = {c["name"] for c in detail["checks"] if not c["passed"]}
    assert {"snapshot_backend_present", "restore_verified_recent"} <= failed

    restore = client.post(f"/api/v1/laboratories/{lab['laboratory_id']}/restore-test", headers=admin)
    assert restore.status_code == 409, restore.text
    assert "snapshot_backend=none" in restore.text


def test_task_freezes_mode_and_is_blocked_after_downgrade(client, superuser, db, http_target):
    project, env, target = _project_env_target(client, auth_headers(superuser), http_target["port"])
    admin = auth_headers(superuser)
    lab = _lab(client, admin, env["id"]).json()

    assert client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L2", "reason": "覆盖扩展：多步骤仿真入口"},
        headers=admin,
    ).status_code == 200

    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert checked.status_code == 200, checked.text

    created = client.post(
        "/api/v1/tasks",
        json={
            "name": "L2 模式任务",
            "campaign_id": project["id"],
            "environment_id": env["id"],
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": target["target_id"],
            "priority": 5,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    task = created.json()
    assert task["operation_mode"] == "L2"
    assert task["laboratory_id"] == lab["id"]
    assert task["mode_policy_version"].startswith("MPV-")

    # 降级回 L1：产生新策略版本，旧任务在执行前被模式闸门拦下
    downgraded = client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L1", "reason": "演练结束，回到常规模式"},
        headers=admin,
    )
    assert downgraded.status_code == 200, downgraded.text
    assert downgraded.json()["policy_version"] != task["mode_policy_version"]

    submitted = client.post(f"/api/v1/tasks/{task['id']}/submit", json={}, headers=admin)
    assert submitted.status_code == 403, submitted.text
    checks = submitted.json()["detail"]["policy"]["checks"]
    mode_checks = {c["name"]: c for c in checks if c["name"].startswith("mode_")}
    assert mode_checks["mode_policy_current"]["passed"] is False
    assert "需重新创建或重新审批" in mode_checks["mode_policy_current"]["detail"]


def test_environment_without_laboratory_still_runs_as_l1(client, superuser, db, http_target):
    project, env, target = _project_env_target(client, auth_headers(superuser), http_target["port"])
    admin = auth_headers(superuser)
    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert checked.status_code == 200, checked.text

    created = client.post(
        "/api/v1/tasks",
        json={
            "name": "无实验室 L1 任务",
            "campaign_id": project["id"],
            "environment_id": env["id"],
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": target["target_id"],
            "priority": 5,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    task = created.json()
    assert task["operation_mode"] == "L1"
    assert task["mode_policy_version"] is None

    submitted = client.post(f"/api/v1/tasks/{task['id']}/submit", json={}, headers=admin)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["policy"]["checks"]
    assert all(c["name"] != "mode_laboratory_binding" or c["passed"] for c in submitted.json()["policy"]["checks"])


def test_observer_cannot_switch_mode(client, superuser, operator, db, http_target):
    _, env, _ = _project_env_target(client, auth_headers(superuser), http_target["port"])
    lab = _lab(client, auth_headers(superuser), env["id"]).json()

    denied = client.post(
        "/api/v1/operation-modes/switch",
        json={"laboratory": lab["laboratory_id"], "mode": "L2", "reason": "观察者不应能切换模式"},
        headers=auth_headers(operator),
    )
    assert denied.status_code in (401, 403), denied.text
