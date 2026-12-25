"""测试任务 API 端到端测试：创建 / 审批 / 执行 / 状态机 / 证据校验"""

import hashlib
import uuid

from backend.tests.factories import auth_headers


def _create_project(client, headers, *, with_authorization=True, code=None):
    campaign_code = code or f"API-{uuid.uuid4().hex[:8].upper()}"
    scope = {"targets": ["127.0.0.1"]}
    if with_authorization:
        scope["authorization"] = {
            "status": "authorized",
            "authorized_by": "pytest",
            "reference": f"AUTH-{campaign_code}",
            "expires_at": "2099-12-31",
        }
    resp = client.post(
        "/api/v1/projects",
        json={"name": f"API 项目 {campaign_code}", "campaign_id": campaign_code, "scope": scope},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_env(client, headers, project_id, *, network_cidr="127.0.0.0/8"):
    resp = client.post(
        "/api/v1/environments",
        json={
            "name": "API 测试环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project_id,
            "network_cidr": network_cidr,
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "ENV-AUTH-001",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _register_target(client, headers, env_id, http_target, *, target_type="web_service"):
    resp = client.post(
        f"/api/v1/environments/{env_id}/targets",
        json={
            "name": "API 本地测试目标",
            "target_type": target_type,
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _check_env(client, headers, env_id):
    resp = client.post(f"/api/v1/environments/{env_id}/check", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_task(client, headers, project_id, env_id, target_id, *, scenario_id="SCN-WEB-001", tool_id="web_security_runner"):
    return client.post(
        "/api/v1/tasks",
        json={
            "name": "API 测试任务",
            "description": "端到端测试任务",
            "campaign_id": project_id,
            "environment_id": env_id,
            "scenario_id": scenario_id,
            "tool_id": tool_id,
            "target": target_id,
            "priority": 5,
        },
        headers=headers,
    )


def test_full_task_lifecycle_and_evidence_verification(client, superuser, operator, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"])
    assert env["status"] == "pending_check"
    assert env["isolation_verified"] is False

    target = _register_target(client, admin, env["id"], http_target)
    check_result = _check_env(client, admin, env["id"])
    assert check_result["check"]["status"] == "passed"
    assert check_result["environment"]["status"] == "active"
    assert check_result["environment"]["isolation_verified"] is True

    created = _create_task(client, admin, project["id"], env["id"], target["target_id"])
    assert created.status_code == 201, created.text
    task = created.json()
    task_ref = task["id"]
    assert task["status"] == "PLANNED"
    assert task["policy"]["decision"] == "requires_approval"
    assert task["policy"]["requires_approval"] is True

    forbidden = client.get(f"/api/v1/tasks/{task_ref}", headers=auth_headers(operator))
    # TASK-AUTH-001：对象级越权统一回 404（不区分"不存在"与"无权"，避免枚举探测）
    assert forbidden.status_code == 404

    submitted = client.post(f"/api/v1/tasks/{task_ref}/submit", json={"comment": "提交审批"}, headers=admin)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "SUBMITTED"

    denied_approve = client.post(f"/api/v1/tasks/{task_ref}/approve", json={}, headers=auth_headers(operator))
    assert denied_approve.status_code == 403

    approved = client.post(f"/api/v1/tasks/{task_ref}/approve", json={"comment": "同意执行"}, headers=admin)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_by"] == superuser.id

    executed = client.post(f"/api/v1/tasks/{task_ref}/execute", headers=admin)
    assert executed.status_code == 200, executed.text
    executed_body = executed.json()
    assert executed_body["execution"]["status"] == "executed"
    assert executed_body["task"]["status"] == "EXECUTED"

    status_body = client.get(f"/api/v1/tasks/{task_ref}/status", headers=admin).json()
    assert status_body["status"] == "EXECUTED"
    assert status_body["latest_execution"]["status"] == "executed"
    assert status_body["evidence_count"] == 2
    timeline_statuses = [event["status"] for event in status_body["timeline"]]
    for expected in ("PLANNED", "SUBMITTED", "APPROVED", "ATTEMPTED", "EXECUTED"):
        assert expected in timeline_statuses

    result_body = client.get(f"/api/v1/tasks/{task_ref}/result", headers=admin).json()
    assert result_body["executed"] is True
    assert len(result_body["evidence"]) == 2

    evidence_list = client.get(f"/api/v1/tasks/{task_ref}/evidence", headers=admin).json()
    assert len(evidence_list) == 2

    for item in evidence_list:
        assert item["hash_verification_status"] == "verified"
        verify_body = client.get(f"/api/v1/evidence/{item['evidence_id']}/verify", headers=admin).json()
        assert verify_body["read_only"] is True
        assert verify_body["verification"]["match"] is True

        download = client.get(f"/api/v1/evidence/{item['evidence_id']}/download", headers=admin)
        assert download.status_code == 200
        assert hashlib.sha256(download.content).hexdigest() == item["original_hash_at_capture"]

    events = client.get("/api/v1/events", params={"task_id": task["task_id"]}, headers=admin).json()
    assert len(events) >= 5

    evaluations = client.get(f"/api/v1/tasks/{task_ref}/policy-evaluations", headers=admin).json()
    stages = {evaluation["stage"] for evaluation in evaluations}
    assert {"create", "submit", "approve", "execute"} <= stages

    approvals = client.get(f"/api/v1/tasks/{task_ref}/approvals", headers=admin).json()
    assert [item["action"] for item in approvals] == ["submitted", "approved"]

    executions = client.get(f"/api/v1/tasks/{task_ref}/executions", headers=admin).json()
    assert len(executions) == 1
    assert executions[0]["attempt_number"] == 1


def test_invalid_state_transitions_edit_rules_pause_resume_cancel(client, superuser, operator, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"])
    target = _register_target(client, admin, env["id"], http_target)
    _check_env(client, admin, env["id"])
    task = _create_task(client, admin, project["id"], env["id"], target["target_id"]).json()
    ref = task["id"]

    # 未提交不能批准 / 执行 / 暂停
    assert client.post(f"/api/v1/tasks/{ref}/approve", json={}, headers=admin).status_code == 409
    assert client.post(f"/api/v1/tasks/{ref}/execute", headers=admin).status_code == 409
    assert client.post(f"/api/v1/tasks/{ref}/pause", json={}, headers=admin).status_code == 409

    # PLANNED 可编辑
    edited = client.put(f"/api/v1/tasks/{ref}", json={"name": "改名后的任务", "priority": 8}, headers=admin)
    assert edited.status_code == 200, edited.text
    assert edited.json()["name"] == "改名后的任务"

    assert client.post(f"/api/v1/tasks/{ref}/submit", json={}, headers=admin).status_code == 200
    # SUBMITTED 不可编辑 / 不可重复提交 / 不可直接执行
    assert client.put(f"/api/v1/tasks/{ref}", json={"name": "x"}, headers=admin).status_code == 409
    assert client.post(f"/api/v1/tasks/{ref}/submit", json={}, headers=admin).status_code == 409
    assert client.post(f"/api/v1/tasks/{ref}/execute", headers=admin).status_code == 409

    assert client.post(f"/api/v1/tasks/{ref}/approve", json={}, headers=admin).status_code == 200
    paused = client.post(f"/api/v1/tasks/{ref}/pause", json={"comment": "暂停"}, headers=admin)
    assert paused.status_code == 200 and paused.json()["status"] == "PAUSED"
    assert client.post(f"/api/v1/tasks/{ref}/execute", headers=admin).status_code == 409
    resumed = client.post(f"/api/v1/tasks/{ref}/resume", json={}, headers=admin)
    assert resumed.status_code == 200 and resumed.json()["status"] == "APPROVED"
    cancelled = client.post(f"/api/v1/tasks/{ref}/cancel", json={"comment": "取消"}, headers=admin)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    assert client.post(f"/api/v1/tasks/{ref}/execute", headers=admin).status_code == 409

    # 拒绝流程
    task2 = _create_task(client, admin, project["id"], env["id"], target["target_id"]).json()
    ref2 = task2["id"]
    assert client.post(f"/api/v1/tasks/{ref2}/submit", json={}, headers=admin).status_code == 200
    denied = client.post(f"/api/v1/tasks/{ref2}/reject", json={"comment": "无"}, headers=auth_headers(operator))
    assert denied.status_code == 403
    rejected = client.post(f"/api/v1/tasks/{ref2}/reject", json={"comment": "范围不足"}, headers=admin)
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["reject_reason"] == "范围不足"


def test_registered_but_unchecked_environment_blocks_task_creation(client, superuser, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"])
    target = _register_target(client, admin, env["id"], http_target)

    resp = _create_task(client, admin, project["id"], env["id"], target["target_id"])
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert any("environment_active" in reason for reason in detail["policy"]["reasons"])
    tasks = client.get("/api/v1/tasks", params={"campaign_id": project["id"]}, headers=admin).json()
    assert tasks == []


def test_task_creation_denied_without_project_authorization(client, superuser, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin, with_authorization=False)
    env = _create_env(client, admin, project["id"])
    target = _register_target(client, admin, env["id"], http_target)
    assert _check_env(client, admin, env["id"])["check"]["status"] == "passed"

    resp = _create_task(client, admin, project["id"], env["id"], target["target_id"])
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert any("project_authorization" in reason for reason in detail["policy"]["reasons"])


def test_environment_change_resets_verification(client, superuser, http_target):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"])
    _register_target(client, admin, env["id"], http_target)
    assert _check_env(client, admin, env["id"])["environment"]["isolation_verified"] is True

    updated = client.put(
        f"/api/v1/environments/{env['id']}", json={"network_cidr": "192.168.50.0/24"}, headers=admin
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["isolation_verified"] is False
    assert body["status"] == "pending_check"