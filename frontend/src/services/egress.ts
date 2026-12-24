// 攻击方出口配置（后端 /api/v1/egress）：代理 / 代理池 API / 出口 IP 查询 / 证书
import { apiRequest } from './http'
import type { EgressListResponse, EgressProfile, ExitIpResponse } from '../types/api'

export interface EgressProfilePayload {
  name: string
  kind: string
  endpoint?: string | null
  auth_ref?: string | null
  ca_bundle_path?: string | null
  client_cert_path?: string | null
  client_key_path?: string | null
  verify_tls?: boolean
  waiver_acknowledged?: boolean
  notes?: string | null
}

/** GET /api/v1/egress/profiles —— 配置列表 + 当前生效项 */
export function listEgressProfiles(): Promise<EgressListResponse> {
  return apiRequest<EgressListResponse>('/egress/profiles')
}

/** POST /api/v1/egress/profiles —— 新建配置（管理员） */
export function createEgressProfile(payload: EgressProfilePayload): Promise<EgressProfile> {
  return apiRequest<EgressProfile>('/egress/profiles', { method: 'POST', body: payload })
}

/** POST /api/v1/egress/profiles/{ref}/activate —— 启用（同类型互斥） */
export function activateEgressProfile(ref: string): Promise<{ profile: EgressProfile; detail: string }> {
  return apiRequest<{ profile: EgressProfile; detail: string }>(
    `/egress/profiles/${encodeURIComponent(ref)}/activate`,
    { method: 'POST' },
  )
}

/** POST /api/v1/egress/profiles/{ref}/deactivate —— 停用，回落直连 */
export function deactivateEgressProfile(ref: string): Promise<{ profile: EgressProfile; detail: string }> {
  return apiRequest<{ profile: EgressProfile; detail: string }>(
    `/egress/profiles/${encodeURIComponent(ref)}/deactivate`,
    { method: 'POST' },
  )
}

/** POST /api/v1/egress/profiles/{ref}/test —— 真实连通测试 */
export function testEgressProfile(
  ref: string,
  targetUrl?: string,
): Promise<{ profile: EgressProfile; result: Record<string, unknown> }> {
  return apiRequest<{ profile: EgressProfile; result: Record<string, unknown> }>(
    `/egress/profiles/${encodeURIComponent(ref)}/test`,
    { method: 'POST', body: { target_url: targetUrl ?? null } },
  )
}

/** DELETE /api/v1/egress/profiles/{ref} */
export function deleteEgressProfile(ref: string): Promise<{ deleted: string }> {
  return apiRequest<{ deleted: string }>(`/egress/profiles/${encodeURIComponent(ref)}`, {
    method: 'DELETE',
  })
}

/** GET /api/v1/egress/exit-ip —— 用当前出口查一次公网 IP */
export function getExitIp(): Promise<ExitIpResponse> {
  return apiRequest<ExitIpResponse>('/egress/exit-ip')
}
