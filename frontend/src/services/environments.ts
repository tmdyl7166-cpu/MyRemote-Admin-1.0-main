import { apiRequest } from './http'
import type {
  ApiEnvironment,
  ApiEnvironmentCheck,
  ApiEnvironmentTarget,
  EnvironmentCreatePayload,
  EnvironmentRecognition,
  EnvironmentUpdatePayload,
  TargetCreatePayload,
} from '../types/api'

export interface EnvironmentQuery {
  project_id?: string
  status_filter?: string
}

function buildQuery(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value) search.set(key, value)
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

/** 测试环境列表：GET /api/v1/environments */
export function listEnvironments(query: EnvironmentQuery = {}): Promise<ApiEnvironment[]> {
  return apiRequest<ApiEnvironment[]>(
    `/environments${buildQuery({ project_id: query.project_id, status_filter: query.status_filter })}`,
  )
}

/** 测试环境详情（含登记目标与最近检查）：GET /api/v1/environments/{id} */
export function getEnvironment(envRef: string): Promise<ApiEnvironment> {
  return apiRequest<ApiEnvironment>(`/environments/${encodeURIComponent(envRef)}`)
}

/** 登记测试环境：POST /api/v1/environments（创建后为 pending_check，未验证） */
export function createEnvironment(payload: EnvironmentCreatePayload): Promise<ApiEnvironment> {
  return apiRequest<ApiEnvironment>('/environments', { method: 'POST', body: payload })
}

/** 编辑测试环境：PUT /api/v1/environments/{id}（修改隔离/网段/配置会重置验证状态） */
export function updateEnvironment(envRef: string, payload: EnvironmentUpdatePayload): Promise<ApiEnvironment> {
  return apiRequest<ApiEnvironment>(`/environments/${encodeURIComponent(envRef)}`, { method: 'PUT', body: payload })
}

/** 停用测试环境：POST /api/v1/environments/{id}/disable */
export function disableEnvironment(envRef: string): Promise<ApiEnvironment> {
  return apiRequest<ApiEnvironment>(`/environments/${encodeURIComponent(envRef)}/disable`, { method: 'POST' })
}

/** 重新启用测试环境：POST /api/v1/environments/{id}/enable（仍需重新检查） */
export function enableEnvironment(envRef: string): Promise<ApiEnvironment> {
  return apiRequest<ApiEnvironment>(`/environments/${encodeURIComponent(envRef)}/enable`, { method: 'POST' })
}

/** 执行真实环境检查：POST /api/v1/environments/{id}/check */
export function checkEnvironment(
  envRef: string,
): Promise<{ environment: ApiEnvironment; check: ApiEnvironmentCheck }> {
  return apiRequest<{ environment: ApiEnvironment; check: ApiEnvironmentCheck }>(
    `/environments/${encodeURIComponent(envRef)}/check`,
    { method: 'POST' },
  )
}

/** 环境识别（A2）：POST /api/v1/environments/{id}/recognize（仅管理员，被动识别） */
export function recognizeEnvironment(
  envRef: string,
): Promise<{ environment: ApiEnvironment; recognition: EnvironmentRecognition }> {
  return apiRequest<{ environment: ApiEnvironment; recognition: EnvironmentRecognition }>(
    `/environments/${encodeURIComponent(envRef)}/recognize`,
    { method: 'POST' },
  )
}

/** 环境检查历史：GET /api/v1/environments/{id}/checks */
export function listEnvironmentChecks(envRef: string): Promise<ApiEnvironmentCheck[]> {
  return apiRequest<ApiEnvironmentCheck[]>(`/environments/${encodeURIComponent(envRef)}/checks`)
}

/** 登记测试目标：POST /api/v1/environments/{id}/targets（地址必须在环境允许网段内） */
export function registerTarget(envRef: string, payload: TargetCreatePayload): Promise<ApiEnvironmentTarget> {
  return apiRequest<ApiEnvironmentTarget>(`/environments/${encodeURIComponent(envRef)}/targets`, {
    method: 'POST',
    body: payload,
  })
}

/** 编辑 / 启停测试目标：PUT /api/v1/environments/{id}/targets/{targetId} */
export function updateTarget(
  envRef: string,
  targetRef: string,
  payload: Partial<TargetCreatePayload> & { enabled?: boolean },
): Promise<ApiEnvironmentTarget> {
  return apiRequest<ApiEnvironmentTarget>(
    `/environments/${encodeURIComponent(envRef)}/targets/${encodeURIComponent(targetRef)}`,
    { method: 'PUT', body: payload },
  )
}
