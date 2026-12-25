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
    endpoint_total: 148,
    unique_paths: 124,
    removed_total: 0,
    by_method: { GET: 96, POST: 30, PATCH: 12, PUT: 4, DELETE: 6 },
    by_module: [{ module: 'backend.api.v1.admin', count: 9 }],
    by_auth: { superuser: 17, admin: 26, user: 94, device_token: 3, public: 8 },
    unknown_auth: 0,
    without_frontend: 96,
    last_snapshot_at: '2026-12-25T09:00:00+00:00',
    recently_added: [],
    recently_removed: [],
  },
  calls: { recent_24h: 12, errors_24h: 1, avg_duration_ms_24h: 18.4, slow_24h: 0, slow_threshold_ms: 1000, total: 12 },
  audit: { recent_24h: 2, total: 2, last: [] },
  observability: { call_writes_enabled: true, call_write_failures: 0, audit_write_failures: 0, note: 'x' },
  capabilities: {
    implemented: ['overview', 'endpoints', 'calls', 'audit'],
    not_implemented: ['providers', 'tools', 'workflows', 'deploy_management'],
    note: 'P1 只读',
  },
}

const ENDPOINTS = {
  total: 1,
  limit: 100,
  offset: 0,
  items: [
    {
      endpoint_identity: 'GET /api/v1/admin/limits',
      method: 'GET',
      path: '/api/v1/admin/limits',
      normalized_path: '/api/v1/admin/limits',
      module: 'backend.api.v1.admin',
      file_path: 'backend/api/v1/admin.py',
      func_name: 'get_limits',
      summary: '限制清单',
      auth_kind: 'superuser',
      permission_source: 'function_body',
      has_frontend_page: true,
      status: 'active',
      first_seen_at: '2026-12-25T09:00:00+00:00',
      last_seen_at: '2026-12-25T09:00:00+00:00',
    },
  ],
}

const CALLS = {
  total: 1,
  limit: 50,
  offset: 0,
  privacy_note: '只记录元数据',
  items: [
    {
      call_id: 'CALL-1',
      correlation_id: 'abc123',
      method: 'GET',
      path: '/api/v1/admin/limits',
      status_code: 200,
      ok: true,
      duration_ms: 12.5,
      actor_id: 'u1',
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
  items: [
    {
      audit_id: 'AUD-1',
      actor_id: 'u1',
      actor_name: 'yeling',
      action: 'limits.update',
      target_type: 'platform_limits',
      target_ref: 'maintenance.read_only',
      before: { 'maintenance.read_only': true },
      after: { 'maintenance.read_only': false },
      result: 'success',
      risk: 'high',
      correlation_id: 'abc123',
      created_at: '2026-12-25T09:02:00+00:00',
    },
  ],
}

function mockApi(user: typeof ADMIN | typeof OBSERVER, handler?: (url: string) => Response | undefined) {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(user)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/developer-center/overview')) {
      if (user === OBSERVER) return json({ detail: '需要管理员权限' }, 403)
      return json(OVERVIEW)
    }
    if (url.includes('/developer-center/endpoints')) return json(ENDPOINTS)
    if (url.includes('/developer-center/calls')) return json(CALLS)
    if (url.includes('/developer-center/audit')) return json(AUDITS)
    const custom = handler?.(url)
    if (custom) return custom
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

describe('开发管理中心（P1 只读）', () => {
  it('渲染真实端点总数、唯一路径与权限分布，并显式标注未实现能力', async () => {
    mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByText('148')).toBeInTheDocument())
    expect(screen.getByText('唯一路径 124 条')).toBeInTheDocument()
    expect(screen.getByText('超级管理员 · 17')).toBeInTheDocument()
    expect(screen.getByText('公开 · 8')).toBeInTheDocument()
    // 未实现能力必须写出来，且没有 Provider 假按钮
    expect(screen.getByText(/AI Provider 接入/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /添加 Provider|执行工具|运行工作流/ })).toBeNull()
  })

  it('接口清单展示方法+路径身份，调用与审计来自真实记录', async () => {
    mockApi(ADMIN)
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByRole('tab', { name: /接口清单（1）/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /接口清单（1）/ }))
    await waitFor(() => expect(screen.getAllByText('/api/v1/admin/limits').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('tab', { name: /调用记录（1）/ }))
    await waitFor(() => expect(screen.getByText('abc123')).toBeInTheDocument())
    expect(screen.getByText('12.5 ms')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: /审计记录（1）/ }))
    await waitFor(() => expect(screen.getByText('limits.update')).toBeInTheDocument())
    expect(screen.getByText('high')).toBeInTheDocument()
  })

  it('非管理员看到权限提示，不渲染控制台数据', async () => {
    mockApi(OBSERVER)
    writeStoredAuth({ access_token: 't', user: OBSERVER, loginAt: '', remember: false })
    renderPage(<DeveloperCenterPage />)

    await waitFor(() => expect(screen.getByText('当前账号没有控制中心权限')).toBeInTheDocument())
    expect(screen.queryByText('148')).toBeNull()
  })
})

