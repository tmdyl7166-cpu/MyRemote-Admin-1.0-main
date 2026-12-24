import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import PolicyPage from '../pages/PolicyPage'
import EvidenceCenterPage from '../pages/EvidenceCenterPage'
import DashboardPage from '../pages/DashboardPage'
import ReportsPage from '../pages/ReportsPage'
import CapabilityCenterPage from '../pages/CapabilityCenterPage'
import OperationModesPage from '../pages/OperationModesPage'
import TargetAnalysisPage from '../pages/TargetAnalysisPage'
import EgressPage from '../pages/EgressPage'
import ContentMatchPage from '../pages/ContentMatchPage'
import CrawlerPage from '../pages/CrawlerPage'

const ADMIN = { id: 'u1', username: 'admin', email: 'a@test.local', is_superuser: true, is_active: true, roles: [], role: 'admin' as const }
const OBSERVER = { id: 'u2', username: 'viewer', email: 'v@test.local', is_superuser: false, is_active: true, roles: [], role: 'observer' as const }

const ADMIN_DASHBOARD = {
  generated_at: '2026-12-24T07:40:00+00:00',
  viewer: { user_id: 'u1', username: 'admin', role: 'admin' },
  system: { database: 'ok', schema_revision_note: '见 /health', worker_mode: 'threadpool(4)' },
  projects: { total: 3 },
  environments: { total: 5, by_status: { ready: 4, pending_check: 1 }, isolation_verified: 2, targets: 7, last_checks: 9 },
  capabilities: { tools_total: 3, tools_by_status: { enabled: 3 }, credentials_total: 2, credentials_by_status: { active: 2 } },
  tasks: { total: 6, by_status: { SUBMITTED: 1, APPROVED: 2, EXECUTED: 3 }, pending_approval: 1 },
  evidence: { total: 11, hash_verification: { verified: 11 } },
  findings: { implemented: false, total: 0, note: '发现项模型尚未实现（路线 S7），此处不提供数字' },
  reports: { implemented: true, total: 2, by_status: { generated: 2 }, note: '报告由任务真实执行记录生成（第 10 步）' },
  defense: { implemented: false, note: 'UDA 防御情报集成为只读同步，尚未实现（路线 S17）' },
  recent_events: [],
  data_sources: ['test_campaigns', 'test_environments', 'test_tasks'],
}

const REPORT_ROW = {
  report_id: 'RPT-TEST-001',
  report_type: 'task_execution',
  format_version: 'v1',
  project_id: 'p-1',
  environment_id: 'e-1',
  task_id: 't-1',
  execution_id: 'EXE-1',
  title: 'TASK-1 测试报告 · 验收项目',
  status: 'generated' as const,
  content_hash: 'b'.repeat(64),
  evidence_count: 1,
  step_count: 1,
  generated_by: 'admin',
  generated_at: '2026-12-24T05:00:00',
  notes: null,
}

function setupAuth(user: typeof ADMIN | typeof OBSERVER = ADMIN) {
  writeStoredAuth({ access_token: 'jwt', user, loginAt: '', remember: true })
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

type Handler = (url: string, init?: RequestInit) => Response | undefined

function mockRoutes(handler: Handler, user: typeof ADMIN | typeof OBSERVER = ADMIN) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.includes('/auth/me')) return new Response(JSON.stringify(user), { status: 200 })
    if (url.includes('/health')) return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 })
    if (url.includes('/admin/dashboard')) return new Response(JSON.stringify(ADMIN_DASHBOARD), { status: 200 })
    const res = handler(url, init)
    if (res) return res
    return new Response(JSON.stringify([]), { status: 200 })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const PENDING_TASK = {
  id: 't1',
  task_id: 'TASK-2026-001',
  name: '授权页面基础检查',
  description: null,
  campaign_id: 'p1',
  campaign_code: 'ART-2026-001',
  campaign_name: '测试项目',
  environment_id: 'e1',
  environment_code: 'ENV-001',
  environment_name: '隔离环境',
  scenario_id: 's1',
  scenario_code: 'SC-001',
  scenario_name: '认证检查',
  tool_id: 'tool1',
  tool_code: 'TOOL-001',
  tool_name: 'Web 安全检查',
  plugin_key: 'web_security_runner',
  target: 'TGT-001',
  priority: 5,
  status: 'SUBMITTED',
  policy_decision: 'requires_approval',
  evidence_requirements: {},
  created_by: 'u1',
  created_at: '2026-12-22T10:00:00',
  updated_at: null,
  submitted_at: '2026-12-22T10:05:00',
  approved_at: null,
  approved_by: null,
  paused_at: null,
  reject_reason: null,
  started_at: null,
  completed_at: null,
}

const POLICY_EVAL = {
  id: 'pe1',
  evaluation_id: 'PE-001',
  task_id: 'TASK-2026-001',
  campaign_id: 'p1',
  stage: 'submit',
  decision: 'requires_approval',
  checks: [
    { name: 'environment_isolation', passed: true, detail: '隔离证据有效' },
    { name: 'tool_authorization', passed: false, detail: '需要人工审批' },
  ],
  reasons: ['工具需要人工审批'],
  evaluated_by: 'u1',
  created_at: '2026-12-22T10:05:00',
}

