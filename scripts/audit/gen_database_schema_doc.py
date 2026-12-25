r"""重新生成 docs/architecture/DATABASE_SCHEMA.md（只读真实库 + ORM 模型，不抄旧文档）。

用法（仓库根目录执行）：$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\gen_database_schema_doc.py
"""
import io
import re
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "test_database.db"
OUT = ROOT / "docs" / "architecture" / "DATABASE_SCHEMA.md"

GROUPS = [
    ("2.1 身份与权限（0024 本轮新增两张关系表）", [
        "users", "roles", "user_roles", "permissions", "role_permissions", "project_memberships"]),
    ("2.2 项目 / 环境 / 目标 / 凭据", [
        "test_campaigns", "test_environments", "environment_targets", "environment_checks", "credentials"]),
    ("2.3 场景 / 工具 / 任务 / 策略", [
        "attack_scenarios", "test_tools", "attack_tools", "tool_imports", "test_tasks", "task_steps",
        "task_executions", "task_events", "task_approvals", "policy_evaluations"]),
    ("2.4 证据与报告", ["evidence_records", "network_evidence", "reports"]),
    ("2.5 能力目录", ["capability_catalog"]),
    ("2.6 三级攻防模式", ["operation_mode_configs", "operation_mode_history", "mode_policy_versions"]),
    ("2.7 出口 / 采集 / 分析", ["egress_profiles", "crawl_runs", "analysis_runs", "content_jobs", "content_matches"]),
    ("2.8 设备测试中心与平台限制", [
        "laboratories", "lab_devices", "lab_consents", "lab_tasks", "lab_events", "platform_limits"]),
    ("2.9 信息获取能力记录", ["info_capability_records"]),
    ("2.10 远程靶场", ["range_targets", "range_checks"]),
    ("2.11 观测与审计", ["api_endpoints", "api_calls", "audit_log"]),
    ("2.12 项目源码档案与静态扫描（PI-001 / 迁移 0026 新增）", [
        "project_profiles", "project_source_scans"]),
    ("2.13 框架表", ["alembic_version"]),
]

c = sqlite3.connect(DB)
q = lambda s, *a: c.execute(s, a).fetchall()

