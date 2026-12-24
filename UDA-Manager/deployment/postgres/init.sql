-- UDA Manager 数据库初始化脚本
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS administrators (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    role_id INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS organizations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    policy_id INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS organization_members (
    id SERIAL PRIMARY KEY,
    org_id INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    role_id INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(org_id, user_id)
);

CREATE TABLE IF NOT EXISTS devices (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    platform VARCHAR(40) NOT NULL,
    os_version VARCHAR(40),
    agent_version VARCHAR(40) DEFAULT '1.0.0',
    owner_type VARCHAR(20) NOT NULL CHECK (owner_type IN ('personal', 'company')),
    organization_id INTEGER REFERENCES organizations(id),
    status VARCHAR(20) DEFAULT 'offline',
    last_seen TIMESTAMPTZ,
    public_key TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS device_credentials (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    public_key TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(device_id)
);

CREATE TABLE IF NOT EXISTS device_ownership (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    owner_type VARCHAR(20) NOT NULL,
    owner_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(device_id)
);

CREATE TABLE IF NOT EXISTS applications (
    id SERIAL PRIMARY KEY,
    app_id VARCHAR(128) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS application_credentials (
    id SERIAL PRIMARY KEY,
    app_id VARCHAR(128) REFERENCES applications(app_id) ON DELETE CASCADE,
    credential_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS permissions (
    id SERIAL PRIMARY KEY,
    code VARCHAR(128) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS permission_requests (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    app_id VARCHAR(128) REFERENCES applications(app_id) ON DELETE CASCADE,
    permission VARCHAR(128) NOT NULL,
    status VARCHAR(40) DEFAULT 'NOT_REQUESTED',
    requested_at TIMESTAMPTZ DEFAULT NOW(),
    decided_at TIMESTAMPTZ,
    decided_by VARCHAR(255),
    expires_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS device_grants (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    permission VARCHAR(128) NOT NULL,
    granted BOOLEAN DEFAULT FALSE,
    source VARCHAR(40) DEFAULT 'user',
    decided_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    UNIQUE(device_id, permission)
);

CREATE TABLE IF NOT EXISTS application_grants (
    id SERIAL PRIMARY KEY,
    app_id VARCHAR(128) REFERENCES applications(app_id) ON DELETE CASCADE,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    permission VARCHAR(128) NOT NULL,
    granted BOOLEAN DEFAULT FALSE,
    UNIQUE(app_id, device_id, permission)
);

CREATE TABLE IF NOT EXISTS device_heartbeats (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    last_seen TIMESTAMPTZ DEFAULT NOW(),
    agent_version VARCHAR(40),
    UNIQUE(device_id)
);

CREATE TABLE IF NOT EXISTS remote_sessions (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(64) REFERENCES devices(id) ON DELETE CASCADE,
    admin_id INTEGER,
    status VARCHAR(40) DEFAULT 'pending',
    started_at TIMESTAMPTZ DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS file_transfers (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES remote_sessions(id) ON DELETE CASCADE,
    direction VARCHAR(20),
    file_name VARCHAR(255),
    file_size BIGINT,
    status VARCHAR(40) DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    id SERIAL PRIMARY KEY,
    actor VARCHAR(255) NOT NULL,
    action VARCHAR(128) NOT NULL,
    target VARCHAR(255) DEFAULT '',
    detail TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_releases (
    id SERIAL PRIMARY KEY,
    platform VARCHAR(40) NOT NULL,
    version VARCHAR(64) NOT NULL,
    checksum VARCHAR(255) NOT NULL,
    download_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(platform, version)
);

CREATE TABLE IF NOT EXISTS system_policies (
    id SERIAL PRIMARY KEY,
    org_id INTEGER REFERENCES organizations(id),
    policy_json JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_devices_status ON devices(status);
CREATE INDEX IF NOT EXISTS idx_devices_platform ON devices(platform);
CREATE INDEX IF NOT EXISTS idx_device_heartbeats_device ON device_heartbeats(device_id);
CREATE INDEX IF NOT EXISTS idx_permission_requests_status ON permission_requests(status);
CREATE INDEX IF NOT EXISTS idx_device_grants_device ON device_grants(device_id);
CREATE INDEX IF NOT EXISTS idx_remote_sessions_device ON remote_sessions(device_id);
CREATE INDEX IF NOT EXISTS idx_audit_events_created ON audit_events(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_events_actor ON audit_events(actor);

INSERT INTO permissions (code, description) VALUES
('device.register', '设备注册'),
('device.status.read', '设备状态同步'),
('device.inventory.read', '必要设备信息读取'),
('screen.share', '屏幕共享'),
('input.control', '鼠标键盘控制'),
('file.upload', '文件上传'),
('file.download', '文件下载'),
('remote.attended', '有人值守远程访问'),
('remote.unattended', '无人值守远程访问'),
('agent.autostart', '开机启动'),
('agent.background', '后台运行'),
('audit.write', '操作审计')
ON CONFLICT (code) DO NOTHING;