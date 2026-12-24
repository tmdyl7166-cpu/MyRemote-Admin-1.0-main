"""场景执行条件 vs 本机隔离环境（local）判定测试

规则：场景要求容器/隔离网络/VM 时，本机环境只有在"隔离验证已通过 + 网段为回环
+ 隔离证据来自 local-restricted 节点"三条同时成立时才被视作等价隔离环境；
其余情况一律判定不匹配，避免用 env_type=local 绕过隔离要求。
"""

from datetime import datetime, timezone

from backend.services.environment_service import is_loopback_network
from backend.services.policy_engine import _local_isolated_equivalent, _scenario_conditions_check
from backend.tests.factories import get_scenario, make_environment, make_project, make_target


def _make_local_env(db, owner, *, evidence_passed=True, node="local-restricted", cidr="127.0.0.0/8"):
    project = make_project(db, owner)
    env = make_environment(
        db,
        project,
        owner,
        env_type="local",
        network_cidr=cidr,
        config={"execution_node": node},
    )
    env.isolation_verified = True
    env.isolation_evidence = {
        "passed": evidence_passed,
        "execution_node": node,
        "network_cidr": cidr,
        "isolation_level": env.isolation_level,
        "loopback_only_scope": is_loopback_network(cidr),
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    db.add(env)
    db.commit()
    db.refresh(env)
    return env


def test_local_isolated_env_satisfies_container_scenario(db, superuser):
    env = _make_local_env(db, superuser)
    target = make_target(db, env, superuser, port=8000)
    scenario = get_scenario(db, "SCN-WEB-001")
    assert _local_isolated_equivalent(env) is True
    check = _scenario_conditions_check(scenario, env, target)
    assert check.passed is True, check.detail


def test_local_env_without_isolation_evidence_still_rejected(db, superuser):
    env = _make_local_env(db, superuser, evidence_passed=False)
    target = make_target(db, env, superuser, port=8000)
    scenario = get_scenario(db, "SCN-WEB-001")
    check = _scenario_conditions_check(scenario, env, target)
    assert check.passed is False
    assert "环境类型 local 不在场景要求" in check.detail


def test_local_env_with_private_cidr_still_rejected(db, superuser):
    env = _make_local_env(db, superuser, cidr="192.168.1.0/24")
    target = make_target(db, env, superuser, port=8000, address="192.168.1.10")
    scenario = get_scenario(db, "SCN-WEB-001")
    check = _scenario_conditions_check(scenario, env, target)
    assert check.passed is False
    assert "环境类型 local 不在场景要求" in check.detail


def test_local_env_with_docker_node_not_treated_as_local_isolated(db, superuser):
    env = _make_local_env(db, superuser, node="docker")
    target = make_target(db, env, superuser, port=8000)
    scenario = get_scenario(db, "SCN-WEB-001")
    assert _local_isolated_equivalent(env) is False
    check = _scenario_conditions_check(scenario, env, target)
    assert check.passed is False
