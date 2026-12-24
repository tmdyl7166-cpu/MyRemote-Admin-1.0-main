import { useMemo, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Avatar, Badge, Breadcrumb, Button, Dropdown, Layout, Menu, Popover, Space, Tag, Tooltip, Typography, type MenuProps } from 'antd'
import {
  BellOutlined,
  CheckCircleOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  GlobalOutlined,
  LogoutOutlined,
  MailOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  SafetyCertificateOutlined,
  SyncOutlined,
  UserOutlined,
} from '@ant-design/icons'
import { NAV_GROUPS, NAV_ITEMS, findNavByPath, type NavItem } from '../config/navigation'
import { describeUserRole, isAdminUser, useAuth } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import DataSourceTag from '../components/DataSourceTag'
import BrandPromo, { displayNameOf } from '../components/BrandPromo'
import { listEvents } from '../services/events'
import { useEffect } from 'react'
import type { ApiTaskEvent } from '../types/api'

const { Header, Content, Sider } = Layout

type Lang = 'zh' | 'en'
const LANG_KEY = 'art_ui_lang'

export default function AdminLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const { session, logout } = useAuth()
  const { state: backend, checking, refresh } = useBackend()
  const [collapsed, setCollapsed] = useState(false)
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem(LANG_KEY) === 'en' ? 'en' : 'zh'))
  const [notifications, setNotifications] = useState<ApiTaskEvent[]>([])
  const [notificationsError, setNotificationsError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    void listEvents({ limit: 6 })
      .then((rows) => {
        if (!cancelled) {
          setNotifications(rows)
          setNotificationsError(null)
        }
      })
      .catch(() => {
        if (!cancelled) setNotificationsError('最近事件加载失败')
      })
    return () => {
      cancelled = true
    }
  }, [location.pathname])

  const currentNav = findNavByPath(location.pathname) ?? NAV_ITEMS[0]
  const label = (item: NavItem) => (lang === 'zh' ? item.labelZh : item.labelEn)
  const groupLabel = (groupKey: string) => {
    const g = NAV_GROUPS.find((x) => x.key === groupKey)
    if (!g) return groupKey
    return lang === 'zh' ? g.labelZh : g.labelEn
  }

  const toggleLang = () => {
    const next: Lang = lang === 'zh' ? 'en' : 'zh'
    setLang(next)
    localStorage.setItem(LANG_KEY, next)
  }

  const menuItems = useMemo<MenuProps['items']>(
    () =>
      NAV_GROUPS.map((group) => ({
        type: 'group' as const,
        key: group.key,
        label: collapsed ? null : lang === 'zh' ? group.labelZh : group.labelEn,
        children: NAV_ITEMS.filter((item) => item.group === group.key).map((item) => ({
          key: item.path,
          icon: item.icon,
          label: label(item),
        })),
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lang, collapsed],
  )

  const unread = notifications.length
  const roleLabel = describeUserRole(session?.user)
  const isAdmin = isAdminUser(session?.user)

  const notificationContent = (
    <div style={{ width: 360 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <span style={{ fontWeight: 600 }}>最近任务事件</span>
        <DataSourceTag source="real" text="Real · /api/v1/events" />
      </div>
      {notificationsError && <div className="muted" style={{ padding: 8 }}>{notificationsError}</div>}
      {!notificationsError && notifications.length === 0 && (
        <div className="muted" style={{ padding: 8 }}>暂无任务事件记录</div>
      )}
      <div style={{ maxHeight: 320, overflow: 'auto' }}>
        {notifications.map((n) => (
          <div
            key={n.id}
            style={{ padding: '8px 10px', borderRadius: 6, background: '#f8fafc', marginBottom: 4, fontSize: 12 }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
              <span>
                <Badge status={['FAILED', 'REJECTED', 'BLOCKED', 'CANCELLED'].includes(n.status) ? 'error' : ['APPROVED', 'EXECUTED'].includes(n.status) ? 'success' : 'processing'} />
                {n.event_type}
              </span>
              <span className="muted">{n.status}</span>
            </div>
            <div className="muted" style={{ marginTop: 2, paddingLeft: 14 }}>
              {n.message || n.action} · 任务 {n.task_id ?? '—'}
            </div>
          </div>
        ))}
      </div>
    </div>
  )

  const userMenu: MenuProps['items'] = [
    {
      key: 'profile',
      icon: <UserOutlined />,
      label: session ? `${displayNameOf(session.user)}（${session.user.username}） · ${roleLabel}` : '未登录',
      disabled: true,
    },
    { key: 'email', icon: <MailOutlined />, label: session?.user.email ?? '—', disabled: true },
    { type: 'divider' },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      onClick: () => {
        logout()
        navigate('/login', { replace: true })
      },
    },
  ]

  return (
    <Layout className="art-layout">
      <Sider className="art-sider" width={248} collapsedWidth={72} collapsible collapsed={collapsed} trigger={null}>
        <div className="art-logo">
          <span className="art-logo-mark">ART</span>
          {!collapsed && (
            <span className="art-logo-text">
              <span className="art-logo-title">AI Red Team</span>
              <span className="art-logo-sub">安全攻防模拟与防御验证</span>
            </span>
          )}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[currentNav.path]}
          items={menuItems}
          onClick={({ key }) => navigate(String(key))}
          style={{ background: 'transparent', borderInlineEnd: 'none', paddingTop: 8 }}
        />
        {!collapsed && (
          <div style={{ padding: '10px 16px 16px' }}>
            <BrandPromo dark compact />
          </div>
        )}
      </Sider>
      <Layout>
        <Header className="art-header">
          <div className="art-header-left">
            <span className="art-header-title">
              {label(currentNav)}{' '}
              <Tag color="blue" style={{ marginLeft: 4, fontWeight: 400 }}>
                {currentNav.labelEn}
              </Tag>
            </span>
            <Breadcrumb
              items={[{ title: groupLabel(currentNav.group) }, { title: label(currentNav) }]}
              style={{ fontSize: 12 }}
            />
          </div>
          <div className="art-header-right">
            <Button
              type="text"
              icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => setCollapsed((c) => !c)}
              aria-label="切换侧边栏"
            />
            <Tooltip title={backend.message}>
              <Tag
                icon={checking ? <SyncOutlined spin /> : backend.connected ? <CheckCircleOutlined /> : <DisconnectOutlined />}
                color={backend.connected ? 'success' : 'warning'}
                style={{ cursor: 'pointer', marginInlineEnd: 0 }}
                onClick={() => void refresh()}
              >
                {checking ? '检测后端…' : backend.connected ? '后端已连接' : '后端未连接'}
              </Tag>
            </Tooltip>
            <Tooltip title={isAdmin ? '当前身份可执行管理操作' : '观察者只能查看，所有写操作会被后端拒绝（403）'}>
              <Tag color={isAdmin ? 'blue' : 'gold'} style={{ marginInlineEnd: 0 }}>
                {isAdmin ? '管理员' : '观察者只读'}
              </Tag>
            </Tooltip>
            <Tooltip title="切换菜单语言（中文 / English）">
              <Button size="small" icon={<GlobalOutlined />} onClick={toggleLang}>
                {lang === 'zh' ? 'EN' : '中文'}
              </Button>
            </Tooltip>
            <Popover content={notificationContent} trigger="click" placement="bottomRight">
              <Badge count={unread} size="small">
                <Button type="text" icon={<BellOutlined />} aria-label="通知" />
              </Badge>
            </Popover>
            <Dropdown menu={{ items: userMenu }} placement="bottomRight">
              <Space style={{ cursor: 'pointer', paddingLeft: 4 }}>
                <Avatar size={30} style={{ background: '#2563eb' }} icon={<ExperimentOutlined />} />
                <span style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.2 }}>
                  <Typography.Text strong style={{ fontSize: 13 }}>{displayNameOf(session?.user)}</Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>{roleLabel}</Typography.Text>
                </span>
              </Space>
            </Dropdown>
          </div>
        </Header>
        <Content className="art-content">
          {session && !isAdmin && (
            <div className="demo-banner info" style={{ marginBottom: 12 }}>
              <SafetyCertificateOutlined />
              <div>
                当前为<b>观察者（只读）</b>身份：可查看项目、环境、任务、执行过程、证据与报告，但不能修改配置、管理凭据、上传工具、连接服务器或启动任务。写操作由后端统一拒绝（403），前端隐藏入口只是体验优化。
              </div>
            </div>
          )}
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
