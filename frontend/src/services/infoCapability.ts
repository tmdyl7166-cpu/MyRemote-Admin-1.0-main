// 红方「信息获取能力」接口封装（/api/v1/redteam/info/*）。
// 只读：能力目录 + 统一结果结构 + 结果记录；前端不补数字、不造样例数据。
import { apiRequest } from './http'

export type CapabilityStatus = 'NOT_DEVELOPED' | 'RESERVED' | 'CONNECTED' | 'TESTABLE'
export type ResultStatus = 'IDENTIFIED' | 'ACQUIRED' | 'NOT_FOUND' | 'FAILED' | 'NEEDS_REVIEW'

export const CAPABILITY_STATUS_COLOR: Record<string, string> = {
  NOT_DEVELOPED: 'default',
  RESERVED: 'blue',
  CONNECTED: 'green',
  TESTABLE: 'cyan',
}

export const RESULT_STATUS_COLOR: Record<string, string> = {
  IDENTIFIED: 'blue',
  ACQUIRED: 'green',
  NOT_FOUND: 'default',
  FAILED: 'red',
  NEEDS_REVIEW: 'gold',
}

export const SENSITIVITY_COLOR: Record<string, string> = {
  LOW: 'default',
  MEDIUM: 'blue',
  HIGH: 'orange',
  CRITICAL: 'red',
}

export interface InfoField {
  key: string
  label: string
  type: string
  note: string
}

export interface InfoSource {
  kind: string
  ref: string
  note: string
  exists: boolean
  rows: number | null
}

export interface InfoCategorySummary {
  key: string
  code: string
  name: string
  purpose: string
  sensitivity: string
  sensitivity_label: string
  high_sensitivity: boolean
  fields: InfoField[]
  field_count: number
  sources: InfoSource[]
  authorization: string
  retention: string
  blockers: string[]
  next_step: string
  counts_by_status: Record<string, number>
  capability_status: CapabilityStatus | string
  capability_status_label: string
  capability_reason: string
  result_status: ResultStatus | string | null
  result_status_label: string | null
  records_total: number
}

export interface StatusItem {
  code: string
  label: string
  level: 'capability' | 'result' | string
  meaning: string
}

export interface InfoOverview {
  categories_total: number
  fields_total: number
  by_capability_status: Record<string, number>
  by_capability_status_label: Record<string, string>
  by_result_status: Record<string, number>
  by_result_status_label: Record<string, string>
  records_total: number
  high_sensitivity_total: number
  categories: InfoCategorySummary[]
  taxonomy: StatusItem[]
  source_types: { code: string; label: string }[]
  sensitivity_scale: { code: string; label: string }[]
  review_status_scale: { code: string; label: string }[]
  note: string
  generated_at: string
}

export interface InfoRecord {
  record_ref: string
  category: string
  category_name: string
  category_code: string | null
  sub_type: string | null
  title: string
  source_type: string
  source_type_label: string
  source_label: string | null
  summary: string | null
  payload: Record<string, unknown>
  status: string
  status_label: string
  sensitivity: string
  sensitivity_label: string
  risk_level: string | null
  target_ref: string | null
  project_id: string | null
  task_id: string | null
  device_ref: string | null
  tool_key: string | null
  authorization_ref: string | null
  approval_ref: string | null
  is_stored: boolean
  storage_location: string | null
  retention_until: string | null
  evidence_id: string | null
  review_status: string
  review_status_label: string
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
  discovered_at: string | null
  created_at: string | null
}

export interface InfoPlatformProfile {
  platform: string
  label: string
  package_types: string[]
  status: string
  status_label: string
  fields: { key: string; label: string }[]
  note?: string
}

export interface InfoCategoryDetail extends InfoCategorySummary {
  /** 跨平台软件档案（只有 I09 应用信息声明） */
  platform_profiles?: InfoPlatformProfile[]
  sample_structure: {
    note: string
    record_ref: string | null
    category: string
    category_label: string
    title: string | null
    source_type: string | null
    status: string | null
    sensitivity: string
    fields: Record<string, null>
    management_fields: string[]
  }
  records: InfoRecord[]
}

export function getInfoCapabilities(): Promise<InfoOverview> {
  return apiRequest<InfoOverview>('/redteam/info/capabilities', { timeoutMs: 20000 })
}

export function getInfoCategory(key: string): Promise<InfoCategoryDetail> {
  return apiRequest<InfoCategoryDetail>(`/redteam/info/capabilities/${key}`, { timeoutMs: 20000 })
}

export function listInfoRecords(category?: string): Promise<{ total: number; items: InfoRecord[] }> {
  const query = category ? `?category=${encodeURIComponent(category)}` : ''
  return apiRequest(`/redteam/info/records${query}`, { timeoutMs: 20000 })
}
