-- permit_test_cases: EIP-2612 测试配置
CREATE TABLE permit_test_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id VARCHAR(50) UNIQUE NOT NULL COMMENT 'Permit测试编号',
    token_contract VARCHAR(100) NOT NULL COMMENT 'Token合约地址',
    chain_id VARCHAR(20) NOT NULL COMMENT '链标识',
    owner_address VARCHAR(100) NOT NULL COMMENT '拥有者地址',
    spender_address VARCHAR(100) NOT NULL COMMENT '授权对象',
    authorized_value VARCHAR(100) NOT NULL COMMENT '授权额度',
    nonce VARCHAR(100) NOT NULL COMMENT 'Nonce',
    deadline VARCHAR(100) NOT NULL COMMENT '失效高度',
    domain_separator VARCHAR(255) NOT NULL COMMENT 'Domain Separator',
    test_description TEXT COMMENT '测试描述',
    validation_result JSONB DEFAULT '{}' COMMENT '签名结构验证结果',
    status VARCHAR(20) NOT NULL DEFAULT 'PLANNED' COMMENT 'PLANNED / APPROVED / SIMULATED / COMPLETED',
    created_at TIMESTAMP DEFAULT NOW(),
 CONSTRAINT chk_permit_chain CHECK (chain_id IN ('ETH_LOCAL', 'TRON_TEST', 'EVM_TESTNET'))
) COMMENT='EIP-2612 测试配置，记录签名结构参数而非完整签名';
