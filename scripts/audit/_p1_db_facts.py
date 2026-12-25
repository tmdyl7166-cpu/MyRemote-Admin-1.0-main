"""打印 P1 相关真实库事实（只读）：head、表数、三张新表行数、快照分布。

用法（仓库根）：
    $env:PYTHONPATH="."
    .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\_p1_db_facts.py
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DB = REPO_ROOT / "test_database.db"


def main() -> int:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    cur = conn.cursor()
    tables = cur.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchone()[0]
    head = cur.execute("SELECT version_num FROM alembic_version").fetchone()
    print("db", DB)
    print("head", head[0] if head else None)
    print("tables", tables)
    for name in ("api_endpoints", "api_calls", "audit_log"):
        rows = cur.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        print(name, rows)

    auth = Counter(
        r[0] for r in cur.execute("SELECT auth_kind FROM api_endpoints").fetchall()
    )
    print("auth_kind", dict(auth))
    src = Counter(
        r[0] for r in cur.execute("SELECT permission_source FROM api_endpoints").fetchall()
    )
    print("auth_source", dict(src))
    status = Counter(
        r[0] for r in cur.execute("SELECT status FROM api_endpoints").fetchall()
    )
    print("status", dict(status))
    paths = cur.execute("SELECT count(DISTINCT path) FROM api_endpoints").fetchone()[0]
    print("unique_paths", paths)
    methods = Counter(
        r[0] for r in cur.execute("SELECT method FROM api_endpoints").fetchall()
    )
    print("methods", dict(methods))

    calls_status = Counter(
        r[0] for r in cur.execute("SELECT status_code FROM api_calls").fetchall()
    )
    print("api_calls_status", dict(sorted(calls_status.items())))
    audit_actions = Counter(
        r[0] for r in cur.execute("SELECT action FROM audit_log").fetchall()
    )
    print("audit_actions", dict(audit_actions))
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
