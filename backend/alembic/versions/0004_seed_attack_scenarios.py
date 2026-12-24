"""seed: first batch of harmless attack simulation scenarios (8 categories)

Revision ID: 0004_seed_attack_scenarios
Revises: 0003_seed_registered_tools
Create Date: 2026-12-20

说明：首批场景仅面向自建 / 专用 / 明确授权的实验环境，不含任何破坏性、隐蔽性、
持久化或针对真实用户 / 真实资产的操作。
"""
import json
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0004_seed_attack_scenarios"
down_revision = "0003_seed_registered_tools"
branch_labels = None
depends_on = None

_BASE_CONDITIONS = {
    "isolation_levels": ["strict", "isolated"],
    "environment_types": ["container", "isolated_network", "vm"],
    "requires_isolation_verified": True,
}

SCENARIOS = [
    {
        "scenario_id": "SCN-WEB-001",
        "name": "Web 基础安全配置检查",
        "category": "web_security",
        "version": "1.0",
        "description": "对登记的自建测试 Web 服务执行基础安全配置检查（HTTPS、安全响应头、信息泄露）。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["web_service"]},
        "allowed_tools": ["web_security_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "输出各项基础安全配置的检查结论与原始响应头证据，不推断防御检测或拦截结果。",
        "evidence_requirements": {"required": ["raw_response", "findings", "sha256"]},
        "risk_level": "low",
        "status": "active",
    },
    {
        "scenario_id": "SCN-AUTH-001",
        "name": "身份认证与会话验证",
        "category": "authentication",
        "version": "1.0",
        "description": "使用环境中登记的专用测试账号验证登录流程与会话校验行为。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["auth_service"], "requires_test_accounts": True},
        "allowed_tools": ["authz_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "验证测试账号可登录并取得会话，错误凭据被拒绝；输出原始响应证据。",
        "evidence_requirements": {"required": ["auth_responses", "sha256"]},
        "risk_level": "low",
        "status": "active",
    },
    {
        "scenario_id": "SCN-AUTHZ-001",
        "name": "访问控制边界验证",
        "category": "authorization",
        "version": "1.0",
        "description": "使用专用测试账号验证受保护路径在未认证 / 已认证状态下的访问控制。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["auth_service"], "requires_test_accounts": True},
        "allowed_tools": ["authz_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "未认证访问受保护路径被拒绝（401/403），已认证测试账号按预期访问；输出原始响应证据。",
        "evidence_requirements": {"required": ["auth_responses", "sha256"]},
        "risk_level": "medium",
        "status": "active",
    },
    {
        "scenario_id": "SCN-NET-001",
        "name": "测试网段服务配置检查",
        "category": "network_security",
        "version": "1.0",
        "description": "对隔离测试网段内登记的自建测试服务执行基础网络配置检查。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["web_service"]},
        "allowed_tools": ["web_security_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "验证登记目标可达并输出基础传输与响应头配置检查结果；不进行端口扫描或流量探测。",
        "evidence_requirements": {"required": ["raw_response", "findings", "sha256"]},
        "risk_level": "low",
        "status": "active",
    },
    {
        "scenario_id": "SCN-APP-001",
        "name": "测试应用基础安全检查",
        "category": "application_security",
        "version": "1.0",
        "description": "对自建测试应用入口执行基础安全配置与响应头检查。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["web_service"]},
        "allowed_tools": ["web_security_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "输出基础安全检查结论与原始证据，不执行漏洞利用。",
        "evidence_requirements": {"required": ["raw_response", "findings", "sha256"]},
        "risk_level": "low",
        "status": "active",
    },
    {
        "scenario_id": "SCN-DATA-001",
        "name": "虚构测试文件完整性验证",
        "category": "data_integrity",
        "version": "1.0",
        "description": "使用虚构测试文件与唯一测试标记，验证自建接收端的接收、访问控制与完整性。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["receiver_endpoint"]},
        "allowed_tools": ["data_integrity_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "接收端返回的哈希与发送端一致，下载内容哈希一致；输出传输与哈希证据。",
        "evidence_requirements": {"required": ["transfer_record", "hash_comparison", "sha256"]},
        "risk_level": "low",
        "status": "active",
    },
    {
        "scenario_id": "SCN-DEF-001",
        "name": "防御检测记录验证",
        "category": "defense_validation",
        "version": "1.0",
        "description": "在授权测试环境执行受控基础检查，用于对照防御系统是否检测并记录该测试行为。",
        "execution_conditions": {**_BASE_CONDITIONS, "target_types": ["web_service"]},
        "allowed_tools": ["web_security_runner"],
        "authorization_requirement": "task-approval",
        "expected_result": "仅记录测试行为实际执行与原始证据；防御检测/拦截结果由独立防御情报流程判定，不在此推断。",
        "evidence_requirements": {"required": ["raw_response", "findings", "sha256"]},
        "risk_level": "medium",
        "status": "active",
    },
    {
        "scenario_id": "SCN-WALLET-001",
        "name": "隔离测试钱包授权参数验证（占位登记）",
        "category": "wallet_security",
        "version": "0.1",
        "description": "预留场景：仅允许专用测试钱包、虚构资产与隔离测试链；首批尚未接入执行器，不可执行。",
        "execution_conditions": {
            "isolation_levels": ["isolated"],
            "environment_types": ["isolated_network"],
            "target_types": ["wallet_test_chain"],
            "requires_isolation_verified": True,
        },
        "allowed_tools": [],
        "authorization_requirement": "super-admin",
        "expected_result": "验证 EIP-2612 / Permit2 / TRON 权限参数，仅记录隔离测试链结果。",
        "evidence_requirements": {"required": ["chain_snapshot", "sha256"]},
        "risk_level": "high",
        "status": "draft",
    },
]


def upgrade() -> None:
    conn = op.get_bind()
    now = datetime.now(timezone.utc)
    for sc in SCENARIOS:
        exists = conn.execute(
            sa.text("SELECT 1 FROM attack_scenarios WHERE scenario_id = :scenario_id"),
            {"scenario_id": sc["scenario_id"]},
        ).first()
        if exists:
            continue
        conn.execute(
            sa.text(
                "INSERT INTO attack_scenarios (id, scenario_id, name, category, version, description, "
                "execution_conditions, allowed_tools, authorization_requirement, expected_result, "
                "evidence_requirements, risk_level, status, created_by, created_at) VALUES (:id, :scenario_id, "
                ":name, :category, :version, :description, :execution_conditions, :allowed_tools, "
                ":authorization_requirement, :expected_result, :evidence_requirements, :risk_level, :status, "
                ":created_by, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "scenario_id": sc["scenario_id"],
                "name": sc["name"],
                "category": sc["category"],
                "version": sc["version"],
                "description": sc["description"],
                "execution_conditions": json.dumps(sc["execution_conditions"]),
                "allowed_tools": json.dumps(sc["allowed_tools"]),
                "authorization_requirement": sc["authorization_requirement"],
                "expected_result": sc["expected_result"],
                "evidence_requirements": json.dumps(sc["evidence_requirements"]),
                "risk_level": sc["risk_level"],
                "status": sc["status"],
                "created_by": "system-seed",
                "created_at": now,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    for sc in SCENARIOS:
        conn.execute(
            sa.text("DELETE FROM attack_scenarios WHERE scenario_id = :scenario_id"),
            {"scenario_id": sc["scenario_id"]},
        )