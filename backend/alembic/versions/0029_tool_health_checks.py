"""0029 工具健康检查历史（tool_health_checks）

背景：`/tools/lifecycle` 是**实时评估**（每次请求都重新探测），但按总任务书 §5.5 需要
"手动健康检查 / 周期性健康检查 / 检查历史 / 版本变化 / 缺失与环境不兼容通知"。
没有历史表时，这些只能靠前端轮询猜，无法回溯。

本迁移只做一件事：新增 `tool_health_checks`（一次检查一行，只追加）：
- `tool_key` / `tool_source`：被检查的工具（external = attack_tools，builtin = test_tools）
- `installation_status` / `version` / `path` / `probe_command`：真实探测结果快照
- `adapter_status` / `compatible` / `ready` / `blocked_at`：六阶段里的 ③④ 与会话结论
- `detail`：人读说明（缺失 / 版本变化 / 不兼容原因）
- `changes`：与上一次检查对比的差异（版本变化、安装状态翻转），JSON，便于审计
- `check_type`：`manual` / `api` / `scheduled`
- `actor_id` / `actor_name`：触发者（定时任务为 system）

不新建第二份工具登记表，也不重复存 `attack_tools` 的台账字段；这里只是"检查记录"。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0029_tool_health_checks"
down_revision = "0028_findings_and_events"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "tool_health_checks"):
        op.create_table(
            "tool_health_checks",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("check_ref", sa.String(length=32), nullable=False, unique=True),
            sa.Column("tool_key", sa.String(length=128), nullable=False),
            sa.Column("tool_source", sa.String(length=16), nullable=False, server_default="external"),
            sa.Column("check_type", sa.String(length=16), nullable=False, server_default="api"),
            sa.Column("installation_status", sa.String(length=32), nullable=True),
            sa.Column("version", sa.String(length=64), nullable=True),
            sa.Column("path", sa.String(length=512), nullable=True),
            sa.Column("probe_command", sa.String(length=256), nullable=True),
            sa.Column("adapter_status", sa.String(length=32), nullable=True),
            sa.Column("compatible", sa.Boolean(), nullable=True),
            sa.Column("ready", sa.Boolean(), nullable=True),
            sa.Column("blocked_at", sa.String(length=32), nullable=True),
            sa.Column("detail", sa.Text(), nullable=True),
            sa.Column("changes", sa.JSON(), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("actor_id", sa.String(length=36), nullable=True),
            sa.Column("actor_name", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_tool_health_checks_tool_key", "tool_health_checks", ["tool_key"])
        op.create_index("ix_tool_health_checks_created_at", "tool_health_checks", ["created_at"])
        op.create_index(
            "ix_tool_health_checks_tool_created", "tool_health_checks", ["tool_key", "created_at"]
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "tool_health_checks"):
        for index in (
            "ix_tool_health_checks_tool_created",
            "ix_tool_health_checks_created_at",
            "ix_tool_health_checks_tool_key",
        ):
            try:
                op.drop_index(index, table_name="tool_health_checks")
            except Exception:  # noqa: BLE001 - 索引已不存在时继续删表
                pass
        op.drop_table("tool_health_checks")