describe('Policy Center 真实集成', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('显示真实策略评估与待审批任务，并通过真实 API 批准', async () => {
    let approved = false
    mockRoutes((url, init) => {
      if (url.includes('/policy-evaluations')) return json([POLICY_EVAL])
      if (url.endsWith('/tasks') && (!init?.method || init.method === 'GET')) {
        return json([approved ? { ...PENDING_TASK, status: 'APPROVED' } : PENDING_TASK])
      }
      if (url.includes('/tasks/t1/approve') && init?.method === 'POST') {
        approved = true
        return json({ ...PENDING_TASK, status: 'APPROVED' })
      }
      return undefined
    })

    renderPage(<PolicyPage />)
    expect(await screen.findByText('PE-001')).toBeInTheDocument()
    expect(screen.getAllByText(/策略评估记录/).length).toBeGreaterThan(0)
    // 切到待审批任务页签
    await userEvent.click(screen.getByRole('tab', { name: /待审批任务/ }))
    expect((await screen.findAllByText('授权页面基础检查')).length).toBeGreaterThan(0)
    const approveButtons = screen.getAllByRole('button', { name: /批\s*准/ })
    await userEvent.click(approveButtons[0])
    const confirmButtons = await screen.findAllByRole('button', { name: /批\s*准/ })
    await userEvent.click(confirmButtons[confirmButtons.length - 1])
    await waitFor(() => expect(approved).toBe(true))
  })
})

describe('Evidence Center 真实校验', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('校验调用后端 verify 并显示真实结果', async () => {
    const fetchMock = mockRoutes((url) => {
      if (url.includes('/evidence/EV-2026-001/verify')) {
        return json({
          evidence_id: 'EV-2026-001',
          storage_path: '/tmp/ev.bin',
          recorded_hash_at_capture: 'abc',
          recorded_file_hash: 'abc',
          recorded_hash_verification_status: 'verified',
          verification: { evidence_id: 'EV-2026-001', exists: true, original_hash: 'abc', current_hash: 'abc', match: true, status: 'verified', detail: '哈希一致' },
          read_only: true,
        })
      }
      if (url.includes('/evidence')) {
        return json([
          {
            id: 'ev1',
            evidence_id: 'EV-2026-001',
            task_id: 'TASK-2026-001',
            task_code: 'TASK-2026-001',
            campaign_code: 'ART-2026-001',
            event_id: null,
            marker_id: null,
            data_type: 'raw_http_response',
            file_hash: 'abc',
            original_hash_at_capture: 'abc',
            file_size: 120,
            hash_verification_status: 'verified',
            source_platform: 'local',
            source_device_id: 'dev-1',
            captured_at: '2026-12-22T10:00:00',
            captured_by: 'runner',
            storage_location: 'local',
            storage_path: '/tmp/ev.bin',
            access_status: 'read_only',
            transfer_status: 'local',
            received_at: null,
          },
        ])
      }
      return undefined
    })

    renderPage(<EvidenceCenterPage />)
    expect((await screen.findAllByText('EV-2026-001')).length).toBeGreaterThan(0)
    const verifyCalls = () => fetchMock.mock.calls.filter((c) => String(c[0]).includes('/verify'))
    for (const button of screen.getAllByRole('button', { name: /校验/ })) {
      await userEvent.click(button)
      if (verifyCalls().length > 0) break
    }
    await waitFor(() => expect(verifyCalls().length).toBeGreaterThan(0))
    expect(await screen.findByText(/本次校验记录（1）/)).toBeInTheDocument()
  })
})

describe('Dashboard 与未实现页面真实性', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('Dashboard 不显示伪造防御统计，明确显示尚未连接', async () => {
    mockRoutes(() => undefined)
    renderPage(<DashboardPage />)
    expect(await screen.findByText(/尚未连接 UDA-Manager 防御情报接口/)).toBeInTheDocument()
    expect(screen.getAllByText(/尚未连接/).length).toBeGreaterThan(0)
    expect(screen.queryByText(/已拦截（BLOCKED）/)).not.toBeInTheDocument()
  })

  it('Dashboard 真实消费 /admin/dashboard 聚合并标注数据来源', async () => {
    const fetchMock = mockRoutes(() => undefined)
    renderPage(<DashboardPage />)
    expect(await screen.findByText(/管理员控制台 · 真实聚合/)).toBeInTheDocument()
    // 后端计数原样展示（环境 5 / 目标 7、隔离已验证 2、任务 6（待审批 1））
    expect(await screen.findByText('5 / 7')).toBeInTheDocument()
    expect(screen.getByText('2')).toBeInTheDocument()
    expect(screen.getByText('6（1）')).toBeInTheDocument()
    expect(screen.getAllByText(/数据来源表：test_campaigns/).length).toBe(1)
    // 未实现模块必须按"尚未实现"显示，而不是 0
    expect(screen.getByText(/发现项：发现项模型尚未实现/)).toBeInTheDocument()
    expect(screen.getByText('报告：已实现（2）')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/admin/dashboard'))).toBe(true)
  })

  it('观察者身份看不到新建入口，且显示只读提示', async () => {
    setupAuth(OBSERVER)
    mockRoutes(() => undefined, OBSERVER)
    renderPage(<DashboardPage />)
    expect(await screen.findByText('观察者只读：无创建/执行权限')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /新建测试项目/ })).not.toBeInTheDocument()
    expect(await screen.findByText(/当前查看身份/)).toBeInTheDocument()
  })

  it('Reports 页面展示真实报告并在详情中显示完整性自检', async () => {
    const fetchMock = mockRoutes((url) => {
      if (url.includes('/reports/RPT-TEST-001')) {
        return new Response(
          JSON.stringify({
            ...REPORT_ROW,
            content: {
              report_type: 'task_execution',
              format_version: 'v1',
              generated_at: '2026-12-24T05:00:00',
              generated_by: 'admin',
              project: { project_id: 'ACC-1', name: '验收项目', status: 'active', authorization: null },
              environment: {
                environment_id: 'ENV-1',
                name: '隔离环境',
                env_type: 'container',
                isolation_level: 'strict',
                isolation_verified: true,
                network_cidr: '127.0.0.0/8',
                status: 'active',
              },
              target: {
                target_id: 'TGT-1',
                name: '本地目标',
                target_type: 'web_service',
                address: '127.0.0.1',
                port: 8020,
                verified_ips: ['127.0.0.1'],
              },
              task: {
                task_id: 'TASK-1',
                name: '任务',
                status: 'EXECUTED',
                priority: 5,
                created_at: null,
                approved_at: null,
                completed_at: null,
              },
              scenario: { scenario_id: 'SCN-WEB-001', name: 'Web 基线' },
              tool: { tool_id: 'TOOL-WEB-001', name: 'Web 检查', plugin_key: 'web_security_runner' },
              execution: {
                execution_id: 'EXE-1',
                runner_key: 'web_security_runner',
                status: 'executed',
                attempt_number: 1,
                started_at: null,
                finished_at: null,
                summary: '1 项通过，7 项未通过（共 8 项）',
                error: null,
              },
              steps: [
                {
                  step_id: 'STEP-1',
                  step_no: 1,
                  name: '策略评估',
                  status: 'completed',
                  duration_ms: 53,
                  started_at: null,
                  finished_at: null,
                  log_ref: 'policy_evaluation_id=POL-1',
                  error: null,
                },
              ],
              findings: { total: 8, failed: 7, passed: 1, items: [{ id: 'F-1', status: 'failed', detail: '缺少 HSTS' }] },
              evidence: [
                {
                  evidence_id: 'EV-1',
                  data_type: 'raw_http_response',
                  file_hash: 'a'.repeat(64),
                  file_size: 1200,
                  hash_verification_status: 'verified',
                  captured_at: null,
                  captured_by: 'runner',
                  execution_id: 'EXE-1',
                },
              ],
              integrity: {
                task_status: 'EXECUTED',
                task_executed: true,
                execution_status: 'executed',
                execution_recorded: true,
                execution_linked_to_task: true,
                step_count: 1,
                steps_all_finished: true,
                evidence_count: 1,
                evidence_hashes_present: true,
                evidence_linked_to_execution: true,
                passed: true,
              },
              data_sources: ['test_tasks', 'task_executions'],
              limitations: ['未接入防御侧数据'],
            },
          }),
          { status: 200 },
        )
      }
      if (url.includes('/reports')) {
        return new Response(JSON.stringify([REPORT_ROW]), { status: 200 })
      }
      return undefined
    })

    renderPage(<ReportsPage />)
    expect(await screen.findByText('RPT-TEST-001')).toBeInTheDocument()
    expect(screen.getByText('TASK-1 测试报告 · 验收项目')).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: '详情' })[0])
    expect(await screen.findByText('数据完整性自检')).toBeInTheDocument()
    expect(await screen.findByText('全部通过')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/reports'))).toBe(true)
  })

  it('Reports 页面对观察者隐藏生成入口并提示只读', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => (url.includes('/reports') ? new Response(JSON.stringify([]), { status: 200 }) : undefined), OBSERVER)
    renderPage(<ReportsPage />)
    expect(await screen.findByText(/当前账号为观察者/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /生成报告/ })).not.toBeInTheDocument()
  })
})

