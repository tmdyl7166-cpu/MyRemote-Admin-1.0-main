import { apiRequest } from './http'

/**
 * 工作流引擎（TASK-WORKFLOW-001 / 迁移 0034）
 *
 * 与后端 backend/api/v1/workflows.py、backend/services/workflow_engine.py 字段对齐：
 * 版本冻结后的 content_hash、节点状态、终态计算全部由后端给出，前端只渲染。
 */

export type WorkflowNodeType = 'start' | 'tool' | 'approval' | 'end'
export type WorkflowFailurePolicy = 'block' | 'skip_downstream' | 'continue'
export type WorkflowRunStatus =
  | 'QUEUED'
  | 'RUNNING'
  | 'WAITING_APPROVAL'
  | 'CANCELLING'
  | 'CANCELLED'
  | 'TIMEOUT'
  | 'SUCCEEDED'
  | 'PARTIAL'
  | 'FAILED'
export type WorkflowNodeStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'WAITING_APPROVAL'
  | 'CANCELLED'
  | 'TIMEOUT'
  | 'SUCCEEDED'
  | 'FAILED'
  | 'SKIPPED'

export interface WorkflowNode {
  key: string
  type: WorkflowNodeType
  title?: string
  tool_key?: string
  params?: Record<string, unknown>
  timeout_seconds?: number
  on_failure?: WorkflowFailurePolicy
  instruction?: string
}

export interface WorkflowEdge {
  from: string
  to: string
}

export interface WorkflowGraph {
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
}

export interface WorkflowVersion {
  version: number
  status: 'DRAFT' | 'FROZEN' | string
  content_hash: string
  node_count: number
  frozen_at: string | null
  created_at: string
  graph?: WorkflowGraph
}

export interface WorkflowDefinition {
  workflow_ref: string
  project_id: string
  name: string
  description: string | null
  status: string
  current_version: number | null
  enabled: boolean
  created_at: string
  updated_at: string | null
  versions?: WorkflowVersion[]
  runs?: WorkflowRun[]
  draft_version?: WorkflowVersion
}

export interface WorkflowNodeRun {
  node_run_ref: string
  node_key: string
  node_type: WorkflowNodeType | string
  title: string | null
  status: WorkflowNodeStatus | string
  attempt: number
  depends_on: string[]
  on_failure: string | null
  tool_key: string | null
  /** 真实工具执行记录引用：可到 /api/v1/tools/runs/{ref} 核对退出码与产物哈希 */
  tool_run_ref: string | null
  approval_ref: string | null
  requires_approval: boolean
  result: Record<string, unknown> | null
  error: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
}

export interface WorkflowApproval {
  approval_ref: string
  node_key: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | string
  title: string | null
  instruction: string | null
  decision_reason: string | null
  requested_at: string
  decided_at: string | null
}

export interface WorkflowRunEvent {
  event_ref: string
  event_type: string
  node_key: string | null
  message: string | null
  actor_name: string | null
  created_at: string
}

export interface WorkflowRun {
  run_ref: string
  workflow_ref: string
  version_no: number
  project_id: string
  environment_id: string | null
  status: WorkflowRunStatus | string
  idempotency_key: string | null
  idempotent_replay: boolean
  node_total: number
  node_succeeded: number
  node_failed: number
  node_skipped: number
  error: string | null
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  created_at: string
  input?: Record<string, unknown> | null
  output?: Record<string, unknown> | null
  nodes?: WorkflowNodeRun[]
  approvals?: WorkflowApproval[]
  events?: WorkflowRunEvent[]
}

export interface NodeTypeGuide {
  node_types: Array<{
    type: string
    description: string
    required_fields: string[]
    optional_fields?: string[]
  }>
  failure_policies: string[]
  run_statuses: string[]
}

export interface WorkflowRunList {
  total: number
  items: WorkflowRun[]
}

/** 节点类型与失败策略参考（只读）：GET /api/v1/workflows/node-types */
export function getNodeTypes(): Promise<NodeTypeGuide> {
  return apiRequest<NodeTypeGuide>('/workflows/node-types')
}

/** 工作流定义列表：GET /api/v1/workflows */
export function listWorkflows(
  params: { limit?: number } = {},
): Promise<{ total: number; items: WorkflowDefinition[] }> {
  const search = new URLSearchParams()
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest(`/workflows${text ? `?${text}` : ''}`)
}

/** 新建工作流（同时产生 draft 版本）：POST /api/v1/workflows */
export function createWorkflow(payload: {
  project_id: string
  name: string
  description?: string | null
  graph: WorkflowGraph
}): Promise<WorkflowDefinition> {
  return apiRequest<WorkflowDefinition>('/workflows', { method: 'POST', body: payload })
}

/** 单个工作流（含版本与最近 20 次运行）：GET /api/v1/workflows/{workflow_ref} */
export function getWorkflow(workflowRef: string): Promise<WorkflowDefinition> {
  return apiRequest<WorkflowDefinition>(`/workflows/${encodeURIComponent(workflowRef)}`)
}

/** 改名字/描述/启用状态（图内容不可改，只能加新版本）：PATCH /api/v1/workflows/{workflow_ref} */
export function updateWorkflow(
  workflowRef: string,
  payload: { name?: string; description?: string | null; enabled?: boolean },
): Promise<WorkflowDefinition> {
  return apiRequest<WorkflowDefinition>(`/workflows/${encodeURIComponent(workflowRef)}`, {
    method: 'PATCH',
    body: payload,
  })
}

