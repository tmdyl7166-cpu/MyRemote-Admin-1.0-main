import { lazy, Suspense, type ComponentType, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { Spin } from 'antd'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import AdminLayout from '../layouts/AdminLayout'
import { PermissionDeniedPage } from '../components/PageStates'
import {
  PROTECTED_PAGE_CAPABILITIES,
  type PageCapability,
} from '../config/pageCapabilities'
import {
  LEGACY_ROUTES,
  buildLegacyTarget,
  withPreservedSearch,
  type LegacyRouteMapping,
} from '../config/legacyRoutes'

// 所有页面按需动态加载；路由由页面能力注册表自动生成，避免“路由存在但未登记”。
type PageComponent = ComponentType<{ area?: string }>
const pageModules = import.meta.glob('../pages/*.tsx')
const lazyPages: Record<string, PageComponent> = {}
Object.entries(pageModules).forEach(([filePath, loader]) => {
  const name = filePath.split('/').pop()?.replace(/\.tsx$/, '')
  if (name) lazyPages[name] = lazy(loader as () => Promise<{ default: PageComponent }>)
})

const LoginPage = lazy(() => import('../pages/LoginPage'))
const PlannedModulePage = lazy(() => import('../components/PlannedModulePage'))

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
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}${location.hash}` }} />
  }
  return <>{children}</>
}

function renderPageElement(page: PageCapability) {
  if (page.component === 'PlannedModulePage') {
    return <PlannedModulePage />
  }
  const Component = lazyPages[page.component] ?? PlannedModulePage
  if (page.component === 'BlueTeamAreaPage') {
    const area = page.route.split('/').filter(Boolean).pop() ?? ''
    return <Component area={area} />
  }
  return <Component />
}

/** 管理员专属页面：前端体验层拦截；后端仍执行原 Admin/RBAC 鉴权 */
function PageRouteGate({ page }: { page: PageCapability }) {
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)
  if ((page.adminOnly || page.permission === 'admin') && !admin) {
    return <PermissionDeniedPage pageTitle={page.title} />
  }
  return <>{renderPageElement(page)}</>
}

/** 旧路由兼容重定向：保留查询参数、hash 与项目上下文，不产生循环 */
function LegacyRedirect({ mapping }: { mapping: LegacyRouteMapping }) {
  const location = useLocation()
  const params = useParams()
  const target = buildLegacyTarget(mapping, { ...params })
  const to = withPreservedSearch(target, location.search, location.hash)
  return <Navigate replace to={to} />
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
          <Route index element={<Navigate to="/ai-overview" replace />} />
          {PROTECTED_PAGE_CAPABILITIES.map((page) => (
            <Route
              key={page.id}
              path={page.route.replace(/^\//, '')}
              element={<PageRouteGate page={page} />}
            />
          ))}
          {LEGACY_ROUTES.map((mapping) => (
            <Route
              key={`legacy:${mapping.from}`}
              path={mapping.from.replace(/^\//, '')}
              element={<LegacyRedirect mapping={mapping} />}
            />
          ))}
          <Route path="*" element={<Navigate to="/ai-overview" replace />} />
        </Route>
        <Route path="*" element={<Navigate to="/ai-overview" replace />} />
      </Routes>
    </Suspense>
  )
}