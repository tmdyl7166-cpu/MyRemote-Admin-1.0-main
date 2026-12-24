import { API_BASE } from './api'
import { ApiError, apiRequest, readStoredAuth } from './http'
import type { ApiEvidence, ApiEvidenceVerifyResponse } from '../types/api'

export interface EvidenceQuery {
  task_id?: string
  campaign_id?: string
  marker_id?: string
  data_type?: string
  hash_status?: string
  limit?: number
}

/** 原始证据元数据列表：GET /api/v1/evidence（只读） */
export function listEvidence(query: EvidenceQuery = {}): Promise<ApiEvidence[]> {
  const search = new URLSearchParams()
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const text = search.toString()
  return apiRequest<ApiEvidence[]>(`/evidence${text ? `?${text}` : ''}`)
}

/** 单条证据元数据：GET /api/v1/evidence/{ref} */
export function getEvidence(evidenceRef: string): Promise<ApiEvidence> {
  return apiRequest<ApiEvidence>(`/evidence/${encodeURIComponent(evidenceRef)}`)
}

/** 只读完整性校验：GET /api/v1/evidence/{ref}/verify（重新计算 SHA-256，不写库） */
export function verifyEvidence(evidenceRef: string): Promise<ApiEvidenceVerifyResponse> {
  return apiRequest<ApiEvidenceVerifyResponse>(`/evidence/${encodeURIComponent(evidenceRef)}/verify`)
}

export interface EvidenceDownload {
  blob: Blob
  filename: string
  sha256: string | null
}

/** 下载原始证据字节：GET /api/v1/evidence/{ref}/download（只读） */
export async function downloadEvidence(evidenceRef: string): Promise<EvidenceDownload> {
  const headers: Record<string, string> = {}
  const stored = readStoredAuth()
  if (stored?.access_token) headers.Authorization = `Bearer ${stored.access_token}`
  let res: Response
  try {
    res = await fetch(`${API_BASE}/evidence/${encodeURIComponent(evidenceRef)}/download`, { headers })
  } catch {
    throw new ApiError(0, '无法连接后端 API，请确认后端服务已启动')
  }
  if (!res.ok) {
    throw new ApiError(res.status, res.status === 404 ? '证据文件不存在' : `下载失败（HTTP ${res.status}）`)
  }
  const blob = await res.blob()
  return {
    blob,
    filename: `${evidenceRef}.bin`,
    sha256: res.headers.get('X-Evidence-SHA256'),
  }
}
