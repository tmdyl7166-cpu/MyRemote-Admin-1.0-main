"""开发管理中心 P1 真实接口测试（迁移 0021）。

覆盖的真实现象（全部走 HTTP 与真实数据库，不 mock 业务）：
- 启动快照：143 条 P0 基线端点 + developer-center 自身 7 条 = 150 条方法级记录，身份唯一且带 /api/v1 前缀；
- 身份规则：同一路径不同方法（GET/PATCH /api/v1/admin/limits）是两条记录，不按路径去重；
- 幂等：重复注册不新增行；上次有本次没有的标 removed，再次出现恢复 active；
- 只读接口权限：管理员可读，非 admin 403；总览数字与库内真实行数一致；
- 手动扫描：管理员可触发、非管理员 403、只写快照且幂等、结果带 ok/duration_ms；
- 调用观测：真实请求落 api_calls（correlation_id / 方法 / 路径 / 状态 / 耗时 / actor / route_class / endpoint_identity）；
- 管理审计：限制修改、账号创建/变更、工具启停落 audit_log，密码字段被脱敏；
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
    # 基线 143（P0 审计）+ 开发管理中心 7 条 + 平台结构目录 2 条（catalog / api-matrix）
    # + 红方活动台账 1 条 + 预先授权自动批准策略 2 条（policy / preview）
    # + 信息获取能力 3 条
    # + 远程靶场 10 条（overview / targets CRUD / activate / check / checks / authorize / observer-summary）
    # 0024（TASK-AUTH-001）新增 5 个管理员 RBAC 端点：168 + 5 = 173
    # 0025（TASK-AUTH-002）新增 7 条：/admin/project-scope/{unassigned,assign,handover}
    # + /developer-center/project/{overview,activity,logs,statistics} = 173 + 7 = 180
    # 0026（TASK-PI-001）新增 5 条：/projects/{id}/profile(GET,PUT)
    # + /projects/{id}/source-scans(POST,GET) + /projects/{id}/source-scans/{scan_ref} = 180 + 5 = 185
    # 0027（TASK-TOOL-001）新增 2 条只读生命周期端点：/tools/lifecycle(GET) + /tools/lifecycle/{tool_key}(GET) = 185 + 2 = 187
    # 0028（TASK-FIND-001）新增 4 条发现项端点：/findings(GET) + /findings/{ref}(GET)
    # + /findings/{ref}/events(GET) + /findings/{ref}(PATCH) = 187 + 4 = 191
    # 0029（TASK-TOOL-002）新增 2 条工具健康检查端点：/tools/health-checks(POST,GET) = 191 + 2 = 193
    # 0030（TASK-NODE-001）新增 7 条执行节点端点：/execution-nodes(GET,POST)
    # + /{ref}(GET) + /{ref}/events(GET) + /{ref}/heartbeat(POST) + /{ref}/status(POST)
    # + /{ref}/rotate-token(POST) = 193 + 7 = 200
    # 0031（TASK-QUEUE-001）新增 13 条：持久化队列 5 条（/task-queue/summary(GET)
    # + /task-queue/jobs(GET) + /task-queue/jobs/{ref}(GET) + /jobs/{ref}/cancel(POST)
    # + /jobs/{ref}/retry(POST)）+ Worker 8 条（/workers(GET,POST) + /workers/summary(GET)
    # + /workers/{ref}(GET) + /workers/{ref}/events(GET) + /workers/{ref}/heartbeat(POST)
    # + /workers/{ref}/status(POST) + /workers/{ref}/rotate-token(POST)）= 200 + 13 = 213
    # 0032（TASK-QUEUE-002）新增 4 条 Worker 执行协议端点：/workers/{ref}/capabilities(POST)
    # + /workers/{ref}/jobs/claim(POST) + /workers/{ref}/jobs/{job_ref}/start(POST)
    # + /workers/{ref}/jobs/{job_ref}/finish(POST) = 213 + 4 = 217
    # 0033（TASK-TOOL-001）新增 6 条工具状态机/执行端点：/tools/state-machine(GET)
    # + /tools/runs(GET) + /tools/runs/{run_ref}(GET) + /tools/{tool_key}/state(GET,POST)
    # + /tools/{tool_key}/runs(POST) = 217 + 6 = 223
    # 0034（TASK-WORKFLOW-001）新增 13 条工作流端点：
    # /workflows(GET,POST) + /workflows/node-types(GET) + /workflows/runs(GET)
    # + /workflows/runs/{run_ref}(GET) + /workflows/runs/{run_ref}/approvals/{approval_ref}(POST)
    # + /workflows/{workflow_ref}(GET,PATCH) + /workflows/{workflow_ref}/versions(POST)
    # + /workflows/{workflow_ref}/versions/{version_no}(GET)
    # + /workflows/{workflow_ref}/versions/{version_no}/freeze(POST)
    # + /workflows/{workflow_ref}/publish(POST) + /workflows/{workflow_ref}/runs(POST) = 223 + 13 = 236
    # 0035（TASK-EXECUTION-004）新增 8 条执行控制端点：
    # /executions/cancel(POST) + /executions/cancel-requests(GET) + /executions/events(GET)
    # + /executions/processes(GET) + /executions/budgets(GET,PUT)
    # + /workflows/runs/{run_ref}/cancel(POST) + /workflows/runs/{run_ref}/budget(GET) = 236 + 8 = 244
    # 0036（TASK-LOCAL-AI-P3-001）新增 23 条本地模型中心端点：
    # /models(GET,POST) + /models/overview(GET) + /models/scan(POST)
    # + /models/runtime/{status,capabilities}(GET) + /models/versions(GET)
    # + /models/capabilities(GET) + /models/test-runs(GET)
    # + /models/instances(GET) + /models/instances/{ref}(GET) + /models/instances/{ref}/status(GET)
    # + /models/instances/{ref}/{health-check,load,stop}(POST)
    # + /models/{model_ref}(GET,PATCH,DELETE) + /models/{model_ref}/versions(GET)
    # + /models/{model_ref}/instances(GET,POST) + /models/{model_ref}/test-runs(GET,POST) = 244 + 23 = 267
    assert total == 267, f"expected 267 method-level endpoints, got {total}"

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
    # 新增口径：活跃/失效、模块数、权限等级分布、请求索引
    assert body["registry"]["active_total"] == body["registry"]["endpoint_total"]
    assert body["registry"]["inactive_total"] == 0
    assert body["registry"]["module_total"] == len(body["registry"]["by_module"])
    assert sum(body["registry"]["by_permission_level"].values()) == body["registry"]["endpoint_total"]
    assert body["registry"]["request_index_size"] > 0
    assert body["registry"]["scan_running"] is False
    # 调用口径：只有 route_class=api 计入请求数与错误数
    assert "route_class=api" in body["calls"]["note"]
    assert "by_actor_type" in body["calls"]

    # P1 只做真实数据：没有 Provider / 成功率这类无数据源指标
    assert "providers" in body["capabilities"]["not_implemented"]
    assert "providers" not in body["capabilities"]["implemented"]
    assert "provider_health" not in body["registry"]
    assert body["observability"]["call_writes_enabled"] is True


def test_modules_endpoint_groups_by_python_module(client, superuser, operator, db):
    # 无 token 必须 401/403，不能匿名读管理数据
    denied = client.get("/api/v1/developer-center/modules")
    assert denied.status_code in (401, 403)
    assert client.get("/api/v1/developer-center/modules", headers=auth_headers(operator)).status_code == 403

    res = client.get("/api/v1/developer-center/modules", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_modules"] == len(body["items"])
    assert body["total_modules"] > 0
    assert sum(item["endpoint_total"] for item in body["items"]) == db.query(ApiEndpoints).count()
    for item in body["items"]:
        assert sum(item["by_method"].values()) == item["endpoint_total"]
        assert sum(item["by_permission_level"].values()) == item["endpoint_total"]
        assert item["unique_paths"] <= item["endpoint_total"]

    admin_module = next(i for i in body["items"] if i["module"] == "backend.api.v1.admin")
    assert admin_module["endpoint_total"] >= 2


def test_manual_scan_is_admin_only_and_idempotent(client, superuser, operator, db):
    denied = client.post("/api/v1/developer-center/endpoints/scan", headers=auth_headers(operator))
    assert denied.status_code == 403, denied.text

    before_total = db.query(ApiEndpoints).count()
    res = client.post("/api/v1/developer-center/endpoints/scan", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ok"] is True
    assert body["source"] == "manual_scan"
    assert body["duration_ms"] >= 0
    assert body["removed"] == 0, "自动扫描自己的路由不应把已有端点标失效"
    assert body["active"] == before_total

    db.expire_all()
    assert db.query(ApiEndpoints).count() == before_total, "重复扫描不能新增重复行"

    # 扫描是管理操作，必须留审计（带 correlation_id 与来源 IP 由 request 自动补齐）
    db.expire_all()
    scan_audit = (
        db.query(AuditLog)
        .filter(AuditLog.action == "developer_center.scan")
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    assert scan_audit is not None
    assert scan_audit.actor_id == superuser.id
    assert scan_audit.result == "success"
    assert scan_audit.correlation_id
    assert scan_audit.source_ip


def test_endpoint_list_and_detail(client, superuser, db):
    res = client.get("/api/v1/developer-center/endpoints?limit=5", headers=auth_headers(superuser))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == db.query(ApiEndpoints).count()
    assert len(body["items"]) == 5
    assert all(item["endpoint_identity"] for item in body["items"])
    # 新列必须出现在返回体里，前端才能展示
    first = body["items"][0]
    for key in ("permission_level", "auth_type", "discovery_source", "is_active"):
        assert key in first

    filtered = client.get(
        "/api/v1/developer-center/endpoints?method=PATCH&module=backend.api.v1.admin",
        headers=auth_headers(superuser),
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] >= 2

    by_level = client.get(
        "/api/v1/developer-center/endpoints?permission_level=SUPERUSER&limit=500",
        headers=auth_headers(superuser),
    )
    assert by_level.status_code == 200
    level_rows = by_level.json()["items"]
    assert level_rows and all(row["permission_level"] == "SUPERUSER" for row in level_rows)

    removed = client.get("/api/v1/developer-center/endpoints?status=removed", headers=auth_headers(superuser))
    assert removed.status_code == 200
    assert removed.json()["total"] == 0

    identity = "PATCH /api/v1/admin/limits"
    detail = client.get(f"/api/v1/developer-center/endpoints/{quote(identity, safe='')}", headers=auth_headers(superuser))
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["method"] == "PATCH"
    assert payload["path"] == "/api/v1/admin/limits"
    assert payload["permission_level"] in ("SUPERUSER", "ADMIN", "AUTHENTICATED", "DEVICE_TOKEN", "PUBLIC", "UNKNOWN")
    assert "avg_duration_ms" in payload["calls"]
    assert "不代表对该接口授予调用权限" in payload["note"]

    missing = client.get("/api/v1/developer-center/endpoints/GET%20%2Fapi%2Fv1%2Fnope", headers=auth_headers(superuser))
    assert missing.status_code == 404


def test_new_route_is_discovered_and_removed_route_marked_inactive(db):
    """真实动态路由：挂到运行中的 app 上能被发现；摘掉后能被标记失效（不是靠写死清单）。"""
    from backend.developer_center.registry.api_registry import collect_routes
    from backend.main import app

    def _temp_probe():
        return {"ok": True}

    # 先做一次基线快照，让"新增 1 条"是可判定的（不依赖前面用例是否跑过）
    snapshot(db, collect_routes(app, use_cache=False))
    before_total = db.query(ApiEndpoints).count()

    app.add_api_route("/api/v1/pytest-temp-probe", _temp_probe, methods=["GET"])
    try:
        records = collect_routes(app, use_cache=False)
        identities = {record.identity for record in records}
        assert "GET /api/v1/pytest-temp-probe" in identities

        added = snapshot(db, records)
        assert added["inserted"] == 1
        assert db.query(ApiEndpoints).count() == before_total + 1
        row = (
            db.query(ApiEndpoints)
            .filter(ApiEndpoints.endpoint_identity == "GET /api/v1/pytest-temp-probe")
            .one()
        )
        assert row.is_active is True and row.status == "active"
        assert row.module == "backend.tests.test_developer_center"
    finally:
        # 摘掉临时路由，再扫一次：必须标 removed，不能继续算活跃
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != "/api/v1/pytest-temp-probe"
        ]
        after_removal = snapshot(db, collect_routes(app, use_cache=False))
        assert after_removal["removed"] == 1
        row = (
            db.query(ApiEndpoints)
            .filter(ApiEndpoints.endpoint_identity == "GET /api/v1/pytest-temp-probe")
            .one()
        )
        assert row.is_active is False and row.status == "removed"
        # 物理清理这一行 + 把真实路由恢复到活跃，避免污染其它用例
        db.delete(row)
        db.commit()
        snapshot(db, collect_routes(app, use_cache=False))
        db.expire_all()
        assert (
            db.query(ApiEndpoints).filter(ApiEndpoints.endpoint_identity == "GET /api/v1/pytest-temp-probe").count()
            == 0
        )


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
    # 新列：调用方类型、路由分类、端点关联（真实请求必须能落到已注册端点）
    assert row.actor_type == "user"
    assert row.route_class == "api"
    assert row.endpoint_identity == "GET /api/v1/admin/limits"
    assert row.endpoint_id is not None
    # 只存元数据：模型里根本没有请求体/请求头字段
    assert not hasattr(ApiCalls, "request_body")
    assert not hasattr(ApiCalls, "headers")

    # 观测接口自身不记录，避免自我放大
    client.get("/api/v1/developer-center/overview", headers=auth_headers(superuser))
    db.expire_all()
    assert db.query(ApiCalls).filter(ApiCalls.path.like("/api/v1/developer-center%")).count() == 0


def test_observability_classifies_actor_and_route(client, superuser, db):
    # 匿名请求：无 token 访问受保护接口 → 401，actor_type=anonymous，ok=False
    anon_correlation = "pytest-corr-anon"
    res = client.get("/api/v1/admin/limits", headers={"X-Request-ID": anon_correlation})
    assert res.status_code in (401, 403), res.text
    assert call_log.flush(5.0)
    db.expire_all()
    anon = db.query(ApiCalls).filter(ApiCalls.correlation_id == anon_correlation).one()
    assert anon.actor_type == "anonymous"
    assert anon.ok is False
    assert anon.status_code in (401, 403)

    # 健康检查：单独分类，不混进业务口径
    health_correlation = "pytest-corr-health"
    client.get("/api/v1/health", headers={"X-Request-ID": health_correlation})
    assert call_log.flush(5.0)
    db.expire_all()
    health = db.query(ApiCalls).filter(ApiCalls.correlation_id == health_correlation).first()
    if health is not None:  # /api/v1/health 若走 SKIP_EXACT 则不记录，两种都合法
        assert health.route_class == "health"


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
    assert limits_row.actor_type == "user"
    assert limits_row.risk == "high"
    assert limits_row.result == "success"
    assert limits_row.source_ip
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


def test_audit_log_written_for_tool_toggle(client, superuser, db):
    """工具启停审计：用**专用临时工具**，不碰真实工具登记（否则会污染其它用例的策略检查）。"""
    from backend.db.models import TestTools

    tool_id = "pytest-audit-tool"
    tool = db.query(TestTools).filter(TestTools.tool_id == tool_id).first()
    created_here = tool is None
    if tool is None:
        tool = TestTools(
            tool_id=tool_id,
            name="pytest 审计工具",
            category="probe",
            version="0.0.1",
            plugin_key=tool_id,
            enabled=True,
            execution_status="unavailable",
            authorization_requirement="none",
            risk_level="low",
        )
        db.add(tool)
        db.commit()
        db.refresh(tool)

    ref = tool.tool_id
    before_enabled = bool(tool.enabled)
    try:
        res = client.put(
            f"/api/v1/tools/{ref}",
            json={"enabled": not before_enabled},
            headers=auth_headers(superuser),
        )
        assert res.status_code == 200, res.text
        assert res.json()["enabled"] is (not before_enabled)

        db.expire_all()
        row = (
            db.query(AuditLog)
            .filter(AuditLog.action == "tool.update", AuditLog.target_ref == ref)
            .order_by(AuditLog.created_at.desc())
            .first()
        )
        assert row is not None
        assert row.actor_type == "user"
        assert row.actor_id == superuser.id
        assert row.before_json["enabled"] is before_enabled
        assert row.after_json["enabled"] is (not before_enabled)
        assert row.before_json["authorization_requirement"] == "none", "非凭据字段不能被脱敏误伤"
        assert row.risk == "high"  # 启停能力变化按高风险登记
        assert row.correlation_id and row.source_ip
    finally:
        # 还原并清理：临时工具不留痕，真实工具状态不受影响
        client.put(f"/api/v1/tools/{ref}", json={"enabled": before_enabled}, headers=auth_headers(superuser))
        if created_here:
            db.query(TestTools).filter(TestTools.tool_id == tool_id).delete()
            db.commit()


def test_sanitize_redacts_sensitive_values():
    cleaned = audit_service.sanitize(
        {
            "username": "a",
            "password": "plain",
            "password_hash": "h",
            "nested": {"api_key": "k", "token": "t", "X-Api-Key": "k2"},
            "long": "x" * 400,
            "authorization_requirement": "none",
            "plugin_key": "pytest-tool",
        }
    )
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["password_hash"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert cleaned["nested"]["X-Api-Key"] == "[REDACTED]"
    assert cleaned["username"] == "a"
    # 不是凭据的业务字段不能被误伤（值只是枚举），否则审计失去可读性
    assert cleaned["authorization_requirement"] == "none"
    assert cleaned["plugin_key"] == "pytest-tool"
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


