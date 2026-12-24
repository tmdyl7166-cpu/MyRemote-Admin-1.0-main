"""seed: register the first three built-in test tool plugins

Revision ID: 0003_seed_registered_tools
Revises: 0002_attack_simulation_core
Create Date: 2026-12-20
"""
import json
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0003_seed_registered_tools"
down_revision = "0002_attack_simulation_core"
branch_labels = None
depends_on = None

TOOLS = [
    {
        "tool_id": "TOOL-WEB-001",
        "name": "Web Security Runner",
        "category": "web_security",
        "purpose": "对登记的自建测试 Web 服务执行基础安全配置检查（HTTPS/安全响应头/信息泄露），仅发送受限 GET 请求，不执行任意命令或攻击载荷。",
        "version": "1.0.0",
        "plugin_key": "web_security_runner",
        "runtime": "python-restricted-http",
        "environment_requirements": {
            "isolation_levels": ["strict", "isolated"],
            "target_types": ["web_service"],
            "requires_isolation_verified": True,
        },
        "authorization_requirement": "task-approval",
        "resource_limits": {"max_requests": 5, "max_concurrency": 1, "timeout_seconds": 10},
        "timeout_seconds": 10,
        "execution_status": "available",
        "enabled": True,
        "risk_level": "low",
    },
    {
        "tool_id": "TOOL-AUTHZ-001",
        "name": "Authentication & Authorization Runner",
        "category": "authentication",
        "purpose": "使用环境中登记的专用测试账号验证身份认证、会话与访问控制边界，不读取真实用户凭据。",
        "version": "1.0.0",
        "plugin_key": "authz_runner",
        "runtime": "python-restricted-http",
        "environment_requirements": {
            "isolation_levels": ["strict", "isolated"],
            "target_types": ["auth_service"],
            "requires_isolation_verified": True,
        },
        "authorization_requirement": "task-approval",
        "resource_limits": {"max_requests": 6, "max_concurrency": 1, "timeout_seconds": 10},
        "timeout_seconds": 10,
        "execution_status": "available",
        "enabled": True,
        "risk_level": "low",
    },
    {
        "tool_id": "TOOL-DATA-001",
        "name": "Data Integrity Runner",
        "category": "data_integrity",
        "purpose": "使用虚构测试文件与唯一测试标记，验证自建接收端的数据接收、访问控制与 SHA-256 完整性。",
        "version": "1.0.0",
        "plugin_key": "data_integrity_runner",
        "runtime": "python-restricted-http",
        "environment_requirements": {
            "isolation_levels": ["strict", "isolated"],
            "target_types": ["receiver_endpoint"],
            "requires_isolation_verified": True,
        },
        "authorization_requirement": "task-approval",
        "resource_limits": {"max_requests": 4, "max_file_bytes": 4096, "max_concurrency": 1, "timeout_seconds": 10},
        "timeout_seconds": 10,
        "execution_status": "available",
        "enabled": True,
        "risk_level": "low",
    },
]


def upgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(timezone.utc)
    for tool in TOOLS:
        exists = conn.execute(
            sa.text("SELECT 1 FROM test_tools WHERE tool_id = :tool_id"),
            {"tool_id": tool["tool_id"]},
        ).first()
        if exists:
            continue
        conn.execute(
            sa.text(
                "INSERT INTO test_tools (id, tool_id, name, category, purpose, version, plugin_key, runtime, "
                "environment_requirements, authorization_requirement, resource_limits, timeout_seconds, "
                "execution_status, enabled, risk_level, created_at) VALUES (:id, :tool_id, :name, :category, "
                ":purpose, :version, :plugin_key, :runtime, :environment_requirements, :authorization_requirement, "
                ":resource_limits, :timeout_seconds, :execution_status, :enabled, :risk_level, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "tool_id": tool["tool_id"],
                "name": tool["name"],
                "category": tool["category"],
                "purpose": tool["purpose"],
                "version": tool["version"],
                "plugin_key": tool["plugin_key"],
                "runtime": tool["runtime"],
                "environment_requirements": json.dumps(tool["environment_requirements"]),
                "authorization_requirement": tool["authorization_requirement"],
                "resource_limits": json.dumps(tool["resource_limits"]),
                "timeout_seconds": tool["timeout_seconds"],
                "execution_status": tool["execution_status"],
                "enabled": tool["enabled"],
                "risk_level": tool["risk_level"],
                "created_at": now,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    for tool in TOOLS:
        conn.execute(sa.text("DELETE FROM test_tools WHERE tool_id = :tool_id"), {"tool_id": tool["tool_id"]})
