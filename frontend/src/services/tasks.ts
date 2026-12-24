import { apiRequest } from './http'
import type {
  ApiEvidence,
  ApiPolicyEvaluationRecord,
  ApiTask,
  ApiTaskApproval,
  ApiTaskEvent,
  ApiTaskExecution,
  ApiTaskExecutionResponse,
  ApiTaskResult,
  ApiTaskStatus,
  TaskCreatePayload,
  TaskUpdatePayload,
} from '../types/api'

export interface TaskQuery {
  campaign_id?: string
  task_status?: string
  environment_id?: string
  scenario_id?: string
}

function buildQuery(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value) search.set(key, value)
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

/** 任务列表：GET /api/v1/tasks */
export function listTasks(query: TaskQuery = {}): Promise<ApiTask[]> {
  return apiRequest<ApiTask[]>(
    `/tasks${buildQuery({
      campaign_id: query.campaign_id,
      task_status: query.task_status,
      environment_id: query.environment_id,
      scenario_id: query.scenario_id,
    })}`,
  )
}

/** 任务详情：GET /api/v1/tasks/{ref} */
export function getTask(taskRef: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}`)
}

/** 创建任务：POST /api/v1/tasks（强制 Policy Engine 检查） */
export function createTask(payload: TaskCreatePayload): Promise<ApiTask> {
  return apiRequest<ApiTask>('/tasks', { method: 'POST', body: payload })
}

/** 编辑 PLANNED 任务：PUT /api/v1/tasks/{ref} */
export function updateTask(taskRef: string, payload: TaskUpdatePayload): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}`, { method: 'PUT', body: payload })
}

/** 提交审批：POST /api/v1/tasks/{ref}/submit（PLANNED → SUBMITTED） */
export function submitTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/submit`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 批准任务：POST /api/v1/tasks/{ref}/approve（仅超级管理员） */
export function approveTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/approve`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 拒绝任务：POST /api/v1/tasks/{ref}/reject（仅超级管理员） */
export function rejectTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/reject`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 执行已批准任务：POST /api/v1/tasks/{ref}/execute（调用受限执行器） */
export function executeTask(taskRef: string): Promise<ApiTaskExecutionResponse> {
  return apiRequest<ApiTaskExecutionResponse>(`/tasks/${encodeURIComponent(taskRef)}/execute`, { method: 'POST' })
}

/** 暂停任务：POST /api/v1/tasks/{ref}/pause（APPROVED → PAUSED） */
export function pauseTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/pause`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 恢复任务：POST /api/v1/tasks/{ref}/resume（PAUSED → APPROVED） */
export function resumeTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/resume`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 取消任务：POST /api/v1/tasks/{ref}/cancel */
export function cancelTask(taskRef: string, comment?: string): Promise<ApiTask> {
  return apiRequest<ApiTask>(`/tasks/${encodeURIComponent(taskRef)}/cancel`, {
    method: 'POST',
    body: { comment: comment || undefined },
  })
}

/** 任务时间线 / 状态：GET /api/v1/tasks/{ref}/status */
export function getTaskStatus(taskRef: string): Promise<ApiTaskStatus> {
  return apiRequest<ApiTaskStatus>(`/tasks/${encodeURIComponent(taskRef)}/status`)
}

/** 任务结果汇总：GET /api/v1/tasks/{ref}/result（未执行返回 executed=false） */
export function getTaskResult(taskRef: string): Promise<ApiTaskResult> {
  return apiRequest<ApiTaskResult>(`/tasks/${encodeURIComponent(taskRef)}/result`)
}

/** 任务事件（时间升序）：GET /api/v1/tasks/{ref}/events */
export function listTaskEvents(taskRef: string): Promise<ApiTaskEvent[]> {
  return apiRequest<ApiTaskEvent[]>(`/tasks/${encodeURIComponent(taskRef)}/events`)
}

/** 任务执行历史：GET /api/v1/tasks/{ref}/executions */
export function listTaskExecutions(taskRef: string): Promise<ApiTaskExecution[]> {
  return apiRequest<ApiTaskExecution[]>(`/tasks/${encodeURIComponent(taskRef)}/executions`)
}

/** 任务原始证据元数据：GET /api/v1/tasks/{ref}/evidence */
export function listTaskEvidence(taskRef: string): Promise<ApiEvidence[]> {
  return apiRequest<ApiEvidence[]>(`/tasks/${encodeURIComponent(taskRef)}/evidence`)
}

/** 任务策略评估记录：GET /api/v1/tasks/{ref}/policy-evaluations */
export function listTaskPolicyEvaluations(taskRef: string): Promise<ApiPolicyEvaluationRecord[]> {
  return apiRequest<ApiPolicyEvaluationRecord[]>(`/tasks/${encodeURIComponent(taskRef)}/policy-evaluations`)
}

/** 任务审批记录：GET /api/v1/tasks/{ref}/approvals */
export function listTaskApprovals(taskRef: string): Promise<ApiTaskApproval[]> {
  return apiRequest<ApiTaskApproval[]>(`/tasks/${encodeURIComponent(taskRef)}/approvals`)
}
