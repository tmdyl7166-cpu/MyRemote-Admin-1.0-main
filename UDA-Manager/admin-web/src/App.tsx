import { useState, useEffect } from 'react'
import {
  Layout,
  Menu,
  Button,
  Space,
  Alert,
  Checkbox,
  Card,
  Table,
  Tag,
  Typography,
} from 'antd'
import { LogoutOutlined, DashboardOutlined, LaptopOutlined, SafetyCertificateOutlined, DesktopOutlined, FileTextOutlined, SettingOutlined, AppstoreOutlined } from '@ant-design/icons'
import 'antd/dist/reset.css'

const { Header, Content, Sider } = Layout
const { Title } = Typography

const pages: { key: string; label: string; icon: React.ReactNode }[] = [
  { key: 'dashboard', label: '控制台首页', icon: <DashboardOutlined /> },
  { key: 'devices', label: '设备管理', icon: <LaptopOutlined /> },
  { key: 'permissions', label: '授权中心', icon: <SafetyCertificateOutlined /> },
  { key: 'remote', label: '远程运维', icon: <DesktopOutlined /> },
  { key: 'applications', label: '应用接入', icon: <AppstoreOutlined /> },
  { key: 'audit', label: '审计中心', icon: <FileTextOutlined /> },
  { key: 'settings', label: '系统设置', icon: <SettingOutlined /> },
]

export default function App() {
  const [collapsed, setCollapsed] = useState(false)
  const [current, setCurrent] = useState<string>('dashboard')
  const [token, setToken] = useState<string | null>(localStorage.getItem('uda_token') || null)
  const [user, setUser] = useState<{ username: string; role: string } | null>(null)

  useEffect(() => {
    if (token) {
      fetch('/api/v1/auth/me', {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => r.json())
        .then((data) => setUser(data))
        .catch(() => {})
    }
  }, [token])

  const onLogin = () => {
    const t = 'demo-token'
    setToken(t)
    localStorage.setItem('uda_token', t)
    setUser({ username: 'admin', role: 'admin' })
  }

  const onLogout = () => {
    setToken(null)
    setUser(null)
    localStorage.removeItem('uda_token')
    setCurrent('dashboard')
  }

  if (!token) {
    return (
      <div style={{ height: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f3f5f8' }}>
        <Card style={{ width: 400 }}>
          <Title level={3}>UDA Manager 管理登录</Title>
          <div style={{ marginTop: 24 }}>
            <Checkbox>记住密码</Checkbox>
            <Button type="primary" block onClick={onLogin} style={{ marginTop: 16 }}>
              登录
            </Button>
          </div>
          <Alert message="演示账号：admin / 任意密码（开发环境）" type="info" showIcon style={{ marginTop: 16 }} />
        </Card>
      </div>
    )
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider collapsible collapsed={collapsed} onCollapse={(c) => setCollapsed(c)}>
        <div className="logo" />
        <Menu theme="dark" defaultSelectedKeys={['dashboard']} selectedKeys={[current]} mode="inline" onClick={({ key }) => setCurrent(key as string)} items={pages.map((p) => ({ key: p.key, label: p.label, icon: p.icon }))} />
      </Sider>
      <Layout>
        <Header style={{ background: '#fff', padding: 0, position: 'sticky', top: 0, zIndex: 1000 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 24px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span style={{ fontWeight: 'bold' }}>UDA Manager</span>
              <span style={{ fontSize: 12, color: '#666' }}>统一设备授权与远程管理平台</span>
            </div>
            <Space>
              <span>{user?.username}</span>
              <Button onClick={onLogout} icon={<LogoutOutlined />}>退出</Button>
            </Space>
          </div>
        </Header>
        <Content style={{ padding: '24px 48px', background: '#f3f5f8', minHeight: 'calc(100vh - 64px)' }}>
          <Title level={2} style={{ marginBottom: 24 }}>
            {pages.find((p) => p.key === current)?.label || '首页'}
          </Title>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 24 }}>
            <Card>
              <Title level={5}>设备总数</Title>
              <Typography.Text copyable style={{ fontSize: 32, fontWeight: 'bold' }}>0</Typography.Text>
            </Card>
            <Card>
              <Title level={5}>在线设备</Title>
              <Tag color="success">0</Tag>
            </Card>
            <Card>
              <Title level={5}>待处理授权</Title>
              <Tag color="warning">0</Tag>
            </Card>
            <Card>
              <Title level={5}>活跃会话</Title>
              <Tag color="blue">0</Tag>
            </Card>
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}