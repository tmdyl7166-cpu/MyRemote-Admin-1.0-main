"""开发管理中心 P1 真实接口测试（迁移 0020）。

覆盖的真实现象（全部走 HTTP 与真实数据库，不 mock 业务）：
- 启动快照：143 条基线端点 + 5 条 developer-center 自身端点 = 148 条方法级记录，身份唯一且带 /api/v1 前缀；
- 身份规则：同一路径不同方法（GET/PATCH /api/v1/admin/limits）是两条记录，不按路径去重；
- 幂等：重复注册不新增行；上次有本次没有的标 removed，再次出现恢复 active；
- 只读接口权限：管理员可读，非 admin 403；总览数字与库内真实行数一致；
- 调用观测：真实请求落 api_calls（correlation_id / 方法 / 路径 / 状态 / 耗时 / actor），不存请求体；
- 管理审计：限制修改、账号创建/变更落 audit_log，密码字段被脱敏；
- 观测/审计写失败时业务响应不变，失败计数可见（不静默）。
"""

from urllib.parse import quote

from sqlalchemy import func

from backend.db.models import ApiCalls, ApiEndpoints, AuditLog
from backend.developer_center.monitoring import call_log
from backend.developer_center.registry.api_registry import RouteRecord, snapshot
from backend.developer_center.security import audit as audit_service
from backend.tests.factories import auth_headers


def _active(db) -> int:
    return db.query(ApiEndpoints).filter(ApiEndpoints.status == "active").count()


def test_startup_snapshot_registers_method_level_endpoints(client, db):
    total = db.query(ApiEndpoints).count()
    # 基线 143（P0 审计）+ 本批次 5 条只读接口
    assert total == 148, f"expected 148 method-level endpoints, got {total}"

    identities = [row.endpoint_identity for row in db.query(ApiEndpoints).all()]
    assert len(identities) == len(set(identities)), "endpoint_identity 必须唯一"

    for row in db.query(ApiEndpoints).all():
        assert row.endpoint_identity == f"{row.method} {row.normalized_path}"
        assert row.path.startswith("/api/") or row.path == "/health"
        if row.path.startswith("/api/"):
            assert row.path.startswith("/api/v1/"), f"路径缺 include 前缀: {row.path}"

    # 同路径不同方法必须是两条记录
    limits = (
        db.query(ApiEndpoints)
        .filter(ApiEndpoints.path == "/api/v1/admin/limits")
        .order_by(ApiEndpoints.method)
        .all()
    )
    assert [row.method for row in limits] == ["GET", "PATCH"]

    # 权限分布：必须存在 public 与 superuser，不允许整库 unknown
    kinds = {row.auth_kind for row in db.query(ApiEndpoints).all()}
    assert {"public", "superuser", "admin", "user", "device_token"} <= kinds
    assert db.query(ApiEndpoints).filter(ApiEndpoints.auth_kind == "unknown").count() == 0

    detail = db.query(ApiEndpoints).filter(ApiEndpoints.path == "/api/v1/admin/limits").first()
    assert detail.permission_source in ("depends", "function_body", "mixed")
    assert detail.route_hash


def test_snapshot_is_idempotent_and_marks_removed(db):
    keep = RouteRecord(
        method="GET",
        path="/api/v1/pytest-keep",
        normalized_path="/api/v1/pytest-keep",
        identity="GET /api/v1/pytest-keep",
        module="pytest",
        file_path="pytest.py",
        func_name="keep",
        summary="",
        auth_kind="admin",
        permission_source="depends",
        route_hash="hash-keep",
    )
    gone = RouteRecord(
        method="POST",
        path="/api/v1/pytest-gone/{item_id}",
        normalized_path="/api/v1/pytest-gone/{}",
        identity="POST /api/v1/pytest-gone/{}",
        module="pytest",
        file_path="pytest.py",
        func_name="gone",
        summary="",
        auth_kind="admin",
        permission_source="depends",
        route_hash="hash-gone",
    )

    first = snapshot(db, [keep, gone])
    assert first["inserted"] == 2
    second = snapshot(db, [keep, gone])
    assert second["inserted"] == 0 and second["updated"] == 0 and second["refreshed"] == 2 and second["removed"] == 0

    third = snapshot(db, [keep])
    assert third["removed"] == 1
    removed_row = db.query(ApiEndpoints).filter(ApiEndpoints.endpoint_identity == gone.identity).first()
    assert removed_row is not None and removed_row.status == "removed"

    fourth = snapshot(db, [keep, gone])
    assert fourth["inserted"] == 0
    db.refresh(removed_row)
    assert removed_row.status == "active"

    db.query(ApiEndpoints).filter(ApiEndpoints.module == "pytest").delete()
    db.commit()


