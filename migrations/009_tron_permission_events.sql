-- tron_permission_events: 多签权限变化事件
CREATE TABLE tron_permission_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id VARCHAR(50) UNIQUE NOT NULL COMMENT '事件编号',
    snapshot_before_id UUID COMMENT '变更前快照ID',
    snapshot_after_id UUID COMMENT '变更后快照ID',
    account_id UUID NOT NULL COMMENT '测试钱包',
    change_type VARCHAR(30) NOT NULL COMMENT 'Owner / Active / Witness / Threshold / Key',
    change_detail JSONB NOT NULL DEFAULT '{}' COMMENT '变化详情（如权重变化）',
    change_timestamp TIMESTAMP NOT NULL DEFAULT NOW() COMMENT '变更时间',
    detected_by VARCHAR(50) COMMENT '检测来源',
    defense_alerted BOOLEAN NOT NULL DEFAULT FALSE COMMENT '防御方是否已告警',
    independent_audit BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否已被独立审计',
    -- 关键原则：只记录权限结构变化的可审计描述，不包含任何可用于篡改的操作信息
    CONSTRAINT chk_change_type CHECK (change_type IN ('Owner', 'Active', 'Witness', 'Threshold', 'Key'))
) COMMENT='TRON多签权限变化事件';
