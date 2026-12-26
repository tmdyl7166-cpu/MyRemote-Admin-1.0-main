import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Avatar,
  Badge,
  Breadcrumb,
  Button,
  Drawer,
  Dropdown,
  Grid,
  Input,
  Layout,
  Menu,
  Popover,
  Select,
  Space,
  Tag,
  Tooltip,
  Typography,
  type MenuProps,
} from 'antd'
import {
  BellOutlined,
  BulbOutlined,
  CheckCircleOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  RightOutlined,
  SearchOutlined,
  SyncOutlined,
  UserOutlined,
} from '@ant-design/icons'
import {
  buildBreadcrumbs,
  filterNavForUser,
  findNavByPath,
  moduleOfNavItem,
  searchNavigation,
  type NavItem,
} from '../config/navigation'
import { findPageCapability } from '../config/pageCapabilities'
import { describeUserRole, isAdminUser, useAuth } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import { useProjectContext } from '../contexts/ProjectContext'
import { useTheme } from '../contexts/ThemeContext'
import { displayNameOf } from '../components/BrandPromo'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { listEvents } from '../services/events'
import { getQueueSummary, type QueueSummary } from '../services/taskQueue'
import { errorMessage } from '../services/http'
import type { ApiTaskEvent } from '../types/api'

const { Header, Content, Sider } = Layout

