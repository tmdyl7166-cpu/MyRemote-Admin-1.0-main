// 平台结构目录（四工作台 / 全部模块 / 统一 API 表）接口封装。
// 全部内容由后端现场核对 `api_endpoints` 快照与 sqlite_master 得出，前端不补任何数字。
import { apiRequest } from './http'

export type WorkspaceKey = 'yeling' | 'redteam' | 'blueteam' | 'observer'
export type DeclaredStatus = 'IMPLEMENTED' | 'PARTIAL' | 'INTERFACE_ONLY' | 'PLANNED'
/** 现场核对后的状态：声明与核对不一致时只降级，不升格 */
export type EffectiveStatus = 'VERIFIED' | 'PARTIAL_VERIFIED' | 'CLAIM_UNVERIFIED' | 'PLANNED' | 'PLANNED_EMPTY'

export interface WorkspaceInfo {
  key: WorkspaceKey
  account: string
  title: string
  subtitle: string
  visible: boolean
  module_total: number
  verified_total: number
  planned_total: number
}

export interface EndpointCheck {
  identity: string
  method: string
  path: string
  registered: boolean
  permission_level: string | null
  func_name: string | null
  source_module: string | null
}

export interface TableCheck {
  name: string
  exists: boolean
  rows: number | null
}

export interface PlatformModule {
  key: string
  workspace: WorkspaceKey
  group: string
  title: string
  purpose: string
  declared_status: DeclaredStatus
  status: EffectiveStatus
  status_reason: string
  status_label: string
  tables: string[]
  endpoints: string[]
  pages: string[]
  how_to_produce: string[]
  how_to_use: string[]
  blockers: string[]
  endpoint_checks: EndpointCheck[]
  table_checks: TableCheck[]
  counts: {
    endpoints_declared: number
    endpoints_registered: number
    tables_declared: number
    tables_present: number
  }
  can_do: string[]
  cannot_do: string[]
}

export interface PlatformCatalog {
  viewer_workspaces: WorkspaceKey[]
  viewer_note: string
  registry: { active_endpoints: number; endpoint_identity_rule: string }
  workspaces: WorkspaceInfo[]
  modules: PlatformModule[]
  summary: {
    module_total: number
    status_counts: Record<string, number>
    endpoints_declared: number
    endpoints_registered: number
    tables_declared: number
    tables_present: number
  }
  captured_at: string
}

export interface ApiMatrixRow {
  workspace: WorkspaceKey
  module_key: string
  module_title: string
  module_status: DeclaredStatus
  method: string
  path: string
  identity: string
  registered: boolean
  permission_level: string | null
  func_name: string | null
  source_module: string | null
}

export interface ApiMatrix {
  viewer_workspaces: WorkspaceKey[]
  viewer_note: string
  rows: ApiMatrixRow[]
  summary: {
    rows: number
    registered: number
    missing: number
    registry_active_endpoints: number
    note: string
  }
  captured_at: string
}

export function getPlatformCatalog(): Promise<PlatformCatalog> {
  return apiRequest<PlatformCatalog>('/platform/catalog', { timeoutMs: 30000 })
}

export function getPlatformApiMatrix(): Promise<ApiMatrix> {
  return apiRequest<ApiMatrix>('/platform/api-matrix', { timeoutMs: 30000 })
}
