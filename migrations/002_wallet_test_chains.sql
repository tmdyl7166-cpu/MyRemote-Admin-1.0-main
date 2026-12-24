-- wallet_test_chains: Ethereum、TRON 测试链配置
CREATE TABLE wallet_test_chains (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chain_id VARCHAR(20) UNIQUE NOT NULL COMMENT '链标识',
    chain_name VARCHAR(50) NOT NULL COMMENT '链名称',
    rpc_url VARCHAR(255) NOT NULL COMMENT '测试链 RPC 地址',
    network_type VARCHAR(20) NOT NULL COMMENT '主网/测试网',
    explorer_url VARCHAR(255) COMMENT '区块链浏览器地址',
    is_active BOOLEAN NOT NULL DEFAULT TRUE COMMENT '是否启用',
    created_at TIMESTAMP DEFAULT NOW(),
    CONSTRAINT chk_chain_id_format CHECK (chain_id IN ('ETH_LOCAL', 'TRON_TEST', 'EVM_TESTNET', 'OTHER'))
) COMMENT='Ethereum、TRON 测试链配置';
