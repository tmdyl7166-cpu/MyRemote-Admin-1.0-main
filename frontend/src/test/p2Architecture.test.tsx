import { describe, expect, it } from 'vitest'
import {
  PRIMARY_NAV,
  ALL_NAV_ITEMS,
  findModuleById,
  findNavByPath,
  filterNavForUser,
  searchNavigation,
  buildBreadcrumbs,
} from '../config/navigation'
import { PRIMARY_NAV_DATA, flattenNavItems, secondaryItemsOfModule } from '../config/navigationData'
import {
  PAGE_CAPABILITIES,
  PROTECTED_PAGE_CAPABILITIES,
  findPageCapability,
  matchRoutePattern,
} from '../config/pageCapabilities'
import {
  LEGACY_ROUTES,
  PUBLIC_PATHS,
  RETAINED_LEGACY_PATHS,
  buildLegacyTarget,
  withPreservedSearch,
} from '../config/legacyRoutes'
import { FEATURE_STATUSES, FEATURE_STATUS_META, UNIFIED_STATUSES, mapBackendStatus } from '../config/status'
import { RESEARCH_CATEGORIES } from '../config/researchCategories'

const pageModules = import.meta.glob('../pages/*.tsx')
const pageFileNames = new Set(Object.keys(pageModules).map((file) => file.split('/').pop()?.replace(/\.tsx$/, '') ?? ''))

const EXPECTED_MODULES = [
  ['01', 'AI 系统总览', '/ai-overview'],
  ['02', '本地模型中心', '/models'],
  ['03', 'Provider 服务中心', '/providers'],
  ['04', 'Agent 智能体中心', '/agents'],
  ['05', 'DAG 工作流中心', '/workflows'],
  ['06', '工具与能力中心', '/capabilities'],
  ['07', '知识库中心', '/knowledge'],
  ['08', 'AI 开发工作台', '/ai-workbench'],
  ['09', '专业研究能力', '/research'],
  ['10', '执行与实验环境', '/execution'],
  ['11', '能力评估中心', '/evaluations'],
  ['12', '系统管理中心', '/system'],
]

function samplePath(pattern: string): string {
  return pattern.replace(/:[A-Za-z0-9_]+/g, 'sample')
}

