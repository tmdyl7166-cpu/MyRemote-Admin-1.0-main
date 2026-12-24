"""测试环境范围校验与真实检查测试"""

import pytest

from backend.services.environment_service import (
    check_target_in_scope,
    extract_host,
    run_environment_check,
    target_base_url,
    validate_network_cidr,
)
from backend.tests.factories import make_environment, make_project, make_target


@pytest.mark.parametrize("cidr", ["10.0.0.0/8", "172.16.0.0/12", "192.168.1.0/24", "127.0.0.0/8"])
def test_validate_network_cidr_allows_private_and_loopback(cidr):
    ok, _ = validate_network_cidr(cidr)
    assert ok is True


@pytest.mark.parametrize("cidr", ["8.8.8.0/24", "0.0.0.0/0", "172.32.0.0/16", "192.169.0.0/16", "not-a-cidr", ""])
def test_validate_network_cidr_rejects_public_and_invalid(cidr):
    ok, _ = validate_network_cidr(cidr)
    assert ok is False


def test_extract_host_and_target_base_url():
    assert extract_host("http://127.0.0.1:8080/app") == "127.0.0.1"
    assert extract_host("10.1.2.3") == "10.1.2.3"
    assert extract_host("") is None

    class _T:
        address = "10.1.2.3"
        protocol = "http"
        port = 8080
        path = "app"

    assert target_base_url(_T()) == "http://10.1.2.3:8080/app"


def test_target_outside_environment_cidr_is_rejected(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, network_cidr="10.0.0.0/8", verified=False)
    target = make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])
    in_scope, detail, _ = check_target_in_scope(target, env.network_cidr)
    assert in_scope is False
    assert "不在允许网段" in detail


def test_registered_environment_is_not_isolated_until_real_check_passes(db, superuser):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False)
    assert env.status == "pending_check"
    assert env.isolation_verified is False

    # 登记目标指向不可达端口（127.0.0.1:1 拒绝连接）
    make_target(db, env, superuser, address="127.0.0.1", port=1)
    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)

    assert check.status == "failed"
    assert env.status == "check_failed"
    assert env.isolation_verified is False
    assert env.last_check_status == "failed"


def test_environment_check_passes_against_reachable_local_target(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False)
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)

    assert check.status == "passed"
    assert env.status == "active"
    assert env.isolation_verified is True
    assert env.last_check_status == "passed"
    checks_by_name = {c["name"]: c for c in check.checks}
    assert checks_by_name["targets_reachable"]["passed"] is True
    assert checks_by_name["targets_in_network_scope"]["passed"] is True


def test_environment_check_fails_without_authorization(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=False, authorization_status="pending")
    make_target(db, env, superuser, address="127.0.0.1", port=http_target["port"])

    check = run_environment_check(db, env, superuser)
    db.commit()
    db.refresh(env)

    assert check.status == "failed"
    assert env.status == "check_failed"
    assert env.isolation_verified is False
