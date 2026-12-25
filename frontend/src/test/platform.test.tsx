import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import PlatformHubPage from '../pages/PlatformHubPage'
import PlatformApiMatrixPage from '../pages/PlatformApiMatrixPage'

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

const DEV_MODULE = {
  key: 'yl_developer',
  workspace: 'yeling' as const,
  group: '全局权限',
  title: '开发管理中心',
  purpose: 'API 端点快照、真实调用观测与管理操作审计',
  declared_status: 'IMPLEMENTED' as const,
  status: 'VERIFIED' as const,
  status_reason: '声明已实现，接口与表全部核对通过',
  status_label: '已实现（有真实数据链路）',
  tables: ['api_endpoints'],
  endpoints: ['GET /api/v1/developer-center/overview'],
  pages: ['/developer-center'],
  how_to_produce: ['后端启动时快照真实路由写入 api_endpoints'],
  how_to_use: ['打开 /developer-center 查看接口清单'],
  blockers: [],
  endpoint_checks: [
    {
      identity: 'GET /api/v1/developer-center/overview',
      method: 'GET',
      path: '/api/v1/developer-center/overview',
      registered: true,
      permission_level: 'ADMIN',
      func_name: 'overview',
      source_module: 'backend.api.v1.developer_center',
    },
  ],
  table_checks: [{ name: 'api_endpoints', exists: true, rows: 152 }],
  counts: { endpoints_declared: 1, endpoints_registered: 1, tables_declared: 1, tables_present: 1 },
  can_do: ['1/1 条声明的接口已在真实路由中注册'],
  cannot_do: [],
}

const RED_MODULE = {
  key: 'rt_subjects',
  workspace: 'redteam' as const,
  group: '测试对象',
  title: '测试对象与设备档案',
  purpose: '按对象查看设备、授权、任务、结果与留存',
  declared_status: 'PARTIAL' as const,
  status: 'CLAIM_UNVERIFIED' as const,
  status_reason: '接口 0/2 未注册；表 1/2 不存在',
  status_label: '部分实现（底座可用，业务未闭环）',
  tables: ['lab_devices', 'test_subjects'],
  endpoints: ['GET /api/v1/redteam/subjects', 'POST /api/v1/redteam/subjects'],
  pages: [],
  how_to_produce: ['先建 test_subjects 表', '再实现列表接口'],
  how_to_use: ['登录红方账号进入测试对象管理'],
  blockers: ['test_subjects 表不存在，无法产生对象档案'],
  endpoint_checks: [
    {
      identity: 'GET /api/v1/redteam/subjects',
      method: 'GET',
      path: '/api/v1/redteam/subjects',
      registered: false,
      permission_level: null,
      func_name: null,
      source_module: null,
    },
  ],
  table_checks: [
    { name: 'lab_devices', exists: true, rows: 1 },
    { name: 'test_subjects', exists: false, rows: null },
  ],
  counts: { endpoints_declared: 2, endpoints_registered: 0, tables_declared: 2, tables_present: 1 },
  can_do: ['1/2 张声明的表存在，且可读到真实行数'],
  cannot_do: ['2 条声明接口未注册，相关按钮/查询不可用', 'test_subjects 表不存在，无法产生对象档案'],
}

const BLUE_MODULE = {
  key: 'bt_assets',
  workspace: 'blueteam' as const,
  group: '资产',
  title: '蓝方资产中心',
  purpose: '资产档案、设备、数据源、检测规则与关联事件',
  declared_status: 'PLANNED' as const,
  status: 'PLANNED' as const,
  status_reason: '声明为未实现',
  status_label: '未实现（仅预留）',
  tables: ['defense_assets'],
  endpoints: ['GET /api/v1/blueteam/assets'],
  pages: [],
  how_to_produce: ['新建 defense_assets 表与迁移', '实现只读列表接口'],
  how_to_use: ['登录蓝方账号，从资产中心进入',
  ],
  blockers: ['defense_assets 表不存在'],
  endpoint_checks: [
    {
      identity: 'GET /api/v1/blueteam/assets',
      method: 'GET',
      path: '/api/v1/blueteam/assets',
      registered: false,
      permission_level: null,
      func_name: null,
      source_module: null,
    },
  ],
  table_checks: [{ name: 'defense_assets', exists: false, rows: null }],
  counts: { endpoints_declared: 1, endpoints_registered: 0, tables_declared: 1, tables_present: 0 },
  can_do: [],
  cannot_do: ['没有对应前端页面', '1 张表不存在，相关数据无法产生'],
}

