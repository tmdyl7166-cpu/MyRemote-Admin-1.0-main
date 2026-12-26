import type { ReactNode } from 'react'
import {
  ApiOutlined,
  AppstoreOutlined,
  BarChartOutlined,
  CodeOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  PartitionOutlined,
  RobotOutlined,
  SettingOutlined,
  ThunderboltOutlined,
  ToolOutlined,
} from '@ant-design/icons'
import {
  PRIMARY_NAV_DATA,
  flattenNavItems,
  secondaryNavItems,
  findModuleById as findModuleDataById,
  secondaryItemsOfModule,
  type NavItemData,
  type NavPermission,
} from './navigationData.ts'
import type { FeatureStatus } from './status.ts'

export type { NavItemData, NavPermission }
export { PRIMARY_NAV_DATA, flattenNavItems, secondaryNavItems, secondaryItemsOfModule }

export interface NavItem extends Omit<NavItemData, 'iconKey' | 'children'> {
  icon: ReactNode
  children: NavItem[]
}

const ICON_MAP: Record<string, ReactNode> = {
  overview: <DashboardOutlined />,
  models: <AppstoreOutlined />,
  providers: <ApiOutlined />,
  agents: <RobotOutlined />,
  workflows: <PartitionOutlined />,
  capabilities: <ToolOutlined />,
  knowledge: <DatabaseOutlined />,
  workbench: <CodeOutlined />,
  research: <ExperimentOutlined />,
  execution: <ThunderboltOutlined />,
  evaluations: <BarChartOutlined />,
  system: <SettingOutlined />,
}

export function iconOf(key?: string): ReactNode {
  if (!key) return <AppstoreOutlined />
  return ICON_MAP[key] ?? <AppstoreOutlined />
}

function hydrate(item: NavItemData): NavItem {
  const { iconKey, children, ...rest } = item
  return {
    ...rest,
    icon: iconOf(iconKey),
    children: (children ?? []).map(hydrate),
  }
}

/** 唯一一级/二级导航树（React 图层，供布局、搜索、面包屑使用） */
export const PRIMARY_NAV: NavItem[] = PRIMARY_NAV_DATA.map(hydrate)

export const ALL_NAV_ITEMS: NavItem[] = PRIMARY_NAV.flatMap((module) => [module, ...module.children])

/** 兼容旧命名：统一导航项（一级 + 二级） */
export const NAV_ITEMS: NavItem[] = ALL_NAV_ITEMS

export function findModuleByKey(key: string): NavItem | undefined {
  return PRIMARY_NAV.find((item) => item.id === key)
}

export function findModuleById(key: string): NavItem | undefined {
  return findModuleByKey(key)
}

export function findNavById(id: string): NavItem | undefined {
  return ALL_NAV_ITEMS.find((item) => item.id === id)
}

export function navItemsOfModule(moduleId: string): NavItem[] {
  return findModuleByKey(moduleId)?.children ?? []
}

function pathMatches(pathname: string, route: string): boolean {
  if (route === '/') return pathname === '/'
  return pathname === route || pathname.startsWith(`${route}/`)
}

/**
 * 给定 pathname 查找最匹配的二级导航项；用于侧栏高亮、面包屑与顶部模块名。
 * 优先精确匹配二级菜单路由；其次按最长前缀回退到所属模块的概览项。
 */
export function findNavByPath(pathname: string): NavItem | undefined {
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  const secondary = PRIMARY_NAV.flatMap((module) => module.children)

  const exact = secondary.find((item) => item.route === normalized)
  if (exact) return exact

  const prefixMatches = secondary
    .filter((item) => pathMatches(normalized, item.route))
    .sort((a, b) => b.route.length - a.route.length)
  if (prefixMatches.length > 0) {
    const best = prefixMatches[0]
    // `/ai-workbench/repositories/:id` 等动态详情页归入模块概览项，而不是误命中前缀二级项
    const module = PRIMARY_NAV.find((m) => m.id === best.parent)
    const exactModuleRoute = module?.route === normalized
    if (exactModuleRoute) return module.children[0] ?? best
    return best
  }

  const module = PRIMARY_NAV.find((m) => pathMatches(normalized, m.route))
  return module?.children[0]
}

export function moduleOfNavItem(item: NavItem | undefined): NavItem | undefined {
  if (!item) return undefined
  if (item.parent === null) return item
  return PRIMARY_NAV.find((module) => module.id === item.parent)
}

/** 根据当前用户是否管理员过滤管理员专属菜单项（前端体验层；后端仍做权威授权） */
export function filterNavForUser(isAdmin: boolean): NavItem[] {
  return PRIMARY_NAV.map((module) => {
    const children = module.children.filter((item) => item.permission !== 'admin' || isAdmin)
    return { ...module, children }
  }).filter((module) => (module.permission !== 'admin' || isAdmin) && module.children.length > 0)
}

export interface BreadcrumbEntry {
  label: string
  route?: string
}

export function buildBreadcrumbs(pathname: string): BreadcrumbEntry[] {
  const item = findNavByPath(pathname)
  if (!item) return []
  const module = moduleOfNavItem(item)
  if (!module) return [{ label: item.label, route: item.route }]
  const list: BreadcrumbEntry[] = [{ label: module.label, route: module.route }]
  if (item.id !== module.id) list.push({ label: item.label, route: item.route })
  return list
}

/** 全局搜索：按模块名/页面名/描述搜索统一导航与页面能力 */
export function searchNavigation(keyword: string, isAdmin: boolean): Array<{
  id: string
  moduleLabel: string
  label: string
  route: string
  feature_status: FeatureStatus
  description: string
}> {
  const kw = keyword.trim().toLowerCase()
  if (!kw) return []
  return PRIMARY_NAV.filter((module) => module.permission !== 'admin' || isAdmin).flatMap((module) =>
    module.children
      .filter((item) => item.permission !== 'admin' || isAdmin)
      .filter((item) =>
        [module.label, module.labelEn, item.label, item.labelEn, item.description, item.route]
          .join(' ')
          .toLowerCase()
          .includes(kw),
      )
      .map((item) => ({
        id: item.id,
        moduleLabel: module.label,
        label: item.label,
        route: item.route,
        feature_status: item.feature_status,
        description: item.description,
      })),
  )
}