/** 追加新草案版本：POST /api/v1/workflows/{workflow_ref}/versions */
export function createVersion(
  workflowRef: string,
  graph: WorkflowGraph,
): Promise<WorkflowVersion & { draft_version?: WorkflowVersion }> {
  return apiRequest(`/workflows/${encodeURIComponent(workflowRef)}/versions`, {
    method: 'POST',
    body: { graph },
  })
}

/** 冻结版本（内容不可再改，重复冻结 409）：POST /api/v1/workflows/{ref}/versions/{n}/freeze */
export function freezeVersion(workflowRef: string, versionNo: number): Promise<WorkflowVersion> {
  return apiRequest<WorkflowVersion>(
    `/workflows/${encodeURIComponent(workflowRef)}/versions/${versionNo}/freeze`,
    { method: 'POST' },
  )
}

/** 发布：把 current_version 指向冻结版本：POST /api/v1/workflows/{ref}/publish */
export function publishWorkflow(workflowRef: string, version?: number): Promise<WorkflowDefinition> {
  const search = new URLSearchParams()
  if (version) search.set('version', String(version))
  const text = search.toString()
  return apiRequest<WorkflowDefinition>(
    `/workflows/${encodeURIComponent(workflowRef)}/publish${text ? `?${text}` : ''}`,
    { method: 'POST' },
  )
}

/** 运行列表：GET /api/v1/workflows/runs */
export function listWorkflowRuns(
  params: { workflow_ref?: string; limit?: number } = {},
): Promise<WorkflowRunList> {
  const search = new URLSearchParams()
  if (params.workflow_ref) search.set('workflow_ref', params.workflow_ref)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<WorkflowRunList>(`/workflows/runs${text ? `?${text}` : ''}`)
}

/** 单次运行详情（节点 / 审批 / 事件）：GET /api/v1/workflows/runs/{run_ref} */
export function getWorkflowRun(runRef: string): Promise<WorkflowRun> {
  return apiRequest<WorkflowRun>(`/workflows/runs/${encodeURIComponent(runRef)}`)
}

/** 发起运行（需已发布版本 + 环境写权限）：POST /api/v1/workflows/{ref}/runs */
export function startWorkflowRun(
  workflowRef: string,
  payload: {
    environment_id: string
    version?: number
    input?: Record<string, unknown>
    idempotency_key?: string
  },
): Promise<{
  run_ref: string
  status: string
  workflow_ref: string
  version_no: number
  idempotent_replay: boolean
  poll: string
}> {
  return apiRequest(`/workflows/${encodeURIComponent(workflowRef)}/runs`, { method: 'POST', body: payload })
}

/** 审批决定（需 task.approve，重复决定 409）：POST /api/v1/workflows/runs/{run_ref}/approvals/{approval_ref} */
export function decideWorkflowApproval(
  runRef: string,
  approvalRef: string,
  payload: { decision: 'approve' | 'reject'; reason?: string | null },
): Promise<WorkflowRun> {
  return apiRequest<WorkflowRun>(
    `/workflows/runs/${encodeURIComponent(runRef)}/approvals/${encodeURIComponent(approvalRef)}`,
    { method: 'POST', body: payload },
  )
}

export const RUN_STATUS_META: Record<string, { label: string; color: string }> = {
  QUEUED: { label: '排队中', color: 'default' },
  RUNNING: { label: '执行中', color: 'processing' },
  RUN_CANCELLING: { label: '正在取消', color: 'volcano' },
  CANCELLING: { label: '正在取消', color: 'volcano' },
  WAITING_APPROVAL: { label: '等待审批', color: 'gold' },
  SUCCEEDED: { label: '成功', color: 'green' },
  PARTIAL: { label: '部分完成', color: 'orange' },
  FAILED: { label: '失败', color: 'red' },
  CANCELLED: { label: '已取消', color: 'default' },
  TIMEOUT: { label: '执行超时', color: 'magenta' },
}

export const NODE_STATUS_META: Record<string, { label: string; color: string }> = {
  PENDING: { label: '待执行', color: 'default' },
  RUNNING: { label: '执行中', color: 'processing' },
  WAITING_APPROVAL: { label: '等待审批', color: 'gold' },
  SUCCEEDED: { label: '成功', color: 'green' },
  FAILED: { label: '失败', color: 'red' },
  CANCELLED: { label: '已取消', color: 'default' },
  TIMEOUT: { label: '超时', color: 'magenta' },
  SKIPPED: { label: '已跳过', color: 'default' },
}

/** 运行中且可被取消的状态（终态一律不可再取消） */
export const CANCELLABLE_RUN_STATUSES = ['QUEUED', 'RUNNING', 'WAITING_APPROVAL']

export const NODE_TYPE_META: Record<string, { label: string; color: string }> = {
  start: { label: '起点', color: 'default' },
  tool: { label: '工具调用', color: 'blue' },
  approval: { label: '人工审批', color: 'gold' },
  end: { label: '终点', color: 'default' },
}

export const FAILURE_POLICY_META: Record<string, { label: string; hint: string }> = {
  block: { label: '阻断', hint: '失败后整条运行判失败，其余节点不再执行' },
  skip_downstream: { label: '跳过下游', hint: '失败后跳过它的下游节点，其余分支继续' },
  continue: { label: '继续', hint: '失败只记录在节点上，下游照常执行' },
}
