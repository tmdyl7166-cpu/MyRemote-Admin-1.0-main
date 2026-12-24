"""Authz Runner 测试：合成测试账号、受限请求预算与证据哈希（不含任何真实凭据）"""

import json

import pytest

from backend.services.runners import RunnerBlocked
from backend.services.runners.authz import AuthzRunner
from backend.tests.conftest import TEST_ACCOUNT
from backend.tests.factories import make_runner_context

SYNTHETIC_ENV_CONFIG = {
    "execution_node": "local-restricted",
    "test_accounts": [
        {
            "username": TEST_ACCOUNT["username"],
            "password": TEST_ACCOUNT["password"],
            "login_path": "/login",
            "protected_path": "/protected",
        }
    ],
}


def _authz_ctx(db, owner, http_target, *, config=None, max_requests=6):
    return make_runner_context(
        db,
        owner,
        http_target,
        runner_key="authz_runner",
        scenario_id="SCN-AUTHZ-001",
        env_config=config or SYNTHETIC_ENV_CONFIG,
        target_type="auth_service",
        max_requests=max_requests,
    )


def test_authz_runner_executes_four_checks_and_emits_evidence(db, superuser, http_target):
    ctx = _authz_ctx(db, superuser, http_target)

    result = AuthzRunner().run(ctx)

    assert result.status == "executed"
    assert result.error is None
    assert result.output["requests_sent"] == 4
    assert result.output["test_account_username"] == TEST_ACCOUNT["username"]
    checks = {c["name"]: c for c in result.output["checks"]}
    assert set(checks) == {
        "unauthenticated_access_blocked",
        "test_account_login_succeeded",
        "authenticated_access_allowed",
        "invalid_credentials_rejected",
    }
    assert all(c["passed"] for c in checks.values()), checks
    steps = {s["step"]: s for s in result.output["steps"]}
    assert steps["unauthenticated_protected_access"]["status_code"] == 401
    assert steps["test_account_login"]["token_received"] is True
    assert steps["authenticated_protected_access"]["status_code"] == 200
    assert steps["invalid_credentials_login"]["status_code"] == 401

    assert len(result.evidence) == 1
    ev = result.evidence[0]
    assert ev.data_type == "auth_verification"
    payload = json.loads(ev.content.decode("utf-8"))
    assert payload["checks_passed"] == 4 and payload["checks_failed"] == 0
    assert payload["test_account_username"] == TEST_ACCOUNT["username"]
    assert payload["requests_sent"] == 4
    # 证据中不得出现测试账号口令明文
    assert TEST_ACCOUNT["password"] not in ev.content.decode("utf-8")


def test_authz_runner_blocked_without_test_accounts(db, superuser, http_target):
    ctx = _authz_ctx(db, superuser, http_target, config={"execution_node": "local-restricted"})
    with pytest.raises(RunnerBlocked) as exc_info:
        AuthzRunner().run(ctx)
    assert "测试账号" in str(exc_info.value)


def test_authz_runner_respects_request_budget(db, superuser, http_target):
    ctx = _authz_ctx(db, superuser, http_target, max_requests=2)
    with pytest.raises(RunnerBlocked):
        AuthzRunner().run(ctx)


def test_authz_runner_blocks_on_scope_and_pinning_drift(db, superuser, http_target):
    ctx = _authz_ctx(db, superuser, http_target)
    ctx.target.verified_ips = ["10.1.2.3"]
    with pytest.raises(RunnerBlocked):
        AuthzRunner().run(ctx)
