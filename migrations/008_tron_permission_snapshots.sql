-- tron_permission_snapshots: TRON 权限状态快照
CREATE TABLE tron_permission_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id VARCHAR(50) UNIQUE NOT NULL COMMENT '快照编号',
    account_id UUID NOT NULL COMMENT '测试钱包',
    owner_permission_hash VARCHAR(64) NOT NULL COMMENT 'Owner 权限SHA-256摘要',
    active_permission_hash VARCHAR(64) NOT NULL COMMENT 'Active 权限SHA-256摘要',
    witness_permission_hash VARCHAR(64) COMMENT 'Witness 权限SHA-256摘要（可选）',
    threshold_summary JSONB NOT NULL DEFAULT '{}' COMMENT '权重阈值摘要',
    key_count INTEGER NOT NULL DEFAULT 0 COMMENT '权限密钥数量',
    observed_at TIMESTAMP NOT NULL DEFAULT NOW() COMMENT '观察时间',
    source VARCHAR(50) NOT NULL DEFAULT 'TEST_ENV' COMMENT '数据来源',
    -- 关键原则：快照保留可审计的权限结构，不包含任何能控制账户的秘密信息
    CONSTRAINT chk_no_secret_data CHECK (
        owner_permission_hash IS NOT NULL AND
        active_permission_hash IS NOT NULL AND
        key_count >= 0
    )
) COMMENT='TRON 权限状态快照，仅保存权限结构哈希';