const CAPABILITY_ROWS = [
  {
    capability_key: 'web.http_baseline',
    name: 'Web HTTP 基线探测',
    category: 'web',
    attack_stage: 'recon',
    kind: 'static_check',
    risk_level: 'low',
    runner_key: 'web_security_runner',
    runner_available: true,
    probe_key: null,
    probe_available: false,
    status: 'available',
    executable: true,
    description: '受限 GET，最多 2 次请求',
    plain_purpose: '打开目标的网页入口，看它是否正常应答、返回什么状态',
    plain_results: 'HTTP 状态码、页面首屏内容（最多 200 字）',
    requires_tools: null,
    plan_hint: '第一步：先确认目标活着',
    input_contract: { target_url: 'string' },
    output_contract: { status: 'string' },
    evidence_types: ['http_response_excerpt'],
    requires_authorization: true,
    updated_at: '2026-12-24T00:00:00+00:00',
  },
  {
    capability_key: 'web.asset_enum',
    name: 'Web 资产枚举',
    category: 'web',
    attack_stage: 'recon',
    kind: 'static_check',
    risk_level: 'medium',
    runner_key: null,
    runner_available: false,
    probe_key: null,
    probe_available: false,
    status: 'planned',
    executable: false,
    description: null,
    plain_purpose: '把站点上能发现的页面、目录和子域名尽量列出来',
    plain_results: '发现的路径/子域名清单与响应状态',
    requires_tools: ['httpx'],
    plan_hint: '补充步：资产面越大，后续检查越准',
    input_contract: {},
    output_contract: {},
    evidence_types: [],
    requires_authorization: true,
    updated_at: '2026-12-24T00:00:00+00:00',
  },
]

const CAPABILITY_INVENTORY = {
  total: 2,
  available: 1,
  planned: 1,
  by_category: { web: { available: 1, planned: 1 } },
  runners_registered: ['web_security_runner', 'authz_runner'],
  probes_registered: ['dns_profile', 'tls_certificate'],
  misconfigured_available_capabilities: [],
}

const ATTACK_TOOLS = [
  {
    tool_key: 'nmap',
    name: 'Nmap',
    group_key: 'offense',
    group_label: '攻方测试',
    phase: '信息收集',
    plain_purpose: '看目标有哪些主机、哪些端口开着、跑什么服务',
    plain_results: '存活主机、开放端口、服务与版本指纹',
    exec_mode: 'cli',
    status: 'not_installed',
    detected_path: null,
    detected_version: null,
    probe_command: null,
    last_probe_at: null,
    safety_note: '只做端口与服务识别，禁止 DoS 参数',
    doc_source: 'docs/工具/红方工具1.md',
    binary_candidates: ['nmap'],
  },
  {
    tool_key: 'git',
    name: 'Git',
    group_key: 'base',
    group_label: '基础环境',
    phase: '基础',
    plain_purpose: '版本管理，用于登记脚本与证据的可追溯版本',
    plain_results: '仓库状态、提交历史',
    exec_mode: 'cli',
    status: 'installed',
    detected_path: 'C:\\Program Files\\Git\\cmd\\git.exe',
    detected_version: 'git version 2.47.0',
    probe_command: 'git --version',
    last_probe_at: '2026-12-24T08:00:00+00:00',
    safety_note: null,
    doc_source: null,
    binary_candidates: ['git'],
  },
]

