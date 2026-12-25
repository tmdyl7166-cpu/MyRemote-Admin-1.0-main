"""只读+副本库探针：验证迁移 0026 的升级 / 降级 / 重放与权限码计数。

做法：复制真实库 test_database.db 到 %TEMP%，用副本库跑：
  0025（现状）→ 0026（升级）→ 0025（降级）→ 0026（重放）。
真实库不被写入。输出结构化结果并给出 RESULT PASS/FAIL。
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "test_database.db"

TMP = Path(tempfile.mkdtemp(prefix="probe_0026_"))
COPY = TMP / "probe.db"
shutil.copy2(SRC, COPY)
os.environ["DATABASE_URL"] = f"sqlite:///{COPY.as_posix()}"

from alembic import command  # noqa: E402

from backend.db.migrate import build_alembic_config  # noqa: E402


def snapshot(label: str) -> dict:
    conn = sqlite3.connect(COPY)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        data = {"label": label, "revision": revision, "table_count": len(tables)}
        data["has_profiles"] = "project_profiles" in tables
        data["has_scans"] = "project_source_scans" in tables
        data["permissions"] = conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
        data["role_permissions"] = conn.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
        if "project_profiles" in tables:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(project_profiles)")]
            data["profile_columns"] = cols
            data["profile_unique_project"] = bool(
                [r for r in conn.execute("PRAGMA index_list(project_profiles)") if r[2] == 1]
            )
        if "project_source_scans" in tables:
            data["scan_columns"] = [r[1] for r in conn.execute("PRAGMA table_info(project_source_scans)")]
        row = conn.execute(
            "SELECT id, codename FROM permissions WHERE codename = 'developer.center.project.manage'"
        ).fetchone()
        data["new_permission"] = {"present": row is not None}
        if row:
            data["new_permission"]["roles"] = [
                r[0]
                for r in conn.execute(
                    "SELECT roles.code FROM role_permissions "
                    "JOIN roles ON roles.id = role_permissions.role_id "
                    "WHERE role_permissions.permission_id = ? ORDER BY roles.code",
                    (row[0],),
                )
            ]
        # 既有业务数据必须一条不少
        data["business_rows"] = {
            "test_campaigns": conn.execute("SELECT COUNT(*) FROM test_campaigns").fetchone()[0],
            "analysis_runs": conn.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0],
            "lab_events": conn.execute("SELECT COUNT(*) FROM lab_events").fetchone()[0],
        }
        return data
    finally:
        conn.close()


def main() -> int:
    cfg = build_alembic_config(os.environ["DATABASE_URL"])
    stages = []
    # 真实库可能已在更高 revision（如 0027），先把副本归一化到 0026 再开始往返
    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    if current == "0027_tool_lifecycle_seed":
        command.downgrade(cfg, "0026_project_source_profiles")
    stages.append(snapshot("before"))

    command.upgrade(cfg, "0026_project_source_profiles")
    stages.append(snapshot("after-upgrade"))

    command.downgrade(cfg, "0025_project_scope_extensions")
    stages.append(snapshot("after-downgrade"))

    command.upgrade(cfg, "0026_project_source_profiles")
    stages.append(snapshot("after-reupgrade"))

    for stage in stages:
        print(stage["label"].upper(), json.dumps(stage, ensure_ascii=False))

    after_up = stages[1]
    after_down = stages[2]
    after_re = stages[3]
    checks = {
        "upgrade_revision": after_up["revision"] == "0026_project_source_profiles",
        "upgrade_tables": after_up["has_profiles"] and after_up["has_scans"],
        "upgrade_permission": after_up["new_permission"]["present"],
        "upgrade_permission_superadmin_only": after_up["new_permission"].get("roles") == ["superadmin"],
        "upgrade_permission_count_47": after_up["permissions"] == 47,
        "profile_unique_project": after_up.get("profile_unique_project") is True,
        "downgrade_revision": after_down["revision"] == "0025_project_scope_extensions",
        "downgrade_tables_dropped": not after_down["has_profiles"] and not after_down["has_scans"],
        "downgrade_permission_removed": not after_down["new_permission"]["present"],
        "downgrade_permission_count_46": after_down["permissions"] == 46,
        "replay_ok": after_re["has_profiles"] and after_re["has_scans"] and after_re["permissions"] == 47,
        "business_data_preserved": all(
            after_re["business_rows"] == stages[0]["business_rows"] for _ in [0]
        ),
    }
    print("CHECKS", json.dumps(checks, ensure_ascii=False))
    ok = all(checks.values())
    print("RESULT", "PASS" if ok else "FAIL", "| copy:", COPY)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
