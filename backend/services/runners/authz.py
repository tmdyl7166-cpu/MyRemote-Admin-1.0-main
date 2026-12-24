"""身份认证与访问控制验证执行器（仅使用环境登记的专用测试账号）"""

import json
import uuid
from typing import Any, Dict, List, Optional

import httpx

from backend.services.environment_service import target_base_url
from backend.services.runners.base import (
    BaseRunner,
    HttpBudget,
    RunnerBlocked,
    RunnerContext,
    RunnerEvidence,
    RunnerMetadata,
    RunnerResult,
)


def _join_url(base: str, path: str) -> str:
    p = (path or "/").strip()
    if not p.startswith("/"):
        p = "/" + p
    return base.rstrip("/") + p


def _summarize_response(resp: httpx.Response) -> Dict[str, Any]:
    return {
        "status_code": resp.status_code,
        "content_type": resp.headers.get("content-type"),
        "set_cookie_present": "set-cookie" in {k.lower() for k in resp.headers.keys()},
        "body_size": len(resp.content or b""),
    }


class AuthzRunner(BaseRunner):
    metadata = RunnerMetadata(
        runner_key="authz_runner",
        name="Authentication & Authorization Runner",
        version="1.0.0",
        purpose="使用环境中登记的专用测试账号验证身份认证、会话与访问控制边界，不读取真实用户凭据。",
        category="authentication",
        default_max_requests=6,
    )

    def execute(self, ctx: RunnerContext) -> RunnerResult:
        config = ctx.environment.config if isinstance(ctx.environment.config, dict) else {}
        accounts = config.get("test_accounts") or []
        if not isinstance(accounts, list) or not accounts:
            raise RunnerBlocked("环境未登记专用测试账号（env.config.test_accounts）")
        account = accounts[0]
        username = account.get("username")
        password = account.get("password")
        if not username or not password:
            raise RunnerBlocked("专用测试账号缺少 username / password")

        base = target_base_url(ctx.target)
        login_path = account.get("login_path") or (ctx.target.path if ctx.target.path else "/login")
        protected_path = account.get("protected_path") or config.get("protected_path") or "/protected"
        login_url = _join_url(base, login_path)
        protected_url = _join_url(base, protected_path)

        steps: List[Dict[str, Any]] = []
        requests_sent = 0
        error: Optional[str] = None

        try:
            with HttpBudget(
                max_requests=ctx.max_requests,
                timeout_seconds=ctx.timeout_seconds,
                expected_ips=list(ctx.target.verified_ips or []),
                max_response_bytes=ctx.max_response_bytes,
                max_file_bytes=ctx.max_file_bytes,
            ) as budget:
                # 1) 未认证访问受保护路径
                r1 = budget.get(protected_url)
                steps.append({"step": "unauthenticated_protected_access", "url": protected_url, **_summarize_response(r1)})

                # 2) 使用专用测试账号登录
                r2 = budget.post_json(login_url, {"username": username, "password": password})
                token = None
                try:
                    payload = r2.json()
                    if isinstance(payload, dict):
                        token = payload.get("token") or payload.get("access_token")
                except Exception:  # noqa: BLE001
                    token = None
                if token:
                    budget.set_bearer_token(token)
                steps.append({
                    "step": "test_account_login",
                    "url": login_url,
                    "username": username,
                    "token_received": bool(token),
                    **_summarize_response(r2),
                })

                # 3) 已认证访问受保护路径
                r3 = budget.get(protected_url)
                steps.append({"step": "authenticated_protected_access", "url": protected_url, **_summarize_response(r3)})

                # 4) 错误凭据登录
                r4 = budget.post_json(login_url, {"username": username, "password": f"invalid-{uuid.uuid4().hex[:8]}"})
                steps.append({"step": "invalid_credentials_login", "url": login_url, **_summarize_response(r4)})
                requests_sent = budget.requests_sent
        except RunnerBlocked:
            raise
        except Exception as exc:  # noqa: BLE001
            error = f"{exc.__class__.__name__}: {exc}"

        by_step = {s["step"]: s for s in steps}
        checks = [
            {
                "name": "unauthenticated_access_blocked",
                "passed": by_step.get("unauthenticated_protected_access", {}).get("status_code") in (401, 403),
                "detail": f"未认证访问返回 {by_step.get('unauthenticated_protected_access', {}).get('status_code')}",
            },
            {
                "name": "test_account_login_succeeded",
                "passed": 200 <= (by_step.get("test_account_login", {}).get("status_code") or 0) < 300,
                "detail": f"测试账号登录返回 {by_step.get('test_account_login', {}).get('status_code')}",
            },
            {
                "name": "authenticated_access_allowed",
                "passed": by_step.get("authenticated_protected_access", {}).get("status_code") == 200,
                "detail": f"已认证访问返回 {by_step.get('authenticated_protected_access', {}).get('status_code')}",
            },
            {
                "name": "invalid_credentials_rejected",
                "passed": by_step.get("invalid_credentials_login", {}).get("status_code") in (401, 403),
                "detail": f"错误凭据登录返回 {by_step.get('invalid_credentials_login', {}).get('status_code')}",
            },
        ] if error is None else []

        passed = sum(1 for c in checks if c["passed"])
        failed = sum(1 for c in checks if not c["passed"])
        output: Dict[str, Any] = {
            "base_url": base,
            "login_url": login_url,
            "protected_url": protected_url,
            "test_account_username": username,
            "requests_sent": requests_sent,
            "steps": steps,
            "checks": checks,
            "checks_passed": passed,
            "checks_failed": failed,
        }
        if error:
            output["error"] = error

        evidence = [
            RunnerEvidence(
                data_type="auth_verification",
                content=json.dumps(output, ensure_ascii=False, indent=2).encode("utf-8"),
                source=f"authz_checks {protected_url}",
                access_status="none",
                transfer_status="none",
            )
        ]

        if error:
            return RunnerResult(
                status="failed",
                summary=f"身份认证与访问控制验证失败：{error}",
                output=output,
                evidence=evidence,
                error=error,
            )
        return RunnerResult(
            status="executed",
            summary=f"身份认证与访问控制验证完成：{passed} 项通过，{failed} 项未通过（共 {len(checks)} 项，共 {requests_sent} 次请求）",
            output=output,
            evidence=evidence,
        )
