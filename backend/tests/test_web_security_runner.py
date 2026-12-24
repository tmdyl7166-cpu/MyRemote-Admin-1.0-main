"""Web Security Runner 测试：真实回环请求、资源限制、证据字节与 SHA-256"""

import hashlib
import json

import pytest

from backend.services.runners import RunnerBlocked, RunnerLimitExceeded
from backend.services.runners.web_security import WebSecurityRunner
from backend.tests.factories import make_runner_context


def test_web_runner_sends_one_request_and_emits_hashable_evidence(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)

    result = WebSecurityRunner().run(ctx)

    assert result.status == "executed"
    assert result.cleanup["status"] == "completed"
    assert result.error is None
    assert result.output["requests_sent"] == 1
    assert result.output["max_requests"] == 5
    assert result.output["status_code"] == 200
    assert result.output["target_url"] == http_target["url"]
    assert result.output["response_headers"]["x-frame-options"] == "DENY"
    assert result.output["checks_passed"] + result.output["checks_failed"] == len(result.output["findings"])

    assert [e.data_type for e in result.evidence] == ["raw_http_response", "web_security_findings"]
    raw = result.evidence[0]
    payload = json.loads(raw.content.decode("utf-8"))
    assert payload["status_code"] == 200
    assert payload["body_sha256"] == result.output["body_sha256"]
    # 目标响应体哈希由测试端独立计算比对
    assert payload["body_sha256"] == hashlib.sha256(b"ai-red-team local test target ok").hexdigest()
    assert payload["body_size"] == len(b"ai-red-team local test target ok")

    findings = json.loads(result.evidence[1].content.decode("utf-8"))
    assert findings["target_url"] == http_target["url"]
    assert len(findings["findings"]) == len(result.output["findings"])


def test_web_runner_blocks_unpinned_target(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    ctx.target.verified_ips = ["10.9.9.9"]

    with pytest.raises(RunnerBlocked) as exc_info:
        WebSecurityRunner().run(ctx)
    assert "固定" in str(exc_info.value) or "解析地址" in str(exc_info.value)


def test_web_runner_blocks_when_isolation_evidence_missing(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    ctx.environment.isolation_evidence = None

    with pytest.raises(RunnerBlocked):
        WebSecurityRunner().run(ctx)


def test_web_runner_respects_max_requests_and_reports_unreachable_target(db, superuser):
    from backend.tests.factories import make_runner_context as _mk

    # 指向未监听端口（127.0.0.1:1）验证失败路径不会伪造成功
    ctx = _mk(db, superuser, {"host": "127.0.0.1", "port": 1, "url": "http://127.0.0.1:1"})
    result = WebSecurityRunner().run(ctx)
    assert result.status == "failed"
    assert result.error
    assert "error" in result.output


def test_http_budget_raises_when_request_count_exhausted():
    from backend.services.runners.base import HttpBudget

    with HttpBudget(max_requests=1, timeout_seconds=1) as budget:
        budget._consume()
        with pytest.raises(RunnerLimitExceeded):
            budget._consume()
    assert budget.requests_sent == 1
