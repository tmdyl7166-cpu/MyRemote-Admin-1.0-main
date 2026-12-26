import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import ToolLifecyclePage from '../pages/ToolLifecyclePage'
import { getToolLifecycle, listToolLifecycle } from '../services/toolLifecycle'
/**
 * 工具能力生命周期页（TASK-TOOL-001）前端契约测试。
 *
 * 只验证"页面按后端 /api/v1/tools/lifecycle 的真实返回语义取数与渲染"：
 * - 六阶段状态真实展示（未安装 / 缺适配器 / 未评估 / 已执行）；
 * - 未带上下文时 ④⑤ 显示"未评估"，不伪造兼容/授权；
 * - 带环境/目标上下文评估时请求带 query 参数；
 * - 后端 404（跨项目/未知工具）时展示错误，不伪造结果。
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

const now = '2026-12-25T20:00:00+00:00'

const stage = (name: string, label: string, status: string, detail: string) => ({
  stage: name,
  label,
  status,
  passed: ['REGISTERED', 'INSTALLED', 'ADAPTER_READY', 'COMPATIBLE', 'AUTHORIZED', 'EXECUTED'].includes(status),
  detail,
  evidence: { note: status },
})

const NMA_P = {
  tool_key: 'nmap',
  name: 'Nmap',
  source: 'external',
  group_key: 'network',
  group_label: '网络与服务探测',
  exec_mode: 'subprocess',
  adapter_version: '1.0.0',
  stages: [
    stage('registration', '工具登记', 'REGISTERED', '已登记到 attack_tools（tool-nmap）'),
    stage('installation', '安装检测', 'NOT_INSTALLED', '执行节点未在 PATH 中找到 nmap'),
    stage('adaptation', '适配检测', 'ADAPTER_READY', '适配器 NmapAdapter v1.0.0'),
    stage('compatibility', '环境检测', 'INCOMPATIBLE', '执行节点未安装 nmap'),
    stage('authorization', '授权检查', 'NOT_EVALUATED', '未提供环境/目标上下文'),
    stage('execution', '真实执行', 'NOT_EXECUTED', '尚无执行记录'),
  ],
  ready_for_execution: false,
  blocked_at: 'installation',
  blocker: '执行节点未在 PATH 中找到 nmap',
  execution_status: 'NOT_EXECUTED',
  evaluated_at: now,
}

const WEB_RUNNER = {
  tool_key: 'web_security_runner',
  name: '受限 Web 安全检查 Runner',
  source: 'builtin',
  tool_id: 'web_security_runner',
  category: 'web_security',
  enabled: true,
  registry_status: 'available',
  adapter_version: '1.0.0',
  stages: [
    stage('registration', '工具登记', 'REGISTERED', '已登记到测试工具注册表（web_security_runner）'),
    stage('installation', '安装检测', 'INSTALLED', '内置受限 Runner 随平台代码发布'),
    stage('adaptation', '适配检测', 'ADAPTER_READY', '内置 Runner web_security_runner v1.0.0'),
    stage('compatibility', '环境检测', 'NOT_EVALUATED', '未提供环境/目标上下文'),
    stage('authorization', '授权检查', 'NOT_EVALUATED', '未提供环境/目标上下文'),
    stage('execution', '真实执行', 'EXECUTED', '最近一次任务执行成功（execution_id=EX-1）'),
  ],
  ready_for_execution: false,
  blocked_at: 'compatibility',
  blocker: '未提供环境/目标上下文',
  execution_status: 'EXECUTED',
  evaluated_at: now,
}

const LIST = {
  total: 2,
  counts: {
    total: 2,
    external: 1,
    builtin: 1,
    registered: 2,
    installed: 1,
    adapter_ready: 2,
    ready_for_execution: 0,
    waiting_for_context: 2,
  },
  items: [NMA_P, WEB_RUNNER],
  evaluated_at: now,
}

const NMA_P_CONTEXT = {
  ...NMA_P,
  stages: NMA_P.stages.map((s) => {
    if (s.stage === 'compatibility') return { ...s, status: 'COMPATIBLE', passed: true, detail: '环境为严格隔离且目标在授权范围内' }
    if (s.stage === 'authorization') return { ...s, status: 'AUTHORIZED', passed: true, detail: '项目与环境授权有效' }
    return s
  }),
  ready_for_execution: true,
  blocked_at: null,
  blocker: null,
  context: { environment_id: 'env-1', target_id: 'tgt-1' },
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

/** 15 态状态机响应（迁移 0033）：与后端 tool_state.state_payload 同结构 */
const STATE_NMAP = {
  tool_key: 'nmap',
  name: 'Nmap',
  lifecycle_state: 'CONFIG_REQUIRED',
  state_label: '缺少配置',
  state_changed_at: now,
  state_changed_by: 'system',
  enabled: true,
  executable: false,
  installed_version: null,
  install_method: 'external',
  platforms: ['any'],
  dependencies: [],
  input_schema: {},
  output_schema: {},
  timeout_seconds: 120,
  resource_budget: {},
  required_capabilities: ['nmap_binary'],
  health_check_method: 'subprocess_version',
  artifact_hash: null,
  last_error: '执行节点未在 PATH 中找到 nmap',
  allowed_actions: [{ action: 'request_install', to_state: 'INSTALL_PENDING', label: '申请安装' }],
  events: [
    {
      event_ref: 'TEV-NMAP0001',
      action: 'require_config',
      from_state: 'REGISTERED',
      to_state: 'CONFIG_REQUIRED',
      result: 'ok',
      actor_name: 'system',
      reason: '执行节点未在 PATH 中找到 nmap',
      error: null,
      created_at: now,
    },
  ],
}

