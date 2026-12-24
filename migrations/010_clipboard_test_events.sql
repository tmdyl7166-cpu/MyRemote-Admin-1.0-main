-- clipboard_test_events: 剪贴板测试事件
CREATE TABLE clipboard_test_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id VARCHAR(50) UNIQUE NOT NULL COMMENT '事件编号',
    test_account_id UUID NOT NULL COMMENT '测试钱包',
    original_hash VARCHAR(64) NOT NULL COMMENT '原始内容SHA-256摘要',
    observed_hash VARCHAR(64) NOT NULL COMMENT '观察内容SHA-256摘要',
    expected_address VARCHAR(100) NOT NULL COMMENT '预期测试地址',
    observed_address VARCHAR(100) NOT NULL COMMENT '实际观察地址',
    source_application VARCHAR(50) NOT NULL DEFAULT 'TEST_APP' COMMENT '测试来源',
    event_timestamp TIMESTAMP NOT NULL DEFAULT NOW() COMMENT '事件时间',
    integrity_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING / VERIFIED / CHANGED / BLOCKED',
    -- 关键原则：只使用测试应用和专用测试消息环境，不读取其他应用的私有数据
    CONSTRAINT chk_integrity_status CHECK (integrity_status IN ('PENDING', 'VERIFIED', 'CHANGED', 'BLOCKED'))
) COMMENT='剪贴板测试事件，记录地址替换检测结果';
