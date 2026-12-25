"""副本库探针：验证迁移 0028（TASK-FIND-001 统一发现项 + 发现项权限码）。

做法：复制真实库 `test_database.db` 到 %TEMP%，在副本上跑：
  当前（0028）→ 0027（降级）→ 0028（升级）→ 0028（再次 upgrade 验证幂等）。
真实库不被写入。

校验点：
1. 降级后 `findings` / `finding_events` 表消失，`permissions` 回到 47、`role_permissions` 回到 94；
2. 升级后两表存在、`permissions` = 49、`role_permissions` = 100，且 `findings` 初始为 0 行；
3. 重复 upgrade 不产生重复权限行；
4. 项目 / 任务 / 证据等既有业务行数在升降级前后完全一致。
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

TMP = Path(tempfile.mkdtemp(prefix="probe_0028_"))
COPY = TMP / "probe.db"
shutil.copy2(SRC, COPY)
os.environ["DATABASE_URL"] = f"sqlite:///{COPY.as_posix()}"

from alembic import command  # noqa: E402

from backend.db.migrate import build_alembic_config  # noqa: E402

BUSINESS_TABLES = (
    "test_campaigns",
    "test_tasks",
    "task_executions",
    "task_events",
    "evidence_records",
    "attack_tools",
    "capability_catalog",
    "project_memberships",
    "project_profiles",
    "project_source_scans",
    "analysis_runs",
)


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def snapshot(label: str) -> dict:
    conn = sqlite3.connect(COPY)
    try:
        revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        tables = _tables(conn)
        findings_count = (
            conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0] if "findings" in tables else None
        )
        events_count = (
            conn.execute("SELECT COUNT(*) FROM finding_events").fetchone()[0]
            if "finding_events" in tables
            else None
        )
        return {
            "label": label,
            "revision": revision,
            "has_findings": "findings" in tables,
            "has_finding_events": "finding_events" in tables,
            "findings": findings_count,
            "finding_events": events_count,
            "permissions": conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0],
            "role_permissions": conn.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0],
            "finding_permissions": [
                row[0]
                for row in conn.execute(
                    "SELECT codename FROM permissions WHERE codename LIKE 'finding.%' ORDER BY codename"
                )
            ],
            "business_rows": {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in BUSINESS_TABLES
                if table in tables
            },
        }
    finally:
        conn.close()


def main() -> int:
    cfg = build_alembic_config(os.environ["DATABASE_URL"])
    before = snapshot("before")
    if before["revision"] != "0028_findings_and_events":
        # 真实库可能仍停在 0027：先在副本上补齐到 0028，再开始升降级验证
        command.upgrade(cfg, "0028_findings_and_events")
        before = snapshot("after-first-upgrade")
    command.downgrade(cfg, "0027_tool_lifecycle_seed")
    down = snapshot("after-downgrade")
    command.upgrade(cfg, "0028_findings_and_events")
    up = snapshot("after-upgrade")
    command.upgrade(cfg, "0028_findings_and_events")
    replay = snapshot("after-replay")

    for stage in (before, down, up, replay):
        print(stage["label"].upper(), json.dumps(stage, ensure_ascii=False))

    checks = {
        "before_at_0028": before["revision"] == "0028_findings_and_events",
        "before_has_findings": before["has_findings"] and before["has_finding_events"],
        "before_permissions_49": before["permissions"] == 49,
        "before_role_permissions_100": before["role_permissions"] == 100,
        "downgrade_revision": down["revision"] == "0027_tool_lifecycle_seed",
        "downgrade_tables_dropped": not down["has_findings"] and not down["has_finding_events"],
        "downgrade_permissions_47": down["permissions"] == 47,
        "downgrade_role_permissions_94": down["role_permissions"] == 94,
        "downgrade_codes_removed": down["finding_permissions"] == [],
        "upgrade_revision": up["revision"] == "0028_findings_and_events",
        "upgrade_tables_created": up["has_findings"] and up["has_finding_events"],
        "upgrade_tables_empty": up["findings"] == 0 and up["finding_events"] == 0,
        "upgrade_permissions_49": up["permissions"] == 49,
        "upgrade_role_permissions_100": up["role_permissions"] == 100,
        "upgrade_codes": up["finding_permissions"] == ["finding.manage", "finding.read"],
        "replay_no_duplicate_permissions": replay["permissions"] == up["permissions"]
        and replay["role_permissions"] == up["role_permissions"],
        "business_rows_preserved": up["business_rows"] == before["business_rows"] == replay["business_rows"],
    }
    print("CHECKS", json.dumps(checks, ensure_ascii=False))
    ok = all(checks.values())
    print("RESULT", "PASS" if ok else "FAIL", "| copy:", COPY)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
