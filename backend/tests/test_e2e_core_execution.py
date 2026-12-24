"""Phase 1.2 攻击侧核心执行链端到端测试（三执行器全链路 + 失败矩阵）"""

import hashlib
import uuid

import pytest

from backend.db.models import TaskExecutions
from backend.tests.conftest import TEST_ACCOUNT
from backend.tests.factories import auth_headers

RUNNERS = [
    pytest.param(
        {
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target_type": "web_service",
            "env_config": {"execution_node": "local-restricted"},
            "evidence_types": {"raw_http_response", "web_security_findings"},
        },
        id="web_security_runner",
    ),
    pytest.param(
        {
            "scenario_id": "SCN-AUTHZ-001",
            "tool_id": "authz_runner",
            "target_type": "auth_service",
            "env_config": {
                "execution_node": "local-restricted",
                "test_accounts": [TEST_ACCOUNT],
            },
            "evidence_types": {"auth_verification"},
        },
        id="authz_runner",
    ),
    pytest.param(
        {
            "scenario_id": "SCN-DATA-001",
            "tool_id": "data_integrity_runner",
            "target_type": "receiver_endpoint",
            "env_config": {"execution_node": "local-restricted"},
            "evidence_types": {"transfer_record", "test_artifact"},
        },
        id="data_integrity_runner",
    ),
]


