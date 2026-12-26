import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import ToolLifecyclePage from '../pages/ToolLifecyclePage'
import { getStateMachine, getToolRun, listToolRuns } from '../services/toolState'
/**
 * 工具 15 态状态机 + 统一执行引擎（TASK-TOOL-001 / 迁移 0033）前端契约测试。
 *
 * 只验证"页面严格按后端真实语义取数与呈现"：
 * - 执行记录表按 GET /tools/runs 真实返回渲染，BLOCKED 不被显示成成功；
 * - 详情抽屉按 GET /tools/{key}/state 渲染状态与后端给出的 allowed_actions，不自行拼状态；
 * - 状态动作失败（409/403）如实报错，不回填成功态；
 * - 未填环境编号不发起执行请求；发起后按 202 → 轮询 GET /tools/runs/{ref} 到终态；
 * - 执行被拒（409）显示错误，不伪造 run_ref。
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

const now = '2026-12-26T01:20:00+00:00'

const stage = (name: string, label: string, status: string, detail: string) => ({
  stage: name,
  label,
  status,
  passed: true,
  detail,
  evidence: { note: status },
})

const HTTP_TOOL = {
  tool_key: 'http_probe',
  name: 'HTTP 探测',
  source: 'builtin',
  group_key: 'network',
  group_label: '网络与服务探测',
  exec_mode: 'builtin',
  adapter_version: '1.0.0',
  stages: [
    stage('registration', '工具登记', 'REGISTERED', '已登记到 attack_tools（http_probe）'),
    stage('installation', '安装检测', 'INSTALLED', '内置适配器随平台代码发布'),
    stage('adaptation', '适配检测', 'ADAPTER_READY', '内置适配器 HttpProbeAdapter v1.0.0'),
    stage('compatibility', '环境检测', 'NOT_EVALUATED', '未提供环境/目标上下文'),
    stage('authorization', '授权检查', 'NOT_EVALUATED', '未提供环境/目标上下文'),
    stage('execution', '真实执行', 'EXECUTED', '最近一次执行成功（TRUN-1）'),
  ],
  ready_for_execution: false,
  blocked_at: 'compatibility',
  blocker: '未提供环境/目标上下文',
  execution_status: 'EXECUTED',
  evaluated_at: now,
}

const LIST = {
  total: 1,
  counts: {
    total: 1,
    external: 0,
    builtin: 1,
    registered: 1,
    installed: 1,
    adapter_ready: 1,
    ready_for_execution: 0,
    waiting_for_context: 1,
  },
  items: [HTTP_TOOL],
  evaluated_at: now,
}

const HEALTH = {
  total: 0,
  items: [],
  latest: {},
  summary: { checks_total: 0, tools_checked: 0, installed: 0, missing: [], adapter_missing: [], version_changes: [] },
}

const MACHINE_STATES = {
  states: [
    { state: 'REGISTERED', label: '已登记' },
    { state: 'INSTALLED', label: '已安装' },
    { state: 'READY', label: '可以调用', executable: true },
    { state: 'DISABLED', label: '已禁用' },
  ],
  edges: [
    { action: 'request_install', from_state: 'REGISTERED', to_state: 'INSTALLED', label: '申请安装' },
    { action: 'install_ok', from_state: 'INSTALLING', to_state: 'INSTALLED', label: '安装完成', system_only: true },
    { action: 'disable', from_state: 'READY', to_state: 'DISABLED', label: '禁用' },
  ],
  executable_states: ['READY'],
  system_actions: ['install_ok'],
}

const STATE_READY = {
  tool_key: 'http_probe',
  name: 'HTTP 探测',
  lifecycle_state: 'READY',
  state_label: '可以调用',
  state_changed_at: now,
  state_changed_by: 'system',
  enabled: true,
  executable: true,
  installed_version: '1.0.0',
  install_method: 'builtin',
  platforms: ['any'],
  dependencies: [],
  input_schema: {},
  output_schema: {},
  timeout_seconds: 120,
  resource_budget: {},
  required_capabilities: ['http_client'],
  health_check_method: 'adapter_probe',
  artifact_hash: null,
  last_error: null,
  allowed_actions: [{ action: 'disable', to_state: 'DISABLED', label: '禁用' }],
  events: [
    {
      event_ref: 'TEV-AAAA1111',
      action: 'health_check_ok',
      from_state: 'HEALTH_CHECKING',
      to_state: 'READY',
      result: 'ok',
      actor_name: 'system',
      reason: '适配器探测通过',
      error: null,
      created_at: now,
    },
    {
      event_ref: 'TEV-BBBB2222',
      action: 'install_ok',
      from_state: 'INSTALLING',
      to_state: 'INSTALLED',
      result: 'ok',
      actor_name: 'system',
      reason: null,
      error: null,
      created_at: now,
    },
  ],
}

const STATE_DISABLED = { ...STATE_READY, lifecycle_state: 'DISABLED', state_label: '已禁用', enabled: false, executable: false, allowed_actions: [{ action: 'enable', to_state: 'READY', label: '启用' }] }

const RUN_BLOCKED = {
  run_ref: 'TRUN-BLOCKED01',
  tool_key: 'http_probe',
  tool_version: '1.0.0',
  status: 'BLOCKED',
  state_at_start: 'READY',
  project_id: 'p1',
  environment_id: 'env-1',
  target_id: null,
  params: {},
  command: [],
  exit_code: null,
  duration_ms: 3,
  error: '执行节点在 PATH 中未找到 nmap',
  artifacts: [],
  started_at: now,
  finished_at: now,
  created_at: now,
  requested_by: 'yeling',
  result: null,
}

const RUN_DONE = {
  ...RUN_BLOCKED,
  run_ref: 'TRUN-DONE0001',
  status: 'SUCCEEDED',
  target_id: 'tgt-1',
  duration_ms: 42,
  exit_code: 0,
  error: null,
  artifacts: [
    { filename: 'evidence-01.bin', path: 'D:/evidence/TRUN-DONE0001/evidence-01.bin', sha256: 'a'.repeat(64), bytes: 128, source: 'http_probe' },
  ],
  result: { status_code: 200, body_sha256: 'b'.repeat(64), headers_present: { 'content-type': 'text/html' } },
  integrity: { total: 1, verified: 1, failed: 0, items: [] },
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

interface MockOptions {
  statePayload?: typeof STATE_READY
  stateStatus?: number
  stateError?: string
  runs?: unknown
  createStatus?: number
  createError?: string
  runDetail?: unknown
}

function mockApi(options: MockOptions = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/tools/state-machine')) return json(MACHINE_STATES)
    if (url.includes('/tools/runs/')) return json(options.runDetail ?? RUN_DONE)
    if (url.includes('/tools/runs')) return json(options.runs ?? { total: 1, items: [RUN_BLOCKED] })
    if (url.includes('/tools/health-checks')) return json(HEALTH)
    if (url.endsWith('/tools/http_probe/state')) {
      if (method === 'POST') {
        if (options.stateStatus && options.stateStatus !== 200) {
          return json({ detail: options.stateError ?? '该动作在当前状态不合法' }, options.stateStatus)
        }
        return json({ tool_key: 'http_probe', event: { event_ref: 'TEV-CCCC3333', action: 'disable', from_state: 'READY', to_state: 'DISABLED', result: 'ok', actor_name: 'yeling', reason: null, error: null, created_at: now }, state: STATE_DISABLED })
      }
      if (options.stateStatus && options.stateStatus !== 200) {
        return json({ detail: options.stateError ?? 'Not Found' }, options.stateStatus)
      }
      return json(options.statePayload ?? STATE_READY)
    }
    if (url.endsWith('/tools/http_probe/runs')) {
      if (method === 'POST') {
        if (options.createStatus && options.createStatus !== 200) {
          return json({ detail: options.createError ?? '工具当前状态不可执行' }, options.createStatus)
        }
        return json({ run_ref: RUN_DONE.run_ref, status: 'QUEUED', poll: `/api/v1/tools/runs/${RUN_DONE.run_ref}`, tool_key: 'http_probe' }, 202)
      }
    }
    if (url.includes('/tools/lifecycle')) return json(LIST)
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
          <MemoryRouter initialEntries={['/tools/lifecycle']}>
            <Routes>
              <Route path="/tools/lifecycle" element={<ToolLifecyclePage />} />
            </Routes>
          </MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

async function openDetail() {
  await waitFor(() => expect(screen.getByText('HTTP 探测')).toBeTruthy())
  fireEvent.click(screen.getAllByText('详情')[0])
  await waitFor(() => expect(screen.getByText(/能力生命周期 · HTTP 探测/)).toBeTruthy())
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('工具 15 态状态机与真实执行面板', () => {
  it('执行记录按 /tools/runs 渲染，BLOCKED 如实标为已拦截', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('工具真实执行记录（统一执行引擎）')).toBeTruthy())
    await waitFor(() => expect(screen.getByText('TRUN-BLOCKED01')).toBeTruthy())
    expect(screen.getAllByText('已拦截').length).toBeGreaterThanOrEqual(1)
    // 拦截原因必须展示，不得显示成成功
    expect(screen.getAllByText(/未找到 nmap/).length).toBeGreaterThanOrEqual(1)
    expect(screen.queryByText('成功')).toBeNull()
  })

  it('详情抽屉按后端 allowed_actions 渲染，提交动作走 POST 并采用后端返回状态', async () => {
    const fn = mockApi()
    renderPage()
    await openDetail()

    await waitFor(() => expect(screen.getByText('15 态状态机')).toBeTruthy())
    await waitFor(() => expect(screen.getAllByText('可以调用').length).toBeGreaterThanOrEqual(1))
    expect(screen.getByText('TEV-AAAA1111')).toBeTruthy()

    const disableBtn = await screen.findByRole('button', { name: /禁\s*用（DISABLED）/ })
    fireEvent.click(disableBtn)

    await waitFor(() => expect(screen.getAllByText('已禁用').length).toBeGreaterThanOrEqual(1))
    const posts = fn.mock.calls.filter(
      (c) => String(c[0]).endsWith('/tools/http_probe/state') && (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
    )
    expect(posts).toHaveLength(1)
    expect(String(posts[0][1]?.body)).toContain('disable')
  })

  it('状态动作返回 409 时如实报错，不把界面改成成功态', async () => {
    mockApi({ stateStatus: 409, stateError: '该动作在当前状态不合法：READY --install_ok-->' })
    renderPage()
    await openDetail()

    await waitFor(() => expect(screen.getByText('状态机加载失败')).toBeTruthy())
    expect(screen.getByText(/该动作在当前状态不合法/)).toBeTruthy()
    // 不得因为一次失败就编造 READY 态
    expect(screen.queryByText('可以调用')).toBeNull()
  })

  it('未填环境编号时不发起执行请求', async () => {
    const fn = mockApi()
    renderPage()
    await openDetail()

    await waitFor(() => expect(screen.getByText('发起真实执行')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /发起执行/ }))

    await waitFor(() =>
      expect(screen.getAllByText(/需要填写环境编号/).length).toBeGreaterThanOrEqual(1),
    )
    const creates = fn.mock.calls.filter(
      (c) => String(c[0]).endsWith('/tools/http_probe/runs') && (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
    )
    expect(creates).toHaveLength(0)
  })

  it('填环境编号后 POST 创建 → 轮询到 SUCCEEDED，展示产物与哈希复算结果', async () => {
    const fn = mockApi()
    renderPage()
    await openDetail()

    await waitFor(() => expect(screen.getByPlaceholderText('环境编号（必填）')).toBeTruthy())
    fireEvent.change(screen.getByPlaceholderText('环境编号（必填）'), { target: { value: 'env-1' } })
    fireEvent.change(screen.getByPlaceholderText('目标编号（http/tls 需要）'), { target: { value: 'tgt-1' } })
    fireEvent.click(screen.getByRole('button', { name: /发起执行/ }))

    await waitFor(() => expect(screen.getByText(/TRUN-DONE0001 · 成功/)).toBeTruthy(), { timeout: 8000 })
    expect(screen.getByText(/校验 1\/1 份，失败 0 份/)).toBeTruthy()
    expect(screen.getAllByText(/body_sha256/).length).toBeGreaterThanOrEqual(1)

    const create = fn.mock.calls.find(
      (c) => String(c[0]).endsWith('/tools/http_probe/runs') && (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
    )
    expect(create).toBeTruthy()
    expect(String(create?.[1]?.body)).toContain('env-1')
    expect(String(create?.[1]?.body)).toContain('tgt-1')
  })

  it('创建被拒（409）时显示拦截原因，不显示成功', async () => {
    mockApi({ createStatus: 409, createError: '工具 http_probe 当前状态 READY 不可执行：环境隔离校验未通过' })
    renderPage()
    await openDetail()

    await waitFor(() => expect(screen.getByPlaceholderText('环境编号（必填）')).toBeTruthy())
    fireEvent.change(screen.getByPlaceholderText('环境编号（必填）'), { target: { value: 'env-bad' } })
    fireEvent.click(screen.getByRole('button', { name: /发起执行/ }))

    await waitFor(() => expect(screen.getByText('发起执行被拒')).toBeTruthy())
    expect(screen.getByText(/环境隔离校验未通过/)).toBeTruthy()
    expect(screen.queryByText(/TRUN-DONE0001 · 成功/)).toBeNull()
  })

  it('服务层严格按接口语义发请求', async () => {
    const fn = mockApi()

    const machine = await getStateMachine()
    expect(machine.executable_states).toEqual(['READY'])

    const runs = await listToolRuns({ limit: 30 })
    expect(runs.items[0].status).toBe('BLOCKED')

    const one = await getToolRun('TRUN-DONE0001')
    expect(one.integrity?.failed).toBe(0)

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.endsWith('/tools/state-machine'))).toBe(true)
    expect(urls.some((u) => u.includes('/tools/runs?limit=30'))).toBe(true)
    expect(urls.some((u) => u.includes('/tools/runs/TRUN-DONE0001'))).toBe(true)
  })
})


