"""Phase 0 基线事实采集（只读）

用途：把"当前仓库 + 当前数据库"的**真实**规模与业务行数一次性打印出来，
供 docs/status/FULL_REPOSITORY_AUDIT.md 的 Phase 0 基线章节引用。
不修改任何文件与数据；所有数字都来自本次运行。

复跑：$env:PYTHONPATH="."; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\phase0_facts.py
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "test_database.db"


def api_facts() -> dict:
    from backend.main import app

    schema = app.openapi()
    paths = schema.get("paths") or {}
    operations = 0
    by_module: dict[str, int] = {}
    for path, item in paths.items():
        for method in item:
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            operations += 1
            segment = path.split("/")
            module = segment[3] if len(segment) > 3 else "root"
            by_module[module] = by_module.get(module, 0) + 1
    return {
        "openapi_paths": len(paths),
        "operations": operations,
        "modules": len(by_module),
        "by_module": dict(sorted(by_module.items(), key=lambda kv: -kv[1])),
    }


def frontend_facts() -> dict:
    pages = sorted(p.stem for p in (ROOT / "frontend" / "src" / "pages").glob("*.tsx"))
    services = sorted(p.stem for p in (ROOT / "frontend" / "src" / "services").glob("*.ts"))
    tests = sorted(p.name for p in (ROOT / "frontend" / "src" / "test").glob("*.test.tsx"))
    return {"pages": len(pages), "services": len(services), "page_tests": len(tests)}


def db_facts() -> dict:
    if not DB_PATH.exists():
        return {"error": "test_database.db 不存在"}
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        revision = cur.execute("SELECT version_num FROM alembic_version").fetchone()
        counts = {}
        for table in (
            "attack_tools",
            "test_tools",
            "capability_catalog",
            "permissions",
            "role_permissions",
            "roles",
            "users",
            "user_roles",
            "project_memberships",
            "test_campaigns",
            "test_environments",
            "environment_targets",
            "test_tasks",
            "task_executions",
            "task_events",
            "evidence_records",
            "reports",
            "analysis_runs",
            "project_profiles",
            "project_source_scans",
        ):
            if table in tables:
                counts[table] = cur.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        return {
            "revision": revision[0] if revision else None,
            "tables": len(tables),
            "counts": counts,
        }
    finally:
        conn.close()


def main() -> None:
    facts = {
        "api": api_facts(),
        "frontend": frontend_facts(),
        "db": db_facts(),
    }
    print(json.dumps(facts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
