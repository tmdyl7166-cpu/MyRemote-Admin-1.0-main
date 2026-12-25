"""0020：开发管理中心 P1 数据底座 —— 端点快照 / 调用记录 / 管理审计。

三张表都是**新增**，不改任何既有表，旧库可直接升级；downgrade 只删这三张表。
- api_endpoints：启动快照，身份 = HTTP 方法 + 规范化路径（同路径不同方法是不同记录）；
- api_calls：请求级观测，只存元数据，不存请求体 / Authorization / Cookie / 密钥；
- audit_log：管理操作留痕，before/after 为脱敏摘要。
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_developer_center_core"
down_revision: Union[str, None] = "0019_recon_cookie_redirect"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "api_endpoints",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("endpoint_identity", sa.String(400), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(400), nullable=False),
        sa.Column("normalized_path", sa.String(400), nullable=False),
        sa.Column("module", sa.String(200), nullable=True),
        sa.Column("file_path", sa.String(400), nullable=True),
        sa.Column("func_name", sa.String(200), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("auth_kind", sa.String(30), nullable=False, server_default="unknown"),
        sa.Column("permission_source", sa.String(20), nullable=False, server_default="none"),
        sa.Column("has_frontend_page", sa.Boolean(), nullable=True),
        sa.Column("route_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_api_endpoints_endpoint_identity", "api_endpoints", ["endpoint_identity"], unique=True)
    op.create_index("ix_api_endpoints_method", "api_endpoints", ["method"])
    op.create_index("ix_api_endpoints_path", "api_endpoints", ["path"])
    op.create_index("ix_api_endpoints_normalized_path", "api_endpoints", ["normalized_path"])
    op.create_index("ix_api_endpoints_module", "api_endpoints", ["module"])
    op.create_index("ix_api_endpoints_auth_kind", "api_endpoints", ["auth_kind"])
    op.create_index("ix_api_endpoints_status", "api_endpoints", ["status"])
    op.create_index("ix_api_endpoints_first_seen_at", "api_endpoints", ["first_seen_at"])
    op.create_index("ix_api_endpoints_last_seen_at", "api_endpoints", ["last_seen_at"])

    op.create_table(
        "api_calls",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("call_id", sa.String(32), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(400), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("req_bytes", sa.Integer(), nullable=True),
        sa.Column("resp_bytes", sa.Integer(), nullable=True),
        sa.Column("error_type", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_api_calls_call_id", "api_calls", ["call_id"], unique=True)
    op.create_index("ix_api_calls_correlation_id", "api_calls", ["correlation_id"])
    op.create_index("ix_api_calls_method", "api_calls", ["method"])
    op.create_index("ix_api_calls_path", "api_calls", ["path"])
    op.create_index("ix_api_calls_status_code", "api_calls", ["status_code"])
    op.create_index("ix_api_calls_ok", "api_calls", ["ok"])
    op.create_index("ix_api_calls_actor_id", "api_calls", ["actor_id"])
    op.create_index("ix_api_calls_created_at", "api_calls", ["created_at"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("audit_id", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("actor_name", sa.String(100), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(60), nullable=False),
        sa.Column("target_ref", sa.String(200), nullable=True),
        sa.Column("before_json", sa.JSON(), nullable=True),
        sa.Column("after_json", sa.JSON(), nullable=True),
        sa.Column("result", sa.String(20), nullable=False, server_default="success"),
        sa.Column("risk", sa.String(10), nullable=False, server_default="low"),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_audit_log_audit_id", "audit_log", ["audit_id"], unique=True)
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])
    op.create_index("ix_audit_log_actor_name", "audit_log", ["actor_name"])
    op.create_index("ix_audit_log_action", "audit_log", ["action"])
    op.create_index("ix_audit_log_target_ref", "audit_log", ["target_ref"])
    op.create_index("ix_audit_log_result", "audit_log", ["result"])
    op.create_index("ix_audit_log_correlation_id", "audit_log", ["correlation_id"])
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("api_calls")
    op.drop_table("api_endpoints")
