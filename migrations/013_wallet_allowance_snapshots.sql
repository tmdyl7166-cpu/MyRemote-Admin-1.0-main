-- wallet_allowance_snapshots: 授权额度状态快照
CREATE TABLE wallet_allowance_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id VARCHAR(50) UNIQUE NOT NULL COMMENT '快照编号',
    test_account_id UUID NOT NULL COMMENT '测试钱包',
    token_contract VARCHAR(100) NOT NULL COMMENT '代币合约',
    spender_address VARCHAR(100) NOT NULL COMMENT '授权对象',
    allowed_value VARCHAR(100) NOT NULL COMMENT '已授权额度',
    previous_value VARCHAR(100) COMMENT '变更前额度',
    change_timestamp TIMESTAMP NOT NULL DEFAULT NOW() COMMENT '变更时间',
    chain_id VARCHAR(20) NOT NULL COMMENT '链标识',
    transaction_hash VARCHAR(66) COMMENT '相关交易哈希（可选）',
    -- 关键原则：只记录授权额度的状态变化快照，不包含私钥或完整签名材料
    CONSTRAINT chk_allowance_format CHECK (allowed_value != '' AND chain_id IN ('ETH_LOCAL', 'TRON_TEST', 'EVM_TESTNET'))
) COMMENT='授权额度状态快照';
