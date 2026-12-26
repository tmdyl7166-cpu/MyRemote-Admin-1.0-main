import { apiRequest } from './http'

/**
 * Provider 凭据引用（只读展示）——复用既有 /api/v1/credentials 接口。
 *
 * 安全约束：后端只保存“秘密存放位置引用”，不接收也不返回秘密本身；
 * 前端只展示引用掩码/脱敏状态与可用性，绝不展示明文密钥。
 */
export interface CredentialReference {
  id: string
  credential_id: string
  name: string
  kind: string
  provider: string
  /** 非管理员视图中后端已掩码；管理员视图中也禁止在前端日志/错误中展开 */
  reference: string
  reference_masked?: boolean
  username?: string | null
  description?: string | null
  secret_fingerprint?: string | null
  status: string
  project_id?: string | null
  created_by?: string | null
  created_at?: string | null
  updated_at?: string | null
  rotated_at?: string | null
  last_used_at?: string | null
  last_used_by?: string | null
  availability?: boolean
}

export interface CredentialAvailability {
  credential_id: string
  provider: string
  status: string
  secret_never_returned: boolean
  availability: boolean
}

export function listCredentials(params: { project_id?: string; status_filter?: string } = {}): Promise<CredentialReference[]> {
  const search = new URLSearchParams()
  if (params.project_id) search.set('project_id', params.project_id)
  if (params.status_filter) search.set('status_filter', params.status_filter)
  const query = search.toString()
  return apiRequest<CredentialReference[]>(`/credentials${query ? `?${query}` : ''}`)
}

export function getCredentialAvailability(credentialRef: string): Promise<CredentialAvailability> {
  return apiRequest<CredentialAvailability>(`/credentials/${encodeURIComponent(credentialRef)}/availability`)
}