const ATTACK_TOOL_SUMMARY = {
  total: 2,
  installed: 1,
  installed_keys: ['git'],
  not_installed: 1,
  by_group: {
    offense: { label: '攻方测试', total: 1, installed: 0 },
    base: { label: '基础环境', total: 1, installed: 1 },
  },
  last_probe_at: '2026-12-24T08:00:00+00:00',
}

describe('攻方能力中心（A1/A3 界面）', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('展示自然语言功能与结果，不把未实现能力当可执行', async () => {
    const fetchMock = mockRoutes((url) => {
      if (url.includes('/capabilities/inventory')) return json(CAPABILITY_INVENTORY)
      if (url.includes('/capabilities')) return json(CAPABILITY_ROWS)
      return undefined
    })
    renderPage(<CapabilityCenterPage />)
    expect(await screen.findByText('Web HTTP 基线探测')).toBeInTheDocument()
    expect(screen.getByText('打开目标的网页入口，看它是否正常应答、返回什么状态')).toBeInTheDocument()
    expect(screen.getByText('HTTP 状态码、页面首屏内容（最多 200 字）')).toBeInTheDocument()
    expect(screen.getByText('把站点上能发现的页面、目录和子域名尽量列出来')).toBeInTheDocument()
    expect(screen.getAllByText('可以执行').length).toBeGreaterThan(0)
    expect(screen.getAllByText('还没做').length).toBeGreaterThan(0)
    expect(screen.getByText(/执行器 2 个 · 只读探针 2 个/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/capabilities/inventory'))).toBe(true)
  })

  it('工具台账按真实探测状态展示，未安装不会被说成已就绪', async () => {
    mockRoutes((url) => {
      if (url.includes('/attack-tools/summary')) return json(ATTACK_TOOL_SUMMARY)
      if (url.includes('/attack-tools')) return json(ATTACK_TOOLS)
      if (url.includes('/capabilities/inventory')) return json(CAPABILITY_INVENTORY)
      if (url.includes('/capabilities')) return json(CAPABILITY_ROWS)
      return undefined
    })
    renderPage(<CapabilityCenterPage />)
    await userEvent.click(await screen.findByRole('tab', { name: /工具台账/ }))
    expect(await screen.findByText('Nmap')).toBeInTheDocument()
    expect(screen.getByText('看目标有哪些主机、哪些端口开着、跑什么服务')).toBeInTheDocument()
    expect(screen.getByText('已安装')).toBeInTheDocument()
    expect(screen.getByText('未安装')).toBeInTheDocument()
    expect(screen.getByText(/共 2 个，已安装 1 个/)).toBeInTheDocument()
  })

  it('观察者只读：显示只读说明且导入按钮禁用', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/capabilities/inventory')) return json(CAPABILITY_INVENTORY)
      if (url.includes('/capabilities')) return json(CAPABILITY_ROWS)
      return undefined
    }, OBSERVER)
    renderPage(<CapabilityCenterPage />)
    expect(await screen.findByText(/观察者只读：可以查看能力目录与导入记录/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: /工具接入/ }))
    const submit = await screen.findByRole('button', { name: /导入并分析/ })
    expect(submit).toBeDisabled()
  })
})

const ANALYSIS_INPUTS = [
  { input_type: 'domain', label: '域名', example: 'example.com', plain: '输入域名先解析 IP' },
  { input_type: 'url', label: '网址', example: 'http://127.0.0.1:8020/', plain: '对入口做连通与响应头检查' },
  {
    input_type: 'region',
    label: '地区',
    example: '菲律宾 马尼拉',
    plain: '地区级检索需要外部数据源，未接入时只给方案',
  },
]

const ANALYSIS_ENV = {
  id: 'env-uuid',
  environment_id: 'ENV-TEST-001',
  project_id: 'p-1',
  name: '本机隔离环境',
  env_type: 'local',
  isolation_level: 'isolated',
  authorization_status: 'authorized',
  status: 'active',
  isolation_verified: true,
  network_cidr: '127.0.0.1/32',
  notes: null,
  created_at: '2026-12-24T00:00:00',
  updated_at: null,
}

const ANALYSIS_PLAN = {
  input_type: 'url',
  input_value: 'http://127.0.0.1:8020/',
  normalized: { host: '127.0.0.1', scheme: 'http', port: 8020, url: 'http://127.0.0.1:8020/', cidr: null },
  environment: {
    environment_id: 'ENV-TEST-001',
    name: '本机隔离环境',
    status: 'active',
    authorization_status: 'authorized',
    isolation_level: 'isolated',
    isolation_verified: true,
  },
  gate: { env_ok: true, env_reason: '', target: true, target_reason: '目标已登记', target_registered: true },
  summary: '共 3 步，其中 3 步现在就能执行。',
  steps: [
    {
      step_no: 1,
      capability_key: 'web.http_baseline',
      title: '确认网页入口活着',
      plain_purpose: '打开这个网址，看它是否正常应答',
      plain_results: 'HTTP 状态码、首屏内容',
      executable: true,
      blocked_reason: null,
      requires_tools: [],
      note: null,
    },
    {
      step_no: 2,
      capability_key: 'web.policy_files',
      title: '看公开的策略文件',
      plain_purpose: '读 robots.txt 与 security.txt',
      plain_results: '两个文件是否存在、大小',
      executable: false,
      blocked_reason: '目标未在该环境登记为目标',
      requires_tools: [],
      note: null,
    },
  ],
  step_total: 2,
  executable_steps: 1,
  blocked_steps: 1,
  probes_available: ['dns_profile', 'policy_files'],
}

