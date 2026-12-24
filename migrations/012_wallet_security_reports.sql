-- wallet_security_reports: 钱包安全报告
CREATE TABLE wallet_security_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id VARCHAR(50) UNIQUE NOT NULL COMMENT '报告编号',
    campaign_id UUID COMMENT '关联测试活动',
    task_id UUID COMMENT '关联测试任务',
    report_type VARCHAR(30) NOT NULL DEFAULT 'COMPREHENSIVE' COMMENT 'COMPREHENSIVE / SUMMARY / REGRESSION',
    title VARCHAR(200) NOT NULL COMMENT '报告标题',
    overall_status VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING / COMPLETED / FAILED',
    -- 关键验证指标
    eip2612_validation JSONB DEFAULT '{}' COMMENT 'EIP-2612验证结果汇总',
    permit2_validation JSONB DEFAULT '{}' COMMENT 'Permit2验证结果汇总',
    tron_permission_changes JSONB DEFAULT '{}' COMMENT 'TRON权限变更记录',
    clipboard_integrity JSONB DEFAULT '{}' COMMENT '剪贴板完整性结果',
    message_integrity JSONB DEFAULT '{}' COMMENT '聊天消息完整性结果',
    -- 关键发现
    key_findings JSONB DEFAULT '[]' COMMENT '关键发现列表',
    recommendations TEXT COMMENT '改进建议',
    -- 发布信息
    published_at TIMESTAMP NULL COMMENT '发布时间',
    published_by VARCHAR(50) COMMENT '发布人',
    -- 访问控制
    is_public BOOLEAN NOT NULL DEFAULT FALSE COMMENT '是否公开',
    access_password VARCHAR(100) COMMENT '访问密码（如需公开）',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
) COMMENT='钱包安全专项报告';
