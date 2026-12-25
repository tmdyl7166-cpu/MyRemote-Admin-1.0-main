import { apiRequest } from './http'

/** 能力清单条目：`implemented` 带 data/表名，`not_implemented` 带 NOT_IMPLEMENTED 状态 */
export interface ProjectCapabilityItem {
  key: string
  label: string
  evidence?: string
  status?: string
}

export interface ProjectProfileCapabilities {
  implemented: ProjectCapabilityItem[]
  not_implemented: ProjectCapabilityItem[]
}

export interface ProjectProfileEntrypoint {
  kind?: string
  path?: string
  note?: string
}

/** GET /projects/{id}/profile —— 项目源码档案（exists=false 表示尚未建立） */
export interface ProjectProfile {
  project: { id: string; campaign_id: string; name: string; status: string }
  exists: boolean
  source_kind: string | null
  repo_url: string | null
  repo_path: string | null
  branch: string | null
  commit_sha: string | null
  /** 只表示"是否配置了凭据引用"，后端不回显引用值 */
  has_credential_ref: boolean
  tech_stack: string[] | null
  entrypoints: ProjectProfileEntrypoint[] | null
  build_hint: string | null
  run_hint: string | null
  profile_status: string
  pending_reason: string | null
  last_scan_id: string | null
  last_scanned_at: string | null
  updated_at: string | null
  capabilities: ProjectProfileCapabilities
}

export interface ProjectProfilePayload {
  source_kind?: string
  repo_path?: string
  repo_url?: string
  branch?: string
  credential_ref?: string
  tech_stack?: string[]
  build_hint?: string
  run_hint?: string
}

export interface ScanRisk {
  type: string
  severity: string
  count: number
  evidence: string[]
  note: string
}

export interface ScanLanguage {
  name: string
  files: number
  share: number
}

export interface ScanDependency {
  manager: string
  file: string
  count: number | null
  packages: string[]
  note?: string
}

export interface ScanModule {
  name: string
  files: number
}

/** 一次静态扫描记录；列表接口不含 languages/dependencies 等明细字段 */
export interface ProjectSourceScan {
  id: string
  scan_id: string
  project_id: string
  trigger: string
  status: string
  source_path: string | null
  branch: string | null
  commit_sha: string | null
  file_total: number | null
  evidence_id: string | null
  error: string | null
  created_by: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string | null
  languages?: ScanLanguage[]
  dependencies?: ScanDependency[]
  configs?: string[]
  entrypoints?: ProjectProfileEntrypoint[]
  modules?: ScanModule[]
  risks?: ScanRisk[]
  build_hint?: string | null
  run_hint?: string | null
}

/** GET /projects/{id}/profile */
export function getProjectProfile(projectId: string): Promise<ProjectProfile> {
  return apiRequest<ProjectProfile>(`/projects/${encodeURIComponent(projectId)}/profile`)
}

/** PUT /projects/{id}/profile —— 需要 developer.center.project.manage（仅超管/管理员） */
export function saveProjectProfile(projectId: string, payload: ProjectProfilePayload): Promise<ProjectProfile> {
  return apiRequest<ProjectProfile>(`/projects/${encodeURIComponent(projectId)}/profile`, {
    method: 'PUT',
    body: payload,
  })
}

/** POST /projects/{id}/source-scans —— 只读静态扫描，不执行仓库代码 */
export function createProjectSourceScan(
  projectId: string,
  payload: { path?: string; trigger?: string } = {},
): Promise<ProjectSourceScan> {
  return apiRequest<ProjectSourceScan>(`/projects/${encodeURIComponent(projectId)}/source-scans`, {
    method: 'POST',
    body: payload,
  })
}

/** GET /projects/{id}/source-scans —— 扫描历史（不含明细） */
export function listProjectSourceScans(
  projectId: string,
  limit = 20,
): Promise<{ project_id: string; total: number; items: ProjectSourceScan[] }> {
  return apiRequest(`/projects/${encodeURIComponent(projectId)}/source-scans?limit=${limit}`)
}

/** GET /projects/{id}/source-scans/{scanId} —— 扫描明细 */
export function getProjectSourceScan(projectId: string, scanId: string): Promise<ProjectSourceScan> {
  return apiRequest<ProjectSourceScan>(
    `/projects/${encodeURIComponent(projectId)}/source-scans/${encodeURIComponent(scanId)}`,
  )
}
