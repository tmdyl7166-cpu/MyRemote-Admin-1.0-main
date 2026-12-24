"""环境隔离验证证据、目标解析地址固定与失效重置测试"""

import pytest

from backend.services.environment_service import (
    check_target_pinning,
    is_loopback_network,
    run_environment_check,
)
from backend.tests.factories import (
    auth_headers,
    make_environment,
    make_project,
    make_target,
)

EXPECTED_CHECKS = {
    "environment_authorization",
    "isolation_level",
    "environment_type",
    "network_cidr",
    "targets_registered",
    "targets_dns_resolution",
    "targets_in_network_scope",
    "targets_reachable",
    "isolation_verification",
}


def _checks_by_name(check):
    return {c["name"]: c for c in check.checks}


def test_environment_check_emits_all_checks_and_pins_resolved_ips(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False)
    target = make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    assert target.verified_ips is None and target.verified_at is None

    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)
    db.refresh(target)

    assert check.status == "passed"
    assert {c["name"] for c in check.checks} == EXPECTED_CHECKS
    assert all(c["passed"] for c in check.checks), check.checks

    assert env.status == "active"
    assert env.isolation_verified is True
    assert env.isolation_verified_at is not None
    assert env.isolation_evidence["passed"] is True
    assert env.isolation_evidence["isolation_passed"] is True
    assert env.isolation_evidence["checks_passed"] is True
    assert env.isolation_evidence["execution_node"] == "local-restricted"
    assert env.isolation_evidence["loopback_only_scope"] is True
    assert env.isolation_evidence["pinned_targets"] == [
        {"target_id": target.target_id, "resolved_ips": ["127.0.0.1"]}
    ]

    assert target.verified_ips == ["127.0.0.1"]
    assert target.verified_at is not None
    pinned_ok, pinned_detail, ips = check_target_pinning(target, env.network_cidr)
    assert pinned_ok is True and ips == ["127.0.0.1"]


def test_failed_recheck_clears_previous_evidence_and_pinning(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False)
    target = make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    assert run_environment_check(db, env, superuser).status == "passed"
    db.commit()
    db.refresh(target)
    assert target.verified_ips == ["127.0.0.1"]

    # 目标端口改为不可达后重新检查：旧证据与固定地址必须被清除
    target.port = 1
    db.commit()
    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)
    db.refresh(target)

    assert check.status == "failed"
    assert env.status == "check_failed"
    assert env.isolation_verified is False
    assert env.isolation_verified_at is None
    assert env.isolation_evidence["passed"] is False
    # 隔离本身仍为回环（isolation_passed=True），但整体检查未通过
    assert env.isolation_evidence["isolation_passed"] is True
    assert env.isolation_evidence["checks_passed"] is False
    assert target.verified_ips is None
    assert target.verified_at is None
    assert _checks_by_name(check)["targets_reachable"]["passed"] is False


def test_local_restricted_requires_loopback_scope(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, network_cidr="10.0.0.0/8", verified=False)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)

    by_name = _checks_by_name(check)
    assert check.status == "failed"
    assert by_name["targets_in_network_scope"]["passed"] is False
    assert by_name["isolation_verification"]["passed"] is False
    assert "回环" in by_name["isolation_verification"]["detail"]
    assert env.isolation_verified is False
    assert env.isolation_evidence["passed"] is False
    assert env.isolation_evidence["loopback_only_scope"] is False


def test_docker_node_requires_enabled_isolated_execution(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(
        db, project, superuser, verified=False, config={"execution_node": "docker"}
    )
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)

    by_name = _checks_by_name(check)
    assert check.status == "failed"
    assert by_name["isolation_verification"]["passed"] is False
    assert "ENABLE_ISOLATED_EXECUTION" in by_name["isolation_verification"]["detail"]
    assert env.isolation_evidence["docker_enabled"] is False
    assert env.isolation_verified is False


@pytest.mark.parametrize(
    "cidr,expected",
    [("127.0.0.0/8", True), ("127.0.0.1/32", True), ("10.0.0.0/8", False), ("0.0.0.0/0", False), ("", False), (None, False)],
)
def test_is_loopback_network(cidr, expected):
    assert is_loopback_network(cidr) is expected


