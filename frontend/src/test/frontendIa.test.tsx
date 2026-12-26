import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import { ALL_NAV_ITEMS, PRIMARY_NAV, findNavByPath } from '../config/navigation'
import { LEGACY_ROUTES } from '../config/legacyRoutes'
import { findPageCapability } from '../config/pageCapabilities'
import { IDENTITIES, identityOfUser } from '../config/identities'
import { BLUETEAM_AREAS } from '../config/blueTeamAreas'
import { CARRIER_STATUS_GROUPS, CARRIER_TYPES, SESSION_STAGES } from '../config/carrier'
import CarrierCenterPage from '../pages/CarrierCenterPage'
import CarrierHtmlPreviewPage from '../pages/CarrierHtmlPreviewPage'
import CarrierRecordsPage from '../pages/CarrierRecordsPage'
import CarrierSessionsPage from '../pages/CarrierSessionsPage'
import BlueTeamAreaPage from '../pages/BlueTeamAreaPage'
import RedteamSoftwareLibraryPage from '../pages/RedteamSoftwareLibraryPage'
import ObserverPage from '../pages/ObserverPage'
import type { BackendUser } from '../types/api'

const ADMIN: BackendUser = {
  id: 'u1',
  username: 'yeling',
  email: 'y@local',
  is_superuser: true,
  is_active: true,
  roles: [],
  role: 'admin',
  display_name: '夜灵',
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const CATEGORIES = [
  {
    key: 'image',
    code: 'I01',
    name: '图片与媒体',
    purpose: '照片、图片、缩略图、视频、音频、媒体元数据',
    sensitivity: 'high',
    sensitivity_label: '高敏',
    capability_status: 'RESERVED',
    capability_status_label: '已预留',
    records_total: 0,
    data_sources: ['lab_devices'],
    field_count: 8,
  },
  {
    key: 'application',
    code: 'I09',
    name: '应用信息',
    purpose: '应用名称、版本、组件、签名、依赖',
    sensitivity: 'medium',
    sensitivity_label: '中敏',
    capability_status: 'NOT_DEVELOPED',
    capability_status_label: '未开发',
    records_total: 0,
    data_sources: [],
    field_count: 8,
  },
]

const INFO_OVERVIEW = {
  categories_total: 2,
  fields_total: 16,
  records_total: 0,
  high_sensitivity: 1,
  by_capability: { RESERVED: 1, NOT_DEVELOPED: 1 },
  categories: CATEGORIES,
  status_taxonomy: { capability: [], result: [] },
  gaps: [],
  generated_at: '2026-12-25T05:00:00',
}

const APP_CATEGORY = {
  key: 'application',
  code: 'I09',
  name: '应用信息',
  purpose: '应用名称、版本、组件、签名、依赖',
  sensitivity: 'medium',
  sensitivity_label: '中敏',
  capability_status: 'NOT_DEVELOPED',
  capability_status_label: '未开发',
  authorization: { basis: 'project_scope', summary: '项目授权范围内', notes: [] },
  retention: { policy: 'metadata_only', days: 30, summary: '只留存元数据' },
  data_sources: [],
  source_tables: [],
  fields: [
    { key: 'app_name', label: '应用名称', type: 'string', note: null },
    { key: 'platform', label: '平台', type: 'enum', note: 'Android / iOS / Windows' },
  ],
  records: [],
  records_total: 0,
  platform_profiles: [
    {
      platform: 'Android',
      label: 'Android 软件包',
      package_types: ['APK', 'AAB'],
      status: 'NOT_BUILT',
      status_label: '未构建',
      fields: [{ key: 'package_name', label: '包名' }],
      note: '没有构建链路',
    },
    {
      platform: 'iOS',
      label: 'iOS 软件包',
      package_types: ['IPA'],
      status: 'NOT_BUILT',
      status_label: '未构建',
      fields: [{ key: 'bundle_id', label: 'Bundle ID' }],
      note: '需要签名证书',
    },
    {
      platform: 'Windows',
      label: 'Windows 程序',
      package_types: ['EXE', 'DLL', 'MSI', 'MSIX'],
      status: 'NOT_BUILT',
      status_label: '未构建',
      fields: [{ key: 'file_version', label: '文件版本' }],
      note: '只有代理源码',
    },
  ],
  gaps: [],
}

function mockApi() {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/redteam/info/capabilities/application')) return json(APP_CATEGORY)
    if (url.includes('/redteam/info/capabilities')) return json(INFO_OVERVIEW)
    if (url.includes('/projects')) return json([{ id: 'p1', campaign_id: 'ACC-1', name: '验收项目', scope: { targets: [] } }])
    if (url.includes('/range/targets')) return json({ total: 1, items: [] })
    if (url.includes('/range/observer-summary'))
      return json({
        sentences: ['当前共登记 1 个靶场目标，其中 1 个最近一次连通检查为可达。'],
        counts: { targets: 1, reachable: 1, checks: 1, projects: 1, defense_log_connected: 0 },
        generated_at: '2026-12-25T05:00:00',
      })
    if (url.includes('/range/overview'))
      return json({
        total: 1,
        active_target: null,
        targets: [],
        recent_checks: [],
        defense_log_connected: 0,
        defense_log_not_connected: 1,
        gaps: [],
      })
    if (url.includes('/redteam/activity-ledger')) return json({ total: 5, items: [], summary: {}, generated_at: '2026-12-25T05:00:00' })
    if (url.includes('/redteam/devices')) return json({ total: 1, items: [] })
    if (url.includes('/evidence')) return json([])
    if (url.includes('/capabilities')) return json([])
    if (url.includes('/attack-tools')) return json([])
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

describe('P2 导航：12 个一级模块与专业研究归位', () => {
  it('12 个一级模块编号、key、路由固定', () => {
    expect(PRIMARY_NAV.map((module) => module.code)).toEqual([
      '01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12',
    ])
    expect(PRIMARY_NAV.map((module) => module.id)).toEqual([
      'ai-overview',
      'models',
      'providers',
      'agents',
      'workflows',
      'capabilities',
      'knowledge',
      'ai-workbench',
      'research',
      'execution',
      'evaluations',
      'system',
    ])
    expect(PRIMARY_NAV.map((module) => module.route)).toEqual([
      '/ai-overview',
      '/models',
      '/providers',
      '/agents',
      '/workflows',
      '/capabilities',
      '/knowledge',
      '/ai-workbench',
      '/research',
      '/execution',
      '/evaluations',
      '/system',
    ])
  })

  it('旧红蓝/靶场页面归入 /research 领域，并通过旧路由映射兼容', () => {
    const research = PRIMARY_NAV.find((module) => module.id === 'research')!
    expect(research.children.map((item) => item.route)).toEqual(
      expect.arrayContaining([
        '/research',
        '/research/red-blue',
        '/research/network-security',
        '/research/vulnerability',
        '/research/reverse-engineering',
        '/research/automation-testing',
        '/research/data-analysis',
        '/research/financial-risk',
        '/research/network-system',
        '/research/custom-projects',
      ]),
    )
    // 信息获取能力旧页迁移到红蓝对抗研究
    const infoCapability = ALL_NAV_ITEMS.find((item) => item.id === 'research-red-blue-info-capabilities')
    expect(infoCapability).toBeUndefined() // 旧页不在二级导航中，但注册表与旧路由映射必须存在
    expect(LEGACY_ROUTES.find((item) => item.from === '/redteam/info-capabilities')?.to).toBe(
      '/research/red-blue/info-capabilities',
    )
    expect(findPageCapability('/research/red-blue/info-capabilities')?.component).toBe('RedteamInfoCapabilityPage')
    // 旧远程靶场页面归入网络与系统分析
    expect(findPageCapability('/research/network-system/range/targets/RNG-AAA111')?.component).toBe('RangeTargetDetailPage')
    expect(findPageCapability('/research/network-system/range')?.component).toBe('RangeOverviewPage')
    // 旧路由不直接出现在新导航中，但重定向到新路由
    expect(findNavByPath('/research/network-system/range/targets/RNG-AAA111')?.route).toBe('/research/network-system')
  })
})

describe('四种身份视图', () => {
  it('身份 → 工作区与首页', () => {
    expect(IDENTITIES.map((item) => item.key)).toEqual(['superadmin', 'redteam', 'blueteam', 'observer'])
    expect(IDENTITIES.find((item) => item.key === 'observer')?.home).toBe('/ai-overview')
    expect(IDENTITIES.find((item) => item.key === 'observer')?.writeAccess).toBe(false)
    expect(IDENTITIES.find((item) => item.key === 'redteam')?.home).toBe('/ai-overview')
  })

  it('后端账号推断身份：超管 / 红方 / 蓝方 / 观察方', () => {
    expect(identityOfUser(ADMIN)).toBe('superadmin')
    expect(identityOfUser({ ...ADMIN, is_superuser: false, role: 'admin' })).toBe('superadmin')
    expect(identityOfUser({ ...ADMIN, is_superuser: false, role: 'operator', roles: ['redteam'] })).toBe('redteam')
    expect(identityOfUser({ ...ADMIN, is_superuser: false, role: 'operator', roles: ['blueteam'] })).toBe('blueteam')
    expect(identityOfUser({ ...ADMIN, is_superuser: false, role: 'observer' })).toBe('observer')
    expect(identityOfUser(null)).toBe('observer')
  })
})

describe('测试载体生成中心', () => {
  it('五步向导走到第 5 步只出结构预览，生成按钮不可用', async () => {
    mockApi()
    renderPage(<CarrierCenterPage />)

    await waitFor(() => expect(screen.getByText('创建流程')).toBeInTheDocument())
    expect(screen.getByText('选择测试目标')).toBeInTheDocument()
    expect(screen.getByText('生成预览信息')).toBeInTheDocument()

    for (let i = 0; i < 4; i += 1) {
      fireEvent.click(screen.getByRole('button', { name: /下一步/ }))
    }

    const generate = await screen.findByRole('button', { name: '生成载体（后端接口未实现）' })
    expect(generate).toBeDisabled()
    expect(screen.getByText('这是结构预览，不是文件')).toBeInTheDocument()
    expect(screen.getAllByText('SHA-256').length).toBeGreaterThan(0)
  })

  it('HTML 载体预览逐项区分六种授权状态', () => {
    mockApi()
    renderPage(<CarrierHtmlPreviewPage />)

    expect(screen.getByText('这是页面效果预览，不是已发布的载体')).toBeInTheDocument()
    expect(screen.getByText('逐项授权结果')).toBeInTheDocument()
    expect(screen.getAllByText('系统权限待处理').length).toBeGreaterThan(0)
    expect(screen.getAllByText('用户已确认').length).toBeGreaterThan(0)
    expect(screen.getByText('状态是结构示例')).toBeInTheDocument()
  })

  it('载体记录：四组状态彼此独立，不会合并成一个状态', () => {
    mockApi()
    renderPage(<CarrierRecordsPage />)

    expect(screen.getByText('四组状态分开设计')).toBeInTheDocument()
    CARRIER_STATUS_GROUPS.forEach((group) => {
      expect(screen.getAllByText(group.label).length).toBeGreaterThan(0)
    })
    expect(screen.getByText('未生成')).toBeInTheDocument()
    expect(screen.getByText('未发布')).toBeInTheDocument()
    expect(screen.getByText('新建载体（接口未实现）')).toBeInTheDocument()
  })

  it('测试会话：五个环节都是未回传，不许拿页面打开时间冒充执行时间', () => {
    mockApi()
    renderPage(<CarrierSessionsPage />)

    expect(screen.getByText('不能用页面打开时间冒充执行时间')).toBeInTheDocument()
    SESSION_STAGES.forEach((stage) => {
      expect(screen.getAllByText(stage.label).length).toBeGreaterThan(0)
    })
    expect(screen.getAllByText(/未回传/).length).toBeGreaterThan(0)
  })
})

describe('跨平台软件档案（I09 子区域）', () => {
  it('三个平台共用一套档案卡片，全部显示未构建', async () => {
    mockApi()
    renderPage(<RedteamSoftwareLibraryPage />)

    await waitFor(() => expect(screen.getByText('软件文件库只有档案结构，没有任何安装包')).toBeInTheDocument())
    expect(screen.getByText('Android 软件包')).toBeInTheDocument()
    expect(screen.getByText('iOS 软件包')).toBeInTheDocument()
    expect(screen.getByText('Windows 程序')).toBeInTheDocument()
    expect(screen.getAllByText('未构建').length).toBeGreaterThanOrEqual(3)
    // 下载与查看档案按钮全部禁用
    screen.getAllByRole('button', { name: /下载文件/ }).forEach((button) => expect(button).toBeDisabled())
  })
})

describe('蓝方页面窗口', () => {
  it('统计位一律显示「—」，并写明业务表不存在', () => {
    mockApi()
    renderPage(<BlueTeamAreaPage area="alerts" />)

    expect(screen.getByText('告警中心')).toBeInTheDocument()
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(4)
    expect(screen.getByText(/业务表尚未建立/)).toBeInTheDocument()
  })

  it('防御验证页：红方有记录、蓝方无数据 → 只能不可判定', async () => {
    mockApi()
    renderPage(<BlueTeamAreaPage area="verification" />)

    await waitFor(() => expect(screen.getAllByText('防御验证报告').length).toBeGreaterThan(0))
    expect(await screen.findByText(/蓝方告警 0 条/)).toBeInTheDocument()
    expect(screen.getAllByText('不可判定').length).toBeGreaterThan(0)
  })
})

describe('观察方：跨工作区只读', () => {
  it('蓝方页签明确写不可判定，不出现已检测', async () => {
    mockApi()
    renderPage(<ObserverPage />)

    await waitFor(() => expect(screen.getByText('观察方工作台')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: '蓝方' }))

    await waitFor(() => expect(screen.getByText('蓝方没有任何可观察的数据')).toBeInTheDocument())
    expect(screen.getAllByText('不可判定').length).toBeGreaterThan(0)
    expect(screen.queryByText('已检测')).toBeNull()
  })
})

describe('载体常量自检', () => {
  it('四种载体类型与四组状态都有明确口径', () => {
    expect(CARRIER_TYPES.map((item) => item.key)).toEqual(['html', 'android', 'ios', 'windows'])
    expect(CARRIER_TYPES.find((item) => item.key === 'html')?.previewReady).toBe(true)
    expect(CARRIER_TYPES.filter((item) => item.buildStatus === 'NOT_BUILT')).toHaveLength(3)
    expect(CARRIER_STATUS_GROUPS.map((group) => group.key)).toEqual(['carrier', 'link', 'consent', 'session'])
    expect(SESSION_STAGES.every((stage) => stage.reached === false)).toBe(true)
  })
})