const ANALYSIS_RUN = {
  run_id: 'RUN-TEST0001',
  input_type: 'url',
  input_value: 'http://127.0.0.1:8020/',
  environment_ref: 'ENV-TEST-001',
  operation_mode: null,
  status: 'PARTIAL',
  summary: '已执行 1/2 步。第 1 步：HTTP 200（结果指纹 abcd1234）',
  step_total: 2,
  step_executed: 1,
  step_blocked: 1,
  results_hash: 'c'.repeat(64),
  created_at: '2026-12-24T08:30:00',
  finished_at: '2026-12-24T08:30:01',
  plan: ANALYSIS_PLAN,
  results: [
    {
      step_no: 1,
      capability_key: 'web.http_baseline',
      title: '确认网页入口活着',
      status: 'executed',
      summary: '目标返回 HTTP 200',
      findings: [{ kind: 'http_status', detail: '状态码 200', severity: 'info' }],
      findings_count: 1,
      evidence: [{ type: 'http_response_excerpt', content: 'HTTP/1.0 200 OK' }],
      metrics: { elapsed_ms: 12 },
    },
    {
      step_no: 2,
      capability_key: 'web.policy_files',
      title: '看公开的策略文件',
      status: 'blocked',
      summary: '目标未在该环境登记为目标',
      findings: [],
      evidence: [],
    },
  ],
}