const CATALOG = {
  viewer_workspaces: ['yeling', 'redteam', 'blueteam', 'observer'],
  viewer_note: '超级管理员视角：可见四个工作台',
  registry: { active_endpoints: 152, endpoint_identity_rule: 'HTTP_METHOD + NORMALIZED_PATH' },
  workspaces: [
    {
      key: 'yeling',
      account: 'yeling',
      title: '夜灵 · 全局控制中心',
      subtitle: '唯一超级管理员：全局配置、权限、审批、数据与审计',
      visible: true,
      module_total: 1,
      verified_total: 1,
      planned_total: 0,
    },
    {
      key: 'redteam',
      account: 'redteam',
      title: '红方工作台',
      subtitle: '项目、程序、测试对象、授权、测试过程、结果与证据',
      visible: true,
      module_total: 1,
      verified_total: 0,
      planned_total: 0,
    },
    {
      key: 'blueteam',
      account: 'blueteam',
      title: '蓝方工作台',
      subtitle: '资产、设备、数据源、告警、事件、策略与响应',
      visible: true,
      module_total: 1,
      verified_total: 0,
      planned_total: 1,
    },
    {
      key: 'observer',
      account: 'observer',
      title: '观察工作台',
      subtitle: '仅按夜灵授权的范围查看，不修改、不审批、不执行',
      visible: true,
      module_total: 0,
      verified_total: 0,
      planned_total: 0,
    },
  ],
  modules: [DEV_MODULE, RED_MODULE, BLUE_MODULE],
  summary: {
    module_total: 3,
    status_counts: { VERIFIED: 1, CLAIM_UNVERIFIED: 1, PLANNED: 1 },
    endpoints_declared: 4,
    endpoints_registered: 1,
    tables_declared: 4,
    tables_present: 2,
  },
  captured_at: '2026-12-25T10:00:00+00:00',
}

const MATRIX = {
  viewer_workspaces: ['yeling', 'redteam', 'blueteam', 'observer'],
  viewer_note: '超级管理员视角：可见四个工作台',
  rows: [
    {
      workspace: 'yeling' as const,
      module_key: 'yl_developer',
      module_title: '开发管理中心',
      module_status: 'IMPLEMENTED' as const,
      method: 'GET',
      path: '/api/v1/developer-center/overview',
      identity: 'GET /api/v1/developer-center/overview',
      registered: true,
      permission_level: 'ADMIN',
      func_name: 'overview',
      source_module: 'backend.api.v1.developer_center',
    },
    {
      workspace: 'blueteam' as const,
      module_key: 'bt_assets',
      module_title: '蓝方资产中心',
      module_status: 'PLANNED' as const,
      method: 'GET',
      path: '/api/v1/blueteam/assets',
      identity: 'GET /api/v1/blueteam/assets',
      registered: false,
      permission_level: null,
      func_name: null,
      source_module: null,
    },
  ],
  summary: {
    rows: 2,
    registered: 1,
    missing: 1,
    registry_active_endpoints: 152,
    note: '只统计本目录声明过的接口',
  },
  captured_at: '2026-12-25T10:00:00+00:00',
}

