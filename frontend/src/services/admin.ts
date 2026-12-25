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

// --- 项目成员与角色（迁移 0024 RBAC 接口 / 0025 起前端接入，仅超级管理员） ---

export interface AdminRoleRow {
  id: string
  code: string
  name: string
  scope: 'GLOBAL' | 'PROJECT'
  description?: string | null
  is_system_role: boolean
  permissions: string[]
  permission_count: number
}

export interface ProjectMemberRow {
  id: string
  campaign_id: string
  campaign_code?: string | null
  project_name?: string | null
  username?: string | null
  display_name?: string | null
  role_code?: string | null
  role_name?: string | null
  is_active: boolean
  assigned_by?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface ScopeGroup {
  resource: string
  table: string
  unassigned: number
  items: Array<{
    ref: string
    label?: string | null
    created_at?: string | null
    environment_id?: string | null
    derivable_project_hint?: {
      campaign_id: string
      campaign_code?: string | null
      project_name?: string | null
      note: string
    } | null
  }>
}

/** GET /api/v1/admin/roles —— 角色 + 权限矩阵（真实表） */
export function listAdminRoles(): Promise<{ total: number; items: AdminRoleRow[]; scope_note: string }> {
  return apiRequest('/admin/roles')
}

/** GET /api/v1/admin/members —— 项目成员关系（含停用），可按项目过滤 */
export function listProjectMembers(campaignId?: string): Promise<{ total: number; items: ProjectMemberRow[] }> {
  const query = campaignId ? `?campaign_id=${encodeURIComponent(campaignId)}` : ''
  return apiRequest(`/admin/members${query}`)
}

/** POST /api/v1/admin/members —— 分配项目角色（重复分配会复用并重新启用，不产生重复行） */
export function assignProjectMember(payload: {
  campaign_id: string
  username: string
  role_code: string
}): Promise<ProjectMemberRow> {
  return apiRequest('/admin/members', { method: 'POST', body: payload })
}

/** PATCH /api/v1/admin/members/{id} —— 启用/停用成员关系（停用后立即失去项目访问权） */
export function setProjectMemberActive(
  membershipId: string,
  isActive: boolean,
): Promise<{ id: string; is_active: boolean }> {
  return apiRequest(`/admin/members/${encodeURIComponent(membershipId)}`, {
    method: 'PATCH',
    body: { is_active: isActive },
  })
}

/** DELETE /api/v1/admin/members/{id} —— 移除成员关系（后端返回 204，无响应体） */
export function removeProjectMember(membershipId: string): Promise<void> {
  return apiRequest(`/admin/members/${encodeURIComponent(membershipId)}`, { method: 'DELETE' })
}

/** GET /api/v1/admin/project-scope/unassigned —— 待归属数据（project_id 为空的历史记录） */
export function listUnassignedScope(): Promise<{
  total_unassigned: number
  groups: ScopeGroup[]
  policy: string
}> {
  return apiRequest('/admin/project-scope/unassigned')
}

/** POST /api/v1/admin/project-scope/assign —— 全局管理员显式归属一条待归属记录 */
export function assignScopeOwner(payload: {
  resource: string
  ref: string
  campaign_id: string
}): Promise<{ resource: string; ref: string; project_id: string; campaign_code?: string | null }> {
  return apiRequest('/admin/project-scope/assign', { method: 'POST', body: payload })
}

/** GET /api/v1/admin/project-scope/handover —— 授权初始化清单（只读，不做任何分配） */
export function getProjectScopeHandover(): Promise<{
  projects: Array<{
    campaign_id: string
    campaign_code?: string | null
    name: string
    status?: string | null
    member_count: number
  }>
  users: Array<{
    user_id: string
    username: string
    display_name?: string | null
    legacy_role?: string | null
    is_superuser: boolean
    is_active: boolean
  }>
  memberships: Array<Record<string, unknown>>
  users_without_project: Array<Record<string, unknown>>
  auto_assignment: boolean
  note: string
}> {
  return apiRequest('/admin/project-scope/handover')
}
