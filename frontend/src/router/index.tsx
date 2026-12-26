import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Spin } from 'antd'
import { useAuth } from '../contexts/AuthContext'
import AdminLayout from '../layouts/AdminLayout'

// Phase 1.3：路由页面动态加载，避免所有页面打入首屏单一构建块
const LoginPage = lazy(() => import('../pages/LoginPage'))
const DashboardPage = lazy(() => import('../pages/DashboardPage'))
const ProjectsPage = lazy(() => import('../pages/ProjectsPage'))
const ProjectProfilePage = lazy(() => import('../pages/ProjectProfilePage'))
const TasksPage = lazy(() => import('../pages/TasksPage'))
const EnvironmentsPage = lazy(() => import('../pages/EnvironmentsPage'))
const AttackSimulationPage = lazy(() => import('../pages/AttackSimulationPage'))
const DefenseIntelligencePage = lazy(() => import('../pages/DefenseIntelligencePage'))
const LinkSimulationPage = lazy(() => import('../pages/LinkSimulationPage'))
const VulnerabilityAnalysisPage = lazy(() => import('../pages/VulnerabilityAnalysisPage'))
const ToolRegistryPage = lazy(() => import('../pages/ToolRegistryPage'))
const ToolLifecyclePage = lazy(() => import('../pages/ToolLifecyclePage'))
const FindingsPage = lazy(() => import('../pages/FindingsPage'))
const CapabilityCenterPage = lazy(() => import('../pages/CapabilityCenterPage'))
const TargetAnalysisPage = lazy(() => import('../pages/TargetAnalysisPage'))
const EgressPage = lazy(() => import('../pages/EgressPage'))
const ContentMatchPage = lazy(() => import('../pages/ContentMatchPage'))
const CrawlerPage = lazy(() => import('../pages/CrawlerPage'))
const RedteamDevicesPage = lazy(() => import('../pages/RedteamDevicesPage'))
const AccessControlPage = lazy(() => import('../pages/AccessControlPage'))
const ProjectMembersPage = lazy(() => import('../pages/ProjectMembersPage'))
const EvidenceCenterPage = lazy(() => import('../pages/EvidenceCenterPage'))
const OptimizationCenterPage = lazy(() => import('../pages/OptimizationCenterPage'))
const BlockchainWalletPage = lazy(() => import('../pages/BlockchainWalletPage'))
const PolicyPage = lazy(() => import('../pages/PolicyPage'))
const ReportsPage = lazy(() => import('../pages/ReportsPage'))
const OperationModesPage = lazy(() => import('../pages/OperationModesPage'))
const SettingsPage = lazy(() => import('../pages/SettingsPage'))
const DeveloperCenterPage = lazy(() => import('../pages/DeveloperCenterPage'))
const PlatformHubPage = lazy(() => import('../pages/PlatformHubPage'))
const PlatformApiMatrixPage = lazy(() => import('../pages/PlatformApiMatrixPage'))
const RedteamActivityLedgerPage = lazy(() => import('../pages/RedteamActivityLedgerPage'))
const RedteamInfoCapabilityPage = lazy(() => import('../pages/RedteamInfoCapabilityPage'))
const RedteamInfoCategoryPage = lazy(() => import('../pages/RedteamInfoCategoryPage'))
const RangeOverviewPage = lazy(() => import('../pages/RangeOverviewPage'))
const RangeTargetsPage = lazy(() => import('../pages/RangeTargetsPage'))
const RangeTargetNewPage = lazy(() => import('../pages/RangeTargetNewPage'))
const RangeTargetDetailPage = lazy(() => import('../pages/RangeTargetDetailPage'))
const RangeChecksPage = lazy(() => import('../pages/RangeChecksPage'))
const RangeAuthorizationPage = lazy(() => import('../pages/RangeAuthorizationPage'))
const RangeTestConfigPage = lazy(() => import('../pages/RangeTestConfigPage'))
const RangeTasksPage = lazy(() => import('../pages/RangeTasksPage'))
const RangeResultsPage = lazy(() => import('../pages/RangeResultsPage'))
const RangeEvidencePage = lazy(() => import('../pages/RangeEvidencePage'))
const RangeReportsPage = lazy(() => import('../pages/RangeReportsPage'))
const RangeNodesPage = lazy(() => import('../pages/RangeNodesPage'))
const TaskQueuePage = lazy(() => import('../pages/TaskQueuePage'))
const RangeWorkflowsPage = lazy(() => import('../pages/RangeWorkflowsPage'))
const BlueTeamPage = lazy(() => import('../pages/BlueTeamPage'))
const BlueTeamLogsPage = lazy(() => import('../pages/BlueTeamLogsPage'))
const BlueTeamCorrelationPage = lazy(() => import('../pages/BlueTeamCorrelationPage'))
const BlueTeamAreaPage = lazy(() => import('../pages/BlueTeamAreaPage'))
const ObserverPage = lazy(() => import('../pages/ObserverPage'))
const ControlOverviewPage = lazy(() => import('../pages/ControlOverviewPage'))
const RedteamOverviewPage = lazy(() => import('../pages/RedteamOverviewPage'))
const RedteamSoftwareLibraryPage = lazy(() => import('../pages/RedteamSoftwareLibraryPage'))
const CarrierCenterPage = lazy(() => import('../pages/CarrierCenterPage'))
const CarrierHtmlPreviewPage = lazy(() => import('../pages/CarrierHtmlPreviewPage'))
const CarrierRecordsPage = lazy(() => import('../pages/CarrierRecordsPage'))
const CarrierSessionsPage = lazy(() => import('../pages/CarrierSessionsPage'))

