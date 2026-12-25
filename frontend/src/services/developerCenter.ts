// 开发管理中心（P1）只读接口封装。全部数据来自后端数据库真实记录，不含任何假数据。
import { apiRequest } from './http'

export interface CenterRegistry {
  endpoint_total: number
  unique_paths: number
  removed_total: number
  by_method: Record<string, number>
  by_module: Array<{ module: string; count: number }>
  by_auth: Record<string, number>
  unknown_auth: number
  without_frontend: number
  last_snapshot_at: string | null
  recently_added: Array<{ endpoint_identity: string; path: string; module: string; auth_kind: string; first_seen_at: string | null }>
  recently_removed: Array<{ endpoint_identity: string; path: string; module: string; updated_at: string | null }>
}

export interface CenterCallsSummary {
  recent_24h: number
  errors_24h: number
  avg_duration_ms_24h: number
  slow_24h: number
  slow_threshold_ms: number
  total: number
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
  endpoint_identity: string
  method: string
  path: string
  normalized_path: string
  module: string | null
  file_path: string | null
  func_name: string | null
  summary: string | null
  auth_kind: string
  permission_source: string
  has_frontend_page: boolean | null
  status: string
  first_seen_at: string | null
  last_seen_at: string | null
}

export interface EndpointDetail extends EndpointRow {
  tags: string[]
  calls: { total: number; last_24h: number }
  note: string
}

export interface CallRow {
  call_id: string
  correlation_id: string
  method: string
  path: string
  status_code: number
  ok: boolean
  duration_ms: number
  actor_id: string | null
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
  action: string
  target_type: string
  target_ref: string | null
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  result: string
  risk: string
  correlation_id: string | null
  created_at: string | null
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
  status?: string
  q?: string
  limit?: number
  offset?: number
}): Promise<Paged<EndpointRow>> {
  return apiRequest<Paged<EndpointRow>>(
    `/developer-center/endpoints${qs({
      method: params.method,
      module: params.module,
      auth_kind: params.authKind,
      status: params.status,
      q: params.q,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

export function getDeveloperEndpoint(identity: string): Promise<EndpointDetail> {
  return apiRequest<EndpointDetail>(`/developer-center/endpoints/${encodeURIComponent(identity)}`)
}

export function listDeveloperCalls(params: {
  method?: string
  onlyErrors?: boolean
  path?: string
  limit?: number
  offset?: number
}): Promise<Paged<CallRow> & { privacy_note: string }> {
  return apiRequest<Paged<CallRow> & { privacy_note: string }>(
    `/developer-center/calls${qs({
      method: params.method,
      only_errors: params.onlyErrors ? 'true' : undefined,
      path: params.path,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}

export function listDeveloperAudit(params: {
  action?: string
  result?: string
  limit?: number
  offset?: number
}): Promise<Paged<AuditRow> & { retention_note: string }> {
  return apiRequest<Paged<AuditRow> & { retention_note: string }>(
    `/developer-center/audit${qs({
      action: params.action,
      result: params.result,
      limit: params.limit,
      offset: params.offset,
    })}`,
  )
}