def test_overview_is_admin_only_and_uses_real_rows(client, db, superuser, operator):
    denied = client.get("/api/v1/developer-center/overview", headers=auth_headers(operator))
    assert denied.status_code == 403, denied.text

    res = client.get("/api/v1/developer-center/overview", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["registry"]["endpoint_total"] == _active(db)
    assert body["registry"]["unique_paths"] == db.query(
        func.count(func.distinct(ApiEndpoints.normalized_path))
    ).filter(ApiEndpoints.status == "active").scalar()
    assert body["registry"]["endpoint_total"] > body["registry"]["unique_paths"]
    assert sum(body["registry"]["by_method"].values()) == body["registry"]["endpoint_total"]
    assert body["registry"]["last_snapshot_at"]

    # P1 只做真实数据：没有 Provider / 成功率这类无数据源指标
    assert "providers" in body["capabilities"]["not_implemented"]
    assert "providers" not in body["capabilities"]["implemented"]
    assert "provider_health" not in body["registry"]
    assert body["observability"]["call_writes_enabled"] is True


def test_endpoint_list_and_detail(client, superuser, db):
    res = client.get("/api/v1/developer-center/endpoints?limit=5", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == db.query(ApiEndpoints).count()
    assert len(body["items"]) == 5
    assert all(item["endpoint_identity"] for item in body["items"])

    filtered = client.get(
        "/api/v1/developer-center/endpoints?method=PATCH&module=backend.api.v1.admin",
        headers=auth_headers(superuser),
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] >= 2

    identity = "PATCH /api/v1/admin/limits"
    detail = client.get(f"/api/v1/developer-center/endpoints/{quote(identity, safe='')}", headers=auth_headers(superuser))
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["method"] == "PATCH"
    assert payload["path"] == "/api/v1/admin/limits"
    assert "不代表对该接口授予调用权限" in payload["note"]

    missing = client.get("/api/v1/developer-center/endpoints/GET%20%2Fapi%2Fv1%2Fnope", headers=auth_headers(superuser))
    assert missing.status_code == 404


def test_request_observability_records_metadata_without_body(client, superuser, db):
    correlation = "pytest-corr-0001"
    res = client.get(
        "/api/v1/admin/limits",
        headers={**auth_headers(superuser), "X-Request-ID": correlation},
    )
    assert res.status_code == 200, res.text
    assert res.headers.get("X-Request-ID") == correlation

    assert call_log.flush(5.0), "调用记录未在 5 秒内落库"
    db.expire_all()
    rows = db.query(ApiCalls).filter(ApiCalls.correlation_id == correlation).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.method == "GET"
    assert row.path == "/api/v1/admin/limits"
    assert row.status_code == 200
    assert row.ok is True
    assert row.duration_ms >= 0
    assert row.actor_id == superuser.id
    # 只存元数据：模型里根本没有请求体/请求头字段
    assert not hasattr(ApiCalls, "request_body")
    assert not hasattr(ApiCalls, "headers")

    # 观测接口自身不记录，避免自我放大
    client.get("/api/v1/developer-center/overview", headers=auth_headers(superuser))
    db.expire_all()
    assert db.query(ApiCalls).filter(ApiCalls.path.like("/api/v1/developer-center%")).count() == 0


def test_audit_log_written_for_limits_and_user_changes(client, superuser, db):
    res = client.patch(
        "/api/v1/admin/limits",
        json={"values": {"maintenance.read_only": False}},
        headers=auth_headers(superuser),
    )
    assert res.status_code == 200, res.text

    created = client.post(
        "/api/v1/admin/users",
        json={"username": "audit-pytest", "password": "Audit@123456", "role": "observer"},
        headers=auth_headers(superuser),
    )
    assert created.status_code == 201, created.text

    patched = client.patch(
        "/api/v1/admin/users/audit-pytest",
        json={"role": "operator", "permissions": ["redteam"]},
        headers=auth_headers(superuser),
    )
    assert patched.status_code == 200, patched.text

    db.expire_all()
    actions = {row.action for row in db.query(AuditLog).all()}
    assert {"limits.update", "user.create", "user.update"} <= actions

    limits_row = (
        db.query(AuditLog)
        .filter(AuditLog.action == "limits.update", AuditLog.actor_id == superuser.id)
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert limits_row is not None
    assert limits_row.actor_name == superuser.username
    assert limits_row.risk == "high"
    assert limits_row.result == "success"
    assert "maintenance.read_only" in (limits_row.after_json or {})

    user_row = (
        db.query(AuditLog)
        .filter(AuditLog.action == "user.update", AuditLog.target_ref == "audit-pytest")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert user_row is not None
    assert user_row.before_json["role"] == "observer"
    assert user_row.after_json["role"] == "operator"
    assert "password" not in str(user_row.after_json).lower()


def test_sanitize_redacts_sensitive_values():
    cleaned = audit_service.sanitize(
        {"username": "a", "password": "plain", "nested": {"api_key": "k", "token": "t"}, "long": "x" * 400}
    )
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert cleaned["username"] == "a"
    assert cleaned["long"].endswith("…") and len(cleaned["long"]) <= 201


def test_audit_write_failure_keeps_business_response(client, superuser, monkeypatch):
    before_failures = audit_service.failures()

    def boom():
        raise RuntimeError("audit db down")

    monkeypatch.setattr(audit_service, "SessionLocal", boom)
    res = client.patch(
        "/api/v1/admin/limits",
        json={"values": {"maintenance.read_only": False}},
        headers=auth_headers(superuser),
    )
    assert res.status_code == 200, res.text
    assert "changed" in res.json()
    assert audit_service.failures() == before_failures + 1


def test_observability_write_failure_keeps_business_response(client, superuser, monkeypatch):
    before_failures = call_log.write_failures()

    def boom():
        raise RuntimeError("call log db down")

    monkeypatch.setattr(call_log, "SessionLocal", boom)
    res = client.get("/api/v1/admin/limits", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    assert call_log.flush(5.0), "写入失败的记录也应完成出队"
    assert call_log.write_failures() >= before_failures + 1
