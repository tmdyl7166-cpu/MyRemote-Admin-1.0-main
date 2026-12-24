import { apiRequest } from './http'
import type { ApiScenario, ApiScenarioCategorySummary, ScenarioCreatePayload } from '../types/api'

export interface ScenarioQuery {
  category?: string
  scenario_status?: string
  risk_level?: string
  search?: string
}

/** 场景库列表：GET /api/v1/scenarios */
export function listScenarios(query: ScenarioQuery = {}): Promise<ApiScenario[]> {
  const search = new URLSearchParams()
  Object.entries(query).forEach(([key, value]) => {
    if (value) search.set(key, value)
  })
  const text = search.toString()
  return apiRequest<ApiScenario[]>(`/scenarios${text ? `?${text}` : ''}`)
}

/** 场景分类汇总：GET /api/v1/scenarios/categories */
export function listScenarioCategories(): Promise<ApiScenarioCategorySummary[]> {
  return apiRequest<ApiScenarioCategorySummary[]>('/scenarios/categories')
}

/** 场景详情：GET /api/v1/scenarios/{ref} */
export function getScenario(scenarioRef: string): Promise<ApiScenario> {
  return apiRequest<ApiScenario>(`/scenarios/${encodeURIComponent(scenarioRef)}`)
}

/** 新增场景：POST /api/v1/scenarios（仅超级管理员） */
export function createScenario(payload: ScenarioCreatePayload): Promise<ApiScenario> {
  return apiRequest<ApiScenario>('/scenarios', { method: 'POST', body: payload })
}

/** 编辑场景：PUT /api/v1/scenarios/{ref}（仅超级管理员） */
export function updateScenario(scenarioRef: string, payload: Partial<ScenarioCreatePayload>): Promise<ApiScenario> {
  return apiRequest<ApiScenario>(`/scenarios/${encodeURIComponent(scenarioRef)}`, { method: 'PUT', body: payload })
}
