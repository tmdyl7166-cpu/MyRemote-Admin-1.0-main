import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RangeOverviewPage from '../pages/RangeOverviewPage'
import RangeTargetsPage from '../pages/RangeTargetsPage'
import RangeChecksPage from '../pages/RangeChecksPage'
import RangeAuthorizationPage from '../pages/RangeAuthorizationPage'
import BlueTeamCorrelationPage from '../pages/BlueTeamCorrelationPage'
import ObserverPage from '../pages/ObserverPage'
import { PRIMARY_NAV, findNavByPath } from '../config/navigation'
import { findPageCapability, PAGE_CAPABILITIES } from '../config/pageCapabilities'
import { LEGACY_ROUTES } from '../config/legacyRoutes'
import { BLUETEAM_AREAS } from '../config/blueTeamAreas'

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

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const TARGET = {
  target_ref: 'RNG-AAA111',
  name: '本机前端站点',
  project_id: 'campaign-uuid',
  target_type: 'website',
  target_type_label: 'Web 网站',
  address: 'http://127.0.0.1:5173',
  port: 5173,
  environment_note: '本机 vite 开发站点',
  owner: 'yeling',
  expires_at: null,
  connection_mode: 'http',
  connection_status: 'REACHABLE',
  connection_status_label: '可达',
  defense_log_status: 'NOT_CONNECTED',
  defense_log_status_label: '未接入',
  is_active: true,
  last_checked_at: '2026-12-25T04:30:42',
  created_at: '2026-12-25T04:30:42',
  updated_at: null,
  authorization_scope: {
    status: 'authorized',
    reference: 'AUTH-2026-1224-LOCAL-LOOPBACK',
    authorized_by: '业务负责人',
    expires_at: '2027-06-30',
    targets: ['127.0.0.1'],
    allowed_tests: ['connectivity'],
    allowed_windows: [],
    notes: null,
  },
  latest_check: {
    check_ref: 'CHK-AAA111',
    status: 'REACHABLE',
    dns: { ok: true, host: '127.0.0.1', addresses: ['127.0.0.1'], is_ip_literal: true, duration_ms: 7.1 },
    tcp: { ok: true, host: '127.0.0.1', port: 5173, duration_ms: 16.3 },
    tls: { ok: null, skipped: 'http 目标不做 TLS' },
    http: { ok: true, status_code: 200, reason: 'OK', server: null, content_type: 'text/html', body_bytes_sampled: 615, duration_ms: 20.1 },
    duration_ms: 43,
    error: null,
    created_at: '2026-12-25T04:30:42',
    target_ref: 'RNG-AAA111',
  },
}

const DEAD_TARGET = {
  ...TARGET,
  target_ref: 'RNG-BBB222',
  name: '关闭端口对照',
  address: 'http://127.0.0.1:1',
  connection_status: 'UNREACHABLE',
  connection_status_label: '不可达',
  is_active: false,
  latest_check: {
    ...TARGET.latest_check,
    check_ref: 'CHK-BBB222',
    status: 'UNREACHABLE',
    tcp: { ok: false, host: '127.0.0.1', port: 1, error: 'TCP 连接失败：connection refused' },
    tls: { ok: null, skipped: '非 https 或 TCP 不通' },
    http: { ok: false, skipped: 'TCP 不通，未发起 HTTP 请求' },
    error: 'TCP 连接失败：connection refused',
    target_ref: 'RNG-BBB222',
  },
}

const OVERVIEW = {
  total: 2,
  active_target: TARGET,
  by_type: { website: 1, ip: 1 },
  by_type_label: { 'Web 网站': 1, 'IP 地址': 1 },
  by_connection_status: { REACHABLE: 1, UNREACHABLE: 1 },
  by_connection_status_label: { 可达: 1, 不可达: 1 },
  defense_log_connected: 0,
  defense_log_not_connected: 2,
  targets: [TARGET, DEAD_TARGET],
  recent_checks: [TARGET.latest_check, DEAD_TARGET.latest_check],
  gaps: ['执行节点：尚未登记任何独立执行节点，任务仍在控制中心进程内执行'],
  note: '靶场只提供登记与连通/授权判定；不代替红方测试业务与蓝方防御业务。',
  generated_at: '2026-12-25T04:31:00',
}

