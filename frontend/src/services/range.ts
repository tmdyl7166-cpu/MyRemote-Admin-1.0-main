// 远程靶场管理接口封装（/api/v1/range/*）。
// 只做登记、真实连通检查与授权判定；前端不补数字、不写死结论。
import { apiRequest } from './http'

export type RangeTargetType =
  | 'virtual_machine'
  | 'website'
  | 'domain'
  | 'ip'
  | 'api'
  | 'multi_device'
  | 'multi_node'

export type ConnectionStatus = 'UNCHECKED' | 'REACHABLE' | 'UNREACHABLE' | 'DEGRADED'
export type DefenseLogStatus = 'NOT_CONNECTED' | 'CONNECTED' | 'PARTIAL' | 'ERROR'

export interface StageResult {
  ok?: boolean | null
  skipped?: string
  error?: string
  duration_ms?: number
  host?: string
  port?: number
  addresses?: string[]
  is_ip_literal?: boolean
  status_code?: number
  reason?: string
  server?: string | null
  content_type?: string | null
  body_bytes_sampled?: number
  subject?: string | null
  issuer?: string | null
  not_after?: string | null
  tls_version?: string | null
}

export interface RangeCheck {
  check_ref: string
  status: ConnectionStatus
  dns: StageResult
  tcp: StageResult
  tls: StageResult
  http: StageResult
  duration_ms: number
  error: string | null
  created_at: string
  created_by?: string | null
  target_ref?: string | null
}

export interface AuthorizationScope {
  status?: string | null
  reference?: string | null
  authorized_by?: string | null
  expires_at?: string | null
  targets: string[]
  allowed_tests: string[]
  allowed_windows: string[]
  notes?: string | null
}

export interface RangeTarget {
  target_ref: string
  name: string
  project_id: string | null
  target_type: RangeTargetType | string
  target_type_label: string
  address: string
  port: number
  environment_note: string | null
  owner: string | null
  expires_at: string | null
  connection_mode: string | null
  connection_status: ConnectionStatus
  connection_status_label: string
  defense_log_status: DefenseLogStatus
  defense_log_status_label: string
  is_active: boolean
  last_checked_at: string | null
  created_at: string | null
  updated_at: string | null
  authorization_scope: AuthorizationScope
  latest_check: RangeCheck | null
}

export interface RangeTargetDetail extends RangeTarget {
  checks: RangeCheck[]
}

export interface RangeOverview {
  total: number
  active_target: RangeTarget | null
  by_type: Record<string, number>
  by_type_label: Record<string, number>
  by_connection_status: Record<string, number>
  by_connection_status_label: Record<string, number>
  defense_log_connected: number
  defense_log_not_connected: number
  targets: RangeTarget[]
  recent_checks: RangeCheck[]
  gaps: string[]
  note: string
  generated_at: string
}

export interface RangeAuthorizeResult {
  target_ref: string
  host: string
  target_level: 'IN_SCOPE' | 'OUT_OF_SCOPE' | 'NO_SCOPE'
  target_scope_targets: string[]
  target_scope_status: string | null
  project_authorization: Record<string, unknown>
  policy_decision: 'AUTO_APPROVE' | 'MANUAL_REVIEW' | 'DENY'
  policy_reason: string
  matched_rules: string[]
  conclusion: string
  note: string
  writes_performed: boolean
  generated_at: string
}

export interface ObserverSummary {
  sentences: string[]
  counts: {
    targets: number
    reachable: number
    checks: number
    projects: number
    defense_log_connected: number
  }
  generated_at: string
}

export interface RangeTargetInput {
  name: string
  address: string
  target_type: string
  project_id?: string | null
  environment_note?: string | null
  owner?: string | null
  expires_at?: string | null
  connection_mode?: string | null
  authorization_scope?: Record<string, unknown> | null
}

