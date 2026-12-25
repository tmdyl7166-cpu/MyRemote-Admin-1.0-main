import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Avatar,
  Badge,
  Breadcrumb,
  Button,
  Dropdown,
  Layout,
  Menu,
  Popover,
  Segmented,
  Space,
  Tag,
  Tooltip,
  Typography,
  type MenuProps,
} from 'antd'
import {
  BellOutlined,
  CheckCircleOutlined,
  CloudServerOutlined,
  DashboardOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  EyeOutlined,
  GlobalOutlined,
  LogoutOutlined,
  MailOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  RadarChartOutlined,
  SafetyCertificateOutlined,
  SyncOutlined,
  ThunderboltOutlined,
  ToolOutlined,
  UserOutlined,
} from '@ant-design/icons'
import {
  NAV_SECTIONS,
  findGroupByKey,
  findNavByPath,
  findSubGroup,
  navItemsOfGroup,
  type NavGroup,
  type NavGroupKey,
  type NavItem,
} from '../config/navigation'
import { IDENTITIES, IDENTITY_BY_KEY, identityOfUser, type IdentityKey } from '../config/identities'
import { describeUserRole, isAdminUser, useAuth } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import DataSourceTag from '../components/DataSourceTag'
import BrandPromo, { displayNameOf } from '../components/BrandPromo'
import { listEvents } from '../services/events'
import type { ApiTaskEvent } from '../types/api'

const { Header, Content, Sider } = Layout

type Lang = 'zh' | 'en'
const LANG_KEY = 'art_ui_lang'
const IDENTITY_KEY = 'art_identity_view'