describe('目标分析与执行页', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('先出方案：展示每步做什么、能拿到什么、能不能跑', async () => {
    mockRoutes((url, init) => {
      if (url.includes('/analysis/inputs')) return json(ANALYSIS_INPUTS)
      if (url.includes('/analysis/runs') && init?.method === 'POST') return json(ANALYSIS_RUN, 200)
      if (url.includes('/analysis/plans')) return json(ANALYSIS_PLAN, 200)
      if (url.includes('/analysis/runs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    })
    renderPage(<TargetAnalysisPage />)
    expect(await screen.findByText('第一步：告诉我要测什么')).toBeInTheDocument()
    await userEvent.type(
      screen.getByPlaceholderText(/例如：example.com/),
      'http://127.0.0.1:8020/',
    )
    await userEvent.click(screen.getByRole('button', { name: /先看方案/ }))
    expect(await screen.findByText('打开这个网址，看它是否正常应答')).toBeInTheDocument()
    expect(screen.getByText('HTTP 状态码、首屏内容')).toBeInTheDocument()
    expect(screen.getByText('可以执行')).toBeInTheDocument()
    expect(screen.getByText('目标未在该环境登记为目标')).toBeInTheDocument()
  })

  it('执行后展示逐步真实结果与证据，观察者按钮禁用', async () => {
    mockRoutes((url, init) => {
      if (url.includes('/analysis/inputs')) return json(ANALYSIS_INPUTS)
      if (url.includes('/analysis/runs') && init?.method === 'POST') return json(ANALYSIS_RUN, 200)
      if (url.includes('/analysis/runs')) return json([ANALYSIS_RUN])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    })
    renderPage(<TargetAnalysisPage />)
    expect(await screen.findByText('RUN-TEST0001')).toBeInTheDocument()
    await userEvent.type(screen.getByPlaceholderText(/例如：example.com/), 'http://127.0.0.1:8020/')
    await userEvent.click(screen.getByRole('button', { name: /生成方案并执行/ }))
    expect(await screen.findByText('目标返回 HTTP 200')).toBeInTheDocument()
    expect(screen.getByText('· 状态码 200 · 严重度 info')).toBeInTheDocument()
    expect(screen.getByText(/http_response_excerpt：HTTP\/1.0 200 OK/)).toBeInTheDocument()
    expect(screen.getAllByText('部分执行').length).toBeGreaterThan(0)
  })

  it('对象型证据与发现项也能安全渲染（真实接口返回的是对象）', async () => {
    const runWithObjects = {
      ...ANALYSIS_RUN,
      results: [
        {
          ...ANALYSIS_RUN.results[0],
          summary: '响应头检查完成',
          findings: [{ kind: 'security_headers', detail: { missing: ['x-frame-options'] }, severity: 'medium' }],
          evidence: [
            {
              type: 'http_security_headers',
              content: { url: 'http://127.0.0.1:8020/', status_code: 200, present: [], missing: ['x-frame-options'] },
            },
          ],
        },
      ],
    }
    mockRoutes((url, init) => {
      if (url.includes('/analysis/inputs')) return json(ANALYSIS_INPUTS)
      if (url.includes('/analysis/runs') && init?.method === 'POST') return json(runWithObjects, 200)
      if (url.includes('/analysis/runs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    })
    renderPage(<TargetAnalysisPage />)
    await userEvent.type(await screen.findByPlaceholderText(/例如：example.com/), 'http://127.0.0.1:8020/')
    await userEvent.click(screen.getByRole('button', { name: /生成方案并执行/ }))
    expect(await screen.findByText('响应头检查完成')).toBeInTheDocument()
    expect(screen.getByText(/http_security_headers：/)).toBeInTheDocument()
    expect(screen.getAllByText(/x-frame-options/).length).toBeGreaterThan(0)
  })

  it('观察者只读：执行按钮禁用并提示', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/analysis/inputs')) return json(ANALYSIS_INPUTS)
      if (url.includes('/analysis/runs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    }, OBSERVER)
    renderPage(<TargetAnalysisPage />)
    expect(await screen.findByText(/观察者只读：可以查看方案与历史记录/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /生成方案并执行/ })).toBeDisabled()
  })
})

const MODE_POLICY = (mode: 'L1' | 'L2' | 'L3', label: string, rank: number) => ({
  mode,
  label,
  rank,
  purpose: `${label}用途`,
  requires_laboratory: rank > 1,
  requires_environment_active: true,
  requires_snapshot_backend: rank === 3,
  requires_restore_verified_within_hours: rank === 3 ? 24 : null,
  allowed_isolation_kinds: ['loopback', 'container'],
  max_parallel_executions: rank,
  max_steps_per_task: rank * 12,
  evidence_policy: rank === 1 ? 'summary' : 'per_step',
  defense_correlation: rank === 3 ? 'required' : 'optional',
  requires_reason: rank > 1,
  requires_budget: rank > 1,
})

const OPERATION_MODE_LAB = {
  id: 'lab-1',
  laboratory_id: 'LAB-TEST01',
  name: 'Web 应用防御实验室',
  description: null,
  environment_id: 'e-1',
  environment_ref: 'ENV-TEST01',
  environment_name: '隔离环境',
  isolation_kind: 'container',
  max_mode: 2,
  snapshot_backend: 'none',
  snapshot_reference: null,
  restore_verified_at: null,
  restore_verified_by: null,
  restore_evidence: null,
  budget: { max_requests_per_task: 20, max_steps: 40, max_parallel: 2 },
  status: 'active',
  current_mode: 'L1' as const,
  mode_policy_version: 'MPV-TEST0001',
  mode_since: '2026-12-24T06:00:00',
  mode_reason: '初始导入',
  created_at: '2026-12-24T05:00:00',
  available_modes: {
    L1: { mode: 'L1' as const, label: '普通模式', available: true, blockers: [], policy: MODE_POLICY('L1', '普通模式', 1) },
    L2: { mode: 'L2' as const, label: '破限模式', available: true, blockers: [], policy: MODE_POLICY('L2', '破限模式', 2) },
    L3: {
      mode: 'L3' as const,
      label: '超限模式',
      available: false,
      blockers: [{ name: 'snapshot_backend_present', detail: 'L3 需要真实可销毁靶场后端（docker/vm）与快照标识；当前为 none 或缺失' }],
      policy: MODE_POLICY('L3', '超限模式', 3),
    },
  },
}

const OPERATION_MODE_OVERVIEW = {
  total: 1,
  modes: [MODE_POLICY('L1', '普通模式', 1), MODE_POLICY('L2', '破限模式', 2), MODE_POLICY('L3', '超限模式', 3)],
  items: [OPERATION_MODE_LAB],
  operator: { username: 'admin', is_superuser: true, can_switch: true },
}

describe('攻防模式控制（三级执行策略）', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    setupAuth()
  })

  it('管理员看到三档差异、L3 因缺可销毁后端被阻断，并可发起真实切换', async () => {
    const fetchMock = mockRoutes((url, init) => {
      if (url.includes('/operation-modes/history')) return json({ total: 1, items: [
        {
          history_id: 'OMH-1',
          laboratory_id: 'LAB-TEST01',
          laboratory_name: 'Web 应用防御实验室',
          from_mode: null,
          to_mode: 'L1',
          reason: '初始导入',
          actor_name: 'admin',
          policy_version: 'MPV-TEST0001',
          checks: [{ name: 'actor_is_superuser', passed: true, detail: '操作者为超级管理员' }],
          created_at: '2026-12-24T06:00:00',
        },
      ] })
      if (url.includes('/operation-modes/switch')) {
        return json({
          laboratory_id: 'LAB-TEST01',
          from_mode: 'L1',
          current_mode: 'L2',
          policy_version: 'MPV-TEST0002',
          policy: MODE_POLICY('L2', '破限模式', 2),
          history_id: 'OMH-2',
          checks: [],
          laboratory: { ...OPERATION_MODE_LAB, current_mode: 'L2', mode_policy_version: 'MPV-TEST0002' },
        })
      }
      if (url.includes('/operation-modes')) return json(OPERATION_MODE_OVERVIEW)
      if (url.includes('/environments')) return json([])
      return undefined
    })

    renderPage(<OperationModesPage />)
    expect(await screen.findByText(/三档是策略差异，不是按钮皮肤/)).toBeInTheDocument()
    expect(await screen.findByText(/L3 需要真实可销毁靶场后端/)).toBeInTheDocument()

    const l3Button = screen.getByRole('button', { name: '切换到超限模式' })
    expect(l3Button).toBeDisabled()

    await userEvent.click(screen.getByRole('button', { name: '切换到破限模式' }))
    const reason = await screen.findByPlaceholderText(/填写切换理由/)
    await userEvent.type(reason, '在授权实验室内提高覆盖与多阶段仿真')
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: '确认切换' }))

    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]).includes('/operation-modes/switch'))).toBe(true)
    })
  })

  it('观察者看不到切换按钮的可用性，并显示只读提示', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/operation-modes/history')) return json({ total: 0, items: [] })
      if (url.includes('/operation-modes')) {
        return json({
          ...OPERATION_MODE_OVERVIEW,
          operator: { username: 'viewer', is_superuser: false, can_switch: false },
        })
      }
      return undefined
    }, OBSERVER)

    renderPage(<OperationModesPage />)
    expect(await screen.findByText(/当前身份为观察者/)).toBeInTheDocument()
    const buttons = await screen.findAllByRole('button', { name: /切换到/ })
    expect(buttons.every((button) => (button as HTMLButtonElement).disabled)).toBe(true)
  })
})

const EGRESS_PROFILE = {
  profile_id: 'EGR-TEST0001',
  name: '住宅代理-菲律宾',
  kind: 'proxy',
  kind_label: '出口代理',
  endpoint: 'http://127.0.0.1:8080',
  auth_ref: 'MY_PROXY_CRED',
  auth_configured: false,
  ca_bundle_path: null,
  client_cert_path: null,
  client_key_path: null,
  verify_tls: true,
  waiver_acknowledged: true,
  is_active: true,
  status: 'passed',
  notes: null,
  last_test_at: '2026-12-24T08:00:00+00:00',
  last_test_result: {
    ok: true,
    detail: '经代理访问成功',
    target: 'http://127.0.0.1:8020/',
    exit_ip: '203.0.113.7',
    pinning_waived: true,
    waiver_note: '代理模式下无法校验对端 IP',
  },
  created_at: '2026-12-24T07:00:00+00:00',
}

