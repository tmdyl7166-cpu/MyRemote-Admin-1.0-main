"""凭据引用中心 + 环境连接测试

覆盖：
1. 请求体带 password / private_key 之类明文字段 → 422（密钥不得进入平台存储）；
2. 管理员创建后只保存引用；返回体不含秘密；availability 只给布尔与原因；
3. 非管理员看不到引用原文（掩码），也不能创建/轮换/停用；
4. 环境绑定凭据 → 环境重置为未验证（pending_check / isolation_verified=false）；
5. connect-test 真实 TCP：开放端口 passed 且有耗时，关闭端口 failed 且有错误；
6. connect-test 拒绝未登记主机的任意探测，且声明 credential_used=false。
"""

import socket
import time

import pytest

from backend.tests.factories import auth_headers, make_environment, make_project, make_target


def _admin_client(client, superuser):
    return auth_headers(superuser)


def _make_credential(client, headers, **overrides):
    payload = {
        "name": "Linux 服务器 SSH 密钥",
        "kind": "ssh_key",
        "provider": "file",
        "reference": "C:/Users/Public/.ssh/id_test_ed25519",
        "username": "ops",
        "description": "pytest 合成的引用，不含真实密钥",
    }
    payload.update(overrides)
    resp = client.post("/api/v1/credentials", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_secret_payload_is_rejected(client, superuser):
    headers = _admin_client(client, superuser)
    for bad_field in ("password", "private_key", "token", "secret"):
        resp = client.post(
            "/api/v1/credentials",
            json={
                "name": "不允许写入秘密",
                "kind": "password",
                "provider": "env",
                "reference": "SOME_VAR",
                bad_field: "super-secret-value",
            },
            headers=headers,
        )
        assert resp.status_code == 422, f"{bad_field} 应被拒绝: {resp.text}"
        assert "super-secret-value" not in resp.text


def test_create_credential_returns_reference_not_secret(client, superuser):
    headers = _admin_client(client, superuser)
    created = _make_credential(client, headers)
    assert created["credential_id"].startswith("CRED-")
    assert created["reference"] == "C:/Users/Public/.ssh/id_test_ed25519"
    assert created["status"] == "active"
    assert created["availability"]["available"] is False  # 引用的文件不存在
    assert "id_test_ed25519" in created["availability"]["detail"] or "不存在" in created["availability"]["detail"]

    availability = client.get(
        f"/api/v1/credentials/{created['credential_id']}/availability", headers=headers
    )
    assert availability.status_code == 200, availability.text
    body = availability.json()
    assert body["secret_never_returned"] is True
    assert set(body["availability"]) == {"available", "detail"} or "verified_by" in body["availability"]


def test_env_provider_availability_reads_only_presence(client, superuser, monkeypatch):
    headers = _admin_client(client, superuser)
    monkeypatch.setenv("PYTEST_DEMO_TOKEN", "should-never-be-returned")
    created = _make_credential(
        client,
        headers,
        name="演示 API Token",
        kind="api_token",
        provider="env",
        reference="PYTEST_DEMO_TOKEN",
    )
    assert created["availability"]["available"] is True
    body = client.get(
        f"/api/v1/credentials/{created['credential_id']}/availability", headers=headers
    ).json()
    assert body["availability"]["available"] is True
    assert "should-never-be-returned" not in str(body)


def test_operator_cannot_manage_and_sees_masked_reference(client, superuser, operator):
    admin = _admin_client(client, superuser)
    created = _make_credential(client, admin)

    op_headers = auth_headers(operator)
    assert client.post(
        "/api/v1/credentials",
        json={"name": "越权", "kind": "password", "provider": "env", "reference": "X"},
        headers=op_headers,
    ).status_code == 403
    assert client.post(
        f"/api/v1/credentials/{created['credential_id']}/disable", headers=op_headers
    ).status_code == 403

    # 非项目成员：列表与详情都不开放（TASK-AUTH-001：无成员关系 = 无项目范围；详情统一 404）
    listed = client.get("/api/v1/credentials", headers=op_headers)
    assert listed.status_code == 403, listed.text
    assert client.get(
        f"/api/v1/credentials/{created['credential_id']}", headers=op_headers
    ).status_code == 404


def test_rotate_and_disable(client, superuser):
    headers = _admin_client(client, superuser)
    created = _make_credential(client, headers)
    rotated = client.post(
        f"/api/v1/credentials/{created['credential_id']}/rotate",
        json={"reference": "C:/Users/Public/.ssh/id_test_ed25519_v2", "secret_fingerprint": "a" * 64},
        headers=headers,
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["reference"].endswith("_v2")
    assert rotated.json()["rotated_at"] is not None

    bad = client.post(
        f"/api/v1/credentials/{created['credential_id']}/rotate",
        json={"secret_fingerprint": "not-a-hash"},
        headers=headers,
    )
    assert bad.status_code == 422

    disabled = client.post(
        f"/api/v1/credentials/{created['credential_id']}/disable", headers=headers
    )
    assert disabled.status_code == 200 and disabled.json()["status"] == "disabled"


def test_bind_credential_resets_environment_verification(client, superuser, db):
    headers = _admin_client(client, superuser)
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=True)
    created = _make_credential(client, headers)

    bound = client.post(
        f"/api/v1/environments/{env.environment_id}/credential",
        json={"credential_id": created["credential_id"]},
        headers=headers,
    )
    assert bound.status_code == 200, bound.text
    body = bound.json()
    assert body["credential"]["credential_id"] == created["credential_id"]
    assert body["isolation_verified"] is False, "绑定凭据后必须重置隔离验证状态"
    assert body["status"] == "pending_check"


def test_connect_test_real_tcp_pass_and_fail(client, superuser, db, http_target):
    headers = _admin_client(client, superuser)
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=True)
    target = make_target(db, env, superuser, port=http_target["port"])

    ok = client.post(
        f"/api/v1/environments/{env.environment_id}/connect-test",
        json={"timeout_seconds": 3},
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["mode"] == "tcp_reachability"
    assert body["credential_used"] is False
    assert body["result"]["reachable"] is True, body["result"]
    assert body["result"]["host"] == "127.0.0.1"
    assert body["result"]["port"] == http_target["port"]
    assert body["check"]["status"] == "passed"

    # 关闭的端口：真实连接失败，必须记录错误而不是假装通过
    closed_port = _free_port()
    target2 = make_target(db, env, superuser, port=closed_port, address="127.0.0.1")
    assert target2.port == closed_port
    failed = client.post(
        f"/api/v1/environments/{env.environment_id}/connect-test",
        json={"port": closed_port, "timeout_seconds": 1},
        headers=headers,
    )
    assert failed.status_code == 200, failed.text
    assert failed.json()["result"]["reachable"] is False
    assert failed.json()["result"]["error"]
    assert failed.json()["check"]["status"] == "failed"

    checks = client.get(
        f"/api/v1/environments/{env.environment_id}/checks", headers=headers
    ).json()
    assert len(checks) >= 2


def test_connect_test_rejects_unregistered_host(client, superuser, db):
    headers = _admin_client(client, superuser)
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser, verified=True)
    make_target(db, env, superuser, port=8000)

    resp = client.post(
        f"/api/v1/environments/{env.environment_id}/connect-test",
        json={"host": "10.255.255.1", "port": 22, "timeout_seconds": 1},
        headers=headers,
    )
    assert resp.status_code == 422, resp.text
    assert "未在本环境登记" in resp.text


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    time.sleep(0.05)
    return port
