import { apiRequest } from './http'
import type { ApiRunner, ApiTool, ToolUpdatePayload } from '../types/api'

export interface ToolQuery {
  enabled?: boolean
  category?: string
}

/** 工具注册表列表：GET /api/v1/tools */
export function listTools(query: ToolQuery = {}): Promise<ApiTool[]> {
  const search = new URLSearchParams()
  if (query.enabled !== undefined) search.set('enabled', String(query.enabled))
  if (query.category) search.set('category', query.category)
  const text = search.toString()
  return apiRequest<ApiTool[]>(`/tools${text ? `?${text}` : ''}`)
}

/** 后端真实注册的受限执行器插件：GET /api/v1/tools/runners */
export function listRunners(): Promise<ApiRunner[]> {
  return apiRequest<ApiRunner[]>('/tools/runners')
}

/** 工具详情：GET /api/v1/tools/{ref} */
export function getTool(toolRef: string): Promise<ApiTool> {
  return apiRequest<ApiTool>(`/tools/${encodeURIComponent(toolRef)}`)
}

/** 启停 / 调整已登记工具：PUT /api/v1/tools/{ref}（仅超级管理员） */
export function updateTool(toolRef: string, payload: ToolUpdatePayload): Promise<ApiTool> {
  return apiRequest<ApiTool>(`/tools/${encodeURIComponent(toolRef)}`, { method: 'PUT', body: payload })
}
