import { apiRequest } from './http'

/**
 * 持久化任务队列 + Worker（TASK-QUEUE-001 / 迁移 0031）
 *
 * 所有字段都来自后端真实行与读取时计算的在线态；前端不补默认值、不猜状态。
 */

export type QueueStatus =
  | 'QUEUED'
  | 'LEASED'
  | 'RUNNING'
  | 'SUCCEEDED'
  | 'FAILED'
  | 'CANCELLED'
  | 'TIMEOUT'
  | 'DEAD_LETTER'

export type WorkerStatus = 'online' | 'offline' | 'heartbeat_timeout' | 'draining' | 'disabled'

export interface QueueRequirements {
  os?: string
  arch?: string
  tools?: string[]
  env_types?: string[]
  min_memory_mb?: number
}

export interface QueueJob {
  job_ref: string
  task_id: string | null
  task_pk: string
  task_name: string | null
  task_status: string | null
  campaign_id: string | null
  requested_by: string | null
  status: QueueStatus | string
  priority: number
  attempt: number
  max_attempts: number
  available_at: string | null
  lease_expires_at: string | null
  lease_expired: boolean
  worker_ref: string | null
  execution_id: string | null
  cancel_requested: boolean
  /** 0032：执行代次（fencing token），每次领取 +1；回写必须带匹配代次 */
  generation: number
  /** 0032：派发要求（空对象 = 不限制） */
  requirements: QueueRequirements
  timeout_seconds: number
  last_error: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string | null
  updated_at: string | null
  /** 取消响应专用：true=已真正取消；false=执行中，仅登记请求 */
  effective?: boolean
  detail?: string
  task?: {
    task_id: string
    name: string
    status: string
    campaign_id: string | null
    approved_at: string | null
  }
}

export interface QueueSummary {
  total: number
  by_status: Record<string, number>
  waiting: number
  expired_leases: number
  cancel_requested: number
  workers_total: number
  generated_at: string
  workers?: WorkerSummary
  lease_seconds_default?: number
}

export interface QueueJobListResponse {
  total: number
  summary: QueueSummary
  items: QueueJob[]
}

export interface Worker {
  worker_ref: string
  name: string
  host: string | null
  process_id: number | null
  version: string | null
  node_ref: string | null
  configured_status: string
  status: WorkerStatus | string
  status_reason: string
  heartbeat_age_seconds: number | null
  stale: boolean
  last_heartbeat_at: string | null
  capability_tags: string[]
  /** 0032：Worker 本机自检后上报的能力；未上报为 null / 空数组，前端不补默认值 */
  os_name: string | null
  arch: string | null
  cpu_cores: number | null
  memory_mb: number | null
  declared_tools: string[]
  runtime_versions: Record<string, string>
  network_caps: string[]
  environments: string[]
  capabilities_reported: boolean
  max_concurrency: number
  running_tasks: number
  available_slots: number
  started_at: string | null
  token_hint: string | null
  token_rotated_at: string | null
  notes: string | null
  created_by: string | null
  created_at: string | null
  updated_at: string | null
  /** 仅注册 / 轮换响应里出现一次 */
  token?: string
  token_notice?: string
  events?: WorkerEvent[]
  open_jobs?: QueueJob[]
}

export interface WorkerCapabilities {
  os_name?: string
  arch?: string
  cpu_cores?: number
  memory_mb?: number
  declared_tools?: string[]
  runtime_versions?: Record<string, string>
  network_caps?: string[]
  environments?: string[]
  capability_tags?: string[]
  version?: string
  host?: string
}

export interface WorkerEvent {
  event_id: string
  event_type: string
  actor_id: string | null
  actor_name: string | null
  detail: Record<string, unknown>
  created_at: string | null
}

export interface WorkerSummary {
  total: number
  by_status: Record<string, number>
  max_concurrency: number
  running_tasks: number
  available_slots: number
  heartbeat_timeout_seconds: number
  generated_at: string
}

export interface WorkerListResponse {
  total: number
  summary: WorkerSummary
  items: Worker[]
  heartbeat_timeout_seconds: number
}

