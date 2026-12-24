import { API_BASE } from './api'
import { ApiError, apiRequest, readStoredAuth } from './http'
import type { ApiReport } from '../types/api'

export interface ReportQuery {
  project_id?: string
  task_id?: string
  limit?: number
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

/** 报告列表（不含 content）：GET /api/v1/reports */
export function listReports(query: ReportQuery = {}): Promise<ApiReport[]> {
  return apiRequest<ApiReport[]>(
    `/reports${buildQuery({ project_id: query.project_id, task_id: query.task_id, limit: query.limit })}`,
  )
}

/** 报告详情（含结构化 content）：GET /api/v1/reports/{ref} */
export function getReport(reportRef: string): Promise<ApiReport> {
  return apiRequest<ApiReport>(`/reports/${encodeURIComponent(reportRef)}`)
}

/** 对已执行任务生成报告：POST /api/v1/tasks/{taskRef}/reports（仅管理员） */
export function generateTaskReport(taskRef: string): Promise<ApiReport> {
  return apiRequest<ApiReport>(`/tasks/${encodeURIComponent(taskRef)}/reports`, { method: 'POST', body: {} })
}

export interface ReportDownload {
  blob: Blob
  filename: string
}

/** 导出报告：GET /api/v1/reports/{ref}/download?format=markdown|html */
export async function downloadReport(
  reportRef: string,
  format: 'markdown' | 'html',
): Promise<ReportDownload> {
  const headers: Record<string, string> = {}
  const stored = readStoredAuth()
  if (stored?.access_token) headers.Authorization = `Bearer ${stored.access_token}`
  let res: Response
  try {
    res = await fetch(
      `${API_BASE}/reports/${encodeURIComponent(reportRef)}/download?format=${format}`,
      { headers },
    )
  } catch {
    throw new ApiError(0, '无法连接后端 API，请确认后端服务已启动')
  }
  if (!res.ok) {
    throw new ApiError(res.status, res.status === 404 ? '报告不存在' : `导出失败（HTTP ${res.status}）`)
  }
  return {
    blob: await res.blob(),
    filename: `${reportRef}.${format === 'html' ? 'html' : 'md'}`,
  }
}
