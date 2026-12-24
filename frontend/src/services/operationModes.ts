import { apiRequest } from './http'
import type {
  ApiLaboratory,
  ApiModeHistoryItem,
  ApiModeSwitchResult,
  ApiOperationModeOverview,
  LaboratoryCreatePayload,
  OperationMode,
} from '../types/api'

/** 实验室 + 当前模式 + 三档可切换性：GET /api/v1/operation-modes */
export function listOperationModes(): Promise<ApiOperationModeOverview> {
  return apiRequest<ApiOperationModeOverview>('/operation-modes')
}

/** 切换模式（仅超级管理员）：POST /api/v1/operation-modes/switch */
export function switchOperationMode(
  laboratory: string,
  mode: OperationMode,
  reason: string,
): Promise<ApiModeSwitchResult> {
  return apiRequest<ApiModeSwitchResult>('/operation-modes/switch', {
    method: 'POST',
    body: { laboratory, mode, reason },
  })
}

/** 切换历史（含每次检查明细）：GET /api/v1/operation-modes/history */
export function listModeHistory(laboratoryId?: string, limit = 50): Promise<ApiModeHistoryItem[]> {
  const params = new URLSearchParams()
  if (laboratoryId) params.set('laboratory_id', laboratoryId)
  params.set('limit', String(limit))
  return apiRequest<{ total: number; items: ApiModeHistoryItem[] }>(
    `/operation-modes/history?${params.toString()}`,
  ).then((data) => data.items)
}

/** 登记实验室（仅超级管理员）：POST /api/v1/laboratories */
export function createLaboratory(payload: LaboratoryCreatePayload): Promise<ApiLaboratory> {
  return apiRequest<ApiLaboratory>('/laboratories', { method: 'POST', body: payload })
}

/** 真实恢复验证：POST /api/v1/laboratories/{ref}/restore-test（无可销毁后端时后端返回 409） */
export function restoreTest(labRef: string): Promise<{ laboratory: ApiLaboratory; restore_evidence: Record<string, unknown> }> {
  return apiRequest(`/laboratories/${encodeURIComponent(labRef)}/restore-test`, { method: 'POST', body: {} })
}
