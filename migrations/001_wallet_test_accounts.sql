-- wallet_test_accounts: 专用测试钱包账户
CREATE TABLE wallet_test_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_code VARCHAR(50) UNIQUE NOT NULL COMMENT '测试钱包编号',
    chain_id VARCHAR(20) NOT NULL COMMENT '链标识',
    public_address VARCHAR(100) NOT NULL COMMENT '测试公开地址',
    account_type VARCHAR(20) NOT NULL COMMENT 'EVM / TRON',
    environment VARCHAR(20) NOT NULL DEFAULT 'LOCAL' COMMENT 'LOCAL / TESTNET',
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE / DISABLED',
    campaign_id UUID COMMENT '关联测试活动',
    created_at TIMESTAMP DEFAULT NOW(),
    -- 关键原则：永不存储私钥、助记词或可恢复秘密材料
    -- 测试签名使用专用隔离签名器或临时密钥
    CONSTRAINT chk_no_sensitive_materials CHECK (
        public_address IS NOT NULL AND
        account_type IN ('EVM', 'TRON') AND
        chain_id IS NOT NULL
    )
) COMMENT='专用测试钱包账户，不存储私钥或助记词';