/** 队列汇总：GET /api/v1/task-queue/summary */
export function getQueueSummary(): Promise<QueueSummary> {
  return apiRequest<QueueSummary>('/task-queue/summary')
}

/** 队列条目列表（项目隔离在后端生效）：GET /api/v1/task-queue/jobs */
export function listQueueJobs(
  params: { status?: string; campaign_id?: string; limit?: number } = {},
): Promise<QueueJobListResponse> {
  const search = new URLSearchParams()
  if (params.status) search.set('status', params.status)
  if (params.campaign_id) search.set('campaign_id', params.campaign_id)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<QueueJobListResponse>(`/task-queue/jobs${text ? `?${text}` : ''}`)
}

/** 条目详情：GET /api/v1/task-queue/jobs/{job_ref} */
export function getQueueJob(jobRef: string): Promise<QueueJob> {
  return apiRequest<QueueJob>(`/task-queue/jobs/${encodeURIComponent(jobRef)}`)
}

/** 取消：POST /api/v1/task-queue/jobs/{job_ref}/cancel（响应 effective 说明是否真的取消） */
export function cancelQueueJob(jobRef: string, reason?: string): Promise<QueueJob> {
  return apiRequest<QueueJob>(`/task-queue/jobs/${encodeURIComponent(jobRef)}/cancel`, {
    method: 'POST',
    body: { reason: reason ?? null },
  })
}

/** 重试：POST /api/v1/task-queue/jobs/{job_ref}/retry */
export function retryQueueJob(jobRef: string, reason?: string): Promise<QueueJob> {
  return apiRequest<QueueJob>(`/task-queue/jobs/${encodeURIComponent(jobRef)}/retry`, {
    method: 'POST',
    body: { reason: reason ?? null },
  })
}

/** Worker 列表：GET /api/v1/workers */
export function listWorkers(params: { status?: string; limit?: number } = {}): Promise<WorkerListResponse> {
  const search = new URLSearchParams()
  if (params.status) search.set('status', params.status)
  if (params.limit) search.set('limit', String(params.limit))
  const text = search.toString()
  return apiRequest<WorkerListResponse>(`/workers${text ? `?${text}` : ''}`)
}

/** Worker 详情（含最近历史与未结束条目）：GET /api/v1/workers/{worker_ref} */
export function getWorker(workerRef: string): Promise<Worker> {
  return apiRequest<Worker>(`/workers/${encodeURIComponent(workerRef)}`)
}

/** 注册 Worker（需 node.manage）：POST /api/v1/workers，明文 token 只返回一次 */
export function registerWorker(payload: {
  name: string
  host?: string
  version?: string
  node_ref?: string
  max_concurrency?: number
  capability_tags?: string[]
  /** 0032：注册时一并上报的能力（真实值必须来自 Worker 本机自检） */
  capabilities?: WorkerCapabilities
  notes?: string
}): Promise<Worker> {
  return apiRequest<Worker>('/workers', { method: 'POST', body: payload })
}

/** 人工设置 Worker 状态（不能设为 online）：POST /api/v1/workers/{worker_ref}/status */
export function updateWorkerStatus(
  workerRef: string,
  status: 'offline' | 'draining' | 'disabled',
  note?: string,
): Promise<Worker> {
  return apiRequest<Worker>(`/workers/${encodeURIComponent(workerRef)}/status`, {
    method: 'POST',
    body: { status, note: note ?? null },
  })
}

/** 轮换 Worker 令牌：POST /api/v1/workers/{worker_ref}/rotate-token */
export function rotateWorkerToken(workerRef: string): Promise<Worker> {
  return apiRequest<Worker>(`/workers/${encodeURIComponent(workerRef)}/rotate-token`, { method: 'POST' })
}

/** Worker 历史：GET /api/v1/workers/{worker_ref}/events */
export function listWorkerEvents(workerRef: string, limit = 100): Promise<WorkerEvent[]> {
  return apiRequest<WorkerEvent[]>(`/workers/${encodeURIComponent(workerRef)}/events?limit=${limit}`)
}
