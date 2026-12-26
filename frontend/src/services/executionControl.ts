import { apiRequest } from './http'

/**
 * 执行控制（TASK-EXECUTION-004 / 迁移 0035）
 *
 * 与 backend/api/v1/executions.py 字段对齐：取消走真实后端取消链路
 * （权限 + 项目隔离 + 持久化取消请求 + 终止受监督进程），预算数字来自后端台账，
 * 前端不做任何本地推断，也不缓存终态。
 */

export type ExecutionTargetKind = 'task' | 'tool_run' | 'workflow_run'
export type CancelRequestStatus = 'PENDING' | 'APPLIED' | 'FAILED' | 'SUPERSEDED' | string

export interface CancelRequestRecord {
  request_ref: string
  target_kind: string
  target_ref: string
  project_id: string | null
  status: CancelRequestStatus
  reason: string | null
  requested_by: string | null
  actor_name: string | null
  requested_at: string
  applied_at: string | null
  effective: boolean
  detail: Record<string, unknown>
}

export interface CancelResult {
  target_kind: string
  target_ref: string
  request: CancelRequestRecord
  /** 取消后目标对象的后端状态（CANCELLED / RUNNING / SUCCEEDED …），不是前端猜的 */
  status: string
  /** 是否真的让目标停下（无受监督进程时 backend 会如实给 false） */
  effective: boolean
  /** 重复取消幂等回放 */
  replay: boolean
  detail: string
}

export interface ExecutionProcessRecord {
  process_ref: string
  target_kind: string
  target_ref: string
  project_id: string | null
  pid: number | null
  parent_pid: number | null
  job_name: string | null
  command_key: string | null
  argv: string[]
  state: string
  kill_reason: string | null
  tree_killed: boolean
  child_pids: number[]
  exit_code: number | null
  stdout_bytes?: number | null
  stderr_bytes?: number | null
  started_at: string | null
  deadline_at: string | null
  exited_at: string | null
  elapsed_ms: number | null
  detail?: Record<string, unknown>
}

export interface ExecutionEventRecord {
  event_ref: string
  event_type: string
  project_id: string | null
  workflow_ref: string | null
  run_ref: string | null
  node_ref: string | null
  execution_ref: string | null
  actor_id: string | null
  actor_name: string | null
  detail: Record<string, unknown>
  created_at: string
}

export interface BudgetMetric {
  limit: number | null
  used: number
  reserved: number
  remaining: number | null
}

export interface BudgetRecord {
  budget_ref: string
  level: 'node' | 'run' | 'project' | string
  scope: string
  project_id: string | null
  limits: Record<string, number>
  enabled: boolean
  window_seconds: number
  window_start: string | null
  metrics: Record<string, BudgetMetric>
  runs_started: number
  active_runs: number
  exhausted_at: string | null
  exhausted_reason: string | null
}

export const BUDGET_METRIC_META: Record<string, { label: string; unit: string }> = {
  runtime_ms: { label: '执行时间', unit: 'ms' },
  output_bytes: { label: '输出量', unit: 'B' },
  operations: { label: '操作/请求次数', unit: '次' },
  concurrent_runs: { label: '并发运行', unit: '个' },
}

export const BUDGET_LEVEL_META: Record<string, { label: string; hint: string }> = {
  node: { label: '节点预算', hint: '约束单个工作流节点的时长、输出量与操作次数' },
  run: { label: '单次运行预算', hint: '约束一次任务/工作流的累计消耗与节点数' },
  project: { label: '项目预算', hint: '约束项目在统计窗口内的并发、累计时长与操作配额' },
}

/** 取消任务 / 工具运行 / 工作流运行：POST /api/v1/executions/cancel */
export function cancelExecution(payload: {
  target_kind: ExecutionTargetKind
  target_ref: string
  reason?: string
}): Promise<CancelResult> {
  return apiRequest<CancelResult>('/executions/cancel', { method: 'POST', body: payload })
}

/** 取消请求记录（取消过程留痕）：GET /api/v1/executions/cancel-requests */
export function listCancelRequests(
  params: { target_kind?: string; status?: string; limit?: number } = {},
): Promise<{ total: number; items: CancelRequestRecord[] }> {
  const search = new URLSearchParams()
  if (params.target_kind) search.set('target_kind', params.target_kind)
  if (params.status) search.set('status', params.status)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest(`/executions/cancel-requests${text ? `?${text}` : ''}`)
}

/** 执行事件（cancel/timeout/budget/process）：GET /api/v1/executions/events */
export function listExecutionEvents(
  params: { event_type?: string; run_ref?: string; limit?: number } = {},
): Promise<{ total: number; items: ExecutionEventRecord[] }> {
  const search = new URLSearchParams()
  if (params.event_type) search.set('event_type', params.event_type)
  if (params.run_ref) search.set('run_ref', params.run_ref)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest(`/executions/events${text ? `?${text}` : ''}`)
}

/** 受监督进程台账（PID / 父子树 / 终止原因）：GET /api/v1/executions/processes */
export function listExecutionProcesses(
  params: { target_ref?: string; limit?: number } = {},
): Promise<{ total: number; items: ExecutionProcessRecord[]; live: number }> {
  const search = new URLSearchParams()
  if (params.target_ref) search.set('target_ref', params.target_ref)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest(`/executions/processes${text ? `?${text}` : ''}`)
}

/** 三级预算台账：GET /api/v1/executions/budgets */
export function listBudgets(
  params: { project_id?: string; run_ref?: string } = {},
): Promise<{ total: number; items: BudgetRecord[]; hard_caps: Record<string, number> }> {
  const search = new URLSearchParams()
  if (params.project_id) search.set('project_id', params.project_id)
  if (params.run_ref) search.set('run_ref', params.run_ref)
  const text = search.toString()
  return apiRequest(`/executions/budgets${text ? `?${text}` : ''}`)
}

/** 预算配置（管理员；超硬顶会被后端夹紧）：PUT /api/v1/executions/budgets */
export function upsertBudget(payload: {
  scope_kind: 'node' | 'run' | 'project'
  scope_ref: string
  limits: Record<string, number>
  project_id?: string | null
  window_seconds?: number
  enabled?: boolean
  note?: string | null
}): Promise<BudgetRecord> {
  return apiRequest<BudgetRecord>('/executions/budgets', { method: 'PUT', body: payload })
}

/** 剩余额度百分比（仅用于进度条，不做任何判断依据） */
export function budgetPercent(metric: BudgetMetric | undefined): number {
  if (!metric || !metric.limit) return 0
  const used = (metric.used || 0) + (metric.reserved || 0)
  return Math.max(0, Math.min(100, Math.round((used / metric.limit) * 100)))
}

/** 预算是否已耗尽（后端 remaining=0 或存在 exhausted_at） */
export function budgetExhausted(record: BudgetRecord, metricKey: string): boolean {
  if (record.exhausted_at) return true
  const metric = record.metrics?.[metricKey]
  return Boolean(metric && metric.limit !== null && metric.remaining === 0)
}
