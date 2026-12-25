// 开发管理中心（P1）接口封装。全部数据来自后端数据库真实记录，不含任何假数据。
// 边界：只有查询 + 受控「重新扫描」；不存在 Provider 管理 / 工具执行 / 部署操作等按钮式调用。
import { apiRequest } from './http'

export interface CenterRegistry {
  endpoint_total: number
  unique_paths: number
  module_total: number
  active_total: number
  inactive_total: number
  removed_total: number
  by_method: Record<string, number>
  by_module: Array<{ module: string; count: number }>
  by_auth: Record<string, number>
  by_permission_level: Record<string, number>
  unknown_auth: number
  without_frontend: number
  last_snapshot_at: string | null
  request_index_size: number
  scan_running: boolean
  recently_added: Array<{
    endpoint_identity: string
    path: string
    module: string | null
    auth_kind: string
    permission_level: string
    first_seen_at: string | null
  }>
  recently_removed: Array<{
    endpoint_identity: string
    path: string
    module: string | null
    updated_at: string | null
  }>
}

export interface CenterCallsSummary {
  recent_24h: number
  errors_24h: number
  avg_duration_ms_24h: number
  slow_24h: number
  slow_threshold_ms: number
  health_24h: number
  total: number
  by_actor_type: Record<string, number>
  linked_to_endpoint_24h: number
  note: string
}

export interface CenterAuditSummary {
  recent_24h: number
  total: number
  last: Array<{
    audit_id: string
    action: string
    target_type: string
    target_ref: string | null
    actor_name: string | null
    actor_type: string
    result: string
    risk: string
    created_at: string | null
  }>
}

export interface CenterOverview {
  generated_at: string
  registry: CenterRegistry
  calls: CenterCallsSummary
  audit: CenterAuditSummary
  observability: {
    call_writes_enabled: boolean
    call_write_failures: number
    audit_write_failures: number
    note: string
  }
  capabilities: { implemented: string[]; not_implemented: string[]; note: string }
}

export interface EndpointRow {
  id: number
  endpoint_identity: string
  method: string
  path: string
  normalized_path: string
  module: string | null
  file_path: string | null
  func_name: string | null
  summary: string | null
  auth_kind: string
  auth_type: string | null
  permission_level: string
  permission_source: string
  discovery_source: string | null
  has_frontend_page: boolean | null
  status: string
  is_active: boolean
  first_seen_at: string | null
  last_seen_at: string | null
}

export interface EndpointDetail extends EndpointRow {
  tags: string[]
  metadata: Record<string, unknown> | null
  calls: { total: number; last_24h: number; errors: number; avg_duration_ms: number }
  note: string
}

export interface ModuleRow {
  module: string
  endpoint_total: number
  unique_paths: number
  by_method: Record<string, number>
  by_permission_level: Record<string, number>
}

export interface CallRow {
  call_id: string
  correlation_id: string
  endpoint_identity: string | null
  endpoint_id: number | null
  method: string
  path: string
  route_class: string | null
  status_code: number
  ok: boolean
  success: boolean
  duration_ms: number
  actor_id: string | null
  actor_type: string | null
  client_ip: string | null
  req_bytes: number | null
  resp_bytes: number | null
  error_type: string | null
  created_at: string | null
}

export interface AuditRow {
  audit_id: string
  actor_id: string | null
  actor_name: string | null
  actor_type: string
  action: string
  target_type: string
  target_ref: string | null
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  result: string
  risk: string
  source_ip: string | null
  correlation_id: string | null
  created_at: string | null
}

export interface ScanResult {
  ok: boolean
  source: string
  duration_ms: number
  scanned_at?: string
  discovered?: number
  unique_identities?: number
  unique_paths?: number
  inserted?: number
  updated?: number
  refreshed?: number
  changed?: number
  removed?: number
  active?: number
  error?: string
}

export interface Paged<T> {
  total: number
  limit: number
  offset: number
  items: T[]
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const parts = Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== '')
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
  return parts.length ? `?${parts.join('&')}` : ''
}

export function getDeveloperCenterOverview(): Promise<CenterOverview> {
  return apiRequest<CenterOverview>('/developer-center/overview')
}

export function listDeveloperEndpoints(params: {
  method?: string
  module?: string
  authKind?: string
  permissionLevel?: string
  status?: string
  q?: string
  orderBy?: string
  order?: string
  limit?: number
  offset?: number
}): Promise<Paged<EndpointRow> & { note: string }> {
  return apiRequest<Paged<EndpointRow> & { note: string }>(
    `/developer-center/endpoints${qs({
      method: params.method,
      module: params.module,
      auth_kind: params.authKind,
      permission_level: params.permissionLevel,
      status: params.status,
      q: params.q,
      order_by: params.orderBy,
      order: params.order,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

export function getDeveloperEndpoint(identity: string): Promise<EndpointDetail> {
  return apiRequest<EndpointDetail>(`/developer-center/endpoints/${encodeURIComponent(identity)}`)
}

export function listDeveloperModules(includeInactive = false): Promise<{
  total_modules: number
  include_inactive: boolean
  items: ModuleRow[]
  note: string
}> {
  return apiRequest(`/developer-center/modules${qs({ include_inactive: includeInactive })}`)
}

export function scanDeveloperEndpoints(): Promise<ScanResult> {
  return apiRequest<ScanResult>('/developer-center/endpoints/scan', { method: 'POST' })
}

export function listDeveloperCalls(params: {
  method?: string
  onlyErrors?: boolean
  path?: string
  routeClass?: string
  actorType?: string
  limit?: number
  offset?: number
}): Promise<Paged<CallRow> & { privacy_note: string; queue: Record<string, number> }> {
  return apiRequest<Paged<CallRow> & { privacy_note: string; queue: Record<string, number> }>(
    `/developer-center/calls${qs({
      method: params.method,
      only_errors: params.onlyErrors ? 'true' : undefined,
      path: params.path,
      route_class: params.routeClass,
      actor_type: params.actorType,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

export function listDeveloperAudit(params: {
  action?: string
  result?: string
  actorType?: string
  limit?: number
  offset?: number
}): Promise<Paged<AuditRow> & { retention_note: string; write_failures: number }> {
  return apiRequest<Paged<AuditRow> & { retention_note: string; write_failures: number }>(
    `/developer-center/audit${qs({
      action: params.action,
      result: params.result,
      actor_type: params.actorType,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

/** GET /developer-center/project/overview —— 单项目业务监控计数（需项目读权限 + 项目成员关系） */
export interface ProjectMonitorOverview {
  generated_at: string
  campaign_id: string
  scope: string
  counts: Record<string, number>
  recent_events: Array<Record<string, unknown>>
  recent_audits: Array<Record<string, unknown>>
  data_sources: Record<string, string>
  not_available: string[]
  note: string
}

export function getDeveloperProjectOverview(campaignId: string): Promise<ProjectMonitorOverview> {
  return apiRequest<ProjectMonitorOverview>(
    `/developer-center/project/overview?campaign_id=${encodeURIComponent(campaignId)}`,
  )
}
