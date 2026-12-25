r"""DOC（Developer & Operations Control Center）能力事实盘点（只读）。

用途：为 TASK-DOC-001 审计报告提供可复现的事实底稿，不做任何写操作。

输出：docs/status/doc_audit_facts.json
用法（仓库根目录）：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\doc_capability_audit.py
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SNAPSHOT = REPO / "docs" / "api" / "api_inventory_snapshot.json"
DB = REPO / "test_database.db"
OUT = REPO / "docs" / "status" / "doc_audit_facts.json"

BACKEND = REPO / "backend"
FRONTEND_SRC = REPO / "frontend" / "src"

# 审计关注的 22 类能力 → 关键字（在代码里搜真实实现痕迹）
KEYWORDS = {
    "project_profile": ["campaign_code", "tech_stack", "source_root", "repository_url", "commit"],
    "git": ["git", "rev-parse", "commit_sha"],
    "llm": ["llama", "openai", "ollama", "model_name", "chat/completions"],
    "build": ["build_jobs", "docker build", "npm run build", "gradle", "maven"],
    "deploy": ["deploy", "release", "rollback"],
    "schedule": ["schedule", "cron", "interval", "apscheduler"],
    "logs": ["runtime_logs", "error_logs", "log_level"],
    "monitor": ["health", "watchdog", "metrics"],
}


def module_of(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 3 and parts[0] == "api" and parts[1] == "v1":
        return parts[2]
    return parts[0] if parts else "root"


def scan_keywords() -> dict:
    hits: dict[str, list[str]] = {}
    files = []
    for base in (BACKEND, FRONTEND_SRC):
        for p in base.rglob("*"):
            if p.suffix not in {".py", ".ts", ".tsx"}:
                continue
            if any(part in {"__pycache__", "node_modules", "dist", "venv", ".venv", "site-packages"} for part in p.parts):
                continue
            files.append(p)
    for label, words in KEYWORDS.items():
        found = []
        for p in files:
            try:
                text = p.read_text(encoding="utf-8", errors="ignore").lower()
            except OSError:
                continue
            if any(w.lower() in text for w in words):
                found.append(str(p.relative_to(REPO)).replace("\\", "/"))
        hits[label] = sorted(found)
    return hits


def main() -> int:
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    routes_by_module: dict[str, list[dict]] = defaultdict(list)
    for r in snap["routes"]:
        routes_by_module[module_of(r["path"])].append(
            {"method": r["method"], "path": r["path"], "operation_id": r["operation_id"]}
        )

    pages = snap.get("pages", {})
    page_prefixes = {}
    for name, calls in pages.items():
        prefixes = sorted({"/" + c["path"].strip("/").split("/")[0] for c in calls if c.get("path")})
        page_prefixes[name] = {"call_count": len(calls), "prefixes": prefixes}

    conn = sqlite3.connect(DB)
    table_rows = {
        row[0]: conn.execute(f'SELECT COUNT(*) FROM "{row[0]}"').fetchone()[0]
        if not row[0].startswith("sqlite_")
        else None
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    }
    revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    counts = {}
    for table in ("permissions", "role_permissions", "roles", "project_memberships", "users"):
        try:
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.Error:
            counts[table] = None
    conn.close()

    facts = {
        "generated_from": {
            "snapshot": str(SNAPSHOT.relative_to(REPO)).replace("\\", "/"),
            "database": str(DB.relative_to(REPO)).replace("\\", "/"),
        },
        "revision": revision,
        "openapi_paths": snap["openapi_paths"],
        "operations": snap["operation_count"],
        "route_count": snap["route_count"],
        "table_count": len([t for t in table_rows if t != "alembic_version"]),
        "table_count_including_alembic": len(table_rows),
        "core_counts": counts,
        "modules": {k: {"count": len(v), "items": v} for k, v in sorted(routes_by_module.items())},
        "pages": page_prefixes,
        "table_rows": table_rows,
        "keyword_hits": scan_keywords(),
    }
    OUT.write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {OUT} rows={len(table_rows)} modules={len(routes_by_module)} pages={len(pages)}")
    print("revision", revision, "counts", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
