import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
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
    status: 'available',
    executable: true,
    description: '受限 GET，最多 2 次请求',
    input_contract: { target_url: 'string' },
    output_contract: { status: 'string' },
    evidence_types: ['http_response_excerpt'],
    requires_authorization: true,
    updated_at: '2026-12-24T00:00:00+00:00',
  },
  {
    capability_key: 'network.port_surface',
    name: '端口与服务暴露面识别',
    category: 'network',
    attack_stage: 'recon',
    kind: 'static_check',
    risk_level: 'medium',
    runner_key: null,
    runner_available: false,
    status: 'planned',
    executable: false,
    description: null,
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
  by_category: { web: { available: 1, planned: 0 }, network: { available: 0, planned: 1 } },
  runners_registered: ['web_security_runner', 'authz_runner'],
  misconfigured_available_capabilities: [],
}

describe('攻方能力中心（A1/A3 界面）', () => {
  beforeEach(() => {
    setupAuth()
    vi.unstubAllGlobals()
  })

  it('展示真实能力目录与未实现标注，不把 planned 当可执行', async () => {
    const fetchMock = mockRoutes((url) => {
      if (url.includes('/capabilities/inventory')) return json(CAPABILITY_INVENTORY)
      if (url.includes('/capabilities')) return json(CAPABILITY_ROWS)
      return undefined
    })
    renderPage(<CapabilityCenterPage />)
    expect(await screen.findByText('Web HTTP 基线探测')).toBeInTheDocument()
    expect(screen.getByText('端口与服务暴露面识别')).toBeInTheDocument()
    expect(screen.getAllByText('可执行').length).toBeGreaterThan(0)
    expect(screen.getAllByText('未实现').length).toBeGreaterThan(0)
    expect(screen.getByText('执行器 2 个')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/capabilities/inventory'))).toBe(true)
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
