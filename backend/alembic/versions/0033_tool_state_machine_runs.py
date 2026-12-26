"""工具 15 态状态机与真实执行记录（TASK-TOOL-001 / 0033）

变更：

1. `attack_tools` 增加 15 态生命周期与元数据列：
   `lifecycle_state` / `state_changed_at` / `state_changed_by` / `enabled` /
   `installed_version` / `install_method` / `platforms` / `dependencies` /
   `input_schema` / `output_schema` / `timeout_seconds` / `resource_budget` /
   `required_capabilities` / `health_check_method` / `artifact_hash` / `last_error`。
2. 新表 `tool_state_events`：状态迁移只追加账本（谁、什么时候、从哪到哪、结果、错误）。
3. 新表 `tool_execution_runs`：工具真实执行记录（参数、命令行、退出码、原始输出、
   `tool-result/1.0` 标准结果、产物 SHA-256、耗时、执行者）。

设计说明：

- 不新建第二套工具注册表。工具登记仍是 `attack_tools`（外部工具，`tool_key` 全局唯一），
  内部受限 Runner 仍是 `test_tools` + `services/runners`。本迁移只给外部工具补状态与执行账本。
- `lifecycle_state` 由服务端状态机推进（`services/tool_state.py`），前端只能提交「动作」，
  不能直接写状态；非法迁移在服务端拒绝并留痕。
- `tool_execution_runs` 只追加，不覆盖历史；每次执行一行，失败也留行（`error` 原文）。

Revision ID: 0033_tool_state_machine_runs
Revises: 0032_node_dispatch_generation
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033_tool_state_machine_runs"
down_revision = "0032_node_dispatch_generation"
branch_labels = None
depends_on = None


TOOL_STATE_COLUMNS = (
    ("lifecycle_state", sa.String(length=24)),
    ("state_changed_at", sa.DateTime()),
    ("state_changed_by", sa.String(length=120)),
    ("enabled", sa.Boolean()),
    ("installed_version", sa.String(length=120)),
    ("install_method", sa.String(length=32)),
    ("platforms", sa.JSON()),
    ("dependencies", sa.JSON()),
    ("input_schema", sa.JSON()),
    ("output_schema", sa.JSON()),
    ("timeout_seconds", sa.Integer()),
    ("resource_budget", sa.JSON()),
    ("required_capabilities", sa.JSON()),
    ("health_check_method", sa.String(length=40)),
    ("artifact_hash", sa.String(length=128)),
    ("last_error", sa.Text()),
)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return False
    return column in {item["name"] for item in inspector.get_columns(table)}


def _has_table(table: str) -> bool:
    return table in set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if not _has_column("attack_tools", "lifecycle_state"):
        op.add_column(
            "attack_tools",
            sa.Column(
                "lifecycle_state", sa.String(length=24), nullable=False, server_default=sa.text("'REGISTERED'")
            ),
        )
    for name, column_type in TOOL_STATE_COLUMNS:
        if name == "lifecycle_state":
            continue
        if not _has_column("attack_tools", name):
            op.add_column("attack_tools", sa.Column(name, column_type, nullable=True))
    if not _has_column("attack_tools", "enabled"):
        # 已登记工具默认启用；禁用是独立于 lifecycle_state 的人工闸门
        op.add_column(
            "attack_tools",
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        )

    if not _has_table("tool_state_events"):
        op.create_table(
            "tool_state_events",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("event_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "tool_pk",
                sa.String(),
                sa.ForeignKey("attack_tools.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("from_state", sa.String(length=24), nullable=True),
            sa.Column("to_state", sa.String(length=24), nullable=False),
            sa.Column("action", sa.String(length=40), nullable=False),
            sa.Column("result", sa.String(length=16), nullable=False, server_default=sa.text("'ok'")),
            sa.Column("actor_id", sa.String(), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("detail", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )

    if not _has_table("tool_execution_runs"):
        op.create_table(
            "tool_execution_runs",            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("run_ref", sa.String(length=40), nullable=False, unique=True, index=True),
            sa.Column(
                "tool_pk",
                sa.String(),
                sa.ForeignKey("attack_tools.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("tool_key", sa.String(length=60), nullable=False, index=True),
            sa.Column("tool_version", sa.String(length=120), nullable=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column(
                "environment_id",
                sa.String(),
                sa.ForeignKey("test_environments.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("target_id", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, index=True),
            sa.Column("state_at_start", sa.String(length=24), nullable=True),
            sa.Column("params", sa.JSON(), nullable=True),
            sa.Column("command", sa.JSON(), nullable=True),
            sa.Column("exit_code", sa.Integer(), nullable=True),
            sa.Column("raw_stdout", sa.Text(), nullable=True),
            sa.Column("raw_stderr", sa.Text(), nullable=True),
            sa.Column("result", sa.JSON(), nullable=True),
            sa.Column("artifacts", sa.JSON(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("worker_ref", sa.String(length=60), nullable=True),
            sa.Column("requested_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )

    _seed_builtin_tools()


BUILTIN_TOOL_SEEDS = (
    {
        "key": "http_probe",
        "name": "HTTP 客户端适配器",
        "phase": "信息收集",
        "purpose": "对已授权目标发一次真实 HTTP(S) 请求，看状态码、响应头与正文摘要",
        "results": "状态码、响应头、正文长度与 SHA-256、缺失的安全响应头",
        "note": "只发 GET/HEAD，不跟随重定向，不携带凭据",
        "source": "内置适配器 backend/services/tool_adapters/http_probe.py",
    },
    {
        "key": "dns_probe",
        "name": "DNS 查询适配器",
        "phase": "信息收集",
        "purpose": "真实解析 A/AAAA，并用本机 nslookup 查 NS/MX/TXT/CNAME/PTR",
        "results": "解析出的记录清单与查询报错原文；无 nslookup 时明确标注查不到",
        "note": "不做区域传送与子域爆破",
        "source": "内置适配器 backend/services/tool_adapters/dns_probe.py",
    },
    {
        "key": "tls_probe",
        "name": "TLS 检查适配器",
        "phase": "信息收集",
        "purpose": "真实 TLS 握手，检查协议版本、加密套件与证书有效期",
        "results": "协议版本、套件、证书主体/签发者/到期时间/SAN/指纹、是否受信任",
        "note": "只读握手，不做协议漏洞探测",
        "source": "内置适配器 backend/services/tool_adapters/tls_probe.py",
    },
    {
        "key": "host_audit",
        "name": "本机安全基线审计",
        "phase": "配置检查",
        "purpose": "只读本机配置做基线检查（防火墙/转发/SSH/共享/远程桌面）",
        "results": "基线事实与发现项（防火墙 OFF、root 登录等），不改任何系统设置",
        "note": "只读；不执行修复动作",
        "source": "内置适配器 backend/services/tool_adapters/host_audit.py",
    },
)


def _seed_builtin_tools() -> None:
    """把第一批内置适配器登记进攻击工具台账（幂等，按 tool_key 判重）。

    初始 `lifecycle_state='INSTALLED'`：内置适配器随控制面进程存在，但没有做过健康检查，
    所以不能直接给 `READY`。`POST /tools/health-checks` 通过后才推进到 `READY`。
    """
    if not _has_column("attack_tools", "lifecycle_state"):
        return
    for item in BUILTIN_TOOL_SEEDS:
        op.execute(
            sa.text(
                "INSERT INTO attack_tools "
                "(id, tool_key, name, group_key, phase, plain_purpose, plain_results, binary_candidates, exec_mode, "
                " status, safety_note, doc_source, created_at, lifecycle_state, enabled, install_method, "
                " health_check_method, timeout_seconds) "
                "SELECT :id, :key, :name, 'offense', :phase, :purpose, :results, NULL, 'builtin', "
                " 'installed', :note, :src, CURRENT_TIMESTAMP, 'INSTALLED', 1, 'builtin', 'builtin', 120 "
                "WHERE NOT EXISTS (SELECT 1 FROM attack_tools WHERE tool_key = :key)"
            ).bindparams(
                id=f"tool-{item['key']}",
                key=item["key"],
                name=item["name"],
                phase=item["phase"],
                purpose=item["purpose"],
                results=item["results"],
                note=item["note"],
                src=item["source"],
            )
        )


def downgrade() -> None:
    if _has_table("tool_execution_runs"):
        op.drop_table("tool_execution_runs")
    if _has_table("tool_state_events"):
        op.drop_table("tool_state_events")
    for item in BUILTIN_TOOL_SEEDS:
        op.execute(sa.text("DELETE FROM attack_tools WHERE tool_key = :key").bindparams(key=item["key"]))
    for name, _ in reversed(TOOL_STATE_COLUMNS):
        if _has_column("attack_tools", name):
            op.drop_column("attack_tools", name)
