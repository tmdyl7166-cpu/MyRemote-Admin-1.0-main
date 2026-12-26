/**
 * P2 旧路由兼容映射（唯一来源）
 *
 * 所有 P0 基线中的受保护旧路由均保留可访问：
 * - 绝大多数旧路由显式重定向到新信息架构中的等价页面，保留查询参数与 hash；
 * - 少量旧路径与新路径语义一致（如 /capabilities 复用为工具与能力中心总览），
 *   作为兼容保留路径记录在 RETAINED_LEGACY_PATHS，并保留其对应的真实功能入口。
 *
 * 约束：重定向目标必须是 pageCapabilities.ts 中登记的新路由；不允许目标再次落入
 * LEGACY_ROUTES.from，避免重定向循环。项目上下文由 ProjectContext + localStorage 持久化，
 * 重定向不会清除项目选择；查询参数（如 ?project= / ?tab=）原样保留。
 */

export interface LegacyRouteMapping {
  from: string
  to: string
  /** 旧页面组件名（来自 P0 前端路由清单，便于审计对照） */
  component: string
  note?: string
}

export const LEGACY_ROUTES: LegacyRouteMapping[] = [
  // 01 AI 系统总览
  { from: '/control/overview', to: '/ai-overview', component: 'ControlOverviewPage', note: '旧工作区总览收敛为平台总览；旧组件保留在 /ai-overview/workspace-overview' },
  { from: '/dashboard', to: '/ai-overview/project-dashboard', component: 'DashboardPage', note: '旧项目运营仪表盘保留为隐藏兼容页面' },

  // 08 AI 开发工作台 / 12 系统管理中心：项目
  { from: '/projects', to: '/system/projects', component: 'ProjectsPage' },
  { from: '/projects/:id', to: '/ai-workbench/repositories/:id', component: 'ProjectProfilePage', note: '项目源码画像归入 AI 开发工作台 · 仓库分析' },

  // 10 执行与实验环境
  { from: '/tasks', to: '/execution/tasks', component: 'TasksPage' },
  { from: '/environments', to: '/execution/environments', component: 'EnvironmentsPage' },
  { from: '/range/nodes', to: '/execution/nodes', component: 'RangeNodesPage' },
  { from: '/range/queue', to: '/execution/queue', component: 'TaskQueuePage' },
  { from: '/range/workflows', to: '/workflows', component: 'RangeWorkflowsPage' },
  { from: '/evidence', to: '/execution/evidence', component: 'EvidenceCenterPage' },
  { from: '/reports', to: '/execution/reports', component: 'ReportsPage' },

  // 06 工具与能力中心（旧 /capabilities 复用为新模块总览，能力目录迁移到 /capabilities/catalog）
  { from: '/tools', to: '/capabilities/registry', component: 'ToolRegistryPage' },
  { from: '/tools/lifecycle', to: '/capabilities/lifecycle', component: 'ToolLifecyclePage' },

  // 09 专业研究能力 · 红蓝对抗研究
  { from: '/redteam', to: '/research/red-blue/devices', component: 'RedteamDevicesPage' },
  { from: '/redteam/overview', to: '/research/red-blue/overview', component: 'RedteamOverviewPage' },
  { from: '/redteam/activity-ledger', to: '/research/red-blue/activity-ledger', component: 'RedteamActivityLedgerPage' },
  { from: '/redteam/info-capabilities', to: '/research/red-blue/info-capabilities', component: 'RedteamInfoCapabilityPage' },
  { from: '/redteam/info-capabilities/:key', to: '/research/red-blue/info-capabilities/:key', component: 'RedteamInfoCategoryPage' },
  { from: '/redteam/software-library', to: '/research/red-blue/software-library', component: 'RedteamSoftwareLibraryPage' },
  { from: '/blueteam', to: '/research/red-blue/blueteam', component: 'BlueTeamPage' },
  { from: '/blueteam/logs', to: '/research/red-blue/blueteam/logs', component: 'BlueTeamLogsPage' },
  { from: '/blueteam/correlation', to: '/research/red-blue/blueteam/correlation', component: 'BlueTeamCorrelationPage' },
  { from: '/blueteam/assets', to: '/research/red-blue/blueteam/assets', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/monitor', to: '/research/red-blue/blueteam/monitor', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/alerts', to: '/research/red-blue/blueteam/alerts', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/incidents', to: '/research/red-blue/blueteam/incidents', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/rules', to: '/research/red-blue/blueteam/rules', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/response', to: '/research/red-blue/blueteam/response', component: 'BlueTeamAreaPage' },
  { from: '/blueteam/verification', to: '/research/red-blue/blueteam/verification', component: 'BlueTeamAreaPage' },
  { from: '/observer', to: '/research/red-blue/observer', component: 'ObserverPage' },
  { from: '/operation-modes', to: '/research/red-blue/operation-modes', component: 'OperationModesPage' },
  { from: '/app-factory', to: '/research/red-blue/carriers', component: 'CarrierCenterPage' },
  { from: '/app-factory/preview/html', to: '/research/red-blue/carriers/preview/html', component: 'CarrierHtmlPreviewPage' },
  { from: '/app-factory/records', to: '/research/red-blue/carriers/records', component: 'CarrierRecordsPage' },
  { from: '/app-factory/sessions', to: '/research/red-blue/carriers/sessions', component: 'CarrierSessionsPage' },

  // 09 专业研究能力 · 网络安全研究
  { from: '/attack-simulation', to: '/research/network-security/attack-simulation', component: 'AttackSimulationPage' },
  { from: '/defense-intelligence', to: '/research/network-security/defense-intelligence', component: 'DefenseIntelligencePage' },
  { from: '/link-simulation', to: '/research/network-security/link-simulation', component: 'LinkSimulationPage' },
  { from: '/egress', to: '/research/network-security/egress', component: 'EgressPage' },
  { from: '/content-match', to: '/research/network-security/content-match', component: 'ContentMatchPage' },

  // 09 专业研究能力 · 漏洞分析与修复验证
  { from: '/vulnerability', to: '/research/vulnerability/analysis', component: 'VulnerabilityAnalysisPage' },
  { from: '/findings', to: '/research/vulnerability/findings', component: 'FindingsPage' },

  // 09 专业研究能力 · 自动化测试 / 金融风控
  { from: '/optimization', to: '/research/automation-testing/optimization', component: 'OptimizationCenterPage' },
  { from: '/blockchain', to: '/research/financial-risk/blockchain', component: 'BlockchainWalletPage' },

  // 09 专业研究能力 · 网络与系统分析（旧远程靶场）
  { from: '/target-analysis', to: '/research/network-system/target-analysis', component: 'TargetAnalysisPage' },
  { from: '/crawler', to: '/research/network-system/crawler', component: 'CrawlerPage' },
  { from: '/range', to: '/research/network-system/range', component: 'RangeOverviewPage' },
  { from: '/range/targets', to: '/research/network-system/range/targets', component: 'RangeTargetsPage' },
  { from: '/range/targets/new', to: '/research/network-system/range/targets/new', component: 'RangeTargetNewPage' },
  { from: '/range/targets/:ref', to: '/research/network-system/range/targets/:ref', component: 'RangeTargetDetailPage' },
  { from: '/range/checks', to: '/research/network-system/range/checks', component: 'RangeChecksPage' },
  { from: '/range/authorization', to: '/research/network-system/range/authorization', component: 'RangeAuthorizationPage' },
  { from: '/range/test-config', to: '/research/network-system/range/test-config', component: 'RangeTestConfigPage' },
  { from: '/range/tasks', to: '/research/network-system/range/tasks', component: 'RangeTasksPage' },
  { from: '/range/results', to: '/research/network-system/range/results', component: 'RangeResultsPage' },
  { from: '/range/evidence', to: '/research/network-system/range/evidence', component: 'RangeEvidencePage' },
  { from: '/range/reports', to: '/research/network-system/range/reports', component: 'RangeReportsPage' },

  // 12 系统管理中心
  { from: '/access-control', to: '/system/users', component: 'AccessControlPage' },
  { from: '/access-control/members', to: '/system/project-members', component: 'ProjectMembersPage' },
  { from: '/settings', to: '/system/settings', component: 'SettingsPage' },
  { from: '/policy', to: '/system/security-policy', component: 'PolicyPage' },
  { from: '/developer-center', to: '/system/developer-center', component: 'DeveloperCenterPage' },
  { from: '/platform', to: '/system/platform', component: 'PlatformHubPage' },
  { from: '/platform/api-matrix', to: '/system/api-matrix', component: 'PlatformApiMatrixPage' },
]

/**
 * 旧路径与新一级入口同形而复用（不产生重定向循环）：
 * /capabilities 旧页面为 CapabilityCenterPage；P2 中 /capabilities 作为工具与能力中心总览，
 * 原能力中心真实功能完整迁移至 /capabilities/catalog，旧路径仍可访问模块入口。
 */
export const RETAINED_LEGACY_PATHS: Array<{ path: string; component: string; newRoute: string; note: string }> = [
  {
    path: '/capabilities',
    component: 'CapabilityCenterPage',
    newRoute: '/capabilities/catalog',
    note: '旧路径复用为工具与能力中心总览；原能力中心真实功能迁移到 /capabilities/catalog，无循环重定向。',
  },
]

export const PUBLIC_PATHS = ['/login']

/** 将带 :param 的目标模板替换为真实参数；用于旧路由兼容重定向 */
export function buildLegacyTarget(
  mapping: Pick<LegacyRouteMapping, 'from' | 'to'>,
  params: Record<string, string | undefined>,
): string {
  return mapping.to.replace(/:([A-Za-z0-9_]+)/g, (_match, key: string) => {
    const value = params[key]
    return value === undefined ? '' : encodeURIComponent(value)
  })
}

/** 保留必要查询参数与 hash，且不丢失项目上下文（项目选择持久化在 ProjectContext） */
export function withPreservedSearch(to: string, search: string, hash: string): string {
  return `${to}${search || ''}${hash || ''}`
}