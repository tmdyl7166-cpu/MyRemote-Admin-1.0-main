"""统一发现项（findings）+ 生命周期事件 + 发现项权限码（0028 / TASK-FIND-001）

Revision ID: 0028_findings_and_events
Revises: 0027_tool_lifecycle_seed
Create Date: 2026-12-25

背景（Phase 0 审计结论）：`task_executions.output` 与 `tool_result.findings` 里已经有
**结构化的发现项**，但它们只存在于一次执行记录的 JSON 里：不能去重、不能跨执行追踪、
不能分配处理人、不能记录"修复 → 复测"，报告中心也只能重新扫描每次输出。
总任务书 Phase 1 要求"统一发现项模型"、Phase 4/5/7/8 的报告与红蓝关联都要引用它。

本迁移只做三件事，全部为**新增**，不改既有表语义：

1. 新表 `findings`
   - `project_id` **NOT NULL** → `test_campaigns.id`：每条发现项必须有项目归属，
     跨项目读取在 SQL 层就被 `AuthzContext.scope_query` 收住（不像证据表需要反查任务）。
   - `fingerprint` UNIQUE：`sha256(project_id|tool_key|kind|subject)`，同项目同工具同对象
     同类型只保留一行，重复出现只累加 `occurrences` 并更新 `last_seen_at`。
   - `status`：open / triaged / accepted / fixed / verified / ignored / false_positive
     （生命周期状态，不等同于执行状态；执行失败不产生发现项状态变化）。
   - 关联：`task_id` / `execution_id` / `environment_id` / `target_id` / `tool_key` / `tool_version`。
   - 证据：`evidence_ids` JSON（引用 `evidence_records.evidence_id`，不复制文件）。
2. 新表 `finding_events`
   - 发现项的**历史变更**：created / reproduced / status_changed / assigned / evidence_linked。
   - 只追加，不删除；`from_status` → `to_status` 可回溯每次状态变化。
3. 权限码 47 → 49：`finding.read`（红/蓝/观察方只读）、`finding.manage`（红方处置）。
   只走 `rbac_catalog.ROLE_PERMISSIONS`，不给任何身份额外扩大范围。

降级：删两个权限码与角色关联，删 `finding_events`、`findings`（含索引）。不触碰既有业务数据。
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0028_findings_and_events"
down_revision = "0027_tool_lifecycle_seed"
branch_labels = None
depends_on = None

FINDINGS = "findings"
FINDING_EVENTS = "finding_events"
NEW_PERMISSION_CODES = ("finding.read", "finding.manage")


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _create_findings_table() -> None:
    if _has_table(FINDINGS):
        return
    op.create_table(
        FINDINGS,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("finding_id", sa.String(32), nullable=False),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("environment_id", sa.String(), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("task_id", sa.String(), sa.ForeignKey("test_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("execution_id", sa.String(50), nullable=True),
        sa.Column("tool_key", sa.String(64), nullable=False),
        sa.Column("tool_version", sa.String(64), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="info"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("subject", sa.String(300), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("recommendation", sa.Text(), nullable=True),
        sa.Column("occurrences", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("assignee_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("ignored_reason", sa.Text(), nullable=True),
        sa.Column("evidence_ids", sa.JSON(), nullable=True),
        sa.Column("source", sa.String(32), nullable=False, server_default="execution"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("finding_id", name="uq_finding_business_id"),
        sa.UniqueConstraint("fingerprint", name="uq_finding_fingerprint"),
    )
    op.create_index(f"ix_{FINDINGS}_project_id", FINDINGS, ["project_id"], unique=False)
    op.create_index(f"ix_{FINDINGS}_status", FINDINGS, ["status"], unique=False)
    op.create_index(f"ix_{FINDINGS}_severity", FINDINGS, ["severity"], unique=False)
    op.create_index(f"ix_{FINDINGS}_tool_key", FINDINGS, ["tool_key"], unique=False)
    op.create_index(f"ix_{FINDINGS}_target_id", FINDINGS, ["target_id"], unique=False)
    op.create_index(f"ix_{FINDINGS}_last_seen_at", FINDINGS, ["last_seen_at"], unique=False)


def _create_finding_events_table() -> None:
    if _has_table(FINDING_EVENTS):
        return
    op.create_table(
        FINDING_EVENTS,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "finding_pk",
            sa.String(),
            sa.ForeignKey(f"{FINDINGS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(32), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("from_status", sa.String(24), nullable=True),
        sa.Column("to_status", sa.String(24), nullable=True),
        sa.Column("actor_id", sa.String(), nullable=True),
        sa.Column("actor_name", sa.String(64), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("event_id", name="uq_finding_event_id"),
    )
    op.create_index(f"ix_{FINDING_EVENTS}_finding_pk", FINDING_EVENTS, ["finding_pk"], unique=False)
    op.create_index(f"ix_{FINDING_EVENTS}_created_at", FINDING_EVENTS, ["created_at"], unique=False)


def _seed_permissions() -> dict:
    """幂等补发现项权限码，返回 codename → id。"""
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()
    ids = {}
    for code in NEW_PERMISSION_CODES:
        display_name, description = catalog.PERMISSIONS[code]
        row = conn.execute(
            sa.text("SELECT id FROM permissions WHERE codename = :code"), {"code": code}
        ).first()
        if row is None:
            permission_id = str(uuid.uuid4())
            conn.execute(
                sa.text(
                    "INSERT INTO permissions (id, name, codename, description) "
                    "VALUES (:id, :name, :code, :description)"
                ),
                {
                    "id": permission_id,
                    "name": display_name,
                    "code": code,
                    "description": description,
                },
            )
        else:
            permission_id = row[0]
            conn.execute(
                sa.text("UPDATE permissions SET name = :name, description = :description WHERE id = :id"),
                {"id": permission_id, "name": display_name, "description": description},
            )
        ids[code] = permission_id
    return ids


def _seed_role_permissions(permission_ids: dict) -> None:
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()
    for role_code, codes in catalog.ROLE_PERMISSIONS.items():
        wanted = [code for code in codes if code in NEW_PERMISSION_CODES]
        if not wanted:
            continue
        role = conn.execute(
            sa.text("SELECT id FROM roles WHERE code = :code"), {"code": role_code}
        ).first()
        if role is None:
            continue
        for code in wanted:
            permission_id = permission_ids.get(code)
            if not permission_id:
                continue
            exists = conn.execute(
                sa.text(
                    "SELECT 1 FROM role_permissions WHERE role_id = :r AND permission_id = :p"
                ),
                {"r": role[0], "p": permission_id},
            ).first()
            if exists:
                continue
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, granted_at) "
                    "VALUES (:r, :p, CURRENT_TIMESTAMP)"
                ),
                {"r": role[0], "p": permission_id},
            )


def upgrade() -> None:
    _create_findings_table()
    _create_finding_events_table()

    if _has_table("permissions"):
        _seed_role_permissions(_seed_permissions())


def downgrade() -> None:
    conn = op.get_bind()

    if _has_table("permissions"):
        placeholders = ", ".join(f":c{i}" for i in range(len(NEW_PERMISSION_CODES)))
        params = {f"c{i}": code for i, code in enumerate(NEW_PERMISSION_CODES)}
        rows = conn.execute(
            sa.text(f"SELECT id FROM permissions WHERE codename IN ({placeholders})"), params
        ).all()
        ids = [row[0] for row in rows]
        if ids and _has_table("role_permissions"):
            r_placeholders = ", ".join(f":p{i}" for i in range(len(ids)))
            r_params = {f"p{i}": pid for i, pid in enumerate(ids)}
            conn.execute(
                sa.text(f"DELETE FROM role_permissions WHERE permission_id IN ({r_placeholders})"),
                r_params,
            )
        conn.execute(
            sa.text(f"DELETE FROM permissions WHERE codename IN ({placeholders})"), params
        )

    if _has_table(FINDING_EVENTS):
        existing = {idx["name"] for idx in _inspector().get_indexes(FINDING_EVENTS)}
        for index_name in (f"ix_{FINDING_EVENTS}_created_at", f"ix_{FINDING_EVENTS}_finding_pk"):
            if index_name in existing:
                op.drop_index(index_name, table_name=FINDING_EVENTS)
        op.drop_table(FINDING_EVENTS)

    if _has_table(FINDINGS):
        existing = {idx["name"] for idx in _inspector().get_indexes(FINDINGS)}
        for index_name in (
            f"ix_{FINDINGS}_last_seen_at",
            f"ix_{FINDINGS}_target_id",
            f"ix_{FINDINGS}_tool_key",
            f"ix_{FINDINGS}_severity",
            f"ix_{FINDINGS}_status",
            f"ix_{FINDINGS}_project_id",
        ):
            if index_name in existing:
                op.drop_index(index_name, table_name=FINDINGS)
        op.drop_table(FINDINGS)
