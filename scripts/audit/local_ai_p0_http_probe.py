"""LOCAL_AI P0 真实 HTTP 探测（只针对临时数据库副本，不触碰仓库根 test_database.db）。

流程：
  1. sqlite backup 把 test_database.db 复制到临时目录；
  2. 环境变量把 DATABASE_URL / EVIDENCE_STORAGE_PATH 指向临时目录，ENVIRONMENT=test，
     关闭开发者中心注册/观测/本地 Worker，再导入 backend.main:app；
  3. 用 fastapi.testclient.TestClient 走真实 ASGI 请求（含 lifespan，真实路由/鉴权/依赖/序列化）；
  4. 签发内存 JWT（不落盘、不输出），验证匿名 401、管理员可用、非管理员受限；
  5. 输出 docs/status/evidence/local_ai_p0_http_probe.json。

用法（仓库根目录）：
  $env:PYTHONPATH="."; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\local_ai_p0_http_probe.py
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "status" / "evidence" / "local_ai_p0_http_probe.json"
DB_PATH = ROOT / "test_database.db"
TMP_ROOT = Path(tempfile.mkdtemp(prefix="local_ai_p0_http_"))
DB_COPY = TMP_ROOT / "test_database_copy.db"
EVIDENCE_TMP = TMP_ROOT / "evidence"
EVIDENCE_TMP.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))

src = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
dst = sqlite3.connect(str(DB_COPY))
try:
    src.backup(dst)
finally:
    dst.close()
    src.close()

os.environ["DATABASE_URL"] = f"sqlite:///{DB_COPY.as_posix()}"
os.environ["ENVIRONMENT"] = "test"
os.environ["DEVELOPER_CENTER_REGISTRY_ENABLED"] = "false"
os.environ["OBSERVABILITY_ENABLED"] = "false"
os.environ["LOCAL_WORKER_ENABLED"] = "false"
os.environ["EVIDENCE_STORAGE_PATH"] = str(EVIDENCE_TMP)
os.environ["SECRET_KEY"] = "local-ai-p0-http-probe-only-" + "x" * 40

from fastapi.testclient import TestClient  # noqa: E402

from backend.core.security import create_access_token  # noqa: E402
from backend.db.base import SessionLocal  # noqa: E402
from backend.db.models import Users  # noqa: E402
from backend.main import app  # noqa: E402

generated_at = datetime.now(timezone.utc).isoformat()
steps: list[dict] = []
checks: dict[str, bool] = {}


def issue_token(*, superuser: bool) -> str:
    db = SessionLocal()
    try:
        q = db.query(Users).filter(Users.is_active.is_(True))
        user = q.filter(Users.is_superuser.is_(True)).first() if superuser else q.filter(Users.is_superuser.is_(False)).first()
        if user is None:
            raise RuntimeError("no matching user")
        return create_access_token(subject=user.id)
    finally:
        db.close()


def shape(payload) -> dict:
    if isinstance(payload, dict):
        return {"type": "object", "keys": sorted(payload.keys())[:20]}
    if isinstance(payload, list):
        return {"type": "array", "length": len(payload)}
    return {"type": type(payload).__name__}


def record(name: str, method: str, path: str, role: str, resp, expect: tuple[int, ...]) -> None:
    try:
        body = resp.json()
    except Exception:
        body = None
    steps.append({
        "name": name,
        "method": method,
        "path": path,
        "role": role,
        "status_code": resp.status_code,
        "expected_status_in": list(expect),
        "pass": resp.status_code in expect,
        "response_shape": shape(body),
        "response_code": body.get("code") if isinstance(body, dict) and "code" in body else None,
    })
    checks[name] = resp.status_code in expect


with TestClient(app) as client:
    health = client.get("/health")
    record("health_no_auth", "GET", "/health", "anonymous", health, (200,))
    if health.status_code == 200:
        hb = health.json()
        steps[-1]["schema_revision"] = hb.get("schema_revision")
        steps[-1]["database"] = hb.get("database")
        checks["health_reports_revision_0035"] = hb.get("schema_revision") == "0035_execution_control"

    status_resp = client.get("/api/v1/status")
    record("api_status_no_auth", "GET", "/api/v1/status", "anonymous", status_resp, (200,))

    openapi_resp = client.get("/openapi.json")
    record("openapi_schema", "GET", "/openapi.json", "anonymous", openapi_resp, (200,))
    if openapi_resp.status_code == 200:
        oa = openapi_resp.json()
        paths = oa.get("paths") or {}
        ops = sum(
            1 for item in paths.values() for m in item
            if m.lower() in {"get", "post", "put", "patch", "delete"}
        )
        steps[-1]["openapi_paths"] = len(paths)
        steps[-1]["openapi_operations"] = ops
        checks["openapi_has_routes"] = len(paths) > 0 and ops > 0

    record("auth_me_anonymous_401", "GET", "/api/v1/auth/me", "anonymous", client.get("/api/v1/auth/me"), (401,))
    record("tools_anonymous_401", "GET", "/api/v1/tools", "anonymous", client.get("/api/v1/tools"), (401,))
    record(
        "login_wrong_password_401",
        "POST",
        "/api/v1/auth/login",
        "anonymous",
        client.post("/api/v1/auth/login", json={"username": "__probe_no_such_user__", "password": "x"}),
        (401, 422),
    )

    admin_token = issue_token(superuser=True)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    me = client.get("/api/v1/auth/me", headers=admin_headers)
    record("auth_me_superuser", "GET", "/api/v1/auth/me", "superuser", me, (200,))

    for name, path in [
        ("workflows_list_read", "/api/v1/workflows"),
        ("workflow_node_types_read", "/api/v1/workflows/node-types"),
        ("tools_list_read", "/api/v1/tools"),
        ("capabilities_inventory_read", "/api/v1/capabilities/inventory"),
        ("findings_list_read", "/api/v1/findings"),
        ("task_queue_jobs_read", "/api/v1/task-queue/jobs"),
        ("developer_center_overview_read", "/api/v1/developer-center/overview"),
        ("admin_permissions_read", "/api/v1/admin/permissions"),
    ]:
        resp = client.get(path, headers=admin_headers)
        record(name, "GET", path, "superuser", resp, (200,))

    node_types = client.get("/api/v1/workflows/node-types", headers=admin_headers)
    if node_types.status_code == 200:
        nb = node_types.json()
        steps[-1]["node_types"] = nb.get("node_types") if isinstance(nb, dict) else nb
        types_raw = nb.get("node_types") if isinstance(nb, dict) else None
        types = [
            (t.get("type") or t.get("key") or t.get("name")) if isinstance(t, dict) else t
            for t in (types_raw or [])
        ]
        checks["workflow_node_types_only_base_four"] = set(types) == {"start", "tool", "approval", "end"}
        steps[-1]["node_type_keys"] = sorted(str(t) for t in types)

    workflows = client.get("/api/v1/workflows", headers=admin_headers)
    if workflows.status_code == 200:
        wb = workflows.json()
        if isinstance(wb, dict):
            steps[-1]["total"] = wb.get("total")
        elif isinstance(wb, list):
            steps[-1]["total"] = len(wb)

    non_super_token = None
    try:
        non_super_token = issue_token(superuser=False)
    except Exception:
        non_super_token = None
    if non_super_token:
        nh = {"Authorization": f"Bearer {non_super_token}"}
        record("auth_me_non_superuser", "GET", "/api/v1/auth/me", "non_superuser", client.get("/api/v1/auth/me", headers=nh), (200,))
        record("admin_permissions_non_superuser_forbidden", "GET", "/api/v1/admin/permissions", "non_superuser", client.get("/api/v1/admin/permissions", headers=nh), (403,))
        record("developer_center_non_superuser_guard", "GET", "/api/v1/developer-center/overview", "non_superuser", client.get("/api/v1/developer-center/overview", headers=nh), (200, 403))

result = "PASS" if all(checks.values()) and bool(checks) else "FAIL"
payload = {
    "generated_at": generated_at,
    "base": "in-process TestClient(backend.main:app) on temporary sqlite copy",
    "actor_tokens_persisted": False,
    "steps": steps,
    "checks": checks,
    "failed_checks": [k for k, v in checks.items() if not v],
    "result": result,
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({
    "result": result,
    "failed_checks": payload["failed_checks"],
    "steps": len(steps),
    "evidence": str(OUT),
}, ensure_ascii=False, indent=1))

shutil.rmtree(TMP_ROOT, ignore_errors=True)
raise SystemExit(0 if result == "PASS" else 1)