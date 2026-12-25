import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import DeveloperCenterPage from '../pages/DeveloperCenterPage'

const ADMIN = {
  id: 'u1',
  username: 'yeling',
  email: 'y@local',
  is_superuser: true,
  is_active: true,
  roles: [],
  role: 'admin' as const,
  display_name: '夜灵',
}

const OBSERVER = {
  id: 'u3',
  username: 'yeling-view',
  email: 'v@local',
  is_superuser: false,
  is_active: true,
  roles: [],
  role: 'observer' as const,
  display_name: '只读观察者',
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const OVERVIEW = {
  generated_at: '2026-12-25T09:00:00+00:00',
  registry: {
    endpoint_total: 150,
    unique_paths: 126,
    module_total: 24,
    active_total: 150,
    inactive_total: 0,
    removed_total: 0,
    by_method: { GET: 96, POST: 32, PATCH: 12, PUT: 4, DELETE: 6 },
    by_module: [{ module: 'backend.api.v1.admin', count: 9 }],
    by_auth: { superuser: 17, admin: 26, user: 94, device_token: 3, public: 8 },
    by_permission_level: { SUPERUSER: 17, ADMIN: 26, AUTHENTICATED: 94, DEVICE_TOKEN: 3, PUBLIC: 8, UNKNOWN: 2 },
    unknown_auth: 2,
    without_frontend: 96,
    last_snapshot_at: '2026-12-25T09:00:00+00:00',
    request_index_size: 150,
    scan_running: false,
    recently_added: [],
    recently_removed: [],
  },
  calls: {
    recent_24h: 12,
    errors_24h: 1,
    avg_duration_ms_24h: 18.4,
    slow_24h: 0,
    slow_threshold_ms: 1000,
    health_24h: 3,
    total: 15,
    by_actor_type: { user: 10, anonymous: 2 },
    linked_to_endpoint_24h: 10,
    note: '统计口径：route_class=api 才计入请求数与错误率',
  },
  audit: { recent_24h: 2, total: 2, last: [] },
  observability: { call_writes_enabled: true, call_write_failures: 0, audit_write_failures: 0, note: 'x' },
  capabilities: {
    implemented: ['overview', 'endpoints', 'modules', 'scan', 'calls', 'audit'],
    not_implemented: ['providers', 'tools', 'workflows', 'deploy_management'],
    note: 'P1 只读 + 受控扫描',
  },
}

const ENDPOINTS = {
  total: 1,
  limit: 200,
  offset: 0,
  note: '注册只代表接口存在',
  items: [
    {
      id: 1,
      endpoint_identity: 'GET /api/v1/admin/limits',
      method: 'GET',
      path: '/api/v1/admin/limits',
      normalized_path: '/api/v1/admin/limits',
      module: 'backend.api.v1.admin',
      file_path: 'backend/api/v1/admin.py',
      func_name: 'get_limits',
      summary: '限制清单',
      auth_kind: 'superuser',
      auth_type: 'jwt',
      permission_level: 'SUPERUSER',
      permission_source: 'function_body',
      discovery_source: 'startup',
      has_frontend_page: true,
      status: 'active',
      is_active: true,
      first_seen_at: '2026-12-25T09:00:00+00:00',
      last_seen_at: '2026-12-25T09:00:00+00:00',
    },
  ],
}

const MODULES = {
  total_modules: 2,
  include_inactive: false,
  note: '同一模块的不同 HTTP 方法分别计数',
  items: [
    {
      module: 'backend.api.v1.admin',
      endpoint_total: 9,
      unique_paths: 6,
      by_method: { GET: 5, PATCH: 4 },
      by_permission_level: { SUPERUSER: 9 },
    },
    {
      module: 'backend.api.v1.tasks',
      endpoint_total: 7,
      unique_paths: 6,
      by_method: { GET: 4, POST: 3 },
      by_permission_level: { AUTHENTICATED: 7 },
    },
  ],
}

const CALLS = {
  total: 1,
  limit: 50,
  offset: 0,
  privacy_note: '只记录元数据',
  queue: { written: 1, failed: 0 },
  items: [
    {
      call_id: 'CALL-1',
      correlation_id: 'abc123',
      endpoint_identity: 'GET /api/v1/admin/limits',
      endpoint_id: 1,
      method: 'GET',
      path: '/api/v1/admin/limits',
      route_class: 'api',
      status_code: 200,
      ok: true,
      success: true,
      duration_ms: 12.5,
      actor_id: 'u1',
      actor_type: 'user',
      client_ip: '127.0.0.1',
      req_bytes: null,
      resp_bytes: 120,
      error_type: null,
      created_at: '2026-12-25T09:01:00+00:00',
    },
  ],
}

const AUDITS = {
  total: 1,
  limit: 50,
  offset: 0,
  retention_note: '只追加',
  write_failures: 0,
  items: [
    {
      audit_id: 'AUD-1',
      actor_id: 'u1',
      actor_name: 'yeling',
      actor_type: 'user',
      action: 'limits.update',
      target_type: 'platform_limits',
      target_ref: 'maintenance.read_only',
      before: { 'maintenance.read_only': true },
      after: { 'maintenance.read_only': false },
      result: 'success',
      risk: 'high',
      source_ip: '127.0.0.1',
      correlation_id: 'abc123',
      created_at: '2026-12-25T09:02:00+00:00',
    },
  ],
}

const SCAN_RESULT = {
  ok: true,
  source: 'manual_scan',
  duration_ms: 42.5,
  scanned_at: '2026-12-25T09:05:00+00:00',
  discovered: 150,
  unique_identities: 150,
  unique_paths: 126,
  inserted: 0,
  updated: 0,
  refreshed: 150,
  changed: 0,
  removed: 0,
  active: 150,
}

function mockApi(user: typeof ADMIN | typeof OBSERVER) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(user)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/developer-center/overview')) {
      if (user === OBSERVER) return json({ detail: '需要管理员权限' }, 403)
      return json(OVERVIEW)
    }
    if (url.includes('/developer-center/endpoints/scan')) {
      if (user === OBSERVER) return json({ detail: '需要管理员权限' }, 403)
      if ((init?.method ?? 'GET').toUpperCase() !== 'POST') return json({ detail: 'method not allowed' }, 405)
      return json(SCAN_RESULT)
    }
    if (url.includes('/developer-center/endpoints/')) {
      return json({ ...ENDPOINTS.items[0], tags: [], metadata: null, calls: { total: 3, last_24h: 2, errors: 0, avg_duration_ms: 11.2 }, note: '注册仅代表接口存在' })
    }
    if (url.includes('/developer-center/endpoints')) return json(ENDPOINTS)
    if (url.includes('/developer-center/modules')) return json(MODULES)
    if (url.includes('/developer-center/calls')) return json(CALLS)
    if (url.includes('/developer-center/audit')) return json(AUDITS)
    return json({})
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function renderPage(ui: React.ReactNode) {
  return render(
    <AntdApp>
      <AuthProvider>
        <BackendProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('开发管理中心（第一阶段 · 真实数据）', () => {
  it('渲染真实端点总数、唯一路径、模块数与权限等级分布，并显式标注未实现能力', async () => {
    mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByText('150')).toBeInTheDocument())
    expect(screen.getByText('唯一路径 126 条 · 模块 24 个')).toBeInTheDocument()
    expect(screen.getByText('超级管理员 · 17')).toBeInTheDocument()
    expect(screen.getByText('公开 · 8')).toBeInTheDocument()
    expect(screen.getByText('未确定权限 2 条（静态无法判定时不猜测，标 UNKNOWN）')).toBeInTheDocument()
    // 未实现能力必须写出来，且没有 Provider 假按钮
    expect(screen.getByText(/AI Provider 接入/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /添加 Provider|执行工具|运行工作流/ })).toBeNull()
  })

  it('接口清单展示方法+路径身份与新列，详情抽屉来自真实接口', async () => {
    mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByRole('tab', { name: /接口清单（1）/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /接口清单（1）/ }))
    await waitFor(() => expect(screen.getAllByText('/api/v1/admin/limits').length).toBeGreaterThan(0))
    expect(screen.getByText('jwt')).toBeInTheDocument()

    fireEvent.click(screen.getAllByText('/api/v1/admin/limits')[0])
    await waitFor(() => expect(screen.getByText('Endpoint 详情')).toBeInTheDocument())
    expect(screen.getByText(/累计 3 次 · 24 小时 2 次/)).toBeInTheDocument()
  })

  it('模块统计按模块聚合，调用与审计展示调用方/来源 IP', async () => {
    mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByRole('tab', { name: /模块统计（2）/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /模块统计（2）/ }))
    await waitFor(() => expect(screen.getByText('backend.api.v1.tasks')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('tab', { name: /调用记录（1）/ }))
    await waitFor(() => expect(screen.getByText('abc123')).toBeInTheDocument())
    expect(screen.getByText('12.5 ms')).toBeInTheDocument()
    expect(screen.getByText('登录用户')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: /审计记录（1）/ }))
    await waitFor(() => expect(screen.getByText('limits.update')).toBeInTheDocument())
    expect(screen.getByText('high')).toBeInTheDocument()
    expect(screen.getByText('127.0.0.1')).toBeInTheDocument()
  })

  it('手动扫描按钮走 POST，并在页面上显示真实扫描结果', async () => {
    const fn = mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByRole('button', { name: /重新扫描/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: /重新扫描/ }))
    await waitFor(() => expect(screen.getByText('开始扫描')).toBeInTheDocument())
    fireEvent.click(screen.getByText('开始扫描'))

    await waitFor(() =>
      expect(screen.getByText(/扫描完成：发现 150 条（唯一 identity 150 \/ 路径 126），新增 0，失效 0/)).toBeInTheDocument(),
    )
    const scanCall = fn.mock.calls.find(([input]) => String(input).includes('/endpoints/scan'))
    expect(scanCall?.[1]?.method).toBe('POST')
  })

  it('非管理员看到权限提示，不渲染控制台数据', async () => {
    mockApi(OBSERVER)
    writeStoredAuth({ access_token: 't', user: OBSERVER, loginAt: '', remember: false })
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByText('当前账号没有控制中心权限')).toBeInTheDocument())
    expect(screen.queryByText('150')).toBeNull()
  })
})
