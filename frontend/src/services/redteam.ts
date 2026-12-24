// 红方设备测试中心（后端 /api/v1/redteam）：登记 → 心跳 → 授权 → 合成样本任务 → 证据
import { apiRequest } from './http'

export type LabScope = 'photo' | 'contact' | 'file'
export type LabTaskKind = 'photo_sample' | 'contact_sample' | 'file_sample'

export interface LabDevice {
  device_ref: string
  os_family: 'ios' | 'android' | 'windows'
  model?: string | null
  os_version?: string | null
  agent_version?: string | null
  status: 'PENDING' | 'ONLINE' | 'OFFLINE'
  online: boolean
  last_heartbeat?: string | null
  seconds_since_heartbeat?: number | null
  scopes: LabScope[]
  owner?: string | null
  environment_id?: string | null
  note?: string | null
  created_at?: string | null
  device_token?: string
  token_notice?: string
}

export interface LabConsent {
  scope: LabScope
  action: 'grant' | 'revoke'
  actor?: string | null
  reason?: string | null
  created_at?: string | null
}

export interface LabTask {
  task_ref: string
  kind: LabTaskKind
  status: 'QUEUED' | 'DONE' | 'REJECTED'
  payload?: Record<string, unknown> | null
  result?: { evidence?: { sha256?: string; synthetic?: boolean }; result?: Record<string, unknown> } | null
  reject_reason?: string | null
  created_by?: string | null
  created_at?: string | null
  completed_at?: string | null
}

export interface LabEvent {
  event_type: string
  device_ref?: string | null
  message: string
  payload?: Record<string, unknown> | null
  created_at?: string | null
}

export interface LabDeviceDetail extends LabDevice {
  consents: LabConsent[]
  tasks: LabTask[]
  events: LabEvent[]
}

export interface DownloadItem {
  os_family: 'ios' | 'android' | 'windows'
  label: string
  available: boolean
  filename?: string | null
  size_bytes?: number | null
  download_path?: string | null
  accepted_suffixes: string[]
  build_hint: string
}

export interface PortalCatalog {
  items: DownloadItem[]
  clients_root: string
}

export interface RedteamGuide {
  label: string
  what_it_does: string
  what_you_get: string[]
  what_it_wont_do: string[]
  scopes: Record<LabScope, string>
}

export function getRedteamGuide(): Promise<RedteamGuide> {
  return apiRequest<RedteamGuide>('/redteam/guide')
}

export function getPortalCatalog(): Promise<PortalCatalog> {
  return apiRequest<PortalCatalog>('/redteam/portal/catalog')
}

export function listLabDevices(limit = 50): Promise<{ items: LabDevice[]; total: number }> {
  return apiRequest(`/redteam/devices?limit=${limit}`)
}

export function getLabDevice(ref: string): Promise<LabDeviceDetail> {
  return apiRequest(`/redteam/devices/${encodeURIComponent(ref)}`)
}

export function registerLabDevice(payload: {
  os_family: string
  model?: string
  os_version?: string
  agent_version?: string
  environment_id?: string
  note?: string
}): Promise<LabDevice> {
  return apiRequest('/redteam/devices', { method: 'POST', body: payload })
}

export function setLabConsent(
  ref: string,
  payload: { scope: LabScope; action: 'grant' | 'revoke'; reason?: string },
): Promise<{ device_ref: string; scopes: LabScope[]; scopes_label: string[] }> {
  return apiRequest(`/redteam/devices/${encodeURIComponent(ref)}/consents`, { method: 'POST', body: payload })
}

export function revokeAllConsents(ref: string): Promise<{ device_ref: string; revoked: LabScope[] }> {
  return apiRequest(`/redteam/devices/${encodeURIComponent(ref)}/consents/revoke-all`, { method: 'POST', body: {} })
}

export function createLabTask(ref: string, kind: LabTaskKind): Promise<LabTask> {
  return apiRequest(`/redteam/devices/${encodeURIComponent(ref)}/tasks`, { method: 'POST', body: { kind } })
}

export function listLabEvents(limit = 30): Promise<{ items: LabEvent[] }> {
  return apiRequest(`/redteam/events?limit=${limit}`)
}