const AUTHORIZE_AUTO = {
  target_ref: 'RNG-AAA111',
  host: '127.0.0.1',
  target_level: 'IN_SCOPE',
  target_scope_targets: ['127.0.0.1'],
  target_scope_status: 'authorized',
  project_authorization: {},
  policy_decision: 'AUTO_APPROVE',
  policy_reason: 'R1：目标在项目授权范围内，数据类别为系统信息',
  matched_rules: ['R1'],
  conclusion: '可执行（项目授权与目标范围都成立）',
  note: '连通检查不代表已授权；授权通过也不代表目标在线。两者分别判定。',
  writes_performed: false,
  generated_at: '2026-12-25T04:31:10',
}

const AUTHORIZE_REVIEW = {
  ...AUTHORIZE_AUTO,
  target_ref: 'RNG-BBB222',
  host: '127.0.0.1',
  target_level: 'OUT_OF_SCOPE',
  policy_decision: 'MANUAL_REVIEW',
  policy_reason: 'R4：项目授权范围未登记目标列表',
  matched_rules: ['R4'],
  conclusion: '需人工审核',
}

const OBSERVER = {
  sentences: [
    '当前共登记 2 个靶场目标，其中 1 个最近一次连通检查为可达。',
    '防御日志接入情况：0 个目标已接入，2 个未接入（未接入代表蓝方视角没有真实日志，不代表没有发生访问）。',
    '本摘要由后端按真实记录生成，前端不写死任何数字。',
  ],
  counts: { targets: 2, reachable: 1, checks: 2, projects: 1, defense_log_connected: 0 },
  generated_at: '2026-12-25T04:31:20',
}

const LEDGER_ROW = {
  activity_id: 'LAB-LT-0001',
  source: 'device_task' as const,
  source_label: '设备合成样本任务',
  technique_category: '合成样本 · 文件',
  project: { code: null, name: null, authorization: { basis: 'none' as const, summary: '设备任务不绑定项目' } },
  device: { ref: 'RT-AAAA1111', target: 'lab-device-1', os_family: 'windows', model: 'Lab VM', status: 'ONLINE', online_rule: '按心跳' },
  device_impact: { recorded: false, summary: '未上报' },
  status: { code: 'QUEUED', label: '已下发', reached: ['计划执行'], flags: {} },
  data_produced: { evidence_count: 0, data_types: [], result_present: false },
  retention: { evidence_stored: 0, storage_locations: [], hash_status: null, summary: '未进入证据库' },
  authorization: { basis: 'device_consent' as const, summary: '设备授权', active_scopes: [], revoked_scopes: [], history: [] },
  timeline: [{ event_type: 'DISPATCHED', message: '已下发', at: '2026-12-25T03:00:00' }],
  missing_dimensions: [],
}

