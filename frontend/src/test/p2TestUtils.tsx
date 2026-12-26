import { vi } from 'vitest'
import { render } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { App as AntdApp } from 'antd'
import { ThemeProvider } from '../contexts/ThemeContext'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import { ProjectProvider } from '../contexts/ProjectContext'
import AppRoutes from '../router'
import { clearStoredAuth, setUnauthorizedHandler, writeStoredAuth } from '../services/http'
import type { BackendUser } from '../types/api'

export const P2_ADMIN: BackendUser = {
  id: 'u1',
  username: 'admin',
  email: 'admin@test.local',
  is_superuser: true,
  is_active: true,
  roles: ['admin'],
  role: 'admin',
  permissions: ['*'],
  display_name: '管理员',
}

export const P2_OPERATOR: BackendUser = {
  id: 'u2',
  username: 'operator',
  email: 'operator@test.local',
  is_superuser: false,
  is_active: true,
  roles: ['operator'],
  role: 'operator',
  permissions: [],
  display_name: '普通用户',
}

export const NOW = '2026-12-26T08:00:00+00:00'

export const P2_PROJECT = {
  id: 'p1',
  campaign_id: 'ART-P2-001',
  name: 'P2 验收项目',
  description: 'P2 路由与权限测试项目',
  scope: null,
  status: 'active',
  start_date: null,
  end_date: null,
  created_by: 'u1',
  created_at: NOW,
}

export const P2_ADMIN_DASHBOARD = {
  generated_at: NOW,
  viewer: { user_id: 'u1', username: 'admin', role: 'admin' },
  system: { database: 'ok', schema_revision_note: '见 /health', worker_mode: 'threadpool(4)' },
  projects: { total: 1 },
  environments: { total: 0, by_status: {}, isolation_verified: 0, targets: 0, last_checks: 0 },
  capabilities: { tools_total: 0, tools_by_status: {}, credentials_total: 0, credentials_by_status: {} },
  tasks: { total: 0, by_status: {}, pending_approval: 0 },
  evidence: { total: 0, hash_verification: {} },
  findings: { implemented: false, total: 0, note: '测试夹具：未实现' },
  reports: { implemented: true, total: 0, note: '测试夹具' },
  defense: { implemented: false, note: '测试夹具' },
  recent_events: [],
  data_sources: ['test_projects'],
}

export const P2_ADMIN_SYSTEM = {
  generated_at: NOW,
  users: { total: 2, admins: 1, observers: 1 },
  schema_revision_note: '见 /health',
}

export const P2_QUEUE_SUMMARY = {
  total: 0,
  by_status: {},
  waiting: 0,
  expired_leases: 0,
  cancel_requested: 0,
  workers_total: 1,
  workers: {
    total: 1,
    by_status: { online: 1 },
    max_concurrency: 2,
    running_tasks: 0,
    available_slots: 2,
    heartbeat_timeout_seconds: 90,
    generated_at: NOW,
  },
  generated_at: NOW,
}

export const P2_WORKER_LIST = {
  total: 0,
  summary: P2_QUEUE_SUMMARY.workers,
  items: [],
  heartbeat_timeout_seconds: 90,
}

export const P2_CAPABILITY_INVENTORY = {
  total: 0,
  available: 0,
  planned: 0,
  by_category: {},
  runners_registered: [],
  probes_registered: [],
  misconfigured_available_capabilities: [],
}

export const P2_NODE_GUIDE = {
  node_types: [
    { type: 'start', description: '起始节点', required_fields: [] },
    { type: 'tool', description: '工具节点', required_fields: ['tool_id'] },
    { type: 'approval', description: '人工审批节点', required_fields: [] },
    { type: 'end', description: '结束节点', required_fields: [] },
  ],
  failure_policies: ['fail', 'continue'],
  run_statuses: ['pending', 'running', 'succeeded', 'failed'],
}

export function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export interface ApiCall {
  url: string
  path: string
  method: string
  body?: string
}

export type ApiOverride = (ctx: {
  url: string
  path: string
  method: string
  init?: RequestInit
}) => Response | Promise<Response> | undefined

export function loginAs(user: BackendUser | null): void {
  clearStoredAuth()
  setUnauthorizedHandler(null)
  if (user) {
    writeStoredAuth({
      access_token: 'p2-test-jwt',
      user,
      loginAt: '2026-12-26 08:00:00',
      remember: true,
    })
  }
}