const EGRESS_LIST = {
  profiles: [EGRESS_PROFILE],
  summary: {
    total: 1,
    active_proxy: EGRESS_PROFILE,
    active_certificate: null,
    ip_lookup_configured: false,
    kinds: [{ kind: 'proxy', label: '出口代理', count: 1 }],
  },
  kinds: [{ kind: 'proxy', label: '出口代理' }],
}

const EXIT_IP = {
  configured: false,
  ip: null,
  detail: '尚未配置出口 IP 查询（如 https://api.ipify.org?format=json）',
  active_proxy: EGRESS_PROFILE,
}

describe('攻击方出口与证书页', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('展示真实出口配置、测试结论与豁免记录', async () => {
    mockRoutes((url) => {
      if (url.includes('/egress/profiles')) return json(EGRESS_LIST)
      if (url.includes('/egress/exit-ip')) return json(EXIT_IP)
      return undefined
    })
    renderPage(<EgressPage />)
    expect(await screen.findByText('当前出口')).toBeInTheDocument()
    expect(await screen.findByText('住宅代理-菲律宾')).toBeInTheDocument()
    expect(screen.getByText('当前生效')).toBeInTheDocument()
    expect(screen.getByText(/经代理访问成功/)).toBeInTheDocument()
    expect(screen.getByText(/已记录豁免/)).toBeInTheDocument()
    expect(screen.queryByText(/secret/i)).toBeNull()
  })

  it('观察者只读：不能新建配置', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/egress/profiles')) return json({ ...EGRESS_LIST, profiles: [] })
      if (url.includes('/egress/exit-ip')) return json({ ...EXIT_IP, active_proxy: null })
      return undefined
    }, OBSERVER)
    renderPage(<EgressPage />)
    expect(await screen.findByText(/观察者只读：可以查看配置与测试结论/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /新建配置/ })).toBeDisabled()
  })
})

const CONTENT_MODES = {
  modes: [
    {
      mode: 'image',
      label: '上传图片找相似',
      need: '一张参考图片 + 要检索的域名或网址（地区可选）',
      result: '每张命中图片的相似度、来源页面、原图地址，按阈值过滤',
      threshold: '默认 0.85；越低命中越多、误报越多',
    },
    {
      mode: 'keyword',
      label: '输入名称做匹配',
      need: '一个名称/关键词 + 要检索的域名或网址',
      result: '页面文本里出现该词的上下文片段，以及图片 alt 命中的图片地址',
      threshold: '不需要',
    },
  ],
  limits: { max_pages: 3, max_images: 24, max_page_bytes: 524288, max_image_bytes: 2097152 },
  region_note: '地区级检索需要外部测绘/搜索数据源（FOFA / Shodan / 图片搜索引擎一类），当前未接入',
  gate_note: '范围里的主机必须先在所选环境登记为目标',
}

const CONTENT_JOB = {
  job_id: 'CJ-TEST0001',
  mode: 'keyword',
  query_text: 'ACME',
  scope: 'http://127.0.0.1:8020/gallery',
  region: null,
  threshold: null,
  environment_ref: 'ENV-001',
  image_sha256: null,
  image_hash: null,
  status: 'EXECUTED',
  summary: '在 2 个页面上匹配「ACME」：命中 2 处（结果指纹 abcdef0123456789）',
  coverage: { pages_requested: 2, pages_with_content: 2, images_seen: 3, images_compared: 0, pinning_waived: false },
  results: {
    mode: 'keyword',
    scope: 'http://127.0.0.1:8020/gallery',
    pages: [{ url: 'http://127.0.0.1:8020/gallery', status: 200, images: 2 }],
    matches: [
      {
        match_id: 'MAT-0001',
        match_type: 'text',
        source_url: 'http://127.0.0.1:8020/gallery',
        image_url: null,
        similarity: null,
        snippet: '这里是 ACME 官方产品图片与说明',
        width: null,
        height: null,
      },
    ],
  },
  results_hash: 'abcdef0123456789',
  error: null,
  created_at: '2026-12-24T08:10:00+00:00',
  finished_at: '2026-12-24T08:10:02+00:00',
  interpretation: {
    headline: '在 2 个页面上匹配「ACME」：命中 2 处',
    what_you_got: ['真实抓取 2 个页面，看到 3 张图片', '命中「ACME」1 处'],
    what_you_can_do: ['把命中的位置整理成复核清单，逐条人工确认'],
    limits: [],
    next_steps: ['对命中的每条记录点开来源页确认'],
  },
}