export default function AdminLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const { session, logout } = useAuth()
  const { state: backend, checking, refresh } = useBackend()
  const [collapsed, setCollapsed] = useState(false)
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem(LANG_KEY) === 'en' ? 'en' : 'zh'))
  const [notifications, setNotifications] = useState<ApiTaskEvent[]>([])
  const [notificationsError, setNotificationsError] = useState<string | null>(null)

  const isAdmin = isAdminUser(session?.user)
  const accountIdentity = identityOfUser(session?.user)
  const [identityView, setIdentityView] = useState<IdentityKey>(() => {
    const stored = localStorage.getItem(IDENTITY_KEY) as IdentityKey | null
    if (stored && IDENTITY_BY_KEY[stored]) return stored
    return identityOfUser(session?.user)
  })

  useEffect(() => {
    // 账号变化（重新登录）后，身份视图跟随账号推断结果，避免残留上一个账号的选择
    if (!isAdmin) setIdentityView(accountIdentity)
  }, [isAdmin, accountIdentity])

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

  const currentNav = findNavByPath(location.pathname) ?? findNavByPath('/control/overview')!
  const label = (item: NavItem) => (lang === 'zh' ? item.labelZh : item.labelEn)
  const groupLabel = (group: NavGroup) => `${group.code} ${lang === 'zh' ? group.labelZh : group.labelEn}`
  const subGroupLabel = (nameZh: string, nameEn: string) => (lang === 'zh' ? nameZh : nameEn)

  const profile = IDENTITY_BY_KEY[identityView] ?? IDENTITY_BY_KEY.superadmin
  const visibleGroups = useMemo(
    () => NAV_SECTIONS.filter((group) => profile.workspaces.includes(group.key)),
    [profile],
  )

  const toggleIdentity = (value: IdentityKey) => {
    setIdentityView(value)
    localStorage.setItem(IDENTITY_KEY, value)
    const target = IDENTITY_BY_KEY[value]
    // 当前页面不在新身份的可见范围内时，落到该身份的默认首页
    const currentGroup = findGroupByKey(currentNav.group)
    if (currentGroup && !target.workspaces.includes(currentGroup.key)) {
      navigate(target.home)
    }
  }

  const toggleLang = () => {
    const next: Lang = lang === 'zh' ? 'en' : 'zh'
    setLang(next)
    localStorage.setItem(LANG_KEY, next)
  }

  const groupIcon: Record<NavGroupKey, ReactNode> = {
    control: <DashboardOutlined />,
    redteam: <ThunderboltOutlined />,
    blueteam: <RadarChartOutlined />,
    tools: <ToolOutlined />,
    range: <CloudServerOutlined />,
    observer: <EyeOutlined />,
  }

  // 工作区 → 二级分组 → 页面（三级菜单）；收起侧边栏时 Ant Design 自动变成悬浮侧拉窗
  const menuItems = useMemo<MenuProps['items']>(() => {
    const workspaceMenus = visibleGroups
      .filter((group) => group.isWorkspace)
      .map((group) => ({
        key: group.key,
        icon: groupIcon[group.key],
        label: collapsed ? subGroupLabel(group.labelZh, group.labelEn) : groupLabel(group),
        title: group.summary,
        children: group.subgroups
          .map((subgroup) => {
            const items = navItemsOfGroup(group.key).filter((item) => item.sub === subgroup.key)
            if (!items.length) return null
            // 只有一个页面且分组名与页面名一致的，直接平铺，避免无意义的第三层
            if (items.length === 1 && group.subgroups.length === 1) {
              return items.map((item) => ({ key: item.path, icon: item.icon, label: label(item), title: item.description }))
            }
            return {
              key: `sub:${group.key}/${subgroup.key}`,
              label: (
                <span>
                  <span className="nav-sub-code">{subgroup.code}</span>
                  {subGroupLabel(subgroup.labelZh, subgroup.labelEn)}
                </span>
              ),
              title: subgroup.summary,
              children: items.map((item) => ({
                key: item.path,
                icon: item.icon,
                label: (
                  <span>
                    {label(item)}
                    {item.preview ? <span className="nav-preview-dot" title="仅界面预览" /> : null}
                  </span>
                ),
                title: item.description,
              })),
            }
          })
          .filter(Boolean),
      }))

    const observerMenu = visibleGroups
      .filter((group) => !group.isWorkspace)
      .map((group) => ({
        key: group.key,
        icon: groupIcon[group.key],
        label: collapsed ? subGroupLabel(group.labelZh, group.labelEn) : `${group.code} · ${lang === 'zh' ? group.labelZh : group.labelEn}`,
        title: group.summary,
        children: navItemsOfGroup(group.key).map((item) => ({
          key: item.path,
          icon: item.icon,
          label: label(item),
          title: item.description,
        })),
      }))

    return [...workspaceMenus, { type: 'divider' as const }, ...observerMenu]
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang, collapsed, visibleGroups])

  const currentGroup = findGroupByKey(currentNav.group)
  const currentSubGroup = findSubGroup(currentNav)

  // 当前工作区 + 二级分组默认展开
  const [openKeys, setOpenKeys] = useState<string[]>([
    currentNav.group,
    `sub:${currentNav.group}/${currentNav.sub}`,
  ])
  useEffect(() => {
    const need = [currentNav.group, `sub:${currentNav.group}/${currentNav.sub}`]
    setOpenKeys((prev) => Array.from(new Set([...prev, ...need])))
  }, [currentNav.group, currentNav.sub])

  const unread = notifications.length
  const roleLabel = describeUserRole(session?.user)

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
      <Sider className="art-sider" width={264} collapsedWidth={72} collapsible collapsed={collapsed} trigger={null}>
        <div className="art-logo">
          <span className="art-logo-mark">ART</span>
          {!collapsed && (
            <span className="art-logo-text">
              <span className="art-logo-title">MyRemote-Admin</span>
              <span className="art-logo-sub">安全测试与攻防管理系统</span>
            </span>
          )}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[currentNav.path]}
          openKeys={collapsed ? undefined : openKeys}
          onOpenChange={(keys) => setOpenKeys(keys as string[])}
          items={menuItems}
          onClick={({ key }) => {
            // 二级分组本身不是页面，点了只展开/收起
            if (String(key).startsWith('sub:')) return
            navigate(String(key))
          }}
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
              {currentNav.preview && (
                <Tag color="gold" style={{ fontWeight: 400 }}>
                  仅界面预览
                </Tag>
              )}
            </span>
            <Breadcrumb
              items={[
                { title: currentGroup ? groupLabel(currentGroup) : 'MyRemote-Admin' },
                ...(currentSubGroup
                  ? [{ title: `${currentSubGroup.code} ${subGroupLabel(currentSubGroup.labelZh, currentSubGroup.labelEn)}` }]
                  : []),
                { title: label(currentNav) },
              ]}
              style={{ fontSize: 12 }}
            />
          </div>
          <div className="art-header-right">
            {isAdmin ? (
              <Tooltip title={`${profile.duty}（身份视图只过滤界面，权限仍由后端判定）`}>
                <Segmented
                  size="small"
                  value={identityView}
                  onChange={(value) => toggleIdentity(value as IdentityKey)}
                  options={IDENTITIES.map((item) => ({ label: item.labelZh, value: item.key }))}
                />
              </Tooltip>
            ) : (
              <Tooltip title={profile.duty}>
                <Tag color={profile.writeAccess ? 'blue' : 'gold'} style={{ marginInlineEnd: 0 }}>
                  {profile.labelZh}
                </Tag>
              </Tooltip>
            )}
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
            <Tooltip title={isAdmin ? '当前身份可执行管理操作' : '观察方只能查看，所有写操作会被后端拒绝（403）'}>
              <Tag color={isAdmin ? 'blue' : 'gold'} style={{ marginInlineEnd: 0 }}>
                {isAdmin ? '管理员' : '观察方只读'}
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
                当前为<b>观察方（只读）</b>身份：可查看项目、环境、任务、执行过程、证据与报告，但不能修改配置、管理凭据、上传工具、连接服务器或启动任务。写操作由后端统一拒绝（403），前端隐藏入口只是体验优化。
              </div>
            </div>
          )}
          {session && isAdmin && identityView !== 'superadmin' && (
            <div className="demo-banner info" style={{ marginBottom: 12 }}>
              <EyeOutlined />
              <div>
                正在以<b>{profile.labelZh}</b>身份视图浏览：侧边栏只显示该身份负责的工作区（{profile.duty}）。
                这是界面过滤，不是权限变更——当前账号的后端权限没有变化。
              </div>
            </div>
          )}
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
