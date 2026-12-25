"""项目源码档案 + 静态扫描记录 + 项目档案管理权限码（0026 / TASK-PI-001）

Revision ID: 0026_project_source_profiles
Revises: 0025_project_scope_extensions
Create Date: 2026-12-25

TASK-PI-001 批准范围：把"项目"从只有名称/状态/描述/编号的记录，升级为能关联
源码仓库、版本信息、技术栈与静态分析成果的**真正项目档案**。

本迁移只做三件事，全部为**新增**，不改任何现有表的列与语义：

1. 新表 `project_profiles`（1:1 挂 `test_campaigns`，`project_id` UNIQUE）
   存：来源类型、仓库地址、本机源码目录、分支、Commit、凭据**引用**（不存明文）、
   技术栈、入口、构建/运行提示、档案状态与待处理原因。
2. 新表 `project_source_scans`
   存：一次静态扫描的输入（路径/分支/Commit）与输出（语言、依赖、配置、入口、
   模块、静态风险）、状态、错误、证据引用、操作人。
3. 权限码 46 → 47：`developer.center.project.manage`
   **项目级**管理码，用于登记源码关联与触发静态扫描。授予范围只走
   `rbac_catalog.ROLE_PERMISSIONS`（superadmin 全量），**不**自动授予
   redteam / blueteam / observer —— 不扩大任何既有身份的能力。

为什么不复用 `project.update`：它是 GLOBAL 语义（项目基础信息与授权范围，
只在全局管理员手上），而本码要求"在目标项目上有成员关系"，两者判定入口不同；
同义码不重复创建，故本迁移先按 codename 判重，已存在则只更新显示名。

降级：删两个权限码及其角色关联，删两张新表（含索引）。不触碰既有业务数据。
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0026_project_source_profiles"
down_revision = "0025_project_scope_extensions"
branch_labels = None
depends_on = None

PROFILE_TABLE = "project_profiles"
SCAN_TABLE = "project_source_scans"
NEW_PERMISSION_CODES = ("developer.center.project.manage",)


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _create_profile_table() -> None:
    if _has_table(PROFILE_TABLE):
        return
    op.create_table(
        PROFILE_TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_kind", sa.String(24), nullable=False, server_default="local_repo"),
        sa.Column("repo_url", sa.String(512), nullable=True),
        sa.Column("repo_path", sa.String(512), nullable=True),
        sa.Column("branch", sa.String(128), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("credential_ref", sa.String(200), nullable=True),
        sa.Column("tech_stack", sa.JSON(), nullable=True),
        sa.Column("entrypoints", sa.JSON(), nullable=True),
        sa.Column("build_hint", sa.String(256), nullable=True),
        sa.Column("run_hint", sa.String(256), nullable=True),
        sa.Column("profile_status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("pending_reason", sa.Text(), nullable=True),
        sa.Column("last_scan_id", sa.String(32), nullable=True),
        sa.Column("last_scanned_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("project_id", name="uq_project_profile_project"),
    )
    op.create_index(f"ix_{PROFILE_TABLE}_project_id", PROFILE_TABLE, ["project_id"], unique=False)
    op.create_index(f"ix_{PROFILE_TABLE}_profile_status", PROFILE_TABLE, ["profile_status"], unique=False)


def _create_scan_table() -> None:
    if _has_table(SCAN_TABLE):
        return
    op.create_table(
        SCAN_TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scan_id", sa.String(32), nullable=False),
        sa.Column("trigger", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("source_path", sa.String(512), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("branch", sa.String(128), nullable=True),
        sa.Column("file_total", sa.Integer(), nullable=True),
        sa.Column("languages", sa.JSON(), nullable=True),
        sa.Column("dependencies", sa.JSON(), nullable=True),
        sa.Column("configs", sa.JSON(), nullable=True),
        sa.Column("entrypoints", sa.JSON(), nullable=True),
        sa.Column("modules", sa.JSON(), nullable=True),
        sa.Column("risks", sa.JSON(), nullable=True),
        sa.Column("build_hint", sa.String(256), nullable=True),
        sa.Column("run_hint", sa.String(256), nullable=True),
        sa.Column("evidence_id", sa.String(64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
    )
    op.create_index(f"ix_{SCAN_TABLE}_project_id", SCAN_TABLE, ["project_id"], unique=False)
    op.create_index(f"ix_{SCAN_TABLE}_scan_id", SCAN_TABLE, ["scan_id"], unique=True)
    op.create_index(f"ix_{SCAN_TABLE}_status", SCAN_TABLE, ["status"], unique=False)
    op.create_index(f"ix_{SCAN_TABLE}_created_at", SCAN_TABLE, ["created_at"], unique=False)


def _seed_permissions() -> dict:
    """幂等补项目档案管理权限码，返回 codename → id。"""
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
    _create_profile_table()
    _create_scan_table()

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

    if _has_table(SCAN_TABLE):
        for index_name in (
            f"ix_{SCAN_TABLE}_created_at",
            f"ix_{SCAN_TABLE}_status",
            f"ix_{SCAN_TABLE}_scan_id",
            f"ix_{SCAN_TABLE}_project_id",
        ):
            existing = {idx["name"] for idx in _inspector().get_indexes(SCAN_TABLE)}
            if index_name in existing:
                op.drop_index(index_name, table_name=SCAN_TABLE)
        op.drop_table(SCAN_TABLE)

    if _has_table(PROFILE_TABLE):
        existing = {idx["name"] for idx in _inspector().get_indexes(PROFILE_TABLE)}
        for index_name in (f"ix_{PROFILE_TABLE}_profile_status", f"ix_{PROFILE_TABLE}_project_id"):
            if index_name in existing:
                op.drop_index(index_name, table_name=PROFILE_TABLE)
        op.drop_table(PROFILE_TABLE)
