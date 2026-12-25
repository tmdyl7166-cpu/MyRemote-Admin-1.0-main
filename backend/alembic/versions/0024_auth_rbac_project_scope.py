"""四身份 + RBAC + 项目成员关系（0024 / TASK-AUTH-001）

Revision ID: 0024_auth_rbac_project_scope
Revises: 0023_info_capability
Create Date: 2026-12-25

本迁移只做身份与权限的**结构与种子**，不含业务表、不含演示数据：

1. `roles` 增补两列
   - `code`：稳定角色代码 `superadmin / redteam / blueteam / observer`；
     业务判断只认 code，不认可改的显示名。
   - `scope`：`GLOBAL`（仅 superadmin）/ `PROJECT`（其余三个，靠项目成员关系分配）。

2. 新建 `role_permissions`（role_id, permission_id）
   历史三张表缺"角色 → 权限"这一段，无法表达 RBAC，本表补上。

3. 新建 `project_memberships`
   （id, campaign_id → test_campaigns.id, user_id → users.id, role_id → roles.id,
    is_active, assigned_by, created_at, updated_at），唯一约束
   `(campaign_id, user_id, role_id)`。同一个用户可以在不同项目担任不同角色。

4. 种子（幂等，按 code / codename 判重，不重复插入）：
   - 4 个系统角色 + 权限码（来自 `backend/core/rbac_catalog.py`，与代码同一份事实）
   - 角色-权限矩阵
   - 旧数据兼容：`users.is_superuser=1` 的账号补 `user_roles` → superadmin；
     `users.role='admin'`（非 superuser）**不**补项目成员关系，
     旧字段仍生效（保持迁移前的管理范围，不扩大）；
     `operator` / `observer` 旧账号**不自动**获得任何项目访问权，等管理员分配。

降级：删除种子行（仅本迁移插入的角色/权限/关联）与两张新表，去掉 roles 两列。
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0024_auth_rbac_project_scope"
down_revision = "0023_info_capability"
branch_labels = None
depends_on = None

ROLE_TABLE = "roles"
PERMISSION_TABLE = "permissions"
ROLE_PERMISSION_TABLE = "role_permissions"
MEMBERSHIP_TABLE = "project_memberships"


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


def _seed_roles() -> dict:
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()
    codes = {}
    for code, (display_name, scope, description) in catalog.ROLES.items():
        row = conn.execute(
            sa.text("SELECT id FROM roles WHERE code = :code"), {"code": code}
        ).first()
        if row is None:
            row = conn.execute(
                sa.text("SELECT id FROM roles WHERE name = :name"), {"name": display_name}
            ).first()
        if row is None:
            role_id = str(uuid.uuid4())
            conn.execute(
                sa.text(
                    "INSERT INTO roles (id, name, description, is_system_role, code, scope) "
                    "VALUES (:id, :name, :description, 1, :code, :scope)"
                ),
                {
                    "id": role_id,
                    "name": display_name,
                    "description": description,
                    "code": code,
                    "scope": scope,
                },
            )
        else:
            role_id = row[0]
            conn.execute(
                sa.text(
                    "UPDATE roles SET code = :code, scope = :scope, is_system_role = 1, "
                    "description = COALESCE(description, :description) WHERE id = :id"
                ),
                {"id": role_id, "code": code, "scope": scope, "description": description},
            )
        codes[code] = role_id
    return codes


def _seed_permissions() -> dict:
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()
    ids = {}
    for code, (display_name, description) in catalog.PERMISSIONS.items():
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
                sa.text(
                    "UPDATE permissions SET name = :name, description = COALESCE(description, :description) "
                    "WHERE id = :id"
                ),
                {"id": permission_id, "name": display_name, "description": description},
            )
        ids[code] = permission_id
    return ids


def _seed_role_permissions(role_ids: dict, permission_ids: dict) -> None:
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()
    for role_code, codes in catalog.ROLE_PERMISSIONS.items():
        role_id = role_ids.get(role_code)
        if not role_id:
            continue
        for code in codes:
            permission_id = permission_ids.get(code)
            if not permission_id:
                continue
            exists = conn.execute(
                sa.text(
                    "SELECT 1 FROM role_permissions WHERE role_id = :r AND permission_id = :p"
                ),
                {"r": role_id, "p": permission_id},
            ).first()
            if exists:
                continue
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id, granted_at) "
                    "VALUES (:r, :p, CURRENT_TIMESTAMP)"
                ),
                {"r": role_id, "p": permission_id},
            )


def _map_legacy_superusers(role_ids: dict) -> None:
    """旧 `is_superuser=1` → 全局 superadmin 角色（只补这一段，不建项目成员）。"""
    role_id = role_ids.get("superadmin")
    if not role_id:
        return
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id FROM users WHERE is_superuser = 1")).all()
    for (user_id,) in rows:
        exists = conn.execute(
            sa.text("SELECT 1 FROM user_roles WHERE user_id = :u AND role_id = :r"),
            {"u": user_id, "r": role_id},
        ).first()
        if exists:
            continue
        conn.execute(
            sa.text(
                "INSERT INTO user_roles (user_id, role_id, assigned_at) "
                "VALUES (:u, :r, CURRENT_TIMESTAMP)"
            ),
            {"u": user_id, "r": role_id},
        )


def upgrade() -> None:
    # 1) roles 增补 code / scope
    if not _has_column(ROLE_TABLE, "code"):
        op.add_column(ROLE_TABLE, sa.Column("code", sa.String(length=40), nullable=True))
    if not _has_column(ROLE_TABLE, "scope"):
        op.add_column(
            ROLE_TABLE,
            sa.Column("scope", sa.String(length=20), nullable=False, server_default="PROJECT"),
        )
    if not _has_index(ROLE_TABLE, "ix_roles_code"):
        op.create_index("ix_roles_code", ROLE_TABLE, ["code"], unique=True)

    # 2) role_permissions
    if not _has_table(ROLE_PERMISSION_TABLE):
        op.create_table(
            ROLE_PERMISSION_TABLE,
            sa.Column("role_id", sa.String(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
            sa.Column(
                "permission_id",
                sa.String(),
                sa.ForeignKey("permissions.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("granted_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        )
        op.create_index(
            "ix_role_permissions_permission_id", ROLE_PERMISSION_TABLE, ["permission_id"], unique=False
        )

    # 3) project_memberships
    if not _has_table(MEMBERSHIP_TABLE):
        op.create_table(
            MEMBERSHIP_TABLE,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "campaign_id",
                sa.String(),
                sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column(
                "role_id", sa.String(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("assigned_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
            sa.Column(
                "updated_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            ),
            sa.UniqueConstraint("campaign_id", "user_id", "role_id", name="uq_project_membership"),
        )
        op.create_index("ix_project_memberships_campaign_id", MEMBERSHIP_TABLE, ["campaign_id"], unique=False)
        op.create_index("ix_project_memberships_user_id", MEMBERSHIP_TABLE, ["user_id"], unique=False)
        op.create_index("ix_project_memberships_role_id", MEMBERSHIP_TABLE, ["role_id"], unique=False)

    # 4) 种子 + 旧数据兼容（幂等）
    role_ids = _seed_roles()
    permission_ids = _seed_permissions()
    _seed_role_permissions(role_ids, permission_ids)
    _map_legacy_superusers(role_ids)


def downgrade() -> None:
    from backend.core import rbac_catalog as catalog

    conn = op.get_bind()

    # 只清理本迁移插入的种子（按 code / codename 精确匹配）
    role_codes = tuple(catalog.ROLES.keys())
    permission_codes = tuple(catalog.PERMISSIONS.keys())

    if _has_table(MEMBERSHIP_TABLE):
        op.drop_table(MEMBERSHIP_TABLE)

    if _has_table(ROLE_PERMISSION_TABLE):
        op.drop_table(ROLE_PERMISSION_TABLE)

    if _has_table(ROLE_TABLE):
        if role_codes:
            placeholders = ", ".join(f":c{i}" for i in range(len(role_codes)))
            params = {f"c{i}": code for i, code in enumerate(role_codes)}
            role_rows = conn.execute(
                sa.text(f"SELECT id FROM roles WHERE code IN ({placeholders})"), params
            ).all()
            role_ids = [row[0] for row in role_rows]
            if role_ids:
                r_placeholders = ", ".join(f":r{i}" for i in range(len(role_ids)))
                r_params = {f"r{i}": rid for i, rid in enumerate(role_ids)}
                conn.execute(
                    sa.text(f"DELETE FROM user_roles WHERE role_id IN ({r_placeholders})"), r_params
                )
                # 种子角色本身也清掉（这些行由本迁移创建，历史库中 roles 为空表）
                conn.execute(
                    sa.text(f"DELETE FROM roles WHERE id IN ({r_placeholders})"), r_params
                )
        if _has_index(ROLE_TABLE, "ix_roles_code"):
            op.drop_index("ix_roles_code", table_name=ROLE_TABLE)
        with op.batch_alter_table(ROLE_TABLE) as batch:
            if _has_column(ROLE_TABLE, "scope"):
                batch.drop_column("scope")
            if _has_column(ROLE_TABLE, "code"):
                batch.drop_column("code")

    if _has_table(PERMISSION_TABLE) and permission_codes:
        placeholders = ", ".join(f":c{i}" for i in range(len(permission_codes)))
        params = {f"c{i}": code for i, code in enumerate(permission_codes)}
        conn.execute(sa.text(f"DELETE FROM permissions WHERE codename IN ({placeholders})"), params)