function PageFallback() {
  return (
    <div style={{ minHeight: 240, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 12 }}>
      <Spin />
      <span>正在加载页面…</span>
    </div>
  )
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { session, initializing } = useAuth()
  const location = useLocation()
  if (initializing) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 12 }}>
        <Spin />
        <span>正在校验登录状态…</span>
      </div>
    )
  }
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <>{children}</>
}

export default function AppRoutes() {
  return (
    <Suspense fallback={<PageFallback />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <RequireAuth>
              <AdminLayout />
            </RequireAuth>
          }
        >
          <Route index element={<Navigate to="/control/overview" replace />} />
          <Route path="control/overview" element={<ControlOverviewPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="projects/:id" element={<ProjectProfilePage />} />
          <Route path="tasks" element={<TasksPage />} />
          <Route path="environments" element={<EnvironmentsPage />} />
          <Route path="attack-simulation" element={<AttackSimulationPage />} />
          <Route path="defense-intelligence" element={<DefenseIntelligencePage />} />
          <Route path="link-simulation" element={<LinkSimulationPage />} />
          <Route path="vulnerability" element={<VulnerabilityAnalysisPage />} />
          <Route path="capabilities" element={<CapabilityCenterPage />} />
          <Route path="target-analysis" element={<TargetAnalysisPage />} />
          <Route path="egress" element={<EgressPage />} />
          <Route path="content-match" element={<ContentMatchPage />} />
          <Route path="crawler" element={<CrawlerPage />} />
          <Route path="redteam" element={<RedteamDevicesPage />} />
          <Route path="access-control" element={<AccessControlPage />} />
          <Route path="access-control/members" element={<ProjectMembersPage />} />
          <Route path="tools" element={<ToolRegistryPage />} />
          <Route path="tools/lifecycle" element={<ToolLifecyclePage />} />
          <Route path="findings" element={<FindingsPage />} />
          <Route path="evidence" element={<EvidenceCenterPage />} />
          <Route path="optimization" element={<OptimizationCenterPage />} />
          <Route path="blockchain" element={<BlockchainWalletPage />} />
          <Route path="policy" element={<PolicyPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="operation-modes" element={<OperationModesPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="developer-center" element={<DeveloperCenterPage />} />
          <Route path="platform" element={<PlatformHubPage />} />
          <Route path="platform/api-matrix" element={<PlatformApiMatrixPage />} />
          <Route path="redteam/activity-ledger" element={<RedteamActivityLedgerPage />} />
          <Route path="redteam/overview" element={<RedteamOverviewPage />} />
          <Route path="redteam/info-capabilities" element={<RedteamInfoCapabilityPage />} />
          <Route path="redteam/info-capabilities/:key" element={<RedteamInfoCategoryPage />} />
          <Route path="redteam/software-library" element={<RedteamSoftwareLibraryPage />} />
          {/* 02 红方 测试载体中心（仅界面预览） */}
          <Route path="app-factory" element={<CarrierCenterPage />} />
          <Route path="app-factory/preview/html" element={<CarrierHtmlPreviewPage />} />
          <Route path="app-factory/records" element={<CarrierRecordsPage />} />
          <Route path="app-factory/sessions" element={<CarrierSessionsPage />} />
          {/* 05 远程靶场 */}
          <Route path="range" element={<RangeOverviewPage />} />
          <Route path="range/targets" element={<RangeTargetsPage />} />
          <Route path="range/targets/new" element={<RangeTargetNewPage />} />
          <Route path="range/targets/:ref" element={<RangeTargetDetailPage />} />
          <Route path="range/checks" element={<RangeChecksPage />} />
          <Route path="range/authorization" element={<RangeAuthorizationPage />} />
          <Route path="range/test-config" element={<RangeTestConfigPage />} />
          <Route path="range/tasks" element={<RangeTasksPage />} />
          <Route path="range/results" element={<RangeResultsPage />} />
          <Route path="range/evidence" element={<RangeEvidencePage />} />
          <Route path="range/reports" element={<RangeReportsPage />} />
          <Route path="range/nodes" element={<RangeNodesPage />} />
          <Route path="range/queue" element={<TaskQueuePage />} />
          <Route path="range/workflows" element={<RangeWorkflowsPage />} />
          {/* 03 蓝方防御工作台 */}
          <Route path="blueteam" element={<BlueTeamPage />} />
          <Route path="blueteam/logs" element={<BlueTeamLogsPage />} />
          <Route path="blueteam/correlation" element={<BlueTeamCorrelationPage />} />
          <Route path="blueteam/assets" element={<BlueTeamAreaPage area="assets" />} />
          <Route path="blueteam/monitor" element={<BlueTeamAreaPage area="monitor" />} />
          <Route path="blueteam/alerts" element={<BlueTeamAreaPage area="alerts" />} />
          <Route path="blueteam/incidents" element={<BlueTeamAreaPage area="incidents" />} />
          <Route path="blueteam/rules" element={<BlueTeamAreaPage area="rules" />} />
          <Route path="blueteam/response" element={<BlueTeamAreaPage area="response" />} />
          <Route path="blueteam/verification" element={<BlueTeamAreaPage area="verification" />} />
          {/* 观察方：跨工作区只读视角 */}
          <Route path="observer" element={<ObserverPage />} />
          <Route path="*" element={<Navigate to="/control/overview" replace />} />
        </Route>
        <Route path="*" element={<Navigate to="/control/overview" replace />} />
      </Routes>
    </Suspense>
  )
}
