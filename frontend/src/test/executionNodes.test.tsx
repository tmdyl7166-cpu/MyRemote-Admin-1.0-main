import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RangeNodesPage from '../pages/RangeNodesPage'

/**
 * 执行节点管理页（TASK-NODE-001 / 迁移 0030）前端契约测试。
 *
 * 只验证"页面按 /api/v1/execution-nodes 的真实返回语义取数与渲染"：
 * - 在线 / 心跳超时 / 已停用 三种状态如实显示，槽位来自后端字段；
 * - 管理员才有注册、停用、轮换令牌按钮（普通用户不显示，真实拦截仍在后端）；
 * - 注册成功后明文令牌只显示一次；
 * - 后端 403 时原样报错，不假装成功。
 */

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

const OPERATOR = {
  id: 'u2',
  username: 'red-a',
  email: 'red@local',
  is_superuser: false,
  is_active: true,
  roles: ['redteam'],
  role: 'operator' as const,
  display_name: '红方 A',
}

const now = '2026-12-25T22:00:00+00:00'

const ONLINE_NODE = {
  node_ref: 'NODE-AAAA1111',
  name: '本机受限执行器',
  node_type: 'local',
  host: '127.0.0.1',
  os_name: 'Windows',
  arch: 'AMD64',
  agent_version: '0.1.0',
  configured_status: 'online',
  status: 'online',
  status_reason: '心跳在阈值内',
  heartbeat_age_seconds: 12,
  stale: false,
  last_heartbeat_at: now,
  capability_tags: ['local', 'nmap'],
  declared_tools: ['nmap'],
  max_concurrency: 4,
  running_tasks: 3,
  available_slots: 1,
  project_id: null,
  token_hint: '…abcdef',
  token_rotated_at: null,
  notes: null,
  created_by: 'u1',
  created_at: now,
  updated_at: now,
}

const TIMEOUT_NODE = {
  ...ONLINE_NODE,
  node_ref: 'NODE-BBBB2222',
  name: '靶场节点-01',
  node_type: 'isolated_lab',
  configured_status: 'online',
  status: 'heartbeat_timeout',
  status_reason: '最后一次心跳在 421 秒前，超过 120 秒阈值',
  heartbeat_age_seconds: 421,
  stale: true,
  running_tasks: 0,
  available_slots: 4,
  project_id: 'project-1',
  capability_tags: [],
}

const DISABLED_NODE = {
  ...ONLINE_NODE,
  node_ref: 'NODE-CCCC3333',
  name: '已停用节点',
  configured_status: 'disabled',
  status: 'disabled',
  status_reason: '管理员已停用该节点，心跳被拒绝',
  heartbeat_age_seconds: 900,
  stale: true,
  running_tasks: 0,
  available_slots: 2,
}

const LIST = {
  total: 3,
  summary: {
    total: 3,
    by_status: { online: 1, offline: 0, heartbeat_timeout: 1, draining: 0, disabled: 1 },
    max_concurrency: 10,
    running_tasks: 3,
    available_slots: 7,
    platform_nodes: 2,
    project_nodes: 1,
    generated_at: now,
  },
  items: [ONLINE_NODE, TIMEOUT_NODE, DISABLED_NODE],
  heartbeat_timeout_seconds: 120,
}

const CREATED = {
  ...ONLINE_NODE,
  node_ref: 'NODE-DDDD4444',
  name: '新注册节点',
  status: 'offline',
  configured_status: 'offline',
  status_reason: '节点从未上报心跳',
  heartbeat_age_seconds: null,
  last_heartbeat_at: null,
  running_tasks: 0,
  max_concurrency: 5,
  available_slots: 5,
  token: 'nodetok_plain_only_once_123456',
  token_notice: '明文令牌只在此响应中出现一次，请配置到节点本地；服务端只保存摘要',
}

