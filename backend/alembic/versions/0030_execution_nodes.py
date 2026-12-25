"""执行节点注册与心跳（execution_nodes / execution_node_events）+ 节点权限码（0030 / TASK-NODE-001）

Revision ID: 0030_execution_nodes
Revises: 0029_tool_health_checks
Create Date: 2026-12-25

背景（Phase 0 审计 + 总任务书 §6.2）：当前"执行节点"只是
`test_environments.config["execution_node"]` 里的一个字符串（`local-restricted` / `docker`），
没有节点实体、没有注册、没有心跳、没有并发上限、没有能力标签，也没有任何历史可回溯。
因此无法回答"这次执行是在哪个节点上跑的""节点现在是否在线""该节点还能接多少任务"。

本迁移只做新增，不改既有表语义：

1. `execution_nodes`：执行节点台账
   - `node_ref` UNIQUE（业务编号，如 `NODE-XXXXXXXX`）；
   - `token_hash`：节点**私钥**只保存 `sha256` 摘要，明文仅在注册/轮换响应中出现一次；
   - `last_heartbeat_at` 是**事实**（最后一次真实心跳时间），在线/离线由读取时按
     `HEARTBEAT_TIMEOUT` 计算得出，不在读取时改写数据库；
   - `project_id` 可为 NULL：NULL 表示平台级基础设施节点（例如本机受限执行器），
     非 NULL 表示只属于某个项目的隔离/远程节点（按项目隔离，跨项目 404）；
   - `max_concurrency` / `running_tasks`：节点自报并发占用，服务端据此算 `available_slots`。
2. `execution_node_events`：只追加的节点历史
   - `registered` / `heartbeat` / `status_changed` / `token_rotated`；
   - 让"谁在什么时候注册/停用/轮换了节点"可回溯，而不是只看当前一行。
3. 权限码 49 → 51：`node.read`（红/蓝/观察方只读，节点是执行事实的一部分）、
   `node.manage`（仅全局管理员：注册、停用、轮换令牌）。

降级：删两个权限码与角色关联，删 `execution_node_events`、`execution_nodes`（含索引）。
不触碰既有业务数据与既有 `environments.config` 语义。
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0030_execution_nodes"
down_revision = "0029_tool_health_checks"
branch_labels = None
depends_on = None

NODES = "execution_nodes"
NODE_EVENTS = "execution_node_events"
NEW_PERMISSION_CODES = ("node.read", "node.manage")

NODE_INDEXES = (
    f"ix_{NODES}_project_id",
    f"ix_{NODES}_status",
    f"ix_{NODES}_last_heartbeat_at",
)
EVENT_INDEXES = (f"ix_{NODE_EVENTS}_node_pk", f"ix_{NODE_EVENTS}_created_at")


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _create_nodes_table() -> None:
    if _has_table(NODES):
        return
    op.create_table(
        NODES,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("node_ref", sa.String(32), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("node_type", sa.String(24), nullable=False),
        sa.Column("host", sa.String(255), nullable=True),
        sa.Column("os_name", sa.String(64), nullable=True),
        sa.Column("arch", sa.String(32), nullable=True),
        sa.Column("agent_version", sa.String(64), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="offline"),
        sa.Column("capability_tags", sa.JSON(), nullable=True),
        sa.Column("declared_tools", sa.JSON(), nullable=True),
        sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("running_tasks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("token_hint", sa.String(16), nullable=False),
        sa.Column("token_rotated_at", sa.DateTime(), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("node_ref", name="uq_execution_node_ref"),
    )
    for index_name, columns in (
        (NODE_INDEXES[0], ["project_id"]),
        (NODE_INDEXES[1], ["status"]),
        (NODE_INDEXES[2], ["last_heartbeat_at"]),
    ):
        op.create_index(index_name, NODES, columns, unique=False)


def _create_node_events_table() -> None:
    if _has_table(NODE_EVENTS):
        return
    op.create_table(
        NODE_EVENTS,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "node_pk",
            sa.String(),
            sa.ForeignKey(f"{NODES}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(32), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=True),
        sa.Column("actor_name", sa.String(64), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("event_id", name="uq_execution_node_event_id"),
    )
    op.create_index(EVENT_INDEXES[0], NODE_EVENTS, ["node_pk"], unique=False)
    op.create_index(EVENT_INDEXES[1], NODE_EVENTS, ["created_at"], unique=False)


def _seed_permissions() -> dict:
    """幂等补节点权限码，返回 codename → id。"""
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
                sa.text("SELECT 1 FROM role_permissions WHERE role_id = :r AND permission_id = :p"),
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
    _create_nodes_table()
    _create_node_events_table()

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
        conn.execute(sa.text(f"DELETE FROM permissions WHERE codename IN ({placeholders})"), params)

    if _has_table(NODE_EVENTS):
        existing = {idx["name"] for idx in _inspector().get_indexes(NODE_EVENTS)}
        for index_name in EVENT_INDEXES:
            if index_name in existing:
                op.drop_index(index_name, table_name=NODE_EVENTS)
        op.drop_table(NODE_EVENTS)

    if _has_table(NODES):
        existing = {idx["name"] for idx in _inspector().get_indexes(NODES)}
        for index_name in NODE_INDEXES:
            if index_name in existing:
                op.drop_index(index_name, table_name=NODES)
        op.drop_table(NODES)
