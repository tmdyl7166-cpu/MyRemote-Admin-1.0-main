-- message_integrity_events: 聊天消息完整性事件
CREATE TABLE message_integrity_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id VARCHAR(50) UNIQUE NOT NULL COMMENT '事件编号',
    test_account_id UUID NOT NULL COMMENT '测试钱包',
    original_content_hash VARCHAR(64) NOT NULL COMMENT '原始内容SHA-256摘要',
    observed_content_hash VARCHAR(64) NOT NULL COMMENT '观察内容SHA-256摘要',
    expected_address VARCHAR(100) NOT NULL COMMENT '预期测试地址',
    observed_address VARCHAR(100) NOT NULL COMMENT '实际观察地址',
    source_application VARCHAR(50) NOT NULL DEFAULT 'TEST_CHAT' COMMENT '测试聊天来源',
    event_timestamp TIMESTAMP NOT NULL DEFAULT NOW() COMMENT '事件时间',
    integrity_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING / VERIFIED / CHANGED / BLOCKED',
    -- 关键原则：使用自建测试聊天应用或官方授权测试环境，不读取其他应用私有数据
    CONSTRAINT chk_integrity_status CHECK (integrity_status IN ('PENDING', 'VERIFIED', 'CHANGED', 'BLOCKED'))
) COMMENT='聊天消息完整性事件';