const HEALTH_CHECK = {
  check_ref: 'HC-AAAA111122',
  tool_key: 'nmap',
  tool_source: 'external',
  check_type: 'manual',
  installation_status: 'NOT_INSTALLED',
  version: null,
  path: null,
  probe_command: 'nmap --version',
  adapter_status: 'ADAPTER_READY',
  compatible: null,
  ready: false,
  blocked_at: 'installation',
  detail: '执行节点 PATH 中未找到该工具的可执行文件；未提供环境/目标上下文，阶段 ④⑤ 无法判定（不代表可执行）',
  changes: {},
  duration_ms: 12,
  actor_name: 'yeling',
  created_at: now,
}

const HEALTH_CHECK_2 = {
  ...HEALTH_CHECK,
  check_ref: 'HC-BBBB333344',
  installation_status: 'INSTALLED',
  version: 'Nmap version 7.96 fake fixture',
  path: 'C:\\fake\\nmap.CMD',
  changes: { version_changed: { from: 'Nmap version 7.95 fake fixture', to: 'Nmap version 7.96 fake fixture' } },
}

const HEALTH = {
  total: 2,
  items: [HEALTH_CHECK_2, HEALTH_CHECK],
  latest: { nmap: HEALTH_CHECK_2 },
  summary: {
    checks_total: 2,
    tools_checked: 1,
    installed: 1,
    missing: ['zaproxy'],
    adapter_missing: [],
    version_changes: [{ tool_key: 'nmap', from: 'Nmap version 7.95 fake fixture', to: 'Nmap version 7.96 fake fixture', at: now }],
    last_checked_at: now,
  },
}

