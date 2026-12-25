import { apiRequest } from './http'

/** 工具能力生命周期的六个阶段（顺序固定，与后端 backend/services/tool_lifecycle.py 对齐）。 */
export type LifecycleStageName =
  | 'registration'
  | 'installation'
  | 'adaptation'
  | 'compatibility'
  | 'authorization'
  | 'execution'

export interface LifecycleStage {
  stage: LifecycleStageName
  label: string
  status: string
  passed: boolean
  detail: string
  evidence: Record<string, unknown>
}

export interface ToolLifecycleContext {
  environment_id: string
  target_id: string | null
}

export interface ToolLifecycle {
  tool_key: string
  name: string
  source: 'external' | 'builtin'
  group_key?: string
  group_label?: string
  exec_mode?: string
  tool_id?: string
  category?: string
  enabled?: boolean
  execution_status?: string
  registry_status?: string
  adapter_version?: string | null
  stages: LifecycleStage[]
  ready_for_execution: boolean
  blocked_at: LifecycleStageName | null
  blocker: string | null
  evaluated_at: string
  context?: ToolLifecycleContext | null
}

export interface ToolLifecycleCounts {
  total: number
  external: number
  builtin: number
  registered: number
  installed: number
  adapter_ready: number
  ready_for_execution: number
  waiting_for_context: number
}

export interface ToolLifecycleListResponse {
  total: number
  counts: ToolLifecycleCounts
  items: ToolLifecycle[]
  evaluated_at: string
}

/** 全量工具生命周期（不带环境/目标上下文：阶段 4/5 为 NOT_EVALUATED）：GET /api/v1/tools/lifecycle */
export function listToolLifecycle(): Promise<ToolLifecycleListResponse> {
  return apiRequest<ToolLifecycleListResponse>('/tools/lifecycle')
}

/** 单个工具生命周期，可带环境/目标上下文评估阶段 4/5：GET /api/v1/tools/lifecycle/{tool_key} */
export function getToolLifecycle(
  toolKey: string,
  params: { environment_id?: string; target_id?: string } = {},
): Promise<ToolLifecycle> {
  const search = new URLSearchParams()
  if (params.environment_id) search.set('environment_id', params.environment_id)
  if (params.target_id) search.set('target_id', params.target_id)
  const text = search.toString()
  return apiRequest<ToolLifecycle>(
    `/tools/lifecycle/${encodeURIComponent(toolKey)}${text ? `?${text}` : ''}`,
  )
}

/** 健康检查记录（与后端 backend/services/tool_health.py 的 check_to_dict 对齐）。 */
export interface ToolHealthCheck {
  check_ref: string
  tool_key: string
  tool_source: string
  check_type: 'manual' | 'api' | 'scheduled' | string
  installation_status: string | null
  version: string | null
  path: string | null
  probe_command: string | null
  adapter_status: string | null
  compatible: boolean | null
  ready: boolean
  blocked_at: LifecycleStageName | null
  detail: string | null
  changes: Record<string, { from: string | null; to: string | null }>
  duration_ms: number | null
  actor_name: string | null
  created_at: string
}

export interface ToolHealthSummary {
  checks_total: number
  tools_checked: number
  installed: number
  missing: string[]
  adapter_missing: string[]
  version_changes: Array<{ tool_key: string; from: string | null; to: string | null; at: string | null }>
  last_checked_at: string | null
}

export interface ToolHealthHistory {
  total: number
  items: ToolHealthCheck[]
  latest: Record<string, ToolHealthCheck>
  summary: ToolHealthSummary
}

/** 健康检查历史与每工具最近状态：GET /api/v1/tools/health-checks */
export function listToolHealthChecks(
  params: { tool_key?: string; limit?: number } = {},
): Promise<ToolHealthHistory> {
  const search = new URLSearchParams()
  if (params.tool_key) search.set('tool_key', params.tool_key)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<ToolHealthHistory>(`/tools/health-checks${text ? `?${text}` : ''}`)
}

/** 触发一次真实健康检查（需 tool.manage）：POST /api/v1/tools/health-checks */
export function runToolHealthCheck(
  toolKey?: string,
  checkType: 'manual' | 'api' | 'scheduled' = 'manual',
): Promise<{ total: number; checks: ToolHealthCheck[]; summary: ToolHealthSummary }> {
  return apiRequest('/tools/health-checks', {
    method: 'POST',
    body: { tool_key: toolKey ?? null, check_type: checkType },
  })
}