def test_check_target_pinning_detects_unpinned_and_drift(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False)
    target = make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    ok, detail, _ = check_target_pinning(target, env.network_cidr)
    assert ok is False and "未" in detail

    target.verified_ips = ["10.9.9.9"]
    ok, detail, _ = check_target_pinning(target, env.network_cidr)
    assert ok is False
    assert "10.9.9.9" in detail and "127.0.0.1" in detail

    target.verified_ips = ["127.0.0.1"]
    ok, detail, _ = check_target_pinning(target, env.network_cidr)
    assert ok is True


def _api_env_setup(client, headers, http_target):
    import uuid

    code = f"ISO-{uuid.uuid4().hex[:8].upper()}"
    project = client.post(
        "/api/v1/projects",
        json={
            "name": f"隔离证据项目 {code}",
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
    env = client.post(
        "/api/v1/environments",
        json={
            "name": "隔离证据环境",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project.json()["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "pytest",
            "authorization_reference": "ENV-ISO-AUTH",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=headers,
    )
    assert env.status_code == 201, env.text
    env_id = env.json()["id"]
    target = client.post(
        f"/api/v1/environments/{env_id}/targets",
        json={
            "name": "隔离证据目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=headers,
    )
    assert target.status_code == 201, target.text
    return env_id, target.json()


def test_environment_api_exposes_and_clears_isolation_evidence(client, superuser, http_target):
    admin = auth_headers(superuser)
    env_id, target = _api_env_setup(client, admin, http_target)

    checked = client.post(f"/api/v1/environments/{env_id}/check", headers=admin)
    assert checked.status_code == 200, checked.text
    body = checked.json()["environment"]
    assert body["isolation_verified"] is True
    assert body["isolation_evidence"]["passed"] is True
    assert body["isolation_verified_at"] is not None
    assert body["targets"][0]["verified_ips"] == ["127.0.0.1"]
    assert body["targets"][0]["verified_at"] is not None
    check_names = {c["name"] for c in checked.json()["check"]["checks"]}
    assert check_names == EXPECTED_CHECKS

    # 修改隔离级别 → 清除证据与固定地址
    edited = client.put(
        f"/api/v1/environments/{env_id}", json={"isolation_level": "isolated"}, headers=admin
    )
    assert edited.status_code == 200, edited.text
    edited_body = edited.json()
    assert edited_body["isolation_verified"] is False
    assert edited_body["isolation_evidence"] is None
    assert edited_body["isolation_verified_at"] is None
    assert edited_body["status"] == "pending_check"
    assert edited_body["targets"][0]["verified_ips"] == []
    assert edited_body["targets"][0]["verified_at"] is None

    # 重新检查通过并再次固定
    recheck = client.post(f"/api/v1/environments/{env_id}/check", headers=admin)
    assert recheck.status_code == 200, recheck.text
    assert recheck.json()["environment"]["targets"][0]["verified_ips"] == ["127.0.0.1"]

    # 新登记目标 → 再次重置全部目标的固定地址
    added = client.post(
        f"/api/v1/environments/{env_id}/targets",
        json={
            "name": "第二个目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": http_target["port"],
            "protocol": "http",
        },
        headers=admin,
    )
    assert added.status_code == 201, added.text
    after_add = client.get(f"/api/v1/environments/{env_id}", headers=admin).json()
    assert after_add["isolation_verified"] is False
    assert after_add["isolation_evidence"] is None
    assert all(t["verified_ips"] == [] for t in after_add["targets"])

    # 停用环境同样清除证据
    client.post(f"/api/v1/environments/{env_id}/check", headers=admin)
    disabled = client.post(f"/api/v1/environments/{env_id}/disable", headers=admin)
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["isolation_evidence"] is None
    assert disabled.json()["isolation_verified"] is False
    assert all(t["verified_ips"] == [] for t in disabled.json()["targets"])

    # 已停用环境不能执行检查
    blocked_check = client.post(f"/api/v1/environments/{env_id}/check", headers=admin)
    assert blocked_check.status_code == 409
