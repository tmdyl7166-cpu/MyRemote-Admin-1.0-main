import { apiRequest } from './http'

/** 节点读取时计算出的状态（与 backend/services/execution_nodes.py 的 effective_status 对齐）。 */
export type NodeStatus = 'online' | 'offline' | 'heartbeat_timeout' | 'draining' | 'disabled'

export type NodeType = 'local' | 'isolated_lab' | 'remote_agent'

export interface ExecutionNode {
  node_ref: string
  name: string
  node_type: NodeType | string
  host: string | null
  os_name: string | null
  arch: string | null
  agent_version: string | null
  /** 数据库里的配置状态（online/offline/draining/disabled） */
  configured_status: string
  /** 读取时计算出的真实状态（含 heartbeat_timeout） */
  status: NodeStatus | string
  status_reason: string
  heartbeat_age_seconds: number | null
  stale: boolean
  last_heartbeat_at: string | null
  capability_tags: string[]
  declared_tools: string[]
  max_concurrency: number
  running_tasks: number
  available_slots: number
  project_id: string | null
  token_hint: string | null
  token_rotated_at: string | null
  notes: string | null
  created_by: string | null
  created_at: string | null
  updated_at: string | null
  /** 仅注册/轮换响应里出现一次 */
  token?: string
  token_notice?: string
}

export interface ExecutionNodeEvent {
  event_id: string
  event_type: string
  actor_id: string | null
  actor_name: string | null
  detail: Record<string, unknown>
  created_at: string | null
}

export interface ExecutionNodeDetail extends ExecutionNode {
  events: ExecutionNodeEvent[]
}

export interface ExecutionNodeSummary {
  total: number
  by_status: Record<string, number>
  max_concurrency: number
  running_tasks: number
  available_slots: number
  platform_nodes: number
  project_nodes: number
  generated_at: string
}

export interface ExecutionNodeListResponse {
  total: number
  summary: ExecutionNodeSummary
  items: ExecutionNode[]
  heartbeat_timeout_seconds: number
}

export interface CreateNodePayload {
  name: string
  node_type: NodeType
  host?: string
  os_name?: string
  arch?: string
  project_id?: string
  max_concurrency?: number
  capability_tags?: string[]
  declared_tools?: string[]
  notes?: string
}

/** 节点列表（项目绑定节点只对项目成员可见）：GET /api/v1/execution-nodes */
export function listExecutionNodes(
  params: { status?: string; node_type?: string; project_id?: string; limit?: number } = {},
): Promise<ExecutionNodeListResponse> {
  const search = new URLSearchParams()
  if (params.status) search.set('status', params.status)
  if (params.node_type) search.set('node_type', params.node_type)
  if (params.project_id) search.set('project_id', params.project_id)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<ExecutionNodeListResponse>(`/execution-nodes${text ? `?${text}` : ''}`)
}

/** 节点详情（含最近 20 条历史）：GET /api/v1/execution-nodes/{node_ref} */
export function getExecutionNode(nodeRef: string): Promise<ExecutionNodeDetail> {
  return apiRequest<ExecutionNodeDetail>(`/execution-nodes/${encodeURIComponent(nodeRef)}`)
}

/** 注册节点（需 node.manage）：POST /api/v1/execution-nodes，明文 token 只返回一次 */
export function createExecutionNode(payload: CreateNodePayload): Promise<ExecutionNode> {
  return apiRequest<ExecutionNode>('/execution-nodes', { method: 'POST', body: payload })
}

/** 人工设置状态（offline/draining/disabled；不能设为 online）：POST /api/v1/execution-nodes/{ref}/status */
export function updateExecutionNodeStatus(
  nodeRef: string,
  status: 'offline' | 'draining' | 'disabled',
  note?: string,
): Promise<ExecutionNode> {
  return apiRequest<ExecutionNode>(`/execution-nodes/${encodeURIComponent(nodeRef)}/status`, {
    method: 'POST',
    body: { status, note: note ?? null },
  })
}

/** 轮换令牌（旧令牌立即失效）：POST /api/v1/execution-nodes/{ref}/rotate-token */
export function rotateExecutionNodeToken(nodeRef: string): Promise<ExecutionNode> {
  return apiRequest<ExecutionNode>(`/execution-nodes/${encodeURIComponent(nodeRef)}/rotate-token`, {
    method: 'POST',
  })
}

/** 节点历史（注册/恢复在线/状态变更/令牌轮换）：GET /api/v1/execution-nodes/{ref}/events */
export function listExecutionNodeEvents(nodeRef: string, limit = 100): Promise<ExecutionNodeEvent[]> {
  return apiRequest<ExecutionNodeEvent[]>(
    `/execution-nodes/${encodeURIComponent(nodeRef)}/events?limit=${limit}`,
  )
}
