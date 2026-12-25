"""五组业务模块的项目归属 + 项目级审计 + 开发中心权限码（0025 / TASK-AUTH-002）

Revision ID: 0025_project_scope_extensions
Revises: 0024_auth_rbac_project_scope
Create Date: 2026-12-25

TASK-AUTH-001（0024）只做了身份、角色、权限矩阵与项目成员关系，没有把
分析 / 采集 / 内容匹配 / 出口 / 靶场实验室这五组业务模块挂到项目上，
审计日志也没有项目维度。本迁移补齐这些**结构**，并新增两个开发中心权限码。

1. 五张业务表各加一列 `project_id`（→ `test_campaigns.id`，ON DELETE SET NULL）
   - `analysis_runs`（/analysis 目标分析与执行）
   - `crawl_runs`（/crawler 网页采集）
   - `content_jobs`（/content 图片相似与名称匹配；`content_matches` 通过 job_id 关联）
   - `egress_profiles`（/egress 出口与证书）
   - `laboratories`（/laboratories 靶场实验室）
   `NULL` 的语义是**待归属**：历史记录或无法确定归属的记录，不猜、不默认、
   不删除，只能由全局管理员通过显式归属接口（`POST /admin/project-scope/assign`）确认。

2. `audit_log` 加一列 `campaign_id`（→ `test_campaigns.id`，ON DELETE SET NULL）
   `NULL` = 平台级操作（用户、角色、项目本身等），有值 = 该项目内的业务操作。
   越权访问留痕也写这一列，便于按项目审阅。

3. 权限码 44 → 46（种子幂等，按 codename 判重）：
   - `developer.center.read`：全局系统监控（端点快照、全站调用记录、系统审计）
   - `developer.center.project.read`：项目业务监控（按项目范围过滤的任务/执行/证据/统计）
   并同步补 `role_permissions`：superadmin 全量；redteam / blueteam / observer 只补
   项目业务监控这一个只读码（不含全局系统监控）。

本迁移**不回填任何 project_id**：历史数据一律保持 NULL（待归属），
不把历史记录统一归入某个默认项目，也不删除任何记录。

降级：删两个新权限码及其角色关联，删 `audit_log.campaign_id` 与五张表的
`project_id`（列与索引），不动任何业务数据行。
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0025_project_scope_extensions"
down_revision = "0024_auth_rbac_project_scope"
branch_labels = None
depends_on = None

SCOPED_TABLES = (
    "analysis_runs",
    "crawl_runs",
    "content_jobs",
    "egress_profiles",
    "laboratories",
)
AUDIT_TABLE = "audit_log"
NEW_PERMISSION_CODES = ("developer.center.read", "developer.center.project.read")


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _has_column(table: str, column: str) -> bool:
    if not _has_table(table):
        return False
    return column in {col["name"] for col in _inspector().get_columns(table)}


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return name in {idx["name"] for idx in _inspector().get_indexes(table)}


def _add_column_with_fk(table: str, column: str) -> None:
    """SQLite 不支持 `ALTER TABLE ... ADD CONSTRAINT`，Alembic 的 add_column 会因此报错。

    直接用 SQLite 支持的 `ADD COLUMN ... REFERENCES` 语法加列（外键写进表 DDL），
    再单独建索引；PostgreSQL 同一句也成立，不需要 batch 重建表。
    """
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(
            f'ALTER TABLE "{table}" ADD COLUMN "{column}" VARCHAR '
            f'REFERENCES "test_campaigns" ("id") ON DELETE SET NULL'
        )
    else:
        op.add_column(
            table,
            sa.Column(
                column,
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )


def _drop_column_plain(table: str, column: str) -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(f'ALTER TABLE "{table}" DROP COLUMN "{column}"')
    else:
        with op.batch_alter_table(table) as batch:
            batch.drop_column(column)


def _add_project_column(table: str) -> None:
    if not _has_table(table):
        return
    if not _has_column(table, "project_id"):
        _add_column_with_fk(table, "project_id")
    index_name = f"ix_{table}_project_id"
    if not _has_index(table, index_name):
        op.create_index(index_name, table, ["project_id"], unique=False)


def _drop_project_column(table: str) -> None:
    if not _has_table(table):
        return
    index_name = f"ix_{table}_project_id"
    if _has_index(table, index_name):
        op.drop_index(index_name, table_name=table)
    if _has_column(table, "project_id"):
        _drop_column_plain(table, "project_id")


def _seed_permissions() -> dict:
    """幂等补两个开发中心权限码，返回 codename → id。"""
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
                sa.text("UPDATE permissions SET name = :name WHERE id = :id"),
                {"id": permission_id, "name": display_name},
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
    for table in SCOPED_TABLES:
        _add_project_column(table)

    if _has_table(AUDIT_TABLE):
        if not _has_column(AUDIT_TABLE, "campaign_id"):
            _add_column_with_fk(AUDIT_TABLE, "campaign_id")
        if not _has_index(AUDIT_TABLE, "ix_audit_log_campaign_id"):
            op.create_index("ix_audit_log_campaign_id", AUDIT_TABLE, ["campaign_id"], unique=False)

    if _has_table("permissions"):
        permission_ids = _seed_permissions()
        _seed_role_permissions(permission_ids)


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

    if _has_table(AUDIT_TABLE):
        if _has_index(AUDIT_TABLE, "ix_audit_log_campaign_id"):
            op.drop_index("ix_audit_log_campaign_id", table_name=AUDIT_TABLE)
        if _has_column(AUDIT_TABLE, "campaign_id"):
            with op.batch_alter_table(AUDIT_TABLE) as batch:
                batch.drop_column("campaign_id")

    for table in reversed(SCOPED_TABLES):
        _drop_project_column(table)
