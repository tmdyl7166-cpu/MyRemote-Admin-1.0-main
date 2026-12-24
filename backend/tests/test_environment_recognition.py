"""A2 环境识别测试

覆盖：真实 HTTP 回环目标识别、结果落库、不可达目标如实标记、
观察者 403、停用环境 409、能力可执行性判定不得"看起来能跑"。
所有目标都是本机合成服务，不涉及真实业务系统。
"""

import socket

import pytest

from backend.db import models as db_models
from backend.tests.factories import auth_headers, make_environment, make_project, make_target


def _closed_port() -> int:
    """拿到一个当前无人监听的端口号，用作不可达目标。"""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _env_with_target(db, owner, http_target, **env_kwargs):
    project = make_project(db, owner)
    env = make_environment(db, project, owner, **env_kwargs)
    target = make_target(db, env, owner, port=http_target["port"])
    return project, env, target


def test_recognize_real_target_reports_fingerprint_and_persists(client, superuser, db, http_target):
    _, env, target = _env_with_target(db, superuser, http_target)

    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    rec = body["recognition"]

    assert rec["environment_id"] == env.environment_id
    assert rec["target_count"] == 1
    entry = rec["targets"][0]
    assert entry["target_id"] == target.target_id
    assert entry["reachable"] is True
    assert entry["transport"] == "http"
    assert entry["http"]["status_code"] == 200
    assert entry["http"]["server"]  # 真实读取到 Server 响应头（BaseHTTP/…）
    assert "http" in rec["services"]

    # 能力矩阵：available 且有 runner 的能力，必须对 web_service 目标可执行
    matrix = {row["capability_key"]: row for row in rec["capabilities"]}
    assert matrix["web.http_baseline"]["executable"] is True
    assert matrix["identity.authz_matrix"]["executable"] is True
    assert target.target_id in matrix["web.http_baseline"]["matched_targets"]
    # 目标类型不匹配的数据一致性能力必须明确不可执行
    assert matrix["data.integrity_probe"]["executable"] is False
    # planned 能力一律不可执行，且不得悄悄绑定 runner
    planned = [row for row in rec["capabilities"] if row["status"] != "available"]
    assert planned and all(row["executable"] is False for row in planned)
    assert all(row["runner_key"] is None for row in planned if row["status"] == "planned")

    # 依赖项真实反映状态
    deps = {d["name"]: d for d in rec["dependencies"]}
    assert deps["target_reachability"]["ok"] is True
    assert deps["isolation_evidence"]["ok"] is True

    # 落库 + 接口回读
    db.expire_all()
    stored = db.query(db_models.TestEnvironments).filter(db_models.TestEnvironments.id == env.id).one()
    assert stored.recognition["environment_id"] == env.environment_id
    assert stored.recognized_at is not None

    listed = client.get(f"/api/v1/environments/{env.environment_id}", headers=auth_headers(superuser))
    assert listed.status_code == 200
    assert listed.json()["recognition"]["target_count"] == 1
    assert listed.json()["recognized_at"]

    # 识别不等于通过检查：状态与隔离结论由 /check 决定，这里不得被改写
    assert body["environment"]["status"] == env.status
    assert body["environment"]["isolation_verified"] == env.isolation_verified


def test_recognize_unreachable_target_is_reported_not_error(client, superuser, db):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    port = _closed_port()
    target = make_target(db, env, superuser, port=port)

    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    rec = res.json()["recognition"]

    entry = rec["targets"][0]
    assert entry["target_id"] == target.target_id
    assert entry["reachable"] is False
    assert entry["notes"]
    matrix = {row["capability_key"]: row for row in rec["capabilities"]}
    assert matrix["web.http_baseline"]["executable"] is False
    assert rec["executable_capabilities"] == []
    deps = {d["name"]: d for d in rec["dependencies"]}
    assert deps["target_reachability"]["ok"] is False
    assert any("不可达" in w for w in rec["warnings"])


def test_recognize_requires_admin(client, superuser, operator, db, http_target):
    _, env, _ = _env_with_target(db, superuser, http_target)
    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(operator))
    assert res.status_code == 403


def test_recognize_unknown_environment_returns_404(client, superuser):
    res = client.post("/api/v1/environments/ENV-NOT-EXIST/recognize", headers=auth_headers(superuser))
    assert res.status_code == 404


def test_recognize_disabled_environment_conflict(client, superuser, db, http_target):
    _, env, _ = _env_with_target(db, superuser, http_target)
    env.status = "disabled"
    db.add(env)
    db.commit()

    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(superuser))
    assert res.status_code == 409


def test_recognize_flags_credential_gap_for_auth_target(client, superuser, db, http_target):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)
    make_target(db, env, superuser, port=http_target["port"], target_type="auth_service")

    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    deps = {d["name"]: d for d in res.json()["recognition"]["dependencies"]}
    assert deps["credential_binding"]["ok"] is False
    assert "凭据" in deps["credential_binding"]["detail"]


def test_recognize_without_targets_warns_empty(client, superuser, db):
    project = make_project(db, superuser)
    env = make_environment(db, project, superuser)

    res = client.post(f"/api/v1/environments/{env.environment_id}/recognize", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    rec = res.json()["recognition"]
    assert rec["target_count"] == 0
    assert rec["executable_capabilities"] == []
    assert any("未登记任何启用目标" in w for w in rec["warnings"])