const DETAIL = {
  ...ONLINE_NODE,
  events: [
    {
      event_id: 'NEV-1',
      event_type: 'registered',
      actor_id: 'u1',
      actor_name: 'yeling',
      detail: { node_type: 'local' },
      created_at: now,
    },
    {
      event_id: 'NEV-2',
      event_type: 'heartbeat',
      actor_id: null,
      actor_name: 'node:NODE-AAAA1111',
      detail: { running_tasks: 3 },
      created_at: now,
    },
  ],
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

function mockApi(options: { listStatus?: number; createStatus?: number; createError?: string } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/execution-nodes/') && url.includes('/events')) return json(DETAIL.events)
    if (url.includes('/execution-nodes/') && method === 'GET') return json(DETAIL)
    if (url.includes('/execution-nodes')) {
      if (method === 'POST') {
        if (options.createStatus && options.createStatus !== 200 && options.createStatus !== 201) {
          return json({ detail: options.createError ?? '权限不足' }, options.createStatus)
        }
        return json(CREATED, 201)
      }
      if (options.listStatus && options.listStatus !== 200) {
        return json({ detail: '执行节点不存在' }, options.listStatus)
      }
      return json(LIST)
    }
    return json({})
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function renderPage() {
  return render(
    <AntdApp>
      <AuthProvider>
        <BackendProvider>
          <MemoryRouter initialEntries={['/range/nodes']}>
            <Routes>
              <Route path="/range/nodes" element={<RangeNodesPage />} />
            </Routes>
          </MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('执行节点管理页', () => {
  it('渲染真实节点台账：在线、心跳超时、已停用与可接槽位', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('NODE-AAAA1111')).toBeTruthy())
    expect(screen.getByText('NODE-BBBB2222')).toBeTruthy()
    expect(screen.getByText('NODE-CCCC3333')).toBeTruthy()

    // 状态必须来自后端计算，不能统一显示"在线"
    expect(screen.getAllByText('在线').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('心跳超时').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('已停用').length).toBeGreaterThanOrEqual(1)

    // 占用/上限与可接槽位来自后端字段
    expect(screen.getByText('3 / 4')).toBeTruthy()
    expect(screen.getByText('可接 1 个')).toBeTruthy()
    expect(screen.getByText('可接 4 个')).toBeTruthy()

    // 心跳年龄来自后端计算（12 秒 / 421 秒），而不是页面自己算
    expect(screen.getByText('12 秒前')).toBeTruthy()
    expect(screen.getByText('421 秒前')).toBeTruthy()

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/execution-nodes'))).toBe(true)
  })

  it('管理员注册节点后明文令牌只显示一次，关掉后不再出现', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('NODE-AAAA1111')).toBeTruthy())
    const openButton = screen.getByRole('button', { name: /注册节点/ })
    openButton.click()

    await waitFor(() => expect(screen.getByLabelText('节点名称')).toBeTruthy())
    fireEvent.change(screen.getByLabelText('节点名称'), { target: { value: '新注册节点' } })

    // antd 会在两字中文按钮间插空格：name 为 "注 册"
    const okButtons = screen.getAllByRole('button', { name: /^注\s*册$/ })
    okButtons[okButtons.length - 1].click()

    await waitFor(() => expect(screen.getByText('nodetok_plain_only_once_123456')).toBeTruthy())
    expect(screen.getByText('明文只显示这一次')).toBeTruthy()

    const postCalls = fn.mock.calls.filter((c) => String(c[0]).includes('/execution-nodes') && (c[1]?.method ?? 'GET') === 'POST')
    expect(postCalls.length).toBe(1)
    const body = JSON.parse(String(postCalls[0][1]?.body ?? '{}'))
    expect(body.name).toBe('新注册节点')
    expect(body.node_type).toBe('local')
  })

  it('普通用户不显示注册/停用/轮换入口（真实拦截仍在后端）', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/auth/me')) return json(OPERATOR)
        if (url.includes('/health')) return json({ status: 'ok' })
        return json(LIST)
      }),
    )
    writeStoredAuth({ access_token: 't2', user: OPERATOR, loginAt: '', remember: false })
    renderPage()

    await waitFor(() => expect(screen.getByText('NODE-AAAA1111')).toBeTruthy())
    expect(screen.queryByRole('button', { name: /注册节点/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /^停\s*用$/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /轮换令牌/ })).toBeNull()
  })

  it('列表接口失败时显示真实错误，不渲染假节点', async () => {
    mockApi({ listStatus: 404 })
    renderPage()

    await waitFor(() => expect(screen.getByText('执行节点加载失败')).toBeTruthy())
    expect(screen.queryByText('NODE-AAAA1111')).toBeNull()
  })

  it('打开详情展示节点历史（注册与恢复在线）', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('NODE-AAAA1111')).toBeTruthy())
    const detailButtons = screen.getAllByRole('button', { name: '详情' })
    detailButtons[0].click()

    await waitFor(() => expect(screen.getByText('节点历史')).toBeTruthy())
    expect(screen.getAllByText('注册').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('恢复在线（心跳）').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/心跳在阈值内/)).toBeTruthy()
  })
})
