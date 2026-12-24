-- wallet_signature_audits: 签名请求审计
CREATE TABLE wallet_signature_audits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    audit_id VARCHAR(50) UNIQUE NOT NULL COMMENT '审计编号',
    test_case_id UUID NOT NULL COMMENT '关联测试用例',
    account_id UUID NOT NULL COMMENT '测试账户',
    signature_type VARCHAR(20) NOT NULL COMMENT 'EIP2612 / PERMIT2',
    domain_valid BOOLEAN NOT NULL DEFAULT FALSE COMMENT '签名域检查',
    chain_id_valid BOOLEAN NOT NULL DEFAULT FALSE COMMENT '链 ID 检查',
    nonce_valid BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Nonce 检查',
    deadline_valid BOOLEAN NOT NULL DEFAULT FALSE COMMENT '有效期检查',
    spender_match BOOLEAN NOT NULL DEFAULT FALSE COMMENT '授权对象是否符合预期',
    value_match BOOLEAN NOT NULL DEFAULT FALSE COMMENT '授权额度是否符合预期',
    result VARCHAR(20) NOT NULL COMMENT '验证结果',
    evidence_id UUID NOT NULL COMMENT '证据编号',
    -- 关键原则：只记录脱敏摘要，不保存可重新提交的完整签名材料
    signature_summary TEXT COMMENT '签名结构脱敏摘要',
    audit_notes TEXT COMMENT '审计备注',
    audited_at TIMESTAMP DEFAULT NOW(),
    audited_by VARCHAR(50) COMMENT '审计人'
) COMMENT='签名请求审计，结构化验证结果和脱敏摘要';
