import { apiRequest } from './http'

/**
 * 统一发现项（TASK-FIND-001 / 迁移 0028）前端服务层。
 *
 * 与后端 `backend/api/v1/findings.py` 一一对应：
 * - 列表 / 详情 / 历史：只读，需要 `finding.read` + 项目成员关系；
 * - 处置：`PATCH`，需要 `finding.manage`，只允许白名单流转（非法流转后端返回 422）。
 *
 * 本模块**没有**创建入口：发现项只能由真实执行结果产生（executor → record_findings），
 * 前端不允许手工造条目，避免把伪造数据写成"发现"。
 */

export type FindingStatus =
  | 'open'
  | 'triaged'
  | 'accepted'
  | 'fixed'
  | 'verified'
  | 'ignored'
  | 'false_positive'

export type FindingSeverity = 'critical' | 'high' | 'medium' | 'low' | 'info'

export interface FindingItem {
  id: string
  finding_id: string
  project_id: string
  project_code: string | null
  environment_id: string | null
  environment_code: string | null
  target_id: string | null
  task_id: string | null
  task_code: string | null
  execution_id: string | null
  tool_key: string
  tool_version: string | null
  fingerprint: string
  kind: string
  title: string
  severity: FindingSeverity
  status: FindingStatus
  status_label: string
  subject: string | null
  detail: string | null
  recommendation: string | null
  occurrences: number
  first_seen_at: string | null
  last_seen_at: string | null
  resolved_at: string | null
  verified_at: string | null
  assignee_id: string | null
  assignee_name: string | null
  resolution_note: string | null
  ignored_reason: string | null
  evidence_ids: string[]
  source: string | null
  created_at: string | null
  updated_at: string | null
  allowed_transitions: FindingStatus[]
}

export interface FindingEvent {
  event_id: string
  event_type: string
  from_status: string | null
  to_status: string | null
  actor_name: string | null
  note: string | null
  payload: Record<string, unknown>
  created_at: string | null
}

export interface FindingDetail extends FindingItem {
  events: FindingEvent[]
}

export interface FindingCounts {
  total: number
  open_total: number
  occurrences_total: number
  by_severity: Record<FindingSeverity, number>
  by_status: Record<FindingStatus, number>
}

export interface FindingListResponse {
  total: number
  counts: FindingCounts
  items: FindingItem[]
}

export interface FindingListParams {
  project_id?: string
  status?: string
  severity?: string
  tool_key?: string
  target_id?: string
  task_id?: string
  execution_id?: string
  limit?: number
}

/** 项目范围内的发现项列表 + 真实汇总：GET /api/v1/findings */
export function listFindings(params: FindingListParams = {}): Promise<FindingListResponse> {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.set(key, String(value))
  })
  const text = search.toString()
  return apiRequest<FindingListResponse>(`/findings${text ? `?${text}` : ''}`)
}

/** 发现项详情（含完整历史）：GET /api/v1/findings/{ref} */
export function getFinding(ref: string): Promise<FindingDetail> {
  return apiRequest<FindingDetail>(`/findings/${encodeURIComponent(ref)}`)
}

/** 发现项历史：GET /api/v1/findings/{ref}/events */
export function listFindingEvents(ref: string): Promise<FindingEvent[]> {
  return apiRequest<FindingEvent[]>(`/findings/${encodeURIComponent(ref)}/events`)
}

/** 处置发现项：PATCH /api/v1/findings/{ref}（白名单流转，非法流转 422） */
export function updateFinding(
  ref: string,
  payload: { status?: FindingStatus; severity?: FindingSeverity; assignee_id?: string; note?: string },
): Promise<FindingItem> {
  return apiRequest<FindingItem>(`/findings/${encodeURIComponent(ref)}`, {
    method: 'PATCH',
    body: payload,
  })
}
