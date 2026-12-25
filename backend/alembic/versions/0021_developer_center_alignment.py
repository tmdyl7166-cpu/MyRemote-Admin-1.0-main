"""0021：开发管理中心 P1 字段对齐（不重写 0020，只增量补列 + 回填）。

背景：P1 的 0020 已建三表并跑通，但字段语义与最终规范有三处缺口：
1. `api_endpoints` 缺"认证方式 / 权限等级 / 发现来源 / 是否活跃 / 扩展元数据"的显式列
   （此前只有 `auth_kind` 一个混合字段、`status` 字符串一个混合状态）；
2. `api_calls` 缺"关联到具体端点"的外键与去规范化标识，也没有 `actor_type`、`route_class`；
3. `audit_log` 缺 `actor_type` 与 `source_ip`（谁、从哪来）。

做法：
- 只 `add_column`（带 server_default，旧行不为空），不删列、不改列、不动旧表；
- 回填用幂等 UPDATE（按主键条件），重复执行结果一致；
- downgrade 用 batch 模式删列，SQLite 上走"重建表"路径；
- `metadata` 是 SQLAlchemy 声明基类的保留属性名，列名用 `metadata_json`。
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021_developer_center_alignment"
down_revision: Union[str, None] = "0020_developer_center_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- api_endpoints：认证方式 / 权限等级 / 发现来源 / 活跃标记 / 扩展元数据 ----
    with op.batch_alter_table("api_endpoints") as batch:
        batch.add_column(sa.Column("auth_type", sa.String(30), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("permission_level", sa.String(30), nullable=False, server_default="UNKNOWN"))
        batch.add_column(sa.Column("discovery_source", sa.String(30), nullable=False, server_default="startup_scan"))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")))
        batch.add_column(sa.Column("metadata_json", sa.JSON(), nullable=True))

    op.create_index("ix_api_endpoints_auth_type", "api_endpoints", ["auth_type"])
    op.create_index("ix_api_endpoints_permission_level", "api_endpoints", ["permission_level"])
    op.create_index("ix_api_endpoints_discovery_source", "api_endpoints", ["discovery_source"])
    op.create_index("ix_api_endpoints_is_active", "api_endpoints", ["is_active"])

    # ---- api_calls：关联端点 / 操作者类型 / 路由分类 ----
    with op.batch_alter_table("api_calls") as batch:
        batch.add_column(sa.Column("endpoint_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("endpoint_identity", sa.String(400), nullable=True))
        batch.add_column(sa.Column("actor_type", sa.String(20), nullable=False, server_default="anonymous"))
        batch.add_column(sa.Column("route_class", sa.String(20), nullable=False, server_default="api"))
        batch.create_foreign_key(
            "fk_api_calls_endpoint_id", "api_endpoints", ["endpoint_id"], ["id"]
        )

    op.create_index("ix_api_calls_endpoint_id", "api_calls", ["endpoint_id"])
    op.create_index("ix_api_calls_endpoint_identity", "api_calls", ["endpoint_identity"])
    op.create_index("ix_api_calls_actor_type", "api_calls", ["actor_type"])
    op.create_index("ix_api_calls_route_class", "api_calls", ["route_class"])

    # ---- audit_log：操作者类型 / 来源地址 ----
    with op.batch_alter_table("audit_log") as batch:
        batch.add_column(sa.Column("actor_type", sa.String(20), nullable=False, server_default="user"))
        batch.add_column(sa.Column("source_ip", sa.String(64), nullable=True))

    op.create_index("ix_audit_log_actor_type", "audit_log", ["actor_type"])

    # ---- 回填（幂等；旧行不为空，语义与代码侧映射一致） ----
    op.execute(
        "UPDATE api_endpoints SET is_active = CASE WHEN status = 'active' THEN 1 ELSE 0 END"
    )
    op.execute(
        "UPDATE api_endpoints SET auth_type = CASE auth_kind "
        "WHEN 'device_token' THEN 'device_token' "
        "WHEN 'public' THEN 'none' "
        "WHEN 'unknown' THEN 'unknown' "
        "ELSE 'jwt' END"
    )
    op.execute(
        "UPDATE api_endpoints SET permission_level = CASE auth_kind "
        "WHEN 'user' THEN 'AUTHENTICATED' "
        "ELSE UPPER(auth_kind) END"
    )
    op.execute(
        "UPDATE api_calls SET actor_type = CASE WHEN actor_id IS NOT NULL THEN 'user' ELSE 'anonymous' END"
    )


def downgrade() -> None:
    op.drop_index("ix_audit_log_actor_type", table_name="audit_log")
    with op.batch_alter_table("audit_log") as batch:
        batch.drop_column("source_ip")
        batch.drop_column("actor_type")

    op.drop_index("ix_api_calls_route_class", table_name="api_calls")
    op.drop_index("ix_api_calls_actor_type", table_name="api_calls")
    op.drop_index("ix_api_calls_endpoint_identity", table_name="api_calls")
    op.drop_index("ix_api_calls_endpoint_id", table_name="api_calls")
    with op.batch_alter_table("api_calls") as batch:
        batch.drop_constraint("fk_api_calls_endpoint_id", type_="foreignkey")
        batch.drop_column("route_class")
        batch.drop_column("actor_type")
        batch.drop_column("endpoint_identity")
        batch.drop_column("endpoint_id")

    op.drop_index("ix_api_endpoints_is_active", table_name="api_endpoints")
    op.drop_index("ix_api_endpoints_discovery_source", table_name="api_endpoints")
    op.drop_index("ix_api_endpoints_permission_level", table_name="api_endpoints")
    op.drop_index("ix_api_endpoints_auth_type", table_name="api_endpoints")
    with op.batch_alter_table("api_endpoints") as batch:
        batch.drop_column("metadata_json")
        batch.drop_column("is_active")
        batch.drop_column("discovery_source")
        batch.drop_column("permission_level")
        batch.drop_column("auth_type")