def _create_project(client, headers):
    code = f"E2E-{uuid.uuid4().hex[:8].upper()}"
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"E2E 项目 {code}",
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
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_env(client, headers, project_id, config):
    resp = client.post(
        "/api/v1/environments",
        json={
            "name": "E2E 隔离环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project_id,
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "E2E-ENV-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": config,
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _register_target(client, headers, env_id, http_target, target_type):
    resp = client.post(
        f"/api/v1/environments/{env_id}/targets",
        json={
            "name": "E2E 本地测试目标",
            "target_type": target_type,
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_task(client, headers, project_id, env_id, target_id, case):
    return client.post(
        "/api/v1/tasks",
        json={
            "name": "E2E 测试任务",
            "description": "核心执行链端到端验证",
            "campaign_id": project_id,
            "environment_id": env_id,
            "scenario_id": case["scenario_id"],
            "tool_id": case["tool_id"],
            "target": target_id,
            "priority": 5,
        },
        headers=headers,
    )


@pytest.mark.parametrize("case", RUNNERS)
def test_full_execution_chain_per_runner(client, superuser, http_target, case):
    admin = auth_headers(superuser)
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"], case["env_config"])
    assert env["isolation_verified"] is False
    assert env["isolation_evidence"] is None
    target = _register_target(client, admin, env["id"], http_target, case["target_type"])
    assert target["verified_ips"] == []

    # 1) 未通过环境检查 → 创建任务被策略拒绝，且不产生任务记录
    denied = _create_task(client, admin, project["id"], env["id"], target["target_id"], case)
    assert denied.status_code == 403, denied.text
    policy_detail = denied.json()["detail"]["policy"]
    assert policy_detail["decision"] == "deny"
    assert any("environment_active" in reason for reason in policy_detail["reasons"])

    # 2) 环境检查 → 产出隔离证据并固定目标 IP
    checked = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert checked.status_code == 200, checked.text
    env_body = checked.json()["environment"]
    assert checked.json()["check"]["status"] == "passed"
    assert env_body["status"] == "active"
    assert env_body["isolation_evidence"]["passed"] is True
    assert env_body["targets"][0]["verified_ips"] == ["127.0.0.1"]

    # 3) 创建任务 → 策略要求人工审批
    created = _create_task(client, admin, project["id"], env["id"], target["target_id"], case)
    assert created.status_code == 201, created.text
    task = created.json()
    ref = task["id"]
    assert task["status"] == "PLANNED"
    assert task["policy"]["decision"] == "requires_approval"
    assert task["policy"]["requires_approval"] is True
    check_names = {c["name"] for c in task["policy"]["checks"]}
    assert {"environment_active", "target_dns_pinned", "tool_environment_requirements"} <= check_names

    # 4) 提交 → 批准 → 执行
    assert client.post(f"/api/v1/tasks/{ref}/submit", json={"comment": "提交"}, headers=admin).status_code == 200
    approved = client.post(f"/api/v1/tasks/{ref}/approve", json={"comment": "同意"}, headers=admin)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"

    executed = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert executed.status_code == 200, executed.text
    execution = executed.json()["execution"]
    assert execution["status"] == "executed", execution.get("error")
    assert executed.json()["task"]["status"] == "EXECUTED"
    assert execution["runner_key"] == case["tool_id"]
    assert execution["output"]["requests_sent"] >= 1
    isolation = execution["output"]["isolation"]
    assert isolation["execution_node"] == "local-restricted"
    assert isolation["target_verified_ips"] == ["127.0.0.1"]
    assert isolation["isolation_verified_at"] is not None

    # 5) 执行记录 / 时间线
    status_body = client.get(f"/api/v1/tasks/{ref}/status", headers=admin).json()
    assert status_body["status"] == "EXECUTED"
    assert status_body["latest_execution"]["execution_id"] == execution["execution_id"]
    timeline_statuses = [event["status"] for event in status_body["timeline"]]
    for expected in ("PLANNED", "SUBMITTED", "APPROVED", "ATTEMPTED", "EXECUTED"):
        assert expected in timeline_statuses

    executions = client.get(f"/api/v1/tasks/{ref}/executions", headers=admin).json()
    assert len(executions) == 1
    assert executions[0]["attempt_number"] == 1

    # 6) 证据：关联 execution_id、哈希校验、下载复核、独立 verify
    evidence_list = client.get(f"/api/v1/tasks/{ref}/evidence", headers=admin).json()
    assert {item["data_type"] for item in evidence_list} == case["evidence_types"]
    for item in evidence_list:
        assert item["execution_id"] == execution["execution_id"]
        assert item["hash_verification_status"] == "verified"
        verify_body = client.get(f"/api/v1/evidence/{item['evidence_id']}/verify", headers=admin).json()
        assert verify_body["read_only"] is True
        assert verify_body["verification"]["match"] is True
        download = client.get(f"/api/v1/evidence/{item['evidence_id']}/download", headers=admin)
        assert download.status_code == 200
        assert hashlib.sha256(download.content).hexdigest() == item["original_hash_at_capture"]

    # 7) 事件载荷包含隔离证据与固定 IP
    events = client.get("/api/v1/events", params={"task_id": task["task_id"]}, headers=admin).json()
    completed = [e for e in events if e["event_type"] == "execution_completed"]
    assert len(completed) == 1
    payload = completed[0]["payload"]
    assert payload["execution_id"] == execution["execution_id"]
    assert payload["isolation_evidence_passed"] is True
    assert payload["target_verified_ips"] == ["127.0.0.1"]
    assert sorted(payload["evidence_ids"]) == sorted(item["evidence_id"] for item in evidence_list)

    # 8) 策略评估覆盖四个阶段，执行阶段包含新增检查项
    evaluations = client.get(f"/api/v1/tasks/{ref}/policy-evaluations", headers=admin).json()
    by_stage = {evaluation["stage"]: evaluation for evaluation in evaluations}
    assert {"create", "submit", "approve", "execute"} <= set(by_stage)
    execute_checks = {c["name"] for c in by_stage["execute"]["checks"]}
    assert {"target_dns_pinned", "tool_environment_requirements", "execution_isolation"} <= execute_checks


def _execution_count(db, task_ref: str) -> int:
    """结束当前只读事务快照后重新统计执行记录（task_executions.task_id 存任务内部主键）。"""
    db.rollback()
    return db.query(TaskExecutions).filter(TaskExecutions.task_id == task_ref).count()


def test_failure_matrix_env_pinning_target_and_recovery(client, superuser, db, http_target):
    from backend.db.models import EnvironmentTargets

    admin = auth_headers(superuser)
    case = RUNNERS[0].values[0]
    project = _create_project(client, admin)
    env = _create_env(client, admin, project["id"], case["env_config"])
    target = _register_target(client, admin, env["id"], http_target, case["target_type"])

    # 场景 A：环境未检查 → 创建任务被拒（403），无任务落库
    denied = _create_task(client, admin, project["id"], env["id"], target["target_id"], case)
    assert denied.status_code == 403
    assert any("environment_active" in r for r in denied.json()["detail"]["policy"]["reasons"])
    listed = client.get(
        "/api/v1/tasks", params={"campaign_id": project["campaign_id"]}, headers=admin
    ).json()
    assert listed == []

    # 正常走完检查 → 创建 → 提交 → 批准
    assert client.post(f"/api/v1/environments/{env['id']}/check", headers=admin).status_code == 200
    task = _create_task(client, admin, project["id"], env["id"], target["target_id"], case).json()
    ref = task["id"]
    assert client.post(f"/api/v1/tasks/{ref}/submit", json={}, headers=admin).status_code == 200
    assert client.post(f"/api/v1/tasks/{ref}/approve", json={}, headers=admin).status_code == 200

    # 场景 B：批准后修改环境隔离配置 → 证据被清除 → 执行被拒（403），无执行记录
    edited = client.put(f"/api/v1/environments/{env['id']}", json={"isolation_level": "isolated"}, headers=admin)
    assert edited.status_code == 200
    assert edited.json()["isolation_evidence"] is None
    denied_exec = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert denied_exec.status_code == 403, denied_exec.text
    reasons = denied_exec.json()["detail"]["policy"]["reasons"]
    assert any("environment_active" in r for r in reasons)
    assert any("execution_isolation" in r for r in reasons)
    assert _execution_count(db, task["id"]) == 0
    assert client.get(f"/api/v1/tasks/{ref}", headers=admin).json()["status"] == "APPROVED"

    # 恢复：重新检查通过并再次固定目标地址
    recheck = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin)
    assert recheck.status_code == 200
    assert recheck.json()["environment"]["targets"][0]["verified_ips"] == ["127.0.0.1"]

    target_row = db.query(EnvironmentTargets).filter(EnvironmentTargets.target_id == target["target_id"]).one()
    original_ips = list(target_row.verified_ips)

    # 场景 C：目标固定解析地址漂移 → 执行被拒（403）
    target_row.verified_ips = ["10.9.9.9"]
    db.commit()
    drift = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert drift.status_code == 403, drift.text
    assert any("target_dns_pinned" in r for r in drift.json()["detail"]["policy"]["reasons"])
    assert _execution_count(db, task["id"]) == 0
    target_row.verified_ips = original_ips
    db.commit()

    # 场景 D：目标停用 → 执行被拒（403）
    target_row.enabled = False
    db.commit()
    disabled = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert disabled.status_code == 403
    assert any("target_registered" in r for r in disabled.json()["detail"]["policy"]["reasons"])
    target_row.enabled = True
    db.commit()

    # 场景 E：恢复后执行成功，且仅产生一次执行
    ok = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert ok.status_code == 200, ok.text
    assert ok.json()["execution"]["status"] == "executed"
    assert _execution_count(db, task["id"]) == 1

    # 场景 F：已执行任务不能重复执行（409）
    again = client.post(f"/api/v1/tasks/{ref}/execute", headers=admin)
    assert again.status_code == 409
