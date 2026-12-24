"""Policy Engine 各分支测试"""

from sqlalchemy import select

from backend.db.models import PolicyEvaluations
from backend.services.policy_engine import evaluate_task_policy
from backend.tests.factories import (
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_target,
    make_task,
    utcnow,
)


def _setup(db, owner, http_target, *, project_kwargs=None, env_kwargs=None, task_kwargs=None):
    project = make_project(db, owner, **(project_kwargs or {}))
    env = make_environment(db, project, owner, **(env_kwargs or {}))
    target = make_target(db, env, owner, port=http_target["port"])
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    task = make_task(db, project, env, scenario, tool, target, owner, **(task_kwargs or {}))
    return project, env, target, scenario, tool, task


def _failed_names(result):
    return {c.name for c in result.checks if not c.passed}


def test_create_allowed_with_manual_approval_required_and_evaluation_persisted(db, superuser, http_target):
    project, env, target, scenario, tool, task = _setup(db, superuser, http_target)

    result = evaluate_task_policy(db, superuser, task, "create")
    db.commit()

    assert result.allowed is True
    assert result.decision == "requires_approval"
    assert result.requires_approval is True
    assert _failed_names(result) == set()

    evaluations = db.scalars(
        select(PolicyEvaluations).where(PolicyEvaluations.task_id == task.task_id)
    ).all()
    assert len(evaluations) == 1
    assert evaluations[0].stage == "create"
    assert evaluations[0].decision == "requires_approval"
    assert evaluations[0].evaluated_by == superuser.id


def test_project_without_authorization_is_denied(db, superuser, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target, project_kwargs={"authorized": False})
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "project_authorization" in _failed_names(result)


def test_expired_project_authorization_is_denied(db, superuser, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target, project_kwargs={"expires_at": "2000-01-01"})
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "project_authorization" in _failed_names(result)


def test_environment_without_isolation_verification_is_denied(db, superuser, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target, env_kwargs={"verified": False})
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "environment_active" in _failed_names(result)


def test_environment_without_authorization_is_denied(db, superuser, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target, env_kwargs={"authorization_status": "pending"})
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "environment_authorization" in _failed_names(result)


