r"""P1 真机验收 v2：对**已经在跑的真实后端**（默认 127.0.0.1:8011、仓库根 test_database.db）取证。

覆盖 P1-02 ~ P1-07 的可观测事实（HTTP + 直接查同一个真实库，两边必须一致）：
1. 迁移 head = 0021，三表新列真实存在；
2. 启动快照：方法级端点 / 唯一路径 / 模块数，identity == "METHOD NORMALIZED_PATH" 且唯一；
3. 权限：permission_level 有值且只出现在约定枚举内，静态判不出的必须是 UNKNOWN 而不是 PUBLIC；
4. 模块统计接口的汇总 == 端点总数（不是另算一套数）；
5. 手动扫描：POST 两次都 ok，行数不变、removed=0（幂等）；非管理员 403；
6. 调用观测：真实请求（带 X-Request-ID）落 api_calls，且在库里能关联到 endpoint_identity / route_class / actor_type；
   匿名请求记 anonymous；developer-center 自身不落库；
7. 审计：limits 写回原值（无功能变化）+ 工具写回原值 → audit_log 有记录，带 actor_type / source_ip / correlation_id；
8. 重启幂等：解析真实启动日志里最近 3 次 "api endpoint snapshot" 行，必须 inserted=0 / removed=0 / active 稳定。

只做只读调用与"写回原值"的可回滚写操作；不读取、不落盘任何密码或令牌明文（令牌只在内存里）。
产物：docs/status/developer-center-p1-acceptance.json

用法：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\p1_acceptance.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8011"
OUT = ROOT / "docs" / "status" / "developer-center-p1-acceptance.json"
STARTUP_LOG = ROOT / "p1b_startup_history.log"

PERMISSION_LEVELS = {"SUPERUSER", "ADMIN", "AUTHENTICATED", "DEVICE_TOKEN", "PUBLIC", "UNKNOWN"}
SNAPSHOT_LINE = re.compile(
    r"api endpoint snapshot: discovered=(?P<discovered>\d+) identities=(?P<identities>\d+) "
    r"paths=(?P<paths>\d+) inserted=(?P<inserted>\d+) updated=(?P<updated>\d+) "
    r"changed=(?P<changed>\d+) removed=(?P<removed>\d+) active=(?P<active>\d+)"
)


def _db():
    sys.path.insert(0, str(ROOT))
    from backend.db.base import SessionLocal

    return SessionLocal()


def issue_token(superuser: bool) -> tuple[str, str]:
    """从本机真实库取一个账号签发短期令牌（不读取也不落盘任何密码）。"""
    from backend.core.security import create_access_token
    from backend.db.models import Users

    db = _db()
    try:
        query = db.query(Users).filter(Users.is_active.is_(True))
        user = (
            query.filter(Users.is_superuser.is_(True)).first()
            if superuser
            else query.filter(Users.is_superuser.is_(False)).first()
        )
        if user is None:
            raise SystemExit("库里没有可用账号（superuser=%s）" % superuser)
        return create_access_token(subject=user.id), user.username
    finally:
        db.close()


def db_facts() -> dict:
    from sqlalchemy import func, text

    from backend.db.models import ApiCalls, ApiEndpoints, AuditLog

    db = _db()
    try:
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
        endpoint_cols = {row[1] for row in db.execute(text("PRAGMA table_info(api_endpoints)"))}
        call_cols = {row[1] for row in db.execute(text("PRAGMA table_info(api_calls)"))}
        audit_cols = {row[1] for row in db.execute(text("PRAGMA table_info(audit_log)"))}
        active = ApiEndpoints.is_active.is_(True)
        return {
            "migration_head": revision,
            "endpoint_cols": sorted(endpoint_cols),
            "call_cols": sorted(call_cols),
            "audit_cols": sorted(audit_cols),
            "endpoints_total": db.query(ApiEndpoints).count(),
            "endpoints_active": db.query(ApiEndpoints).filter(active).count(),
            "endpoints_inactive": db.query(ApiEndpoints).filter(ApiEndpoints.is_active.is_(False)).count(),
            "unique_paths": int(
                db.query(func.count(func.distinct(ApiEndpoints.normalized_path))).filter(active).scalar() or 0
            ),
            "modules": int(
                db.query(func.count(func.distinct(ApiEndpoints.module))).filter(active).scalar() or 0
            ),
            "duplicate_identities": int(
                db.query(func.count(ApiEndpoints.endpoint_identity)).scalar()
                - db.query(func.count(func.distinct(ApiEndpoints.endpoint_identity))).scalar()
            ),
            "bad_identity": db.query(ApiEndpoints)
            .filter(
                ApiEndpoints.endpoint_identity
                != (ApiEndpoints.method + " " + ApiEndpoints.normalized_path)
            )
            .count(),
            "null_permission_level": db.query(ApiEndpoints)
            .filter(ApiEndpoints.permission_level.is_(None))
            .count(),
            "permission_levels": [
                {"level": row[0], "count": int(row[1])}
                for row in db.query(ApiEndpoints.permission_level, func.count(ApiEndpoints.id))
                .group_by(ApiEndpoints.permission_level)
                .all()
            ],
            "calls_total": db.query(ApiCalls).count(),
            "calls_linked": db.query(ApiCalls).filter(ApiCalls.endpoint_identity.isnot(None)).count(),
            "audit_total": db.query(AuditLog).count(),
        }
    finally:
        db.close()


def db_call_row(correlation_id: str) -> dict | None:
    from backend.db.models import ApiCalls

    db = _db()
    try:
        row = db.query(ApiCalls).filter(ApiCalls.correlation_id == correlation_id).first()
        if row is None:
            return None
        return {
            "method": row.method,
            "path": row.path,
            "status_code": row.status_code,
            "ok": row.ok,
            "duration_ms": row.duration_ms,
            "actor_id": row.actor_id,
            "actor_type": row.actor_type,
            "route_class": row.route_class,
            "endpoint_identity": row.endpoint_identity,
            "endpoint_id": row.endpoint_id,
        }
    finally:
        db.close()


def db_audit_row(action: str, target_ref: str | None = None) -> dict | None:
    from backend.db.models import AuditLog

    db = _db()
    try:
        query = db.query(AuditLog).filter(AuditLog.action == action)
        if target_ref:
            query = query.filter(AuditLog.target_ref == target_ref)
        row = query.order_by(AuditLog.created_at.desc()).first()
        if row is None:
            return None
        return {
            "audit_id": row.audit_id,
            "actor_id": row.actor_id,
            "actor_type": row.actor_type,
            "action": row.action,
            "target_type": row.target_type,
            "target_ref": row.target_ref,
            "result": row.result,
            "risk": row.risk,
            "source_ip": row.source_ip,
            "correlation_id": row.correlation_id,
            "before_keys": sorted((row.before_json or {}).keys()),
            "after_keys": sorted((row.after_json or {}).keys()),
            "has_redaction": "[REDACTED]" in json.dumps(row.after_json or {}, ensure_ascii=False),
        }
    finally:
        db.close()


def startup_snapshots(limit: int = 3) -> list[dict]:
    if not STARTUP_LOG.exists():
        return []
    rows: list[dict] = []
    for line in STARTUP_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        match = SNAPSHOT_LINE.search(line)
        if match:
            rows.append({key: int(value) for key, value in match.groupdict().items()})
    return rows[-limit:]


def main() -> int:
    token, username = issue_token(superuser=True)
    try:
        observer_token, observer_name = issue_token(superuser=False)
    except SystemExit:
        observer_token, observer_name = None, None

    headers = {"Authorization": f"Bearer {token}"}
    evidence: dict = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "base_url": BASE,
        "actor": username,
        "observer": observer_name,
        "steps": [],
    }

    with httpx.Client(base_url=BASE, timeout=30.0) as client:
        health = client.get("/api/v1/health")
        evidence["steps"].append({"step": "health", "status": health.status_code})

        overview = client.get("/api/v1/developer-center/overview", headers=headers)
        if overview.status_code != 200:
            print("overview failed", overview.status_code, overview.text[:400])
            OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
            return 1
        body = overview.json()
        registry = body["registry"]
        evidence["steps"].append({"step": "overview", "status": 200, "registry": registry, "calls": body["calls"]})

        endpoints = client.get("/api/v1/developer-center/endpoints?limit=3", headers=headers)
        evidence["steps"].append(
            {
                "step": "endpoints(limit=3)",
                "status": endpoints.status_code,
                "total": endpoints.json().get("total"),
                "sample": endpoints.json().get("items", [])[:3],
            }
        )

        modules = client.get("/api/v1/developer-center/modules", headers=headers)
        modules_body = modules.json()
        evidence["steps"].append(
            {
                "step": "modules",
                "status": modules.status_code,
                "total_modules": modules_body.get("total_modules"),
                "sum_endpoints": sum(item["endpoint_total"] for item in modules_body.get("items", [])),
            }
        )

        observer_denied = None
        if observer_token:
            observer_denied = client.get(
                "/api/v1/developer-center/modules",
                headers={"Authorization": f"Bearer {observer_token}"},
            ).status_code
        scan_denied = None
        if observer_token:
            scan_denied = client.post(
                "/api/v1/developer-center/endpoints/scan",
                headers={"Authorization": f"Bearer {observer_token}"},
            ).status_code

        before_total = endpoints.json().get("total")
        scan1 = client.post("/api/v1/developer-center/endpoints/scan", headers=headers)
        scan2 = client.post("/api/v1/developer-center/endpoints/scan", headers=headers)
        evidence["steps"].append(
            {
                "step": "scan x2",
                "status": [scan1.status_code, scan2.status_code],
                "first": scan1.json(),
                "second": scan2.json(),
            }
        )

        # 真实业务请求（只读）
        read_corr = "p1b-accept-read"
        limits = client.get("/api/v1/admin/limits", headers={**headers, "X-Request-ID": read_corr})
        evidence["steps"].append(
            {"step": "admin.get_limits", "status": limits.status_code, "x_request_id": limits.headers.get("x-request-id")}
        )

        # 匿名请求（无 token）：必须记 anonymous，且不改变响应语义
        anon_corr = "p1b-accept-anon"
        anon = client.get("/api/v1/admin/limits", headers={"X-Request-ID": anon_corr})
        evidence["steps"].append({"step": "admin.get_limits(anon)", "status": anon.status_code})

        # developer-center 自身不落库（避免自我放大）
        dc_corr = "p1b-accept-dc"
        client.get("/api/v1/developer-center/overview", headers={**headers, "X-Request-ID": dc_corr})

        # 审计：写回原值（无功能变化，可回滚）
        current = {item["key"]: item["value"] for item in limits.json()["items"]}
        patch = client.patch(
            "/api/v1/admin/limits",
            json={"values": {"maintenance.read_only": current["maintenance.read_only"]}},
            headers=headers,
        )
        evidence["steps"].append({"step": "admin.patch_limits(same-value)", "status": patch.status_code})

        # 审计：工具写回原值（不改变任何能力）
        tools = client.get("/api/v1/tools", headers=headers)
        tool_ref = None
        if tools.status_code == 200:
            items = tools.json()
            items = items.get("items", items) if isinstance(items, dict) else items
            if items:
                tool_ref = items[0].get("tool_id") or items[0].get("id")
        tool_put = None
        if tool_ref:
            tool_put = client.put(
                f"/api/v1/tools/{tool_ref}",
                json={"execution_status": items[0].get("execution_status")},
                headers=headers,
            ).status_code
        evidence["steps"].append({"step": "tools.put(same-value)", "status": tool_put, "tool_ref": tool_ref})

        calls_api = client.get("/api/v1/developer-center/calls?limit=5", headers=headers)
        evidence["steps"].append({"step": "calls(limit=5)", "status": calls_api.status_code, "queue": calls_api.json().get("queue")})
        audits_api = client.get("/api/v1/developer-center/audit?limit=5", headers=headers)
        evidence["steps"].append({"step": "audit(limit=5)", "status": audits_api.status_code})

    facts = db_facts()
    read_row = db_call_row(read_corr)
    anon_row = db_call_row(anon_corr)
    dc_row = db_call_row(dc_corr)
    limits_audit = db_audit_row("limits.update")
    tool_audit = db_audit_row("tool.update", tool_ref)
    scan_audit = db_audit_row("developer_center.scan")
    snapshots = startup_snapshots()

    evidence["db_facts"] = facts
    evidence["observed"] = {
        "read_call_row": read_row,
        "anon_call_row": anon_row,
        "dc_call_row": dc_row,
        "limits_audit": limits_audit,
        "tool_audit": tool_audit,
        "scan_audit": scan_audit,
        "startup_snapshots": snapshots,
        "observer_status": {"modules": observer_denied, "scan": scan_denied},
    }

    endpoint_cols = set(facts["endpoint_cols"])
    call_cols = set(facts["call_cols"])
    audit_cols = set(facts["audit_cols"])
    levels = {item["level"] for item in facts["permission_levels"]}

    checks = {
        # 1. 迁移与结构
        "migration_head_is_0021": facts["migration_head"] == "0021_developer_center_alignment",
        "endpoint_new_cols_present": {"auth_type", "permission_level", "discovery_source", "is_active", "metadata_json"}
        <= endpoint_cols,
        "call_new_cols_present": {"actor_type", "route_class", "endpoint_id", "endpoint_identity"} <= call_cols,
        "audit_new_cols_present": {"actor_type", "source_ip"} <= audit_cols,
        # 2. 注册口径
        "overview_matches_db": registry["endpoint_total"] == facts["endpoints_active"]
        and registry["unique_paths"] == facts["unique_paths"]
        and registry["module_total"] == facts["modules"],
        "identity_unique": facts["duplicate_identities"] == 0,
        "identity_is_method_plus_path": facts["bad_identity"] == 0,
        "endpoint_total_gt_unique_paths": facts["endpoints_active"] > facts["unique_paths"],
        # 3. 权限口径
        "permission_level_populated": facts["null_permission_level"] == 0,
        "permission_level_enum_only": levels <= PERMISSION_LEVELS,
        # 4. 模块统计
        "modules_sum_equals_total": evidence["steps"][3]["sum_endpoints"] == facts["endpoints_active"],
        "modules_count_matches": modules_body.get("total_modules") == facts["modules"],
        # 5. 扫描幂等 + 权限
        "scan_ok_twice": scan1.status_code == 200
        and scan2.status_code == 200
        and scan1.json().get("ok") is True
        and scan2.json().get("ok") is True,
        "scan_idempotent": scan1.json().get("inserted") == 0
        and scan2.json().get("inserted") == 0
        and scan1.json().get("removed") == 0
        and scan2.json().get("removed") == 0
        and scan2.json().get("active") == before_total,
        "scan_and_modules_forbidden_for_observer": observer_denied in (403, None)
        and scan_denied in (403, None),
        "scan_audited": scan_audit is not None and scan_audit["result"] == "success",
        # 6. 调用观测
        "x_request_id_echoed": limits.headers.get("x-request-id") == read_corr,
        "call_row_recorded": read_row is not None and read_row["status_code"] == 200 and read_row["ok"] is True,
        "call_row_actor_type_user": bool(read_row) and read_row["actor_type"] == "user",
        "call_row_route_class_api": bool(read_row) and read_row["route_class"] == "api",
        "call_row_linked_endpoint": bool(read_row) and read_row["endpoint_identity"] == "GET /api/v1/admin/limits",
        "anon_call_recorded_as_anonymous": bool(anon_row) and anon_row["actor_type"] == "anonymous",
        "developer_center_not_recorded": dc_row is None,
        # 7. 审计
        "limits_audit_present": limits_audit is not None and limits_audit["result"] == "success",
        "limits_audit_has_request_context": bool(limits_audit)
        and bool(limits_audit["correlation_id"])
        and bool(limits_audit["source_ip"]),
        "limits_audit_actor_is_user": bool(limits_audit) and limits_audit["actor_type"] == "user",
        "tool_audit_present": tool_audit is not None,
        "tool_audit_has_before_after": bool(tool_audit)
        and bool(tool_audit["before_keys"])
        and bool(tool_audit["after_keys"]),
        "no_write_failures": body["observability"]["call_write_failures"] == 0
        and body["observability"]["audit_write_failures"] == 0,
        # 8. 重启幂等（真实启动日志）
        "restarts_idempotent": len(snapshots) >= 3
        and all(item["inserted"] == 0 and item["removed"] == 0 for item in snapshots[-3:])
        and len({item["active"] for item in snapshots[-3:]}) == 1,
    }
    evidence["checks"] = checks
    evidence["failed_checks"] = [name for name, ok in checks.items() if not ok]
    evidence["result"] = "PASS" if all(checks.values()) else "FAIL"
    OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"result": evidence["result"], "failed": evidence["failed_checks"]}, ensure_ascii=False, indent=2))
    print("evidence:", OUT)
    return 0 if evidence["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
