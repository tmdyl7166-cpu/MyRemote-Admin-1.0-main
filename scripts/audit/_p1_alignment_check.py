"""副本库校验 0021：升级 → 收列 → 降级 → 再升级（不触碰仓库真实库）。

用法（仓库根）：
    $env:PYTHONPATH="."
    .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\_p1_alignment_check.py
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE = REPO_ROOT / "test_database.db"
TARGET = Path(tempfile.gettempdir()) / "p1-alignment-test.db"

if not SOURCE.exists():
    raise SystemExit(f"真实库不存在：{SOURCE}")
shutil.copy2(SOURCE, TARGET)
os.environ["DATABASE_URL"] = f"sqlite:///{TARGET.as_posix()}"

from alembic import command  # noqa: E402

from backend.db.migrate import build_alembic_config, current_revision  # noqa: E402

EXPECT_ENDPOINT = {"auth_type", "permission_level", "discovery_source", "is_active", "metadata_json"}
EXPECT_CALL = {"endpoint_id", "endpoint_identity", "actor_type", "route_class"}
EXPECT_AUDIT = {"actor_type", "source_ip"}


def cols(table: str) -> set:
    con = sqlite3.connect(TARGET)
    try:
        return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}
    finally:
        con.close()


def main() -> int:
    cfg = build_alembic_config()
    print("copy:", TARGET)
    print("start revision:", current_revision())

    command.upgrade(cfg, "head")
    print("after upgrade:", current_revision())
    print("api_endpoints new cols:", sorted(EXPECT_ENDPOINT & cols("api_endpoints")))
    print("api_calls new cols:", sorted(EXPECT_CALL & cols("api_calls")))
    print("audit_log new cols:", sorted(EXPECT_AUDIT & cols("audit_log")))

    con = sqlite3.connect(TARGET)
    try:
        rows = con.execute(
            "SELECT auth_type, permission_level, is_active, discovery_source FROM api_endpoints LIMIT 3"
        ).fetchall()
        print("backfilled sample:", rows)
        print("active count:", con.execute("SELECT count(*) FROM api_endpoints WHERE is_active = 1").fetchone()[0])
        print(
            "auth_type dist:",
            con.execute("SELECT auth_type, count(*) FROM api_endpoints GROUP BY auth_type").fetchall(),
        )
        print(
            "permission_level dist:",
            con.execute(
                "SELECT permission_level, count(*) FROM api_endpoints GROUP BY permission_level"
            ).fetchall(),
        )
        print(
            "call actor_type dist:",
            con.execute("SELECT actor_type, count(*) FROM api_calls GROUP BY actor_type").fetchall(),
        )
        # 重复执行 upgrade 不应报错、不应重复加列
        command.upgrade(cfg, "head")
        print("repeat upgrade ok; endpoint cols:", len(cols("api_endpoints")))

        command.downgrade(cfg, "0020_developer_center_core")
        print("after downgrade:", current_revision())
        print("new cols removed:", not (EXPECT_ENDPOINT & cols("api_endpoints")))
        print("legacy cols kept:", {"endpoint_identity", "method", "path", "status"} <= cols("api_endpoints"))

        command.upgrade(cfg, "head")
        print("re-upgrade:", current_revision())
        print("re-added cols:", sorted(EXPECT_ENDPOINT & cols("api_endpoints")))
    finally:
        con.close()

    kept = sqlite3.connect(TARGET)
    try:
        print("api_endpoints rows:", kept.execute("SELECT count(*) FROM api_endpoints").fetchone()[0])
        print("api_calls rows:", kept.execute("SELECT count(*) FROM api_calls").fetchone()[0])
        print("audit_log rows:", kept.execute("SELECT count(*) FROM audit_log").fetchone()[0])
    finally:
        kept.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