export function installApiMock(
  user: BackendUser = P2_ADMIN,
  override?: ApiOverride,
): { fetchMock: ReturnType<typeof vi.fn>; calls: ApiCall[]; mutations: () => ApiCall[] } {
  const calls: ApiCall[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    const parsed = new URL(url, 'http://localhost')
    const path = parsed.pathname.startsWith('/api/v1')
      ? parsed.pathname.slice('/api/v1'.length) || '/'
      : parsed.pathname
    calls.push({ url, path, method, body: typeof init?.body === 'string' ? init.body : undefined })

    if (override) {
      const custom = await override({ url, path, method, init })
      if (custom) return custom
    }

    if (path === '/health') return jsonResponse({ status: 'ok', database: 'ok' })
    if (path === '/auth/me') return jsonResponse(user)
    if (path === '/auth/login') {
      return jsonResponse({ access_token: 'p2-login-jwt', token_type: 'bearer', expires_in: 3600, user })
    }
    if (path === '/projects') return jsonResponse([P2_PROJECT])
    if (path === `/projects/${P2_PROJECT.id}`) return jsonResponse(P2_PROJECT)
    if (path === '/admin/dashboard') return jsonResponse(P2_ADMIN_DASHBOARD)
    if (path === '/admin/system') return jsonResponse(P2_ADMIN_SYSTEM)
    if (path === '/admin/users') return jsonResponse({ items: [], total: 0 })
    if (path === '/admin/roles') return jsonResponse({ items: [], total: 0 })
    if (path === '/task-queue/summary') return jsonResponse(P2_QUEUE_SUMMARY)
    if (path === '/task-queue/jobs') {
      return jsonResponse({ total: 0, summary: P2_QUEUE_SUMMARY, items: [] })
    }
    if (path === '/workers') return jsonResponse(P2_WORKER_LIST)
    if (path === '/execution/budgets') return jsonResponse({ total: 0, items: [], hard_caps: {} })
    if (path === '/execution/processes') return jsonResponse({ total: 0, items: [], live: 0 })
    if (path === '/execution/events') return jsonResponse({ total: 0, items: [] })
    if (path === '/execution/cancel-requests') return jsonResponse({ total: 0, items: [] })
    if (path === '/execution/nodes') {
      return jsonResponse({ total: 0, summary: {}, items: [], heartbeat_timeout_seconds: 60 })
    }
    if (path === '/capabilities/inventory') return jsonResponse(P2_CAPABILITY_INVENTORY)
    if (path === '/capabilities') return jsonResponse([])
    if (path === '/tools/runners') return jsonResponse([])
    if (path === '/tools') return jsonResponse([])
    if (path === '/workflows/node-types') return jsonResponse(P2_NODE_GUIDE)
    if (path === '/workflows/runs') return jsonResponse({ total: 0, items: [] })
    if (path === '/workflows') return jsonResponse({ total: 0, items: [] })
    if (path === '/tasks') return jsonResponse([])
    if (path === '/events') return jsonResponse([])
    if (path === '/evidence') return jsonResponse([])
    if (path === '/reports') return jsonResponse([])
    if (path === '/credentials') return jsonResponse([])
    return jsonResponse({ detail: `P2 测试 Mock 未配置该接口：${method} ${path}` }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    fetchMock,
    calls,
    mutations: () => calls.filter((call) => call.method !== 'GET' && call.method !== 'HEAD'),
  }
}

function LocationProbe() {
  const location = useLocation()
  return (
    <div data-testid="location-probe">
      {location.pathname}
      {location.search}
      {location.hash}
    </div>
  )
}

export function renderP2App(initialEntries: string[], options: { probe?: boolean } = {}) {
  return render(
    <ThemeProvider>
      <AntdApp>
        <AuthProvider>
          <BackendProvider>
            <MemoryRouter initialEntries={initialEntries}>
              <ProjectProvider>
                <AppRoutes />
                {options.probe ? <LocationProbe /> : null}
              </ProjectProvider>
            </MemoryRouter>
          </BackendProvider>
        </AuthProvider>
      </AntdApp>
    </ThemeProvider>,
  )
}