function mockApi(overrides: Record<string, unknown> = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/projects')) return json([])
    if (url.includes('/redteam/activity-ledger')) return json({ total: 1, items: [LEDGER_ROW], summary: {}, generated_at: '2026-12-25T04:00:00' })
    if (url.includes('/range/observer-summary')) return json(OBSERVER)
    if (url.includes('/range/overview')) return json(OVERVIEW)
    if (url.includes('/authorize') && method === 'POST') {
      return json(String(url).includes('BBB222') ? AUTHORIZE_REVIEW : AUTHORIZE_AUTO)
    }
    if (url.includes('/check') && method === 'POST') return json({ check: TARGET.latest_check, target: TARGET })
    if (url.includes('/range/targets')) return json({ total: 2, items: [TARGET, DEAD_TARGET] })
    return json(overrides[url] ?? {})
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

describe('P2 信息架构：旧专业研究模块归位到 /research', () => {
  it('12 个一级模块存在，研究分类覆盖红蓝对抗与网络与系统分析', () => {
    expect(PRIMARY_NAV).toHaveLength(12)
    const research = PRIMARY_NAV.find((module) => module.id === 'research')!
    const categoryRoutes = research.children.map((item) => item.route)
    expect(categoryRoutes).toEqual(expect.arrayContaining(['/research/red-blue', '/research/network-system']))

    // 爬虫旧页归入网络与系统分析（资产采集中心）
    expect(findPageCapability('/research/network-system/crawler')?.component).toBe('CrawlerPage')
    expect(LEGACY_ROUTES.find((item) => item.from === '/crawler')?.to).toBe('/research/network-system/crawler')

    // 旧远程靶场页面全部迁入 /research/network-system/range 下
    const rangePages = PAGE_CAPABILITIES.filter(
      (page) => page.moduleId === 'research' && page.route.startsWith('/research/network-system/range'),
    ).map((page) => page.route)
    expect(rangePages).toEqual(
      expect.arrayContaining([
        '/research/network-system/range',
        '/research/network-system/range/targets',
        '/research/network-system/range/targets/new',
        '/research/network-system/range/checks',
        '/research/network-system/range/authorization',
        '/research/network-system/range/test-config',
        '/research/network-system/range/tasks',
        '/research/network-system/range/results',
        '/research/network-system/range/evidence',
        '/research/network-system/range/reports',
      ]),
    )

    // 蓝方 8 个业务区域全部迁入红蓝对抗研究
    BLUETEAM_AREAS.forEach((area) => {
      const canonical = area.key === 'sources'
        ? '/research/red-blue/blueteam/logs'
        : `/research/red-blue/blueteam/${area.key}`
      expect(PAGE_CAPABILITIES.some((page) => page.route === canonical)).toBe(true)
    })
    expect(findPageCapability('/research/red-blue/blueteam/correlation')?.component).toBe('BlueTeamCorrelationPage')
    expect(LEGACY_ROUTES.find((item) => item.from === '/blueteam/logs')?.to).toBe('/research/red-blue/blueteam/logs')

    // 旧 /tools 归位到唯一的主工具注册表入口；分类页复用同一真实组件展示分类视图
    expect(findPageCapability('/capabilities/registry')?.component).toBe('ToolRegistryPage')
    expect(findPageCapability('/capabilities/categories')?.component).toBe('ToolRegistryPage')
    expect(PAGE_CAPABILITIES.filter((page) => page.component === 'ToolRegistryPage' && page.route === '/capabilities/registry')).toHaveLength(1)
    expect(LEGACY_ROUTES.find((item) => item.from === '/tools')?.to).toBe('/capabilities/registry')
  })

  it('最长前缀匹配：研究领域二级导航按分类高亮，页面能力按完整路由匹配', () => {
    expect(findNavByPath('/research/network-system/range/targets/RNG-AAA111')?.route).toBe('/research/network-system')
    expect(findNavByPath('/research/network-system/range/targets/new')?.route).toBe('/research/network-system')
    expect(findNavByPath('/research/red-blue/blueteam/logs')?.route).toBe('/research/red-blue')
    expect(findPageCapability('/research/network-system/range/targets/RNG-AAA111')?.component).toBe('RangeTargetDetailPage')
    expect(findPageCapability('/research/network-system/range/targets/new')?.component).toBe('RangeTargetNewPage')
    expect(findPageCapability('/research/network-system/range/targets')?.component).toBe('RangeTargetsPage')
    expect(findPageCapability('/execution/nodes')?.component).toBe('RangeNodesPage')
  })
})

describe('远程靶场总览', () => {
  it('展示真实目标数、切换中目标、防御日志未接入与后端给出的缺口', async () => {
    mockApi()
    renderPage(<RangeOverviewPage />)

    await waitFor(() => expect(screen.getByText('靶场目标总数')).toBeInTheDocument())
    expect(screen.getAllByText('本机前端站点').length).toBeGreaterThan(0)
    expect(screen.getAllByText('RNG-AAA111').length).toBeGreaterThan(0)
    expect(screen.getByText(/未接入 2 个/)).toBeInTheDocument()
    expect(screen.getByText(/执行节点：尚未登记任何独立执行节点/)).toBeInTheDocument()
    expect(screen.getByText('切换中')).toBeInTheDocument()
  })
})

describe('靶场目标管理', () => {
  it('列出目标并显示连通/日志/授权范围状态', async () => {
    mockApi()
    renderPage(<RangeTargetsPage />)

    await waitFor(() => expect(screen.getByText('目标清单')).toBeInTheDocument())
    expect(screen.getByText('本机前端站点')).toBeInTheDocument()
    expect(screen.getByText('关闭端口对照')).toBeInTheDocument()
    expect(screen.getAllByText('可达').length).toBeGreaterThan(0)
    expect(screen.getAllByText('未接入').length).toBeGreaterThan(0)
    expect(screen.getAllByText('1 个范围条目').length).toBeGreaterThan(0)
  })
})

describe('目标连接检查', () => {
  it('可达与不可达分开显示，失败原因来自真实检查结果', async () => {
    mockApi()
    renderPage(<RangeChecksPage />)

    await waitFor(() => expect(screen.getByText('每个目标最近一次检查')).toBeInTheDocument())
    expect(screen.getAllByText('HTTP 200').length).toBeGreaterThan(0)
    expect(screen.getByText(/TCP 连接失败：connection refused/)).toBeInTheDocument()
    expect(screen.getByText('UNREACHABLE')).toBeTruthy()
  })
})

describe('授权范围管理', () => {
  it('现场判定分别给出 AUTO_APPROVE 与 MANUAL_REVIEW，并标注不写库', async () => {
    mockApi()
    renderPage(<RangeAuthorizationPage />)

    await waitFor(() => expect(screen.getByText('目标范围与现场判定')).toBeInTheDocument())
    expect(screen.getByText(/转人工审核（R4）/)).toBeInTheDocument()

    const buttons = screen.getAllByRole('button', { name: /现场判定/ })
    fireEvent.click(buttons[0])
    await waitFor(() => expect(screen.getByText('AUTO_APPROVE')).toBeInTheDocument())

    fireEvent.click(buttons[1])
    await waitFor(() => expect(screen.getByText('MANUAL_REVIEW')).toBeInTheDocument())
    expect(screen.getByText(/判定只读：不写 task_approvals、不写 audit_log/)).toBeInTheDocument()
  })
})

describe('红蓝效果对照', () => {
  it('蓝方没有日志时所有结论都是不可判定', async () => {
    mockApi()
    renderPage(<BlueTeamCorrelationPage />)

    await waitFor(() => expect(screen.getByText('对照清单（真实记录）')).toBeInTheDocument())
    expect(screen.getAllByText('不可判定').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/蓝方没有任何日志来源/).length).toBeGreaterThan(0)
    expect(screen.queryByText('已检测')).toBeNull()
  })
})

describe('观察方', () => {
  it('句子与计数直接来自后端，不写死数字', async () => {
    mockApi()
    renderPage(<ObserverPage />)

    await waitFor(() => expect(screen.getByText('自然语言摘要')).toBeInTheDocument())
    expect(screen.getByText(/当前共登记 2 个靶场目标/)).toBeInTheDocument()
    expect(screen.getByText(/本摘要由后端按真实记录生成/)).toBeInTheDocument()
    expect(screen.getByText('句子与数字均由后端按库内真实记录生成')).toBeInTheDocument()
  })
})
