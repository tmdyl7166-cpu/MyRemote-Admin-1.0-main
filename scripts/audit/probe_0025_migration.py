r"""0025 迁移升级/回滚探针（在数据库副本上执行，不碰真实库）。

用法（仓库根目录）：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe probe_0025_migration.py
"""

import os
import shutil
import sqlite3
from pathlib import Path

from alembic import command

from backend.db.migrate import build_alembic_config

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "test_database.db"
DST = Path(os.environ.get("TEMP", ".")) / "p0025_probe.db"


def columns(conn, table):
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


def indexes(conn, table):
    return [row[1] for row in conn.execute(f"PRAGMA index_list({table})")]


def snapshot(label):
    conn = sqlite3.connect(DST)
    rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    out = {"label": label, "revision": rev[0] if rev else None}
    for table in (
        "analysis_runs",
        "crawl_runs",
        "content_jobs",
        "egress_profiles",
        "laboratories",
        "audit_log",
    ):
        out[table] = {
            "has_project_id": "project_id" in columns(conn, table),
            "has_campaign_id": "campaign_id" in columns(conn, table),
            "indexes": [i for i in indexes(conn, table) if "project_id" in i or "campaign_id" in i],
            "rows": conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
            "unassigned": (
                conn.execute(f"SELECT COUNT(*) FROM {table} WHERE project_id IS NULL").fetchone()[0]
                if "project_id" in columns(conn, table)
                else None
            ),
        }
    out["permissions"] = conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
    out["role_permissions"] = conn.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
    out["new_codes"] = [
        r[0]
        for r in conn.execute(
            "SELECT codename FROM permissions WHERE codename LIKE 'developer.center%' ORDER BY codename"
        )
    ]
    conn.close()
    return out


def main():
    if DST.exists():
        DST.unlink()
    shutil.copyfile(SRC, DST)
    url = f"sqlite:///{DST.as_posix()}"
    print("copy:", DST)

    cfg = build_alembic_config(url)
    # 副本若已经停在 0025（真实库升级后的常态），先降回 0024，保证 before 基线一致
    current = snapshot("probe-current")["revision"]
    if current == "0025_project_scope_extensions":
        command.downgrade(cfg, "0024_auth_rbac_project_scope")
        print("copy was already at 0025 -> downgraded to 0024 for baseline")

    before = snapshot("before")
    print("BEFORE", before)

    command.upgrade(cfg, "0025_project_scope_extensions")
    after = snapshot("after-upgrade")
    print("AFTER UPGRADE", after)

    command.downgrade(cfg, "0024_auth_rbac_project_scope")
    rolled = snapshot("after-downgrade")
    print("AFTER DOWNGRADE", rolled)

    command.upgrade(cfg, "0025_project_scope_extensions")
    again = snapshot("after-reupgrade")
    print("AFTER REUPGRADE", again)

    ok = (
        before["revision"] == "0024_auth_rbac_project_scope"
        and after["revision"] == "0025_project_scope_extensions"
        and all(after[t]["has_project_id"] for t in ("analysis_runs", "crawl_runs", "content_jobs", "egress_profiles", "laboratories"))
        and after["audit_log"]["has_campaign_id"]
        and after["permissions"] == 46
        and after["role_permissions"] == 93
        and after["new_codes"] == ["developer.center.project.read", "developer.center.read"]
        and rolled["revision"] == "0024_auth_rbac_project_scope"
        and not rolled["analysis_runs"]["has_project_id"]
        and not rolled["audit_log"]["has_campaign_id"]
        and rolled["permissions"] == 44
        and rolled["role_permissions"] == 88
        and all(rolled[t]["rows"] == before[t]["rows"] for t in ("analysis_runs", "crawl_runs", "content_jobs", "egress_profiles", "laboratories", "audit_log"))
        and again["permissions"] == 46
    )
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
