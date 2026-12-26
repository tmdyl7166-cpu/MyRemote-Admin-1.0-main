import { apiRequest } from './http'

/**
 * 工具 15 态状态机与真实执行记录（TASK-TOOL-001 / 迁移 0033）
 *
 * 与后端 backend/services/tool_state.py、backend/services/tool_run.py 对齐：
 * 状态与合法动作由后端给出，前端只渲染，不自行拼状态。
 */

export type LifecycleState =
  | 'DRAFT'
  | 'REGISTERED'
  | 'CONFIG_REQUIRED'
  | 'INSTALL_PENDING'
  | 'INSTALLING'
  | 'INSTALLED'
  | 'HEALTH_CHECKING'
  | 'READY'
  | 'DEGRADED'
  | 'DISABLED'
  | 'UPDATE_PENDING'
  | 'UPDATING'
  | 'FAILED'
  | 'REMOVING'
  | 'REMOVED'

export interface ToolStateEvent {
  event_ref: string
  action: string
  from_state: string | null
  to_state: string | null
  result: 'ok' | 'rejected' | 'failed' | string
  actor_name: string | null
  reason: string | null
  error: string | null
  created_at: string
}

export interface ToolStatePayload {
  tool_key: string
  name: string
  lifecycle_state: LifecycleState | string
  state_label: string
  state_changed_at: string | null
  state_changed_by: string | null
  enabled: boolean
  executable: boolean
  installed_version: string | null
  install_method: string | null
  platforms: string[]
  dependencies: string[]
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  timeout_seconds: number | null
  resource_budget: Record<string, unknown>
  required_capabilities: string[]
  health_check_method: string | null
  artifact_hash: string | null
  last_error: string | null
  allowed_actions: Array<{ action: string; to_state: string; label: string }>
  events: ToolStateEvent[]
}

export interface StateMachineDefinition {
  states: Array<{ state: string; label: string; executable?: boolean }>
  edges: Array<{ action: string; from_state: string; to_state: string; label: string; system_only?: boolean }>
  executable_states: string[]
  system_actions: string[]
}

export interface ToolRunArtifact {
  /** 后端落盘文件名（evidence-NN.bin），integrity 复算按它定位 */
  file?: string
  filename?: string
  /** 绝对路径：用户可直接到磁盘核对 */
  path?: string
  sha256?: string
  sha256_on_disk?: string
  bytes?: number
  data_type?: string
  source?: string
}

export interface ToolRun {
  run_ref: string
  tool_key: string
  tool_version: string | null
  status: 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'BLOCKED' | string
  state_at_start: string | null
  project_id: string | null
  environment_id: string | null
  target_id: string | null
  params: Record<string, unknown>
  command: string[]
  exit_code: number | null
  duration_ms: number | null
  error: string | null
  artifacts: ToolRunArtifact[]
  started_at: string | null
  finished_at: string | null
  created_at: string
  requested_by: string | null
  result?: Record<string, unknown> | null
  raw_stdout?: string | null
  integrity?: { total: number; verified: number; failed: number; items?: Array<Record<string, unknown>> }
}

export interface ToolRunList {
  total: number
  items: ToolRun[]
}

/** 15 态状态机定义：GET /api/v1/tools/state-machine */
export function getStateMachine(): Promise<StateMachineDefinition> {
  return apiRequest<StateMachineDefinition>('/tools/state-machine')
}

/** 单个工具的当前状态 + 迁移账本 + 合法动作：GET /api/v1/tools/{tool_key}/state */
export function getToolState(toolKey: string): Promise<ToolStatePayload> {
  return apiRequest<ToolStatePayload>(`/tools/${encodeURIComponent(toolKey)}/state`)
}

/** 提交一次状态迁移（需 tool.manage）：POST /api/v1/tools/{tool_key}/state
 *
 * 后端真实返回是 `{ tool_key, event, state }`：`state` 是迁移后的完整状态载荷，
 * `event` 是这次迁移写进账本的那一行。前端不得假设状态字段在顶层。
 */
export function postToolState(
  toolKey: string,
  action: string,
  reason?: string,
): Promise<{ tool_key: string; event: ToolStateEvent; state: ToolStatePayload }> {
  return apiRequest(`/tools/${encodeURIComponent(toolKey)}/state`, {
    method: 'POST',
    body: { action, reason: reason ?? null },
  })
}

/** 执行记录列表（需 tool.read，按项目作用域收口）：GET /api/v1/tools/runs */
export function listToolRuns(params: { tool_key?: string; limit?: number } = {}): Promise<ToolRunList> {
  const search = new URLSearchParams()
  if (params.tool_key) search.set('tool_key', params.tool_key)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<ToolRunList>(`/tools/runs${text ? `?${text}` : ''}`)
}

/** 单次执行详情 + 产物哈希复算：GET /api/v1/tools/runs/{run_ref} */
export function getToolRun(runRef: string): Promise<ToolRun> {
  return apiRequest<ToolRun>(`/tools/runs/${encodeURIComponent(runRef)}`)
}

/** 通过统一执行引擎发起真实调用（需 tool.manage + 环境写权限）：POST /api/v1/tools/{tool_key}/runs */
export function createToolRun(
  toolKey: string,
  payload: { environment_id: string; target_id?: string; params?: Record<string, unknown> },
): Promise<{ run_ref: string; status: string; poll: string; tool_key: string }> {
  return apiRequest(`/tools/${encodeURIComponent(toolKey)}/runs`, { method: 'POST', body: payload })
}

/** 15 态中文标签与颜色（与后端 tool_state.STATE_LABELS 同口径）。 */
export const STATE_META: Record<string, { label: string; color: string }> = {
  DRAFT: { label: '草稿', color: 'default' },
  REGISTERED: { label: '已登记', color: 'blue' },
  CONFIG_REQUIRED: { label: '缺少配置', color: 'orange' },
  INSTALL_PENDING: { label: '等待安装', color: 'default' },
  INSTALLING: { label: '安装中', color: 'processing' },
  INSTALLED: { label: '已安装', color: 'cyan' },
  HEALTH_CHECKING: { label: '健康检查中', color: 'processing' },
  READY: { label: '可以调用', color: 'green' },
  DEGRADED: { label: '部分能力异常', color: 'gold' },
  DISABLED: { label: '已禁用', color: 'red' },
  UPDATE_PENDING: { label: '等待更新', color: 'default' },
  UPDATING: { label: '更新中', color: 'processing' },
  FAILED: { label: '操作失败', color: 'red' },
  REMOVING: { label: '卸载中', color: 'processing' },
  REMOVED: { label: '已卸载', color: 'default' },
}

export const RUN_STATUS_META: Record<string, { label: string; color: string }> = {
  QUEUED: { label: '排队中', color: 'default' },
  RUNNING: { label: '执行中', color: 'processing' },
  CANCELLING: { label: '正在取消', color: 'volcano' },
  SUCCEEDED: { label: '成功', color: 'green' },
  FAILED: { label: '失败', color: 'red' },
  BLOCKED: { label: '已拦截', color: 'orange' },
  // TASK-EXECUTION-004：硬取消与超时是两种独立终态，不和 FAILED 混用
  CANCELLED: { label: '已取消', color: 'default' },
  TIMEOUT: { label: '执行超时', color: 'magenta' },
}
