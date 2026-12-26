import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RedteamInfoCapabilityPage from '../pages/RedteamInfoCapabilityPage'
import RedteamInfoCategoryPage from '../pages/RedteamInfoCategoryPage'
import { PRIMARY_NAV } from '../config/navigation'
import { findPageCapability } from '../config/pageCapabilities'
import { LEGACY_ROUTES } from '../config/legacyRoutes'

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

const json = (payload: unknown) => new Response(JSON.stringify(payload), { status: 200 })

const TAXONOMY = [
  { code: 'NOT_DEVELOPED', label: '未开发', level: 'capability', meaning: '目前只有界面规划，没有数据结构' },
  { code: 'RESERVED', label: '已预留', level: 'capability', meaning: '已有数据结构，但数据来源未接入' },
  { code: 'CONNECTED', label: '已接入', level: 'capability', meaning: '已连接实际数据来源' },
  { code: 'TESTABLE', label: '可测试', level: 'capability', meaning: '可在授权环境执行测试' },
  { code: 'IDENTIFIED', label: '已识别', level: 'result', meaning: '已识别到相关信息' },
  { code: 'ACQUIRED', label: '已获取', level: 'result', meaning: '已取得授权范围内的测试数据' },
  { code: 'NOT_FOUND', label: '未发现', level: 'result', meaning: '执行了但没有发现' },
  { code: 'FAILED', label: '执行失败', level: 'result', meaning: '执行未成功' },
  { code: 'NEEDS_REVIEW', label: '待审核', level: 'result', meaning: '需要管理员确认' },
]

function category(overrides: Record<string, unknown> = {}) {
  return {
    key: 'website',
    code: 'I08',
    name: '网站信息',
    purpose: '授权站点页面、标题、技术框架、公开资源与公开接口',
    sensitivity: 'LOW',
    sensitivity_label: '低',
    high_sensitivity: false,
    fields: [
      { key: 'url', label: '页面地址', type: 'string', note: '实际访问的页面 URL' },
      { key: 'page_title', label: '页面标题', type: 'string', note: 'HTML title' },
      { key: 'http_meta', label: '响应元数据', type: 'json', note: '状态码、Content-Type' },
    ],
    field_count: 3,
    sources: [
      { kind: 'table', ref: 'range_checks', note: '连通检查已真实产生 http 结果', exists: true, rows: 2 },
      { kind: 'table', ref: 'crawl_runs', note: '爬虫采集运行记录', exists: true, rows: 5 },
    ],
    authorization: '需授权范围覆盖该站点，并允许页面与公开资源采集',
    retention: '页面快照默认不落库，只留元数据与哈希',
    blockers: ['页面结构解析与公开资源清单未实现'],
    next_step: '先做单页解析（title/资源/响应头），结果写入统一记录表',
    counts_by_status: { IDENTIFIED: 0, ACQUIRED: 0, NOT_FOUND: 0, FAILED: 0, NEEDS_REVIEW: 0 },
    capability_status: 'RESERVED',
    capability_status_label: '已预留',
    capability_reason: '声明数据来源的表已存在，但该类还没有任何真实记录',
    result_status: null,
    result_status_label: null,
    records_total: 0,
    ...overrides,
  }
}

const CONTACT = category({
  key: 'contact',
  code: 'I02',
  name: '联系人信息',
  purpose: '授权测试样本中的联系人姓名、电话、邮箱',
  sensitivity: 'HIGH',
  sensitivity_label: '高',
  high_sensitivity: true,
  capability_status: 'NOT_DEVELOPED',
  capability_status_label: '未开发',
  capability_reason: '既没有该类记录表，也没有可用的数据来源表',
  sources: [],
  field_count: 2,
  fields: [
    { key: 'contact_name', label: '联系人姓名', type: 'string', note: '合成样本姓名' },
    { key: 'phone', label: '电话号码', type: 'string', note: '测试号码' },
  ],
})

