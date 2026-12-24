// 管理员控制台聚合接口（后端全部来自真实表，未实现模块显式 implemented=false）
import { apiRequest } from './http'
import type { AdminDashboard, AdminSystemOverview } from '../types/api'

/** GET /api/v1/admin/dashboard */
export function getAdminDashboard(): Promise<AdminDashboard> {
  return apiRequest<AdminDashboard>('/admin/dashboard')
}

/**
 * 校验聚合响应是否真的具备控制台所需字段。
 * 后端换了返回结构、或请求被中间层替换成别的 JSON 时，宁可报"结构不符"，
 * 也不要把 undefined 当 0 渲染出去。
 */
export function parseAdminDashboard(payload: unknown): AdminDashboard {
  const required = ['projects', 'environments', 'capabilities', 'tasks', 'evidence', 'data_sources'] as const
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new Error('控制台聚合接口返回的不是对象，无法作为控制台数据使用')
  }
  const missing = required.filter((key) => !(key in (payload as Record<string, unknown>)))
  if (missing.length) {
    throw new Error(`控制台聚合接口返回结构不符，缺少字段：${missing.join('、')}`)
  }
  return payload as AdminDashboard
}

/** GET /api/v1/admin/system */
export function getAdminSystem(): Promise<AdminSystemOverview> {
  return apiRequest<AdminSystemOverview>('/admin/system')
}