tables = [r[0] for r in q("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
rows = {t: q(f'select count(*) from "{t}"')[0][0] for t in tables}
rev = q("select version_num from alembic_version")[0][0]
migrations = sorted(p.name for p in (ROOT / "backend" / "alembic" / "versions").glob("0*.py"))

from backend.db.models import Base  # noqa: E402

orm = sorted(Base.metadata.tables.keys())
only_db = [t for t in tables if t not in orm and t != "alembic_version"]
only_orm = [t for t in orm if t not in tables]

L = []
L.append("# 数据库结构与迁移说明（DATABASE_SCHEMA）\n")
L.append("> 生成方式：对**当前真实库** `test_database.db` 执行 `PRAGMA table_info` / `PRAGMA foreign_key_list` + 读取 `backend/db/models.py` 的 ORM 元数据，逐表导出（**不是**从旧文档抄写，脚本为 `scripts/audit/gen_database_schema_doc.py`）。")
L.append(f"> 生成时点：{datetime.now().strftime('%Y-%m-%d %H:%M')} · 迁移 head：`{rev}` · 库中实际表：**{len(tables)} 张**")
L.append("> 上一版本文档停留在 `0019` / 38 张表，已整体重写；数字一律以本页实测为准。\n")
L.append("---\n")
L.append("## 1. 关键事实\n")
L.append("| 项 | 实测值 |\n|---|---|")
L.append(f"| Alembic 版本 | {len(migrations)} 个：`{migrations[0][:-3]}` … `{migrations[-1][:-3]}` |")
L.append(f"| 库中实际表 | **{len(tables)} 张**（含 `alembic_version`） |")
L.append(f"| ORM 模型表 | **{len(orm)} 张**（`backend/db/models.py`） |")
L.append(f"| 只有表没有模型 | {('、'.join(only_db) or '无')} |")
L.append(f"| 只有模型没有表 | {('、'.join(only_orm) or '无')} |")
L.append(f"| 种子/现库行数 | roles {rows['roles']}、permissions {rows['permissions']}、role_permissions {rows['role_permissions']}、"
         f"user_roles {rows['user_roles']}、project_memberships {rows['project_memberships']} |")
L.append("| 迁移入口 | `backend/db/migrate.py`（`current / head / verify / upgrade [--no-backup]`；降级用 `alembic.command.downgrade`） |")
L.append("| 中文 Windows 兼容 | `migrate.py` 以 UTF-8 读 `alembic.ini`（Alembic 默认按 locale 编码，GBK 下会崩） |")
L.append("\n---\n")
L.append(f"## 2. 表清单与列（{len(tables)} 张，方括号内为真实行数）\n")

for title, names in GROUPS:
    L.append(f"### {title}\n")
    for n in names:
        if n not in tables:
            L.append(f"**`{n}`**：库中不存在（文档不登记不存在的表）\n")
            continue
        cols = q(f'PRAGMA table_info("{n}")')
        fks = q(f'PRAGMA foreign_key_list("{n}")')
        idx = q(f'PRAGMA index_list("{n}")')
        L.append(f"**`{n}`** [{rows[n]}]")
        L.append("")
        L.append("| # | 列 | 类型 | 非空 | 默认 | 主键 |")
        L.append("|---|---|---|---|---|---|")
        for cid, name, typ, notnull, dflt, pk in cols:
            L.append(f"| {cid} | `{name}` | {typ or '—'} | {'是' if notnull else ''} | {dflt if dflt is not None else ''} | {'是' if pk else ''} |")
        if fks:
            L.append("")
            L.append("外键：" + "；".join(f"`{f[3]}` → `{f[2]}.{f[4]}`" for f in fks))
        uniq = [i[1] for i in idx if i[2]]
        if uniq:
            L.append("")
            L.append("唯一索引：" + "、".join(f"`{u}`" for u in uniq))
        L.append("")

covered = {n for _, names in GROUPS for n in names}
uncovered = [t for t in tables if t not in covered]
if uncovered:
    # 防漏网：新迁移建的表如果没有登记到 GROUPS，会在这一节显式暴露，而不是被静默丢掉
    L.append("### 2.14 未登记分组（需补进 GROUPS）\n")
    for n in uncovered:
        cols = q(f'PRAGMA table_info("{n}")')
        L.append(f"**`{n}`** [{rows[n]}] 列：{'、'.join(c[1] for c in cols)}")
        L.append("")

L.append(f"- 实测：库中 {len(tables)} 张表、ORM {len(orm)} 张表；只有表无模型：{('、'.join(only_db) or '无')}；只有模型无表：{('、'.join(only_orm) or '无')}。")
L.append("- `network_evidence` 是历史「有表无模型」的死表（0019 之前遗留），本轮未接管、未删除，也不对外提供接口。")
L.append("- 0024 之前 `roles` / `permissions` / `user_roles` 三表为空且**没有角色→权限关联**，RBAC 名存实亡；0024 建 `role_permissions` 并把 `rbac_catalog` 的 4 角色 / 44 权限码 / 88 条关联幂等写入。")
L.append("- `project_memberships` 目前 0 行：没有任何用户的项目角色被自动分配（迁移只把 `is_superuser=1` 映射为全局 `superadmin`）。")
L.append("\n---\n")
L.append("## 4. 迁移操作手册（实测可用）\n")
L.append("```powershell")
L.append('$env:PYTHONPATH="."')
L.append(r".\backend\venv\Scripts\python.exe -m backend.db.migrate current   # 当前版本")
L.append(r".\backend\venv\Scripts\python.exe -m backend.db.migrate head      # 代码 head")
L.append(r".\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade   # 升级（SQLite 自动备份 <db>.bak-<时间戳>）")
L.append(r".\backend\venv\Scripts\python.exe -m backend.db.migrate verify    # 必须输出 at head")
L.append("```")
L.append("\n回滚（`migrate.py` 没有 downgrade 子命令，用 Alembic API，且**只在副本库上做**）：")
L.append("```python")
L.append("from alembic import command")
L.append("from backend.db.migrate import build_alembic_config")
L.append(r'cfg = build_alembic_config("sqlite:///D:/path/to/copy.db")')
L.append('command.downgrade(cfg, "0023_info_capability")')
L.append('command.upgrade(cfg, "head")')
L.append("```")
L.append("\n---\n")
L.append("## 5. 变更纪律\n")
L.append("1. 改结构只能走 Alembic 迁移；禁止直接改库文件、禁止改历史迁移（发现写错就新建一条修）。")
L.append("2. 新增表/列必须同时更新：本文件（重跑 `scripts/audit/gen_database_schema_doc.py`）、`docs/api/04`、前端 `types/api.ts`（若对外暴露）。")
L.append("3. 种子数据必须幂等（按业务码判重），重复 `upgrade` 不得产生重复行。")
L.append("4. 迁移前必须确认：`current` / `head`、目标库用途、已有备份；迁移失败先分析，不允许靠删表清库过关。")
L.append("5. 降级只在副本上验证，且必须写 `downgrade`。")

OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", OUT, len("\n".join(L)))
print("tables", len(tables), "orm", len(orm), "rev", rev)
print("only_db", only_db, "only_orm", only_orm)