function mockApi(catalogPayload: unknown = CATALOG) {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/platform/catalog')) return json(catalogPayload)
    if (url.includes('/platform/api-matrix')) return json(MATRIX)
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

describe('平台结构总览（四身份 / 三工作台 / 全局管理中心）', () => {
  it('展示四个工作台、模块总数与现场核对统计，未实现模块明确标为预留', async () => {
    mockApi()
    renderPage(<PlatformHubPage />)

    await waitFor(() => expect(screen.getByText('模块总数')).toBeInTheDocument())
    expect(screen.getAllByText('夜灵 · 全局控制中心').length).toBeGreaterThan(0)
    expect(screen.getAllByText('红方工作台').length).toBeGreaterThan(0)
    expect(screen.getAllByText('蓝方工作台').length).toBeGreaterThan(0)
    expect(screen.getAllByText('观察工作台').length).toBeGreaterThan(0)
    // 声明接口已注册 1/4；表 2/4
    expect(screen.getByText('1/4')).toBeInTheDocument()
    expect(screen.getByText('2/4')).toBeInTheDocument()

    // 默认在夜灵工作台：开发管理中心已核对
    expect(screen.getByText('开发管理中心')).toBeInTheDocument()
    expect(screen.getAllByText('已实现 · 已核对').length).toBeGreaterThan(0)
  })

  it('切到蓝方工作台后，预留模块显示为未实现，并可打开详情看“怎么产生/怎么用”', async () => {
    mockApi()
    renderPage(<PlatformHubPage />)

    await waitFor(() => expect(screen.getByRole('tab', { name: /蓝方工作台/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /蓝方工作台/ }))

    await waitFor(() => expect(screen.getByText('蓝方资产中心')).toBeInTheDocument())
    expect(screen.getAllByText('未实现 · 仅预留').length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: /查看它现在能做什么/ }))

    await waitFor(() => expect(screen.getByText('数据该怎么产生（负责人按这个顺序做）')).toBeInTheDocument())
    expect(screen.getByText('新建 defense_assets 表与迁移')).toBeInTheDocument()
    expect(screen.getByText('页面该怎么用（超管实际操作路径）')).toBeInTheDocument()
    expect(screen.getByText('登录蓝方账号，从资产中心进入')).toBeInTheDocument()
    // 接口与表的核对结果必须可见（未注册 / 不存在）
    expect(screen.getAllByText('未注册').length).toBeGreaterThan(0)
    expect(screen.getByText('不存在')).toBeInTheDocument()
  })

  it('红方模块的声明与核对不一致时标红，并列出阻断项', async () => {
    mockApi()
    renderPage(<PlatformHubPage />)

    await waitFor(() => expect(screen.getByRole('tab', { name: /红方工作台/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /红方工作台/ }))

    await waitFor(() => expect(screen.getByText('测试对象与设备档案')).toBeInTheDocument())
    expect(screen.getAllByText('声明未通过核对').length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: /查看它现在能做什么/ }))
    await waitFor(() => expect(screen.getByText('接口 0/2 未注册；表 1/2 不存在')).toBeInTheDocument())
    expect(screen.getByText('阻断项（为什么不完整）')).toBeInTheDocument()
    expect(screen.getAllByText('test_subjects 表不存在，无法产生对象档案').length).toBeGreaterThan(0)
  })

  it('接口不可用时提示失败并保留重试，不用示例数据填充', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/auth/me')) return json(ADMIN)
        if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
        if (url.includes('/platform/catalog')) return json({ detail: '内部错误' }, 500)
        return json({})
      }),
    )
    renderPage(<PlatformHubPage />)

    await waitFor(() => expect(screen.getByText('平台目录加载失败')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /重\s*试/ })).toBeInTheDocument()
    expect(screen.queryByText('模块总数')).toBeNull()
  })
})

describe('统一 API 表', () => {
  it('逐行展示方法+路径与注册状态，未注册单独标出', async () => {
    mockApi()
    renderPage(<PlatformApiMatrixPage />)

    await waitFor(() => expect(screen.getByText('/api/v1/developer-center/overview')).toBeInTheDocument())
    expect(screen.getByText('/api/v1/blueteam/assets')).toBeInTheDocument()
    expect(screen.getAllByText('已注册').length).toBeGreaterThan(0)
    expect(screen.getAllByText('未注册').length).toBeGreaterThan(0)
    // 汇总卡与口径说明
    expect(screen.getByText('声明接口行数')).toBeInTheDocument()
    expect(screen.getByText('已筛选行数')).toBeInTheDocument()
    expect(screen.getByText('这张表只回答一件事：声明的接口到底存不存在')).toBeInTheDocument()
  })
})