const OVERVIEW = {
  categories_total: 12,
  fields_total: 47,
  by_capability_status: { RESERVED: 9, NOT_DEVELOPED: 3 },
  by_capability_status_label: { RESERVED: '已预留', NOT_DEVELOPED: '未开发' },
  by_result_status: { IDENTIFIED: 0, ACQUIRED: 0, NOT_FOUND: 0, FAILED: 0, NEEDS_REVIEW: 0 },
  by_result_status_label: { IDENTIFIED: '已识别', ACQUIRED: '已获取', NOT_FOUND: '未发现', FAILED: '执行失败', NEEDS_REVIEW: '待审核' },
  records_total: 0,
  high_sensitivity_total: 3,
  categories: [CONTACT, category()],
  taxonomy: TAXONOMY,
  source_types: [
    { code: 'REAL', label: '真实请求响应' },
    { code: 'SAMPLE', label: '合成样本' },
    { code: 'REDACTED', label: '脱敏信息' },
  ],
  sensitivity_scale: [{ code: 'LOW', label: '低' }],
  review_status_scale: [{ code: 'PENDING', label: '待审核' }],
  note: '本页只展示能力规划与结构：没有任何采集器在运行。',
  generated_at: '2026-12-25T05:30:00',
}

const DETAIL = {
  ...category(),
  sample_structure: {
    note: '结构示例：只有字段位，没有任何数据',
    record_ref: null,
    category: 'website',
    category_label: '网站信息',
    title: null,
    source_type: null,
    status: null,
    sensitivity: 'LOW',
    fields: { url: null, page_title: null, http_meta: null },
    management_fields: ['来源设备 / 目标 / 项目 / 执行任务', '授权范围与审批单号'],
  },
  records: [],
}

const RECORD = {
  record_ref: 'INF-DEMO0001',
  category: 'website',
  category_name: '网站信息',
  category_code: 'I08',
  sub_type: null,
  title: '示例页面 /index.html',
  source_type: 'REAL',
  source_type_label: '真实请求响应',
  source_label: 'lab.example.com',
  summary: null,
  payload: { url: 'https://lab.example.com/index.html' },
  status: 'ACQUIRED',
  status_label: '已获取',
  sensitivity: 'LOW',
  sensitivity_label: '低',
  risk_level: null,
  target_ref: 'RNG-AAA111',
  project_id: null,
  task_id: null,
  device_ref: null,
  tool_key: null,
  authorization_ref: 'PRJ-DEMO scope',
  approval_ref: null,
  is_stored: true,
  storage_location: 'evidence/demo/index.meta.json',
  retention_until: null,
  evidence_id: 'EVD-DEMO-001',
  review_status: 'PENDING',
  review_status_label: '待审核',
  reviewed_by: null,
  reviewed_at: null,
  review_note: null,
  discovered_at: '2026-12-25T05:00:00',
  created_at: '2026-12-25T05:00:00',
}

