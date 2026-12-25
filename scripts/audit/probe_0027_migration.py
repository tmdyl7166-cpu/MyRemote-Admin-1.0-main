"""只读+副本库探针：验证迁移 0027（TASK-TOOL-001 工具台账补登 Syft / Grype）。

做法：复制真实库 test_database.db 到 %TEMP%，用副本库跑：
  当前（0027）→ 0026（降级）→ 0027（升级）→ 0027（再次 upgrade 验证幂等）。
真实库不被写入。只增/删 attack_tools 里 id 为 tool-syft / tool-grype 的两条种子行，
其余工具与项目业务数据必须一条不少。输出结构化结果并给出 RESULT PASS/FAIL。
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

TMP = Path(tempfile.mkdtemp(prefix="probe_0027_"))
COPY = TMP / "probe.db"
shutil.copy2(SRC, COPY)
os.environ["DATABASE_URL"] = f"sqlite:///{COPY.as_posix()}"

from alembic import command  # noqa: E402

from backend.db.migrate import build_alembic_config  # noqa: E402

SEED_IDS = ("tool-syft", "tool-grype")


def snapshot(label: str) -> dict:
    conn = sqlite3.connect(COPY)
    try:
        revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM attack_tools").fetchone()[0]
        seeds = conn.execute(
            "SELECT id, tool_key, group_key, status, binary_candidates FROM attack_tools "
            "WHERE id IN (?, ?) ORDER BY id",
            SEED_IDS,
        ).fetchall()
        other_tools = conn.execute(
            "SELECT COUNT(*) FROM attack_tools WHERE id NOT IN (?, ?)", SEED_IDS
        ).fetchone()[0]
        return {
            "label": label,
            "revision": revision,
            "attack_tools": total,
            "other_tools": other_tools,
            "seed_rows": [list(r) for r in seeds],
            "business_rows": {
                "test_campaigns": conn.execute("SELECT COUNT(*) FROM test_campaigns").fetchone()[0],
                "analysis_runs": conn.execute("SELECT COUNT(*) FROM analysis_runs").fetchone()[0],
                "permissions": conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0],
                "role_permissions": conn.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0],
                "project_memberships": conn.execute("SELECT COUNT(*) FROM project_memberships").fetchone()[0],
            },
        }
    finally:
        conn.close()


def main() -> int:
    cfg = build_alembic_config(os.environ["DATABASE_URL"])
    stages = []
    snapshot_before = snapshot("before")
    stages.append(snapshot_before)

    command.downgrade(cfg, "0026_project_source_profiles")
    stages.append(snapshot("after-downgrade"))

    command.upgrade(cfg, "0027_tool_lifecycle_seed")
    stages.append(snapshot("after-upgrade"))

    # 再次 upgrade（幂等）：不应产生重复行
    command.upgrade(cfg, "0027_tool_lifecycle_seed")
    stages.append(snapshot("after-replay"))

    for stage in stages:
        print(stage["label"].upper(), json.dumps(stage, ensure_ascii=False))

    before, down, up, replay = stages
    seed_keys = sorted(r[1] for r in up["seed_rows"])
    seed_ids = sorted(r[0] for r in up["seed_rows"])
    checks = {
        "before_at_0027": before["revision"] == "0027_tool_lifecycle_seed",
        "downgrade_revision": down["revision"] == "0026_project_source_profiles",
        "downgrade_seeds_removed": down["seed_rows"] == [],
        "downgrade_total_equals_other": down["attack_tools"] == down["other_tools"],
        "upgrade_revision": up["revision"] == "0027_tool_lifecycle_seed",
        "upgrade_seed_ids": seed_ids == ["tool-grype", "tool-syft"],
        "upgrade_seed_keys": seed_keys == ["grype", "syft"],
        "upgrade_seed_status_not_installed": all(r[3] == "not_installed" for r in up["seed_rows"]),
        "upgrade_total_is_other_plus_two": up["attack_tools"] == up["other_tools"] + 2,
        "replay_no_duplicates": replay["attack_tools"] == up["attack_tools"] and replay["seed_rows"] == up["seed_rows"],
        "other_tools_preserved": down["other_tools"] == before["other_tools"] == up["other_tools"] == replay["other_tools"],
        "business_data_preserved": up["business_rows"] == before["business_rows"] == replay["business_rows"],
    }
    print("CHECKS", json.dumps(checks, ensure_ascii=False))
    ok = all(checks.values())
    print("RESULT", "PASS" if ok else "FAIL", "| copy:", COPY)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())