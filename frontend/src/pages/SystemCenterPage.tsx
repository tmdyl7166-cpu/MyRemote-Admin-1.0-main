import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { findPageCapability } from '../config/pageCapabilities'
import {
  getAdminDashboard,
  getAdminSystem,
  listAdminRoles,
  listAdminUsers,
  type AdminRoleRow,
  type AdminUserRow,
} from '../services/admin'
import { errorMessage } from '../services/http'
import type { AdminDashboard, AdminSystemOverview } from '../types/api'

export default function SystemCenterPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null)
  const [system, setSystem] = useState<AdminSystemOverview | null>(null)
  const [users, setUsers] = useState<AdminUserRow[]>([])
  const [roles, setRoles] = useState<AdminRoleRow[]>([])
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    setLoading(true)
    const nextErrors: Record<string, string> = {}
    const [dashRes, systemRes, usersRes, rolesRes] = await Promise.allSettled([
      getAdminDashboard(),
      getAdminSystem(),
      listAdminUsers(),
      listAdminRoles(),
    ])
    if (dashRes.status === 'fulfilled') setDashboard(dashRes.value)
    else nextErrors.dashboard = errorMessage(dashRes.reason)
    if (systemRes.status === 'fulfilled') setSystem(systemRes.value)
    else nextErrors.system = errorMessage(systemRes.reason)
    if (usersRes.status === 'fulfilled') setUsers(Array.isArray(usersRes.value.items) ? usersRes.value.items : [])
    else nextErrors.users = errorMessage(usersRes.reason)
    if (rolesRes.status === 'fulfilled') setRoles(Array.isArray(rolesRes.value.items) ? rolesRes.value.items : [])
    else nextErrors.roles = errorMessage(rolesRes.reason)
    setErrors(nextErrors)
    setLoading(false)
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const userColumns: TableColumnsType<AdminUserRow> = [
    { title: '用户', dataIndex: 'username', render: (value: string, row) => <span>{row.display_name || value}<div className="mono muted">{value} · {row.email}</div></span> },
    { title: '角色', dataIndex: 'role', width: 110, render: (value: string, row) => <span><Tag color={value === 'admin' ? 'blue' : value === 'observer' ? 'gold' : 'default'}>{value}</Tag>{row.is_superuser ? <Tag color="purple">superuser</Tag> : null}</span> },
    { title: '状态', dataIndex: 'is_active', width: 100, render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag color="red">停用</Tag>) },
    { title: '权限数', dataIndex: 'permissions', width: 100, render: (value: string[]) => value?.length ?? 0 },
    { title: '最近登录', dataIndex: 'last_login', width: 180, render: (value: string | null) => value?.replace('T', ' ').slice(0, 19) || '—' },
  ]

  const roleColumns: TableColumnsType<AdminRoleRow> = [
    { title: '角色', dataIndex: 'name', render: (value: string, row) => <span>{value} <span className="mono muted">{row.code}</span></span> },
    { title: '作用域', dataIndex: 'scope', width: 110, render: (value: string) => <Tag>{value}</Tag> },
    { title: '系统角色', dataIndex: 'is_system_role', width: 100, render: (value: boolean) => (value ? '是' : '否') },
    { title: '权限数', dataIndex: 'permission_count', width: 100 },
    { title: '说明', dataIndex: 'description', render: (value: string | null) => value || '—' },
  ]

  const subLinks: Array<[string, string, string]> = [
    ['/system/users', '用户管理', '账号、角色分配与启停'],
    ['/system/roles', '角色管理', '角色权限矩阵（真实表）'],
    ['/system/permissions', '权限管理', '权限目录与平台限制'],
    ['/system/project-members', '项目成员与角色', '项目成员关系与停用'],
    ['/system/projects', '项目管理', '项目与作用域配置'],
    ['/system/credentials', 'Provider 凭据管理', '只读脱敏凭据引用'],
    ['/system/settings', '系统设置', '平台设置与连接状态'],
    ['/system/audit', '审计日志', 'Developer Center 调用与审计'],
    ['/system/security-policy', '安全策略', '策略与审批规则'],
    ['/system/health', '系统健康', '后端与数据库健康'],
    ['/system/developer-center', 'Developer Center', '接口观测与扫描'],
    ['/system/platform', '平台结构', '平台模块与数据结构'],
    ['/system/api-matrix', 'API 矩阵', '平台 API 清单'],
    ['/system/maintenance', '平台维护', 'P12 规划（当前不可操作）'],
  ]

  return (
    <div className="page-wrap system-center-page" data-page-id={page?.id ?? 'system-overview'}>
      <PageHeader
        title="系统总览"
        subtitle="系统管理中心 · 管理员专属总览；沿用既有用户、角色、权限与项目体系，不另建权限系统"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新真实数据
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="管理员专属页面：前端访问拦截 + 后端 Admin 鉴权双重保护"
        description="所有统计来自现有真实接口 /api/v1/admin/dashboard、/admin/system、/admin/users、/admin/roles。非管理员由路由守卫直接拒绝访问；即使绕过前端，后端仍按既有 RBAC 拒绝。"
      />

      {Object.keys(errors).length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="部分管理员聚合接口加载失败"
          description={Object.entries(errors).map(([k, v]) => `${k}：${v}`).join('；')}
        />
      ) : null}

      {loading && !dashboard && !system && users.length === 0 ? <PageLoading label="加载系统管理中心数据…" /> : null}

      <div className="stat-grid p2-stat-grid">
        <StatCard title="用户总数" value={errors.system ? '—' : system?.users.total ?? '—'} color="#2563eb" foot={errors.system ? `加载失败：${errors.system}` : `管理员 ${system?.users.admins ?? '—'} · 观察者 ${system?.users.observers ?? '—'}`} />
        <StatCard title="角色总数" value={errors.roles ? '—' : roles.length} color="#8b5cf6" foot={errors.roles ? `加载失败：${errors.roles}` : '来自 /api/v1/admin/roles'} />
        <StatCard title="项目总数" value={errors.dashboard ? '—' : dashboard?.projects.total ?? '—'} color="#10b981" foot={errors.dashboard ? `加载失败：${errors.dashboard}` : '来自 /api/v1/admin/dashboard'} />
        <StatCard title="任务总数 / 待审批" value={errors.dashboard ? '—' : `${dashboard?.tasks.total ?? '—'} / ${dashboard?.tasks.pending_approval ?? '—'}`} color="#f59e0b" foot={errors.dashboard ? `加载失败：${errors.dashboard}` : '来自 /api/v1/admin/dashboard'} />
        <StatCard title="能力/工具台账" value={errors.dashboard ? '—' : `${dashboard?.capabilities.tools_total ?? '—'} / ${dashboard?.capabilities.credentials_total ?? '—'}`} color="#06b6d4" foot={errors.dashboard ? `加载失败：${errors.dashboard}` : '工具数 / 凭据数'} />
        <StatCard title="证据总数" value={errors.dashboard ? '—' : dashboard?.evidence.total ?? '—'} color="#ef4444" foot={errors.dashboard ? `加载失败：${errors.dashboard}` : `报告：${dashboard?.reports.implemented ? dashboard.reports.total : '未实现'} · 发现：${dashboard?.findings.implemented ? dashboard.findings.total : '未实现'}`} />
      </div>

      <PanelCard title="系统管理中心入口" hint={<Tag>统一归属 /system</Tag>}>
        <div className="entry-link-grid compact-grid">
          {subLinks.map(([to, title, desc]) => {
            const cap = findPageCapability(to)
            return (
              <Link key={to} to={to} className="entry-link-card">
                <b>{title}</b>
                <span>{desc}</span>
                <span className="entry-link-foot">
                  {cap ? <FeatureStatusTag status={cap.featureStatus} compact /> : null}
                  {cap?.permission === 'admin' ? <Tag color="blue">admin</Tag> : null}
                </span>
              </Link>
            )
          })}
        </div>
      </PanelCard>

      <div className="two-col">
        <PanelCard title="用户列表（真实）" hint={<Tag>GET /api/v1/admin/users</Tag>} extra={<Link to="/system/users">前往用户管理</Link>}>
          {errors.users ? (
            <PageError message={errors.users} onRetry={() => void load()} />
          ) : users.length > 0 ? (
            <Table rowKey="username" size="small" pagination={{ pageSize: 6 }} columns={userColumns} dataSource={users} />
          ) : (
            <div className="muted">{loading ? '加载中…' : '暂无用户数据。'}</div>
          )}
        </PanelCard>

        <PanelCard title="角色矩阵（真实）" hint={<Tag>GET /api/v1/admin/roles</Tag>} extra={<Link to="/system/roles">前往角色管理</Link>}>
          {errors.roles ? (
            <PageError message={errors.roles} onRetry={() => void load()} />
          ) : roles.length > 0 ? (
            <Table rowKey="id" size="small" pagination={{ pageSize: 6 }} columns={roleColumns} dataSource={roles} />
          ) : (
            <div className="muted">{loading ? '加载中…' : '暂无角色数据。'}</div>
          )}
        </PanelCard>
      </div>

      <PanelCard title="系统运行信息（真实）" hint={<Tag>GET /api/v1/admin/dashboard</Tag>}>
        {dashboard ? (
          <ul className="p2-list">
            <li>查看者：<b>{dashboard.viewer.username}</b>（{dashboard.viewer.role}）</li>
            <li>数据库：<UnifiedStatusTag raw={dashboard.system.database === 'ok' ? 'READY' : dashboard.system.database} /> <span className="mono">{dashboard.system.database}</span></li>
            <li>Worker 模式：<b>{dashboard.system.worker_mode}</b></li>
            <li>Schema 说明：<span className="mono">{dashboard.system.schema_revision_note}</span></li>
            <li>数据源：{dashboard.data_sources?.join(' / ') || '—'}</li>
          </ul>
        ) : errors.dashboard ? (
          <PageError message={errors.dashboard} onRetry={() => void load()} />
        ) : (
          <div className="muted">加载中…</div>
        )}
      </PanelCard>
    </div>
  )
}