export function getRangeOverview(): Promise<RangeOverview> {
  return apiRequest<RangeOverview>('/range/overview', { timeoutMs: 20000 })
}

export function listRangeTargets(params: { target_type?: string; connection_status?: string; project_id?: string } = {}): Promise<{
  total: number
  items: RangeTarget[]
}> {
  const query = Object.entries(params)
    .filter(([, value]) => Boolean(value))
    .map(([key, value]) => `${key}=${encodeURIComponent(String(value))}`)
    .join('&')
  return apiRequest(`/range/targets${query ? `?${query}` : ''}`, { timeoutMs: 20000 })
}

export function createRangeTarget(body: RangeTargetInput): Promise<RangeTarget> {
  return apiRequest<RangeTarget>('/range/targets', { method: 'POST', body, timeoutMs: 20000 })
}

export function getRangeTarget(targetRef: string): Promise<RangeTargetDetail> {
  return apiRequest<RangeTargetDetail>(`/range/targets/${targetRef}`, { timeoutMs: 20000 })
}

export function updateRangeTarget(targetRef: string, body: Record<string, unknown>): Promise<RangeTarget> {
  return apiRequest<RangeTarget>(`/range/targets/${targetRef}`, { method: 'PATCH', body, timeoutMs: 20000 })
}

export function activateRangeTarget(targetRef: string): Promise<RangeTarget> {
  return apiRequest<RangeTarget>(`/range/targets/${targetRef}/activate`, { method: 'POST', timeoutMs: 20000 })
}

export function checkRangeTarget(targetRef: string): Promise<{ check: RangeCheck; target: RangeTarget }> {
  return apiRequest(`/range/targets/${targetRef}/check`, { method: 'POST', timeoutMs: 60000 })
}

export function listRangeChecks(targetRef: string, limit = 20): Promise<{ items: RangeCheck[] }> {
  return apiRequest(`/range/targets/${targetRef}/checks?limit=${limit}`, { timeoutMs: 20000 })
}

export function authorizeRangeTarget(targetRef: string, dataCategories?: string[]): Promise<RangeAuthorizeResult> {
  return apiRequest<RangeAuthorizeResult>(`/range/targets/${targetRef}/authorize`, {
    method: 'POST',
    body: { data_categories: dataCategories ?? null },
    timeoutMs: 20000,
  })
}

export function getObserverSummary(): Promise<ObserverSummary> {
  return apiRequest<ObserverSummary>('/range/observer-summary', { timeoutMs: 20000 })
}

// 目标类型与状态的展示口径（与后端 TARGET_TYPES / CONNECTION_STATUS 对齐）
export const TARGET_TYPE_OPTIONS: { value: RangeTargetType; label: string; hint: string }[] = [
  { value: 'website', label: 'Web 网站', hint: '登记到页面的 URL，检查会请求首页或指定路径' },
  { value: 'domain', label: '域名', hint: '只登记域名时按 https 443 处理' },
  { value: 'ip', label: 'IP 地址', hint: '登记 IP 或 IP:端口，按 http 处理' },
  { value: 'virtual_machine', label: '虚拟机', hint: '虚拟机上的服务地址，授权范围按机器登记' },
  { value: 'api', label: 'API 测试目标', hint: '授权范围内的接口地址，不做越权探测' },
  { value: 'multi_device', label: '多设备靶场', hint: '一组设备组成的环境，需要逐台登记范围' },
  { value: 'multi_node', label: '多节点靶场', hint: '多节点集群环境，连接检查按入口节点' },
]

export const CONNECTION_STATUS_COLOR: Record<string, string> = {
  REACHABLE: 'success',
  DEGRADED: 'warning',
  UNREACHABLE: 'error',
  UNCHECKED: 'default',
}

export const DEFENSE_LOG_COLOR: Record<string, string> = {
  CONNECTED: 'success',
  PARTIAL: 'warning',
  ERROR: 'error',
  NOT_CONNECTED: 'default',
}
