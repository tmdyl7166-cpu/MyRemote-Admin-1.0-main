"""执行控制：硬取消 / 超时 / 三级预算（TASK-EXECUTION-004 / 0035）

变更（只加表，不改既有表结构；工具执行与工作流语义不变，新增的是"控制面"）：

1. `execution_budgets`：预算配置。三级：`node`（单节点）/ `run`（单次运行）/
   `project`（项目，可按窗口统计）。`limits` 是 JSON，只能收紧不能突破模式硬顶。
2. `execution_budget_usage`：额度账本。每个（预算 × 窗口）一行，`used_*` 为已消费，
   `reserved_*` 为在途预留；扣减用条件 UPDATE，靠数据库保证不会超额。
3. `execution_processes`：真实子进程生命周期。记 PID / 进程组 / Job 名 / 命令键 /
   起止时间 / 退出码 / 终止原因 / 是否连子进程一起终止。
4. `execution_cancel_requests`：取消请求台账。请求与结果分开留痕（`PENDING` /
   `APPLIED` / `FAILED` / `IGNORED`），重复请求按 (target_kind, target_ref, status) 幂等。
5. `execution_control_events`：统一事件账本（cancel.requested/completed/failed、
   timeout、process.terminated/exit、budget.consumed/exhausted/rejected）。

同时把内置「受控子进程探针」`proc_probe` 登记进 `attack_tools`（`READY`，内置，
用于真实父子进程的取消/超时验证；不开放任意命令执行）。

Revision ID: 0035_execution_control
Revises: 0034_workflow_engine
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0035_execution_control"
down_revision = "0034_workflow_engine"
branch_labels = None
depends_on = None

TABLES = (
    "execution_budgets",
    "execution_budget_usage",
    "execution_processes",
    "execution_cancel_requests",
    "execution_control_events",
)


def _has_table(table: str) -> bool:
    return table in set(sa.inspect(op.get_bind()).get_table_names())


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table not in set(inspector.get_table_names()):
        return False
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_table("execution_budgets"):
        op.create_table(
            "execution_budgets",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("budget_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("scope_kind", sa.String(length=16), nullable=False, index=True),  # node / run / project
            sa.Column("scope_ref", sa.String(length=120), nullable=False, index=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
                nullable=True,
                index=True,
            ),
            sa.Column("limits", sa.JSON(), nullable=True),
            sa.Column("window_seconds", sa.Integer(), nullable=False, server_default=sa.text("86400")),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("scope_kind", "scope_ref", name="uq_execution_budget_scope"),
        )

    if not _has_table("execution_budget_usage"):
        op.create_table(
            "execution_budget_usage",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "budget_id",
                sa.String(),
                sa.ForeignKey("execution_budgets.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            ),
            sa.Column("window_start", sa.DateTime(), nullable=False, index=True),
            sa.Column("used_runtime_ms", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("used_output_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("used_operations", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("reserved_runtime_ms", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("reserved_output_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("reserved_operations", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("runs_started", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("active_runs", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("exhausted_at", sa.DateTime(), nullable=True),
            sa.Column("exhausted_reason", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("budget_id", "window_start", name="uq_execution_budget_window"),
        )

    if not _has_table("execution_processes"):
        op.create_table(
            "execution_processes",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("process_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("target_kind", sa.String(length=20), nullable=False, index=True),  # tool_run / task / workflow_node
            sa.Column("target_ref", sa.String(length=80), nullable=False, index=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("pid", sa.Integer(), nullable=True),
            sa.Column("parent_pid", sa.Integer(), nullable=True),
            sa.Column("process_group", sa.String(length=64), nullable=True),
            sa.Column("job_name", sa.String(length=120), nullable=True),
            sa.Column("command_key", sa.String(length=48), nullable=False),
            sa.Column("argv", sa.JSON(), nullable=True),
            sa.Column("state", sa.String(length=20), nullable=False, index=True),
            sa.Column("kill_reason", sa.String(length=20), nullable=True),
            sa.Column("tree_killed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("child_pids", sa.JSON(), nullable=True),
            sa.Column("exit_code", sa.Integer(), nullable=True),
            sa.Column("stdout_bytes", sa.Integer(), nullable=True),
            sa.Column("stderr_bytes", sa.Integer(), nullable=True),
            sa.Column("started_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("deadline_at", sa.DateTime(), nullable=True),
            sa.Column("exited_at", sa.DateTime(), nullable=True),
            sa.Column("elapsed_ms", sa.Integer(), nullable=True),
            sa.Column("detail", sa.JSON(), nullable=True),
        )

    if not _has_table("execution_cancel_requests"):
        op.create_table(
            "execution_cancel_requests",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("request_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("target_kind", sa.String(length=20), nullable=False, index=True),
            sa.Column("target_ref", sa.String(length=80), nullable=False, index=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("status", sa.String(length=20), nullable=False, index=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("requested_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("requested_at", sa.DateTime(), nullable=False, index=True),
            sa.Column("applied_at", sa.DateTime(), nullable=True),
            sa.Column("effective", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("detail", sa.JSON(), nullable=True),
        )

    if not _has_table("execution_control_events"):
        op.create_table(
            "execution_control_events",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("event_ref", sa.String(length=48), nullable=False, unique=True, index=True),
            sa.Column("event_type", sa.String(length=48), nullable=False, index=True),
            sa.Column(
                "project_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
            sa.Column("workflow_ref", sa.String(length=40), nullable=True, index=True),
            sa.Column("run_ref", sa.String(length=80), nullable=True, index=True),
            sa.Column("node_ref", sa.String(length=80), nullable=True),
            sa.Column("execution_ref", sa.String(length=80), nullable=True, index=True),
            sa.Column("actor_id", sa.String(), nullable=True),
            sa.Column("actor_name", sa.String(length=120), nullable=True),
            sa.Column("detail", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        )

    _seed_proc_probe()
    # 在途预算预留要跟着运行行走：API 线程、执行线程、取消请求可能在不同线程/进程结算，
    # 只放内存会在重启或跨线程收口时"占着额度不还"。
    if _has_table("tool_execution_runs") and not _has_column("tool_execution_runs", "budget_reservation"):
        op.add_column("tool_execution_runs", sa.Column("budget_reservation", sa.JSON(), nullable=True))
    if _has_table("workflow_runs") and not _has_column("workflow_runs", "budget_reservation"):
        op.add_column("workflow_runs", sa.Column("budget_reservation", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has_column("workflow_runs", "budget_reservation"):
        op.drop_column("workflow_runs", "budget_reservation")
    if _has_column("tool_execution_runs", "budget_reservation"):
        op.drop_column("tool_execution_runs", "budget_reservation")
    op.execute(sa.text("DELETE FROM attack_tools WHERE tool_key = 'proc_probe'"))
    for table in TABLES:
        if _has_table(table):
            op.drop_table(table)


def _seed_proc_probe() -> None:
    """登记受控子进程探针工具（幂等；`READY` 是因为它随控制面进程存在且不依赖外部二进制）。

    它只执行仓库内两个固定 helper（`backend/services/probes/*.py`），参数只允许
    整数/浮点时长，**不接受任意命令行**，因此不会变成"任意命令执行"入口。
    """
    if not _has_column("attack_tools", "lifecycle_state"):
        return
    op.execute(
        sa.text(
            "INSERT INTO attack_tools "
            "(id, tool_key, name, group_key, phase, plain_purpose, plain_results, binary_candidates, exec_mode, "
            " status, safety_note, doc_source, created_at, lifecycle_state, enabled, install_method, "
            " health_check_method, timeout_seconds) "
            "SELECT 'tool-proc_probe', 'proc_probe', '受控子进程探针', 'offense', '配置检查', "
            " '在受监督子进程里跑固定 helper（可带一层子进程），用于验证取消/超时的真实进程终止', "
            " '父子进程 PID、逐秒输出、退出码与终止原因（CANCEL / TIMEOUT）', NULL, 'builtin', 'installed', "
            " '只执行仓库内固定 helper，参数仅为数值时长；不执行任意命令、不访问网络', "
            " '内置适配器 backend/services/tool_adapters/proc_probe.py', CURRENT_TIMESTAMP, 'READY', 1, 'builtin', "
            " 'builtin', 120 "
            "WHERE NOT EXISTS (SELECT 1 FROM attack_tools WHERE tool_key = 'proc_probe')"
        )
    )
