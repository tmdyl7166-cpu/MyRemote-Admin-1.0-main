// 红方测试活动全链路台账 + 预先授权自动批准策略。只读数据，全部来自后端现有表聚合。
import { apiRequest } from './http'

export type LedgerSource = 'device_task' | 'project_task'

export interface LedgerAuthorization {
  basis: 'device_consent' | 'project_authorization' | 'none'
  summary: string
  active_scopes?: string[]
  revoked_scopes?: string[]
  last_granted_at?: string | null
  last_granted_by?: string | null
  history?: Array<{ scope: string; action: string; actor: string | null; reason: string | null; at: string | null }>
  project_code?: string | null
  project_name?: string | null
  status?: string | null
  authorized_by?: string | null
  reference?: string | null
  expires_at?: string | null
  authorized_targets?: string[] | null
  approvals?: Array<{ action: string; actor_id: string; comment: string | null; at: string | null }>
}

export interface LedgerRow {
  activity_id: string
  source: LedgerSource
  source_label: string
  technique_category: string
  project: { code: string | null; name: string | null; authorization: LedgerAuthorization }
  device: {
    ref: string | null
    target?: string | null
    os_family?: string | null
    model?: string | null
    status?: string | null
    last_heartbeat?: string | null
    platform?: string | null
    environment_id?: string | null
    online_rule?: string
  }
  device_impact: { recorded: boolean; summary: string }
  status: { code: string; label: string; reached: string[]; flags: Record<string, boolean> }
  data_produced: { evidence_count: number; data_types: string[]; result_present: boolean }
  retention: { evidence_stored: number; storage_locations: string[]; hash_status: string[] | null; summary: string }
  authorization: LedgerAuthorization
  timeline: Array<{ event_type: string; message: string; at: string | null }>
  missing_dimensions: string[]
}

export interface LedgerResponse {
  total: number
  limit: number
  offset: number
  items: LedgerRow[]
  summary: {
    by_source: Record<string, number>
    by_status: Record<string, number>
    with_evidence: number
    with_authorization_basis: number
    stage_counts: Record<string, number>
  }
  dimension_gaps: string[]
  note: string
  generated_at: string
}

export function getActivityLedger(params: {
  limit?: number
  offset?: number
  source?: LedgerSource | ''
}): Promise<LedgerResponse> {
  const search = new URLSearchParams()
  if (params.limit) search.set('limit', String(params.limit))
  if (params.offset) search.set('offset', String(params.offset))
  if (params.source) search.set('source', params.source)
  const qs = search.toString()
  return apiRequest<LedgerResponse>(`/redteam/activity-ledger${qs ? `?${qs}` : ''}`, { timeoutMs: 30000 })
}

export interface ApprovalPolicy {
  policy_version: string
  precedence: string[]
  precedence_note: string
  rules: Array<{ id: string; name: string; decision: string; detail: string }>
  sensitive_categories: Array<{ key: string; label: string }>
  boundary: string[]
}

export interface ApprovalPreview {
  policy_version: string
  decision: 'AUTO_APPROVE' | 'MANUAL_REVIEW' | 'DENY'
  decision_label: string
  reason: string
  matched_rules: Array<{ rule: string; decision: string; reason: string }>
  evidence: {
    project_found: boolean
    project_code?: string | null
    authorization_status: string | null
    expires_at: string | null
    authorized_targets: string[]
    requested_targets: string[]
    outside_targets: string[]
    sensitive_categories: string[]
    revoked_scopes: string[]
    device_found: boolean
  }
  requested: {
    project_id: string | null
    targets: string[]
    data_categories: string[]
    is_new_subject: boolean
    device_ref: string | null
  }
  writes_performed: boolean
  write_path_note: string
  generated_at: string
}

export function getApprovalPolicy(): Promise<ApprovalPolicy> {
  return apiRequest<ApprovalPolicy>('/platform/approval-policy')
}

export function previewApproval(payload: {
  project_id?: string
  targets: string[]
  data_categories: string[]
  is_new_subject: boolean
  device_ref?: string
}): Promise<ApprovalPreview> {
  return apiRequest<ApprovalPreview>('/platform/approval-policy/preview', { method: 'POST', body: payload })
}