function mockApi(options: { detailStatus?: number; detailError?: string; healthStatus?: number; healthError?: string } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/tools/health-checks')) {
      if (options.healthStatus && options.healthStatus !== 200) {
        return json({ detail: options.healthError ?? '权限不足' }, options.healthStatus)
      }
      if (method === 'POST') {
        return json({ total: 1, checks: [HEALTH_CHECK], summary: HEALTH.summary })
      }
      return json(HEALTH)
    }
    if (url.endsWith('/tools/nmap/state')) return json(STATE_NMAP)
    if (url.includes('/tools/runs/')) return json({})
    if (url.includes('/tools/runs')) return json({ total: 0, items: [] })
    if (url.includes('/tools/state-machine')) return json({ states: [], edges: [], executable_states: ['READY'], system_actions: [] })
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/tools/lifecycle/')) {
      if (method === 'GET' && options.detailStatus && options.detailStatus !== 200) {
        return json({ detail: options.detailError ?? 'Not Found' }, options.detailStatus)
      }
      return json(NMA_P_CONTEXT)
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

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('工具能力生命周期页', () => {
  it('渲染六阶段列与真实状态：未安装、未评估、已执行', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('Nmap')).toBeTruthy())
    expect(screen.getByText('web_security_runner')).toBeTruthy()
    // 阶段列（antd 表格会额外渲染测量行，因此用 getAllByText）
    for (const title of ['① 登记', '② 安装', '③ 适配', '④ 兼容', '⑤ 授权', '⑥ 执行']) {
      expect(screen.getAllByText(title).length).toBeGreaterThanOrEqual(1)
    }
    // 未安装 / 未评估 / 已执行 都必须如实显示
    expect(screen.getAllByText('未安装').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('未评估').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('已执行').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('内置 Runner').length).toBeGreaterThanOrEqual(1)
    // 统计卡
    expect(screen.getByText('执行节点已安装')).toBeTruthy()

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/tools/lifecycle'))).toBe(true)
  })

  it('打开详情后展示六阶段说明，带上下文评估时请求带 environment_id/target_id 并显示授权通过', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('Nmap')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])

    await waitFor(() => expect(screen.getByText(/能力生命周期 · Nmap/)).toBeTruthy())
    expect(screen.getByText('执行节点未在 PATH 中找到 nmap')).toBeTruthy()

    fireEvent.change(screen.getByPlaceholderText('环境编号（environment_id）'), { target: { value: 'env-1' } })
    fireEvent.change(screen.getByPlaceholderText('目标编号（target_id，可选）'), { target: { value: 'tgt-1' } })
    fireEvent.click(screen.getByRole('button', { name: /评\s*估/ }))

    await waitFor(() => expect(screen.getByText(/阶段 ①–⑤ 全部通过/)).toBeTruthy())
    const detailCall = fn.mock.calls.map((c) => String(c[0])).find((u) => u.includes('/tools/lifecycle/nmap'))
    expect(detailCall).toBeTruthy()
    expect(detailCall).toContain('environment_id=env-1')
    expect(detailCall).toContain('target_id=tgt-1')
  })

  it('后端返回 404 时显示错误，不伪造结果', async () => {
    mockApi({ detailStatus: 404, detailError: '环境不存在或无权访问' })
    renderPage()

    await waitFor(() => expect(screen.getByText('Nmap')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])
    await waitFor(() => expect(screen.getByText(/能力生命周期 · Nmap/)).toBeTruthy())

    fireEvent.change(screen.getByPlaceholderText('环境编号（environment_id）'), { target: { value: 'other' } })
    fireEvent.click(screen.getByRole('button', { name: /评\s*估/ }))

    await waitFor(() => expect(screen.getByText('上下文评估失败')).toBeTruthy())
    expect(screen.getByText('环境不存在或无权访问')).toBeTruthy()
  })

  it('服务层严格按接口语义发请求', async () => {
    const fn = mockApi()

    const list = await listToolLifecycle()
    expect(list.counts.total).toBe(2)
    expect(list.items[0].stages).toHaveLength(6)

    const one = await getToolLifecycle('nmap', { environment_id: 'env-1' })
    expect(one.context?.environment_id).toBe('env-1')

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.endsWith('/tools/lifecycle'))).toBe(true)
    expect(urls.some((u) => u.includes('/tools/lifecycle/nmap?environment_id=env-1'))).toBe(true)
  })

  it('展示健康检查历史：真实安装状态、版本变化与汇总，不把未安装算作正常', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('健康检查历史')).toBeTruthy())
    await waitFor(() =>
      expect(screen.getAllByText(/Nmap version 7\.96 fake fixture/).length).toBeGreaterThan(0),
    )

    // 版本变化必须显式展示（不是只写"已安装"）
    expect(screen.getAllByText('version_changed').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/7\.95 fake fixture/).length).toBeGreaterThan(0)
    // 汇总里的缺口如实显示
    expect(screen.getByText(/版本变化记录/)).toBeTruthy()
    expect(screen.getAllByText(/zaproxy/).length).toBeGreaterThan(0)
    // 未安装与可执行=否 都要出现
    expect(screen.getAllByText('未安装').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/^否（/).length).toBeGreaterThanOrEqual(1)
  })

  it('点“检查全部工具”发 POST /tools/health-checks，失败时如实报错', async () => {
    const fn = mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('检查全部工具')).toBeTruthy())

    fireEvent.click(screen.getByRole('button', { name: /检查全部工具/ }))
    await waitFor(() => {
      const calls = fn.mock.calls.filter((c) => String(c[0]).includes('/tools/health-checks'))
      expect(calls.some((c) => ((c[1]?.method ?? 'GET') as string).toUpperCase() === 'POST')).toBe(true)
    })

    vi.restoreAllMocks()
    mockApi({ healthStatus: 403, healthError: '当前账号缺少该操作所需权限' })
    renderPage()
    await waitFor(() => expect(screen.getAllByText('检查全部工具').length).toBeGreaterThan(0))
    const buttons = screen.getAllByRole('button', { name: /检查全部工具/ })
    fireEvent.click(buttons[buttons.length - 1])
    await waitFor(() =>
      expect(screen.getAllByText('健康检查历史加载失败').length).toBeGreaterThan(0),
    )
    expect(screen.getAllByText('当前账号缺少该操作所需权限').length).toBeGreaterThan(0)
  })
})