export default function AdminLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const screens = Grid.useBreakpoint()
  const isMobile = screens.lg === false
  const { session, logout } = useAuth()
  const { state: backend, checking, refresh: refreshBackend } = useBackend()
  const { projects, selectedProjectId, selectedCampaignId, project, loading: projectLoading, error: projectError, setSelectedProjectId } = useProjectContext()
  const { mode: themeMode, toggleMode } = useTheme()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [panelOpen, setPanelOpen] = useState(false)
  const [searchText, setSearchText] = useState('')
  const [notifications, setNotifications] = useState<ApiTaskEvent[]>([])
  const [notificationsError, setNotificationsError] = useState<string | null>(null)
  const [queue, setQueue] = useState<QueueSummary | null>(null)
  const [queueLoading, setQueueLoading] = useState(false)
  const [queueError, setQueueError] = useState<string | null>(null)

  const isAdmin = isAdminUser(session?.user)
  const visibleNav = useMemo(() => filterNavForUser(isAdmin), [isAdmin])
  const currentNav: NavItem = findNavByPath(location.pathname) ?? findNavByPath('/ai-overview')!
  const currentModule = moduleOfNavItem(currentNav)
  const currentCapability = findPageCapability(location.pathname)
  const currentPageTitle = currentCapability?.title ?? currentNav.label
  const baseBreadcrumbs = buildBreadcrumbs(location.pathname)
  // 迁移后的旧专业研究页面 / 动态详情页可能不在二级菜单中：面包屑追加页面能力标题，避免误显示为上级分类
  const breadcrumbs =
    currentCapability &&
    baseBreadcrumbs.length > 0 &&
    baseBreadcrumbs[baseBreadcrumbs.length - 1].label !== currentCapability.title
      ? [...baseBreadcrumbs, { label: currentCapability.title, route: currentCapability.route }]
      : baseBreadcrumbs

  const [openKeys, setOpenKeys] = useState<string[]>(() => (currentModule ? [`module:${currentModule.id}`] : []))

  // 路由切换时自动展开当前一级模块（用户仍可手动折叠其他模块）
  useEffect(() => {
    if (!currentModule) return
    const key = `module:${currentModule.id}`
    setOpenKeys((prev) => (prev.includes(key) ? prev : [...prev, key]))
  }, [currentModule])

  useEffect(() => {
    setMobileNavOpen(false)
  }, [location.pathname])

  // 顶部通知：复用真实任务事件接口
  useEffect(() => {
    let cancelled = false
    void listEvents({ campaign_id: selectedCampaignId ?? undefined, limit: 6 })
      .then((rows) => {
        if (cancelled) return
        setNotifications(Array.isArray(rows) ? rows : [])
        setNotificationsError(null)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setNotifications([])
        setNotificationsError(errorMessage(err))
      })
    return () => {
      cancelled = true
    }
  }, [location.pathname, selectedCampaignId])

  const fetchQueue = useCallback(async () => {
    setQueueLoading(true)
    try {
      setQueue(await getQueueSummary())
      setQueueError(null)
    } catch (err) {
      setQueue(null)
      setQueueError(errorMessage(err))
    } finally {
      setQueueLoading(false)
    }
  }, [])

  useEffect(() => {
    void fetchQueue()
  }, [fetchQueue, location.pathname, selectedCampaignId])

  const searchResults = useMemo(
    () => (searchText.trim() ? searchNavigation(searchText, isAdmin).slice(0, 10) : []),
    [searchText, isAdmin],
  )

  const menuItems = useMemo<MenuProps['items']>(
    () =>
      visibleNav.map((module) => ({
        key: `module:${module.id}`,
        icon: module.icon,
        title: module.description,
        label: (
          <span className="p2-nav-module-label">
            <span className="p2-nav-code">{module.code}</span>
            <span>{module.label}</span>
          </span>
        ),
        children: module.children.map((item) => ({
          key: item.route,
          title: item.description,
          label: (
            <span className="p2-nav-item-label">
              <span className="p2-nav-item-text">{item.label}</span>
              <span
                className={`p2-nav-status-dot p2-status-${item.feature_status}`}
                title={`功能状态：${item.feature_status}`}
                aria-label={`${item.label} 状态 ${item.feature_status}`}
              />
            </span>
          ),
        })),
      })),
    [visibleNav],
  )

  const handleMenuClick: MenuProps['onClick'] = ({ key }) => {
    if (String(key).startsWith('module:')) return
    navigate(String(key))
    setMobileNavOpen(false)
  }

  const renderMenu = (compact: boolean) => (
    <Menu
      theme="dark"
      mode="inline"
      inlineCollapsed={compact}
      selectedKeys={[currentNav.route]}
      openKeys={compact ? undefined : openKeys}
      onOpenChange={(keys) => setOpenKeys(keys as string[])}
      items={menuItems}
      onClick={handleMenuClick}
      className="p2-nav-menu"
    />
  )

  const unread = notifications.length
  const roleLabel = describeUserRole(session?.user)

  const userMenu: MenuProps['items'] = [
    {
      key: 'profile',
      icon: <UserOutlined />,
      label: session ? `${displayNameOf(session.user)}（${session.user.username}） · ${roleLabel}` : '未登录',
      disabled: true,
    },
    { key: 'email', label: session?.user.email ?? '—', disabled: true },
    ...(isAdmin
      ? [{ type: 'divider' as const }, { key: 'health', label: '系统健康', onClick: () => navigate('/system/health') }]
      : []),
    { type: 'divider' as const },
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

  const notificationContent = (
    <div style={{ width: 360 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <span style={{ fontWeight: 600 }}>最近任务事件</span>
        <Tag color="green" style={{ marginInlineEnd: 0 }}>真实 /api/v1/events</Tag>
      </div>
      {notificationsError ? <div className="muted" style={{ padding: 8 }}>加载失败：{notificationsError}</div> : null}
      {!notificationsError && notifications.length === 0 ? <div className="muted" style={{ padding: 8 }}>暂无任务事件记录</div> : null}
      <div style={{ maxHeight: 320, overflow: 'auto' }}>
        {notifications.map((n) => (
          <div key={n.id} className="p2-notification-item">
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
      <div style={{ marginTop: 8 }}>
        <Link to="/execution/logs" onClick={() => setSearchText('')}>查看执行日志</Link>
      </div>
    </div>
  )

  const sidebarContent = (
    <>
      <div className="art-logo p2-logo">
        <span className="art-logo-mark">AI</span>
        {!(collapsed && !isMobile) ? (
          <span className="art-logo-text">
            <span className="art-logo-title">Local AI Platform</span>
            <span className="art-logo-sub">本地 AI 开发与研究平台</span>
          </span>
        ) : null}
      </div>
      {renderMenu(collapsed && !isMobile)}
      {!(collapsed && !isMobile) ? (
        <div className="p2-sider-foot">
          <span>P2 信息架构</span>
          <span className="p2-sider-foot-sub">12 模块 · 真实功能与规划入口分区</span>
        </div>
      ) : null}
    </>
  )

  const projectSelectOptions = [
    { value: '', label: `全部可见项目（${projects.length}）` },
    ...projects.map((item) => ({ value: item.id, label: `${item.name} · ${item.campaign_id}` })),
  ]

  const healthStatusLabel = checking
    ? '系统检测中…'
    : !backend.connected
      ? '系统未连接'
      : backend.database === 'unavailable'
        ? 'DEGRADED · 数据库不可用'
        : '系统就绪'

  return (
    <Layout className="art-layout p2-layout">
      {!isMobile ? (
        <Sider
          className="art-sider p2-sider"
          width={272}
          collapsedWidth={72}
          collapsible
          collapsed={collapsed}
          trigger={null}
        >
          {sidebarContent}
        </Sider>
      ) : (
        <Drawer
          placement="left"
          width={288}
          open={mobileNavOpen}
          onClose={() => setMobileNavOpen(false)}
          closable={false}
          styles={{ body: { padding: 0, background: '#0b1220' } }}
        >
          <div className="p2-mobile-sider">{sidebarContent}</div>
        </Drawer>
      )}

      <Layout className="p2-main-layout">
        <Header className="art-header p2-header">
          <div className="p2-header-left">
            <Button
              type="text"
              icon={isMobile ? <MenuUnfoldOutlined /> : collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => (isMobile ? setMobileNavOpen(true) : setCollapsed((c) => !c))}
              aria-label="切换侧边栏"
            />
            <div className="p2-header-title-wrap">
              <div className="p2-header-title">
                <span className="p2-module-code">{currentModule?.code ?? '01'}</span>
                <span>{currentModule?.label ?? 'AI 系统总览'}</span>
                <span className="p2-header-sep">/</span>
                <span className="p2-page-title">{currentPageTitle}</span>
                {currentCapability ? <FeatureStatusTag status={currentCapability.featureStatus} compact /> : null}
              </div>
              <Breadcrumb
                className="p2-breadcrumb"
                items={
                  breadcrumbs.length > 0
                    ? breadcrumbs.map((entry) => ({ title: entry.label }))
                    : [{ title: currentModule?.label ?? 'AI 系统总览' }, { title: currentPageTitle }]
                }
              />
            </div>
          </div>

          <div className="p2-header-right">
            <div className="global-search">
              <Input
                allowClear
                prefix={<SearchOutlined />}
                placeholder="搜索模块 / 页面…"
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                onPressEnter={() => {
                  if (searchResults.length > 0) {
                    navigate(searchResults[0].route)
                    setSearchText('')
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Escape') setSearchText('')
                }}
                aria-label="全局搜索"
              />
              {searchText.trim() ? (
                <div className="global-search-results" role="listbox" aria-label="导航搜索结果">
                  {searchResults.length > 0 ? (
                    searchResults.map((item) => (
                      <Link
                        key={item.id}
                        to={item.route}
                        className="global-search-item"
                        onClick={() => setSearchText('')}
                      >
                        <span>
                          <b>{item.label}</b>
                          <span className="muted"> · {item.moduleLabel}</span>
                        </span>
                        <FeatureStatusTag status={item.feature_status} compact />
                      </Link>
                    ))
                  ) : (
                    <div className="global-search-empty">无匹配页面</div>
                  )}
                </div>
              ) : null}
            </div>

            <Tooltip title={projectError ? `项目列表加载失败：${projectError}` : '切换当前项目（项目上下文持久化）'}>
              <span data-testid="project-selector" className="p2-project-select">
                <Select
                  size="small"
                  loading={projectLoading}
                  value={selectedProjectId ?? ''}
                  options={projectSelectOptions}
                  onChange={(value) => setSelectedProjectId(value || null)}
                  popupMatchSelectWidth={false}
                  showSearch
                  optionFilterProp="label"
                  aria-label="当前项目"
                />
              </span>
            </Tooltip>

            <Tooltip title={queueError ? `队列状态加载失败：${queueError}` : '任务队列状态（真实 /api/v1/task-queue/summary）'}>
              <Link to="/execution/queue" className="p2-header-status" data-testid="task-status-entry">
                <Tag icon={queueLoading ? <SyncOutlined spin /> : undefined} color={queueError ? 'warning' : 'blue'} style={{ marginInlineEnd: 0 }}>
                  {queueError
                    ? '队列状态不可用'
                    : queue
                      ? `队列等待 ${queue.waiting} · 失败 ${queue.by_status?.FAILED ?? 0}`
                      : '队列状态加载中…'}
                </Tag>
              </Link>
            </Tooltip>

            <Tooltip title={`${backend.message}（点击重新检测）`}>
              <Tag
                data-testid="system-status-entry"
                icon={checking ? <SyncOutlined spin /> : backend.connected ? <CheckCircleOutlined /> : <DisconnectOutlined />}
                color={backend.connected && backend.database !== 'unavailable' ? 'success' : 'warning'}
                style={{ cursor: 'pointer', marginInlineEnd: 0 }}
                onClick={() => void refreshBackend()}
              >
                {healthStatusLabel}
              </Tag>
            </Tooltip>

            <Tooltip title={`当前${themeMode === 'dark' ? '深色' : '浅色'}主题，点击切换`}>
              <Button type="text" icon={<BulbOutlined />} onClick={toggleMode} aria-label="切换主题" />
            </Tooltip>

            <Tooltip title="显示 / 隐藏右侧详情面板（按需展示，不强制占用页面空间）">
              <Button
                type="text"
                icon={<RightOutlined rotate={panelOpen ? 180 : 0} />}
                onClick={() => setPanelOpen((v) => !v)}
                aria-label="切换右侧面板"
                data-testid="right-panel-toggle"
              />
            </Tooltip>

            <Popover content={notificationContent} trigger="click" placement="bottomRight">
              <Badge count={unread} size="small">
                <Button type="text" icon={<BellOutlined />} aria-label="通知" />
              </Badge>
            </Popover>

            <Dropdown menu={{ items: userMenu }} placement="bottomRight">
              <Space className="p2-user-menu" style={{ cursor: 'pointer', paddingLeft: 4 }}>
                <Avatar size={28} style={{ background: '#2563eb' }} icon={<ExperimentOutlined />} />
                <span className="p2-user-text">
                  <Typography.Text strong style={{ fontSize: 12 }}>{displayNameOf(session?.user)}</Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>{roleLabel}</Typography.Text>
                </span>
              </Space>
            </Dropdown>
          </div>
        </Header>

        <div className="p2-body-row">
          <Content className="art-content p2-content">
            {session && !isAdmin ? (
              <div className="demo-banner info p2-banner" style={{ marginBottom: 12 }}>
                <ExperimentOutlined />
                <div>
                  当前账号为<b>非管理员</b>：管理员专属页面与菜单入口已受限（前端体验层拦截），后端仍按既有 RBAC 与项目权限执行权威授权。写操作由后端统一校验，前端隐藏入口不构成安全边界。
                </div>
              </div>
            ) : null}
            <Outlet />
          </Content>

          {panelOpen ? (
            <aside className="p2-right-panel" aria-label="页面与执行详情面板">
              <div className="p2-right-panel-head">
                <b>页面与执行详情</b>
                <Button type="text" size="small" onClick={() => setPanelOpen(false)} aria-label="关闭右侧面板">×</Button>
              </div>
              <div className="p2-right-panel-body">
                <section>
                  <h4>当前页面能力</h4>
                  {currentCapability ? (
                    <dl className="p2-detail-list">
                      <dt>页面</dt><dd>{currentCapability.title}</dd>
                      <dt>路由</dt><dd className="mono">{currentCapability.route}</dd>
                      <dt>所属模块</dt><dd>{currentCapability.moduleLabel}</dd>
                      <dt>真实状态</dt><dd><FeatureStatusTag status={currentCapability.featureStatus} compact /></dd>
                      <dt>权限要求</dt><dd>{currentCapability.adminOnly || currentCapability.permission === 'admin' ? '管理员专属（后端 Admin 鉴权）' : '已登录用户（后端 RBAC / 项目作用域）'}</dd>
                      <dt>页面说明</dt><dd>{currentCapability.businessDescription}</dd>
                      <dt>空状态</dt><dd>{currentCapability.emptyState}</dd>
                    </dl>
                  ) : (
                    <div className="muted">当前路径为旧路由兼容跳转或未登记路径，完成跳转后显示页面能力信息。</div>
                  )}
                </section>

                <section>
                  <h4>当前项目上下文</h4>
                  <dl className="p2-detail-list">
                    <dt>项目</dt><dd>{project?.name ?? '全部可见项目'}</dd>
                    <dt>项目编号</dt><dd className="mono">{selectedCampaignId ?? '—'}</dd>
                    <dt>可见项目数</dt><dd>{projects.length}</dd>
                  </dl>
                </section>

                <section>
                  <h4>任务队列状态</h4>
                  {queueError ? (
                    <div className="muted">加载失败：{queueError}</div>
                  ) : queue ? (
                    <dl className="p2-detail-list">
                      <dt>队列总数</dt><dd>{queue.total}</dd>
                      <dt>等待中</dt><dd>{queue.waiting}</dd>
                      <dt>过期租约</dt><dd>{queue.expired_leases}</dd>
                      <dt>取消请求</dt><dd>{queue.cancel_requested}</dd>
                      <dt>Worker 总数</dt><dd>{queue.workers_total}</dd>
                    </dl>
                  ) : (
                    <div className="muted">加载中…</div>
                  )}
                </section>

                <section>
                  <h4>最近任务事件</h4>
                  {notificationsError ? (
                    <div className="muted">加载失败：{notificationsError}</div>
                  ) : notifications.length > 0 ? (
                    <ul className="p2-panel-events">
                      {notifications.slice(0, 5).map((n) => (
                        <li key={n.id}>
                          <span className="mono">{n.event_type}</span>
                          <div className="muted">{n.message || n.action} · {n.task_id ?? '—'}</div>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="muted">暂无任务事件记录</div>
                  )}
                </section>
              </div>
            </aside>
          ) : null}
        </div>
      </Layout>
    </Layout>
  )
}