def test_unregistered_target_is_denied(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    target = make_target(db, env, superuser, port=http_target["port"])
    task = make_task(
        db, project, env, get_scenario(db, "SCN-WEB-001"), get_tool(db, "web_security_runner"), target, superuser
    )
    task.target = "TGT-NOT-REGISTERED"
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "target_registered" in _failed_names(result)


def test_tool_not_allowed_by_scenario_is_denied(db, superuser, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    target = make_target(db, env, superuser, port=http_target["port"])
    task = make_task(
        db, project, env, get_scenario(db, "SCN-WEB-001"), get_tool(db, "authz_runner"), target, superuser
    )
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "tool_allowed_by_scenario" in _failed_names(result)


def test_scenario_conditions_mismatch_is_denied(db, superuser, http_target):
    # 场景要求 container/isolated_network/vm，local 环境不匹配
    _, _, _, _, _, task = _setup(db, superuser, http_target, env_kwargs={"env_type": "local"})
    result = evaluate_task_policy(db, superuser, task, "create")
    assert result.allowed is False
    assert "scenario_conditions" in _failed_names(result)


def test_other_user_without_project_permission_is_denied(db, superuser, operator, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target)
    result = evaluate_task_policy(db, operator, task, "create")
    assert result.allowed is False
    assert "user_permission" in _failed_names(result)


def test_approve_requires_superuser(db, superuser, operator, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target)
    denied = evaluate_task_policy(db, operator, task, "approve")
    assert denied.allowed is False
    assert "user_permission" in _failed_names(denied)

    allowed = evaluate_task_policy(db, superuser, task, "approve")
    assert allowed.allowed is True
    assert allowed.decision == "allow"


def test_execute_requires_manual_approval_record(db, superuser, http_target):
    _, _, _, _, _, task = _setup(db, superuser, http_target, task_kwargs={"approved": False})
    denied = evaluate_task_policy(db, superuser, task, "execute")
    assert denied.allowed is False
    assert "manual_approval" in _failed_names(denied)

    task.approved_by = superuser.id
    task.approved_at = utcnow()
    allowed = evaluate_task_policy(db, superuser, task, "execute")
    assert allowed.allowed is True
    assert allowed.decision == "allow"


def test_submit_stage_requires_execution_isolation(db, superuser, http_target):
    _, env, _, _, _, task = _setup(db, superuser, http_target)
    assert evaluate_task_policy(db, superuser, task, "submit").allowed is True

    env.isolation_verified = False
    result = evaluate_task_policy(db, superuser, task, "submit")
    assert result.allowed is False
    assert "execution_isolation" in _failed_names(result)


def test_target_dns_pinned_detects_missing_pin_and_drift(db, superuser, http_target):
    _, _, target, _, _, task = _setup(db, superuser, http_target)
    baseline = evaluate_task_policy(db, superuser, task, "create")
    assert baseline.allowed is True
    assert "target_dns_pinned" not in _failed_names(baseline)

    target.verified_ips = None
    unpinned = evaluate_task_policy(db, superuser, task, "create")
    assert unpinned.allowed is False
    assert "target_dns_pinned" in _failed_names(unpinned)

    target.verified_ips = ["10.9.9.9"]
    drifted = evaluate_task_policy(db, superuser, task, "create")
    assert drifted.allowed is False
    assert "target_dns_pinned" in _failed_names(drifted)

    target.verified_ips = ["127.0.0.1"]
    restored = evaluate_task_policy(db, superuser, task, "create")
    assert restored.allowed is True
    assert "target_dns_pinned" not in _failed_names(restored)


def test_execution_isolation_requires_evidence_dict_and_matching_node(db, superuser, http_target):
    _, env, _, _, _, task = _setup(db, superuser, http_target, task_kwargs={"approved": True})
    assert evaluate_task_policy(db, superuser, task, "execute").allowed is True

    # isolation_verified=True 但缺少证据字典 → 拒绝
    env.isolation_evidence = None
    missing = evaluate_task_policy(db, superuser, task, "execute")
    assert missing.allowed is False
    assert "execution_isolation" in _failed_names(missing)
    detail = {c.name: c.detail for c in missing.checks}["execution_isolation"]
    assert "证据" in detail

    # 证据存在但 passed 非 True → 拒绝
    env.isolation_evidence = {"passed": False, "execution_node": "local-restricted"}
    not_passed = evaluate_task_policy(db, superuser, task, "execute")
    assert not_passed.allowed is False
    assert "execution_isolation" in _failed_names(not_passed)

    # 证据 passed=True 但 isolation_verified 被重置 → 拒绝
    env.isolation_evidence = {"passed": True, "execution_node": "local-restricted"}
    env.isolation_verified = False
    not_verified = evaluate_task_policy(db, superuser, task, "execute")
    assert not_verified.allowed is False
    assert "execution_isolation" in _failed_names(not_verified)

    # 证据通过但执行节点与当前配置不一致 → 拒绝
    env.isolation_verified = True
    env.config = {"execution_node": "docker"}
    mismatch = evaluate_task_policy(db, superuser, task, "execute")
    assert mismatch.allowed is False
    assert "execution_isolation" in _failed_names(mismatch)
    detail = {c.name: c.detail for c in mismatch.checks}["execution_isolation"]
    assert "执行节点" in detail or "Docker" in detail


def test_tool_environment_requirements_check_enforced(db, superuser, http_target):
    _, env, target, _, tool, task = _setup(db, superuser, http_target)
    baseline = evaluate_task_policy(db, superuser, task, "create")
    assert "tool_environment_requirements" not in _failed_names(baseline)

    # 目标类型不满足工具声明 → 拒绝
    target.target_type = "auth_service"
    wrong_target = evaluate_task_policy(db, superuser, task, "create")
    assert wrong_target.allowed is False
    assert "tool_environment_requirements" in _failed_names(wrong_target)
    target.target_type = "web_service"

    # 隔离级别不满足工具声明 → 拒绝
    original_req = dict(tool.environment_requirements or {})
    tool.environment_requirements = {**original_req, "isolation_levels": ["isolated"]}
    wrong_level = evaluate_task_policy(db, superuser, task, "create")
    assert wrong_level.allowed is False
    assert "tool_environment_requirements" in _failed_names(wrong_level)

    # 工具要求隔离校验但环境未验证 → 拒绝
    tool.environment_requirements = {"requires_isolation_verified": True}
    env.isolation_verified = False
    unverified = evaluate_task_policy(db, superuser, task, "create")
    assert unverified.allowed is False
    assert "tool_environment_requirements" in _failed_names(unverified)
    assert "environment_active" in _failed_names(unverified)