describe('图片相似 / 名称匹配页', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('名称匹配执行后展示命中来源与自然语言解读', async () => {
    mockRoutes((url, init) => {
      if (url.includes('/content/modes')) return json(CONTENT_MODES)
      if (url.includes('/content/jobs') && init?.method === 'POST') return json(CONTENT_JOB, 201)
      if (url.includes('/content/jobs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    })
    renderPage(<ContentMatchPage />)
    expect(await screen.findByText('第一步：告诉我要找什么')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: '输入名称做匹配' }))
    await userEvent.type(screen.getByPlaceholderText(/要匹配的名称/), 'ACME')
    await userEvent.type(screen.getByPlaceholderText(/127.0.0.1:8020/), 'http://127.0.0.1:8020/gallery')
    await userEvent.click(screen.getByRole('button', { name: /执行并取结果/ }))
    expect((await screen.findAllByText(/命中 2 处/)).length).toBeGreaterThan(0)
    expect(await screen.findByText('这里是 ACME 官方产品图片与说明')).toBeInTheDocument()
    expect(await screen.findByText('这次拿到了什么')).toBeInTheDocument()
    expect(screen.getByText(/真实抓取 2 个页面/)).toBeInTheDocument()
  })

  it('观察者只读：执行按钮禁用且提示地区维度限制', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/content/modes')) return json(CONTENT_MODES)
      if (url.includes('/content/jobs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    }, OBSERVER)
    renderPage(<ContentMatchPage />)
    expect(await screen.findByText(/观察者只读：可以查看历史任务与命中明细/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /执行并取结果/ })).toBeDisabled()
    expect(screen.getAllByText(/地区级检索需要外部测绘\/搜索数据源/).length).toBeGreaterThan(0)
  })
})

const CRAWLER_GUIDE = {
  label: '爬虫采集（页面 / 图片 / 名称线索）',
  what_it_does: '从一个已登记的入口地址出发，按同源广度优先抓页面',
  what_you_get: ['页面清单：URL、状态码、标题', '图片清单：地址与 alt', 'robots.txt 判定与跳过的 URL'],
  what_it_wont_do: ['不执行 JavaScript、不登录', '不跨主机、不猜隐藏目录'],
  limits: { max_pages: 10, max_depth: 3, max_page_bytes: 524288, max_images: 200, max_delay_ms: 5000, default_delay_ms: 500 },
  gate_note: '入口主机必须先在所选环境登记为目标',
  region_note: '地区字段不参与抓取：平台没有接入地区级测绘/搜索数据源',
}

const CRAWL_RUN = {
  run_id: 'CR-TEST0001',
  seed_url: 'http://127.0.0.1:8031/index.html',
  keyword: 'ACME',
  environment_ref: 'ENV-001',
  status: 'EXECUTED',
  summary: '真实抓取 2 个页面（失败 0），整理出 2 张图片、3 条链接；关键词「ACME」命中 2 处；结果指纹 abcdef0123456789',
  limits: { max_pages: 3, max_depth: 1, delay_ms: 0, respect_robots: true },
  robots: { url: 'http://127.0.0.1:8031/robots.txt', status: 200, mode: 'parsed', reason: '已按 robots.txt 规则逐条判定', disallow: ['/private'], allow: [], sitemaps: [] },
  pages: [
    { url: 'http://127.0.0.1:8031/index.html', depth: 0, status: 200, bytes: 640, title: 'ACME 测试站点首页', text_length: 42, links: 3, images: 1 },
    { url: 'http://127.0.0.1:8031/gallery.html', depth: 1, status: 200, bytes: 520, title: 'ACME 产品画廊', text_length: 30, links: 1, images: 1 },
  ],
  skipped: [{ url: 'http://127.0.0.1:8031/private', reason: 'robots.txt 禁止抓取该路径', depth: 1 }],
  images: [
    { url: 'http://127.0.0.1:8031/img/base.png', alt: 'ACME 首页横幅', page: 'http://127.0.0.1:8031/index.html', depth: 0 },
  ],
  hits: [
    { type: 'text', url: 'http://127.0.0.1:8031/index.html', title: 'ACME 测试站点首页', snippet: '…ACME 提供合成产品与素材…' },
    { type: 'image_alt', url: 'http://127.0.0.1:8031/img/base.png', page: 'http://127.0.0.1:8031/index.html', snippet: 'ACME 首页横幅' },
  ],
  coverage: { pages_ok: 2, pages_requested: 2, pages_failed: 0, bytes_total: 1160, images_seen: 2, links_seen: 4, truncated: false, pinning_waived: false },
  results_hash: 'abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789',
  error: null,
  created_at: '2026-12-24T09:00:00+00:00',
  finished_at: '2026-12-24T09:00:02+00:00',
  interpretation: {
    headline: '真实抓取 2 个页面',
    what_you_got: ['真实抓取 2 个页面，失败 0 个', '整理出 2 张图片'],
    what_you_can_do: ['图片清单可直接作为「图片相似检索」的输入'],
    limits: ['robots.txt 已按规则逐条判定'],
    next_steps: ['把这次结果作为基线，改版后再跑同一入口'],
  },
}

describe('爬虫采集页', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('采集执行后展示页面/图片/命中与自然语言解读', async () => {
    mockRoutes((url, init) => {
      if (url.includes('/crawler/guide')) return json(CRAWLER_GUIDE)
      if (url.includes('/crawler/runs') && init?.method === 'POST') return json(CRAWL_RUN, 201)
      if (url.includes('/crawler/runs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    })
    renderPage(<CrawlerPage />)
    expect(await screen.findByText('第一步：从哪儿开始抓')).toBeInTheDocument()
    await userEvent.type(screen.getByPlaceholderText(/127.0.0.1:8031/), 'http://127.0.0.1:8031/index.html')
    await userEvent.type(screen.getByPlaceholderText('例如：ACME'), 'ACME')
    await userEvent.click(screen.getByRole('button', { name: /开始采集/ }))
    expect((await screen.findAllByText(/真实抓取 2 个页面/)).length).toBeGreaterThan(0)
    expect(await screen.findByText('ACME 产品画廊')).toBeInTheDocument()
    expect((await screen.findAllByText(/「ACME」命中 2 处/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText(/已按 robots.txt 规则逐条判定/)).length).toBeGreaterThan(0)
    expect(await screen.findByText('这次拿到了什么')).toBeInTheDocument()
  })

  it('观察者只读：采集按钮禁用，仍可看边界说明', async () => {
    setupAuth(OBSERVER)
    mockRoutes((url) => {
      if (url.includes('/crawler/guide')) return json(CRAWLER_GUIDE)
      if (url.includes('/crawler/runs')) return json([])
      if (url.includes('/environments')) return json([ANALYSIS_ENV])
      return undefined
    }, OBSERVER)
    renderPage(<CrawlerPage />)
    expect(await screen.findByText(/观察者只读：可以查看历史采集结果与解读/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /开始采集/ })).toBeDisabled()
    expect(screen.getAllByText(/地区字段不参与抓取/).length).toBeGreaterThan(0)
  })
})