function mockApi(detail: unknown = DETAIL) {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/redteam/info/capabilities/')) return json(detail)
    if (url.includes('/redteam/info/capabilities')) return json(OVERVIEW)
    if (url.includes('/redteam/info/records')) return json({ total: 0, items: [] })
    return json({})
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function renderPage(ui: React.ReactNode, path = '/redteam/info-capabilities') {
  return render(
    <AntdApp>
      <AuthProvider>
        <BackendProvider>
          <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('信息获取能力 · 归属专业研究红蓝对抗领域', () => {
  it('归入 /research/red-blue，旧路由映射到新路由且仅登记一次', () => {
    const research = PRIMARY_NAV.find((module) => module.id === 'research')
    expect(research?.children.map((item) => item.route)).toContain('/research/red-blue')
    const item = findPageCapability('/research/red-blue/info-capabilities')
    expect(item?.component).toBe('RedteamInfoCapabilityPage')
    expect(item?.title).toBe('情报能力中心')
    expect(item?.legacyRoutes).toContain('/redteam/info-capabilities')
    expect(LEGACY_ROUTES.find((route) => route.from === '/redteam/info-capabilities')?.to).toBe(
      '/research/red-blue/info-capabilities',
    )
    expect(
      LEGACY_ROUTES.filter((route) => route.from === '/redteam/info-capabilities'),
    ).toHaveLength(1)
  })
})

describe('信息获取能力总览', () => {
  it('展示 12 类、已预留/未开发、真实结果 0 条与九态口径', async () => {
    mockApi()
    renderPage(<RedteamInfoCapabilityPage />)

    await waitFor(() => expect(screen.getAllByText('信息类别').length).toBeGreaterThan(0))
    expect(screen.getAllByText('12').length).toBeGreaterThan(0)
    expect(screen.getByText('真实结果记录')).toBeInTheDocument()
    expect(screen.getByText('九态状态口径')).toBeInTheDocument()
    // 九个状态都渲染出来（标签 + 表格单元会有多处）
    expect(screen.getAllByText('已预留').length).toBeGreaterThan(0)
    expect(screen.getAllByText('未开发').length).toBeGreaterThan(0)
    expect(screen.getAllByText('待审核').length).toBeGreaterThan(0)
    // 类别行
    expect(screen.getByText('网站信息')).toBeInTheDocument()
    expect(screen.getByText('联系人信息')).toBeInTheDocument()
    // 页面明确说明现在不可能有数据
    expect(screen.getByText('这一页现在不可能有数据，这是设计如此')).toBeInTheDocument()
  })

  it('高敏类别有标记，并给出真实/合成/脱敏的来源口径', async () => {
    mockApi()
    renderPage(<RedteamInfoCapabilityPage />)

    await waitFor(() => expect(screen.getByText('高敏类别的处理规则')).toBeInTheDocument())
    expect(screen.getAllByText('高敏').length).toBeGreaterThan(0)
    expect(screen.getByText(/真实请求响应/)).toBeInTheDocument()
    expect(screen.getByText(/SAMPLE · 合成样本/)).toBeInTheDocument()
    expect(screen.getAllByText(/脱敏信息/).length).toBeGreaterThan(0)
  })
})

describe('信息类别详情', () => {
  it('字段结构、来源现场核对、结果位空态与结构示例都在', async () => {
    mockApi()
    renderPage(
      <Routes>
        <Route path="/redteam/info-capabilities/:key" element={<RedteamInfoCategoryPage />} />
      </Routes>,
      '/redteam/info-capabilities/website',
    )

    await waitFor(() => expect(screen.getByText('统一结果结构（字段）')).toBeInTheDocument())
    expect(screen.getAllByText('页面标题').length).toBeGreaterThan(0)
    expect(screen.getByText('声明的数据来源（现场核对）')).toBeInTheDocument()
    expect(screen.getByText('range_checks')).toBeInTheDocument()
    expect(screen.getAllByText('存在').length).toBeGreaterThan(0)
    // 结果位为空，且说明原因
    expect(screen.getByText(/0 条：该类采集能力尚未实现/)).toBeInTheDocument()
    // 结构示例明确不是数据
    expect(screen.getAllByText(/结构示例/).length).toBeGreaterThan(0)
    expect(screen.getByText(/本页没有任何采集动作/)).toBeInTheDocument()
  })

  it('采集器写库后同一页面直接显示真实记录（不需要改页面）', async () => {
    mockApi({
      ...DETAIL,
      records: [RECORD],
      records_total: 1,
      capability_status: 'CONNECTED',
      capability_status_label: '已接入',
      result_status: 'ACQUIRED',
      result_status_label: '已获取',
    })
    renderPage(
      <Routes>
        <Route path="/redteam/info-capabilities/:key" element={<RedteamInfoCategoryPage />} />
      </Routes>,
      '/redteam/info-capabilities/website',
    )

    await waitFor(() => expect(screen.getByText('INF-DEMO0001')).toBeInTheDocument())
    expect(screen.getByText('示例页面 /index.html')).toBeInTheDocument()
    expect(screen.getAllByText('已获取').length).toBeGreaterThan(0)
    expect(screen.getByText('EVD-DEMO-001')).toBeInTheDocument()
    expect(screen.getByText('已保存')).toBeInTheDocument()
  })
})