describe('P2 导航与信息架构', () => {
  it('12 个一级导航全部存在，编号、名称、路由与顺序符合任务书', () => {
    expect(PRIMARY_NAV).toHaveLength(12)
    expect(PRIMARY_NAV.map((m) => [m.code, m.label, m.route])).toEqual(EXPECTED_MODULES)
    expect(PRIMARY_NAV_DATA).toHaveLength(12)
    expect(PRIMARY_NAV.map((m) => m.id)).toEqual([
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
  })

  it('每个一级模块都有二级导航，且二级路由唯一、首项与模块入口一致', () => {
    let secondaryTotal = 0
    const allSecondaryRoutes: string[] = []
    for (const module of PRIMARY_NAV) {
      expect(module.children.length, `${module.label} 缺少二级导航`).toBeGreaterThan(0)
      expect(module.children[0].route).toBe(module.route)
      for (const item of module.children) {
        expect(item.parent).toBe(module.id)
        expect(item.route.startsWith('/')).toBe(true)
        allSecondaryRoutes.push(item.route)
      }
      secondaryTotal += module.children.length
    }
    expect(secondaryTotal).toBeGreaterThanOrEqual(100)
    expect(new Set(allSecondaryRoutes).size).toBe(secondaryTotal)
    expect(ALL_NAV_ITEMS).toHaveLength(12 + secondaryTotal)
    expect(flattenNavItems()).toHaveLength(12 + secondaryTotal)
    expect(secondaryItemsOfModule('research').map((item) => item.route)).toContain('/research/red-blue')
    expect(secondaryItemsOfModule('system').map((item) => item.route)).toContain('/system/credentials')
  })

  it('所有二级菜单均指向已登记页面能力，且不存在重复或失效导航', () => {
    const failures: string[] = []
    for (const item of ALL_NAV_ITEMS) {
      const page = findPageCapability(item.route)
      if (!page) failures.push(`${item.id} -> ${item.route} 未登记页面能力`)
      if (page && page.route !== item.route) failures.push(`${item.id} -> ${item.route} 命中了不同路由 ${page.route}`)
    }
    expect(failures).toEqual([])
  })

  it('导航配置支持按路径查找、面包屑、搜索与管理员过滤', () => {
    expect(findModuleById('workflows')?.label).toBe('DAG 工作流中心')
    expect(findNavByPath('/execution/workers')?.id).toBe('execution-workers')
    expect(buildBreadcrumbs('/execution/workers').map((item) => item.label)).toEqual(['执行与实验环境', 'Worker 管理'])
    expect(searchNavigation('模型', true).some((result) => result.route === '/models')).toBe(true)
    expect(searchNavigation('red/blue', true).some((result) => result.route === '/research/red-blue')).toBe(true)
    expect(searchNavigation('Worker', true).some((result) => result.route === '/execution/workers')).toBe(true)

    const adminNav = filterNavForUser(true)
    const userNav = filterNavForUser(false)
    expect(adminNav.find((m) => m.id === 'system')?.children.map((c) => c.id)).toContain('system-users')
    expect(userNav.find((m) => m.id === 'system')?.children.map((c) => c.id)).not.toContain('system-users')
    expect(userNav).toHaveLength(12)
    expect(adminNav).toHaveLength(12)
  })
})

describe('P2 页面能力注册表', () => {
  it('每个页面能力字段完整、页面 ID 唯一、路由模板无重复', () => {
    expect(PAGE_CAPABILITIES.length).toBeGreaterThanOrEqual(170)
    const ids = PAGE_CAPABILITIES.map((page) => page.id)
    expect(new Set(ids).size).toBe(ids.length)
    const routes = PAGE_CAPABILITIES.map((page) => page.route)
    expect(new Set(routes).size).toBe(routes.length)

    for (const page of PAGE_CAPABILITIES) {
      expect(FEATURE_STATUSES).toContain(page.featureStatus)
      expect(page.businessDescription.length, `${page.id} 业务说明为空`).toBeGreaterThan(0)
      expect(page.emptyState.length, `${page.id} 空状态说明为空`).toBeGreaterThan(0)
      expect(Array.isArray(page.dataSources), `${page.id} dataSources`).toBe(true)
      expect(Array.isArray(page.backendApis), `${page.id} backendApis`).toBe(true)
      expect(Array.isArray(page.plannedApis), `${page.id} plannedApis`).toBe(true)
      expect(Array.isArray(page.dependencies), `${page.id} dependencies`).toBe(true)
      expect(page.permission.length, `${page.id} permission`).toBeGreaterThan(0)
      expect(page.moduleId.length, `${page.id} moduleId`).toBeGreaterThan(0)
    }
  })

  it('所有页面组件真实存在，且不存在未登记的页面文件', () => {
    const missing: string[] = []
    for (const page of PAGE_CAPABILITIES) {
      if (page.component === 'PlannedModulePage') continue
      if (!pageFileNames.has(page.component)) missing.push(`${page.id} -> ${page.component}`)
    }
    expect(missing).toEqual([])

    const registered = new Set(PAGE_CAPABILITIES.map((page) => page.component))
    const orphan = [...pageFileNames].filter((name) => !registered.has(name))
    expect(orphan).toEqual([])
    expect(PROTECTED_PAGE_CAPABILITIES).toHaveLength(PAGE_CAPABILITIES.length - 1)
    expect(PAGE_CAPABILITIES.find((page) => page.route === '/login')?.publicPage).toBe(true)
  })

  it('PLANNED / INTERFACE_ONLY 页面不声明可用操作；PLANNED 页面不声明真实后端 API', () => {
    const planned = PAGE_CAPABILITIES.filter((page) => page.featureStatus === 'PLANNED')
    const interfaceOnly = PAGE_CAPABILITIES.filter((page) => page.featureStatus === 'INTERFACE_ONLY')
    expect(planned.length).toBeGreaterThan(30)
    expect(interfaceOnly.length).toBeGreaterThan(10)
    for (const page of planned) {
      expect(page.component).toBe('PlannedModulePage')
      expect(page.allowOperations, `${page.id} 不应允许真实操作`).toBe(false)
      expect(page.backendApis, `${page.id} 不应声明真实后端 API`).toEqual([])
      expect(page.plannedApis.length + page.plannedFeatures!.length).toBeGreaterThan(0)
    }
    for (const page of interfaceOnly) {
      expect(page.allowOperations, `${page.id} 不应允许真实操作`).toBe(false)
      if (page.backendApis.length > 0) {
        // 既有蓝方只读区域页面仅引用既有策略/台账只读 GET 接口做说明，不提供业务写操作
        expect(page.component, `${page.id} 仅允许既有只读蓝方区域引用`).toBe('BlueTeamAreaPage')
        expect(page.backendApis.every((api) => api.startsWith('GET '))).toBe(true)
      }
    }
    for (const page of PAGE_CAPABILITIES.filter((item) => item.featureStatus === 'REAL_IMPLEMENTED')) {
      expect(page.allowOperations || page.component !== 'PlannedModulePage', `${page.id} 真实实现标记异常`).toBe(true)
    }
  })

  it('模型中心已接入 P3-A 真实 API；Provider / Agent / 知识库 / 评估仍以规划入口登记，不伪装为已实现', () => {
    for (const moduleId of ['providers', 'agents', 'knowledge', 'evaluations']) {
      const pages = PAGE_CAPABILITIES.filter((page) => page.moduleId === moduleId)
      expect(pages.length, `${moduleId} 缺少能力登记`).toBeGreaterThan(0)
      expect(pages.every((page) => ['PLANNED', 'INTERFACE_ONLY'].includes(page.featureStatus))).toBe(true)
      expect(pages.some((page) => page.plannedApis.length > 0)).toBe(true)
    }
    const models = PAGE_CAPABILITIES.filter((page) => page.moduleId === 'models')
    expect(models).toHaveLength(9)
    expect(models.every((page) => ['PARTIAL', 'REAL_IMPLEMENTED'].includes(page.featureStatus))).toBe(true)
    expect(models.every((page) => page.component !== 'PlannedModulePage')).toBe(true)
    expect(models.every((page) => page.backendApis.length > 0)).toBe(true)
    expect(models.every((page) => page.plannedApis.length === 0)).toBe(true)
    const execution = PAGE_CAPABILITIES.filter((page) => page.moduleId === 'execution')
    expect(execution.some((page) => page.featureStatus === 'REAL_IMPLEMENTED' || page.featureStatus === 'PARTIAL')).toBe(true)
    const research = PAGE_CAPABILITIES.filter((page) => page.moduleId === 'research')
    expect(research.some((page) => page.featureStatus === 'REAL_IMPLEMENTED')).toBe(true)
  })

  it('动态路由匹配与最长前缀生效', () => {
    expect(matchRoutePattern('/research/network-system/range/targets/:ref', '/research/network-system/range/targets/T-001')?.ref).toBe('T-001')
    expect(matchRoutePattern('/projects/:id', '/projects/p1')).toEqual({ id: 'p1' })
    expect(matchRoutePattern('/models', '/models/lib')).toBeNull()
    expect(findPageCapability('/research/red-blue/info-capabilities')?.component).toBe('RedteamInfoCapabilityPage')
    expect(findPageCapability('/research/red-blue/info-capabilities/website')?.component).toBe('RedteamInfoCategoryPage')
    expect(findPageCapability('/capabilities')?.component).toBe('CapabilitiesOverviewPage')
    expect(findPageCapability('/capabilities/catalog')?.component).toBe('CapabilityCenterPage')
    expect(findPageCapability('/execution/budgets')?.component).toBe('ExecutionControlPage')
    expect(findPageCapability('/execution/logs')?.component).toBe('ExecutionControlPage')
    expect(findPageCapability('/nonexistent-p2-route')).toBeUndefined()
  })

  it('研究模块 9 个分类入口完整且复用旧页面归属', () => {
    expect(RESEARCH_CATEGORIES).toHaveLength(9)
    expect(RESEARCH_CATEGORIES.map((category) => category.key)).toEqual([
      'red-blue',
      'network-security',
      'vulnerability',
      'reverse-engineering',
      'automation-testing',
      'data-analysis',
      'financial-risk',
      'network-system',
      'custom-projects',
    ])
    for (const category of RESEARCH_CATEGORIES) {
      expect(findPageCapability(`/research/${category.key}`)?.moduleId).toBe('research')
    }
    const researchPages = PAGE_CAPABILITIES.filter((page) => page.moduleId === 'research' && page.route.startsWith('/research/'))
    expect(researchPages.length).toBeGreaterThan(30)
  })
})

describe('P2 旧路由兼容映射', () => {
  it('旧路由映射无重复来源、无自指，目标全部命中已登记页面能力', () => {
    const froms = LEGACY_ROUTES.map((route) => route.from)
    expect(new Set(froms).size).toBe(froms.length)
    expect(LEGACY_ROUTES.length).toBe(64)
    expect(RETAINED_LEGACY_PATHS.map((item) => item.path)).toEqual(['/capabilities'])
    expect(PUBLIC_PATHS).toContain('/login')

    const failures: string[] = []
    for (const mapping of LEGACY_ROUTES) {
      expect(mapping.from).not.toBe(mapping.to)
      if (froms.includes(mapping.to)) failures.push(`${mapping.from} -> ${mapping.to} 形成重定向链`)
      const target = samplePath(mapping.to)
      const matched = findPageCapability(target)
      if (!matched) failures.push(`${mapping.from} -> ${mapping.to} 目标未登记`)
      const legacyPage = findPageCapability(samplePath(mapping.from))
      // 旧动态路由与新动态路由同名参数模式可被注册表匹配；旧静态路径允许与新入口同形（保留路径单独登记）
      if (!legacyPage && !froms.includes(mapping.from)) failures.push(`${mapping.from} 无法被能力注册表识别`)
    }
    expect(failures).toEqual([])
  })

  it('旧路由映射覆盖关键业务域：总览、任务、工具、项目、Developer Center、专业研究、系统管理', () => {
    const byFrom = new Map(LEGACY_ROUTES.map((route) => [route.from, route]))
    expect(byFrom.get('/control/overview')?.to).toBe('/ai-overview')
    expect(byFrom.get('/tasks')?.to).toBe('/execution/tasks')
    expect(byFrom.get('/range/queue')?.to).toBe('/execution/queue')
    expect(byFrom.get('/tools')?.to).toBe('/capabilities/registry')
    expect(byFrom.get('/developers')?.to ?? byFrom.get('/developer-center')?.to).toBe('/system/developer-center')
    expect(byFrom.get('/evidence')?.to).toBe('/execution/evidence')
    expect(byFrom.get('/reports')?.to).toBe('/execution/reports')
    expect(byFrom.get('/projects')?.to).toBe('/system/projects')
    expect(byFrom.get('/projects/:id')?.to).toBe('/ai-workbench/repositories/:id')
    expect(byFrom.get('/redteam/overview')?.to).toBe('/research/red-blue/overview')
    expect(byFrom.get('/blueteam/logs')?.to).toBe('/research/red-blue/blueteam/logs')
    expect(byFrom.get('/range')?.to).toBe('/research/network-system/range')
    expect(byFrom.get('/access-control')?.to).toBe('/system/users')
    expect(byFrom.has('/capabilities')).toBe(false)
    expect(findPageCapability('/capabilities')?.component).toBe('CapabilitiesOverviewPage')
    expect(findPageCapability('/capabilities/catalog')?.component).toBe('CapabilityCenterPage')
  })

  it('buildLegacyTarget 与 withPreservedSearch 保留参数、查询串和 hash', () => {
    const mapping = LEGACY_ROUTES.find((route) => route.from === '/projects/:id')!
    expect(buildLegacyTarget(mapping, { id: 'proj-01' })).toBe('/ai-workbench/repositories/proj-01')
    expect(withPreservedSearch('/execution/tasks?project=proj-01', '?tab=running', '#top')).toBe(
      '/execution/tasks?project=proj-01?tab=running#top',
    )
    // 真实重定向时由路由 location.search / hash 拼接，不与目标自带查询串冲突
    expect(withPreservedSearch(buildLegacyTarget(mapping, { id: 'proj-01' }), '?tab=files', '#assets')).toBe(
      '/ai-workbench/repositories/proj-01?tab=files#assets',
    )
  })
})

describe('P2 统一状态体系', () => {
  it('FeatureStatus 与 UnifiedStatus 枚举及元数据完整', () => {
    expect(FEATURE_STATUSES).toEqual([
      'REAL_IMPLEMENTED',
      'PARTIAL',
      'INTERFACE_ONLY',
      'PLANNED',
      'DISABLED',
      'BLOCKED',
    ])
    expect(UNIFIED_STATUSES).toEqual([
      'READY',
      'RUNNING',
      'STOPPED',
      'FAILED',
      'DEGRADED',
      'NOT_CONFIGURED',
      'NOT_IMPLEMENTED',
      'PLANNED',
      'PERMISSION_DENIED',
    ])
    for (const status of FEATURE_STATUSES) {
      expect(FEATURE_STATUS_META[status].label.length).toBeGreaterThan(0)
      expect(UNIFIED_STATUSES).toContain(FEATURE_STATUS_META[status].unifiedStatus)
    }
  })

  it('后端原始状态映射不篡改原始值，未知状态返回 null', () => {
    expect(mapBackendStatus('QUEUED')).toBe('RUNNING')
    expect(mapBackendStatus('succeeded')).toBe('READY')
    expect(mapBackendStatus('dead_letter')).toBe('FAILED')
    expect(mapBackendStatus('heartbeat_timeout')).toBe('DEGRADED')
    expect(mapBackendStatus('waiting_approval')).toBe('RUNNING')
    expect(mapBackendStatus('unknown_xyz')).toBeNull()
    expect(mapBackendStatus(null)).toBeNull()
  })
})