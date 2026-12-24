-- wallet_test_cases: 钱包安全测试用例
CREATE TABLE wallet_test_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id VARCHAR(50) UNIQUE NOT NULL COMMENT '测试用例编号',
    case_name VARCHAR(100) NOT NULL COMMENT '测试用例名称',
    test_standard VARCHAR(30) NOT NULL COMMENT 'EIP-2612 / Permit2 / TRON / Clipboard / Message',
    description TEXT NOT NULL COMMENT '测试描述',
    category VARCHAR(30) NOT NULL COMMENT '分类',
    chain_id VARCHAR(20) NOT NULL COMMENT '测试链',
    setup_script TEXT COMMENT '环境搭建脚本（仅引用，不执行）',
    test_steps TEXT COMMENT '测试步骤描述',
    expected_result TEXT COMMENT '预期结果',
    status VARCHAR(20) NOT NULL DEFAULT 'PLANNED' COMMENT 'PLANNED / APPROVED / SIMULATED / COMPLETED',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
) COMMENT='钱包安全测试用例';
