-- wallet_contract_registry: 测试 Token 和 Permit2 合约登记
CREATE TABLE wallet_contract_registry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_address VARCHAR(100) UNIQUE NOT NULL COMMENT '合约地址',
    contract_name VARCHAR(100) NOT NULL COMMENT '合约名称',
    contract_type VARCHAR(30) NOT NULL COMMENT 'Token / Permit2 / Permit',
    chain_id VARCHAR(20) NOT NULL COMMENT '所属链',
    symbol VARCHAR(20) NOT NULL COMMENT '代币符号',
    decimals INTEGER NOT NULL DEFAULT 18 COMMENT '小数位',
    permit_type VARCHAR(20) COMMENT 'EIP-2612 / Permit2',
    is_verified BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否已审核',
    test_purpose VARCHAR(100) COMMENT '测试目的描述',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
 CONSTRAINT chk_contract_type CHECK (contract_type IN ('Token', 'Permit', 'Permit2')),
 CONSTRAINT chk_chain_in_registry CHECK (chain_id IN ('ETH_LOCAL', 'TRON_TEST', 'EVM_TESTNET'))
) COMMENT='测试 Token 和 Permit2 合约登记';
