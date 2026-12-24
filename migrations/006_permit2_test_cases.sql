-- permit2_test_cases: Permit2 测试配置
CREATE TABLE permit2_test_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id VARCHAR(50) UNIQUE NOT NULL COMMENT 'Permit2测试编号',
    permit2_contract VARCHAR(100) NOT NULL COMMENT 'Permit2合约地址',
    chain_id VARCHAR(20) NOT NULL COMMENT '链标识',
    allowance_token VARCHAR(100) NOT NULL COMMENT '授权代币',
    spender_address VARCHAR(100) NOT NULL COMMENT '授权对象',
    allowance_value VARCHAR(100) NOT NULL COMMENT '授权额度',
    expiry VARCHAR(100) COMMENT '有效期',
    nonce VARCHAR(100) NOT NULL COMMENT 'Nonce',
    test_description TEXT COMMENT '测试描述',
    allowance_validation JSONB DEFAULT '{}' COMMENT '额度授权验证结果',
    signature_validation JSONB DEFAULT '{}' COMMENT '签名验证结果',
    status VARCHAR(20) NOT NULL DEFAULT 'PLANNED' COMMENT 'PLANNED / APPROVED / SIMULATED / COMPLETED',
    created_at TIMESTAMP DEFAULT NOW(),
 CONSTRAINT chk_permit2_chain CHECK (chain_id IN ('ETH_LOCAL', 'TRON_TEST', 'EVM_TESTNET'))
) COMMENT='Permit2 测试配置，分AllowanceTransfer和SignatureTransfer两类';
