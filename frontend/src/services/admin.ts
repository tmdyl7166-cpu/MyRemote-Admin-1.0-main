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

// --- 限制中心 / 账号与权限（迁移 0018，仅超级管理员） ---

export interface PlatformLimit {
  key: string
  label: string
  description: string
  group: string
  value: boolean | number | string
  default: boolean | number | string
  source: 'db' | 'default'
  updated_by?: string | null
  updated_at?: string | null
}

export interface AdminUserRow {
  username: string
  display_name?: string | null
  email: string
  role: 'admin' | 'observer' | 'operator'
  is_superuser: boolean
  is_active: boolean
  permissions: string[]
  date_joined?: string | null
  last_login?: string | null
}

export interface PermissionItem {
  key: string
  label: string
  what: string
}

export function listLimits(): Promise<{ items: PlatformLimit[]; note: string }> {
  return apiRequest('/admin/limits')
}

export function updateLimits(values: Record<string, boolean | number | string>): Promise<{ changed: PlatformLimit[] }> {
  return apiRequest('/admin/limits', { method: 'PATCH', body: { values } })
}

export function resetLimits(): Promise<{ items: PlatformLimit[] }> {
  return apiRequest('/admin/limits/reset', { method: 'POST', body: {} })
}

export function listPermissionCatalog(): Promise<{ items: PermissionItem[] }> {
  return apiRequest('/admin/permissions')
}

export function listAdminUsers(): Promise<{ total: number; items: AdminUserRow[]; note: string }> {
  return apiRequest('/admin/users')
}

export function createAdminUser(payload: {
  username: string
  password: string
  display_name?: string
  role: 'admin' | 'observer' | 'operator'
  is_superuser?: boolean
  permissions?: string[]
}): Promise<AdminUserRow> {
  return apiRequest('/admin/users', { method: 'POST', body: payload })
}

export function updateAdminUser(
  username: string,
  payload: { display_name?: string; role?: string; is_active?: boolean; password?: string; permissions?: string[] },
): Promise<AdminUserRow> {
  return apiRequest(`/admin/users/${encodeURIComponent(username)}`, { method: 'PATCH', body: payload })
}
