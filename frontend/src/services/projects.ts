import { apiRequest } from './http'
import type { ApiProject, ProjectCreatePayload, ProjectUpdatePayload } from '../types/api'

/** 项目列表：GET /api/v1/projects（超管看全部，普通用户仅看自己创建的） */
export function listProjects(status?: string): Promise<ApiProject[]> {
  const query = status ? `?status_filter=${encodeURIComponent(status)}` : ''
  return apiRequest<ApiProject[]>(`/projects${query}`)
}

/** 项目详情：GET /api/v1/projects/{id} */
export function getProject(id: string): Promise<ApiProject> {
  return apiRequest<ApiProject>(`/projects/${encodeURIComponent(id)}`)
}

/** 创建项目：POST /api/v1/projects（仅超级管理员） */
export function createProject(payload: ProjectCreatePayload): Promise<ApiProject> {
  return apiRequest<ApiProject>('/projects', { method: 'POST', body: payload })
}

/** 编辑项目：PUT /api/v1/projects/{id} */
export function updateProject(id: string, payload: ProjectUpdatePayload): Promise<ApiProject> {
  return apiRequest<ApiProject>(`/projects/${encodeURIComponent(id)}`, { method: 'PUT', body: payload })
}

/** 删除项目：DELETE /api/v1/projects/{id}（仅超级管理员；有关联任务时后端转为归档） */
export function deleteProject(id: string): Promise<void> {
  return apiRequest<void>(`/projects/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
