// 本地模型中心真实 API 客户端（TASK-LOCAL-AI-P3-001 / P3A-08）
// 统一走 services/http.ts（JWT 注入 / 错误归一化 / 超时 / 取消），不绕过后端鉴权。
import { apiRequest } from './http'

export type ModelFormat = 'GGUF' | string

export interface ModelCapability {
  capability_key: string
  capability_value: Record<string, unknown> | null
  verified: boolean
  verification_ref: string | null
  created_at?: string | null
  updated_at?: string | null
  version_ref?: string
  version?: string
  model_ref?: string
  model_name?: string
}

export interface ModelVersion {
  version_ref: string
  version: string
  format: ModelFormat
  storage_ref: string
  file_name: string
  file_size: number
  sha256: string
  architecture: string | null
  quantization: string | null
  context_length: number | null
  source: string | null
  model_metadata: Record<string, unknown> | null
  status: string
  file_status: string
  validated_at: string | null
  created_at: string
  updated_at: string | null
  capabilities: ModelCapability[]
  unified_status?: string
  instance_count?: number
  model_ref?: string
  model_name?: string
}

export interface ModelInstance {
  instance_ref: string
  model_ref?: string
  model_name?: string
  version_ref?: string
  version?: string
  version_status?: string
  project_ref?: string | null
  project_name?: string | null
  runtime: string
  host: string | null
  port: number | null
  pid: number | null
  status: string
  runtime_config: RuntimeConfig
  resource_summary: ResourceMetrics | null
  error_code: string | null
  error_message: string | null
  started_at: string | null
  stopped_at: string | null
  last_health_check: string | null
  created_at: string
  updated_at: string | null
  unified_status?: string
  live?: ModelInstanceLive
  effective_status?: string
  live_status?: string
  effective_error_code?: string | null
  needs_attention?: boolean
  stop_result?: {
    stopped: boolean
    forced: boolean
    already_exited: boolean
    exit_code: number | null
    detail: string | null
  }
}

export interface RuntimeConfig {
  context_length?: number
  threads?: number
  gpu_layers?: number
  parallel?: number
}

export interface ResourceMetrics {
  available: boolean
  memory_rss_bytes?: number | null
  cpu_time_seconds?: number | null
  gpu_available?: boolean | null
  gpu_memory_bytes?: number | null
  detail?: string | null
}

export interface ModelInstanceLive {
  alive: boolean
  identity_matches: boolean
  healthy: boolean
  detail: string | null
  error_code: string | null
  metrics?: ResourceMetrics | null
  checked_at?: string | null
}

export interface ModelArtifact {
  model_ref: string
  artifact_ref?: string
  name: string
  description: string | null
  family: string | null
  source: string | null
  format: ModelFormat
  status: string
  project_ref: string | null
  project_name: string | null
  created_at: string
  updated_at: string | null
  version_count: number
  latest_version: ModelVersion | null
  versions: ModelVersion[]
  can_load: boolean
  file_status: string
  quantization: string | null
  context_length: number | null
  file_size: number
  sha256: string | null
  storage_ref: string | null
  capabilities_declared: number
  capabilities_verified: number
  unified_status?: string
  instances?: ModelInstance[]
}

export interface ModelTestRun {
  test_run_ref: string
  trace_id: string | null
  test_type: string
  status: string
  latency_ms: number | null
  first_token_latency_ms: number | null
  tokens_per_second: number | null
  prompt_tokens: number | null
  completion_tokens: number | null
  memory_usage: ResourceMetrics | null
  result_summary: Record<string, unknown> | null
  error_code: string | null
  error_message: string | null
  evidence_ref: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  project_ref: string | null
  project_name: string | null
  model_ref: string | null
  model_name: string | null
  version_ref: string | null
  version: string | null
  instance_ref: string | null
}

export interface ModelScanItem {
  storage_ref: string
  file_name: string
  file_size: number | null
  sha256: string | null
  format: string
  format_version: number | null
  tensor_count: number | null
  metadata_count: number | null
  supported: boolean
  valid: boolean
  registered: boolean
  duplicate: boolean
  duplicate_of: { artifact_ref?: string | null; version_ref?: string | null; storage_ref?: string | null } | null
  error_code: string | null
  error_message: string | null
}

export interface ModelScanResult {
  storage_available: boolean
  error_code: string | null
  detail: string | null
  items: ModelScanItem[]
  truncated: boolean
  skipped_symlinks: number
  scanned_at: string | null
  known_registered_hashes?: number
}

export interface StorageStatus {
  configured: boolean
  available: boolean
  error_code: string | null
  detail: string
}

export interface RuntimeSummary {
  runtime: string
  status: string
  available: boolean
  version: string | null
  detail_code: string | null
  detail: string
  host: string
}

export interface RuntimeStatus {
  runtime: string
  status: string
  available: boolean
  version: string | null
  executable_configured: boolean
  executable_available: boolean
  executable_name: string
  host: string
  port_range: string
  detail_code: string | null
  detail: string
  storage: StorageStatus
  active_instances: number
  running_instances: number
  unhealthy_instances: number
  checked_at: string
  runtime_poc_status: string
}

export interface RuntimeCapabilities {
  runtime: string
  available: boolean
  detected_version: string | null
  supported_formats: string[]
  supported_inference_types: string[]
  default_host: string
  port_range: string
  supported_parameters: Record<string, { min: number; max: number; default: number }>
  inference_limits?: Record<string, number>
  gpu_acceleration?: string
  notes?: string
  storage?: StorageStatus
  runtime_poc_status?: string
}

export interface ModelsOverview {
  total_models: number
  registered_models: number
  available_models: number
  loaded_models: number
  running_instances: number
  abnormal_instances: number
  active_instances: number
  total_instances: number
  total_test_runs: number
  recent_test_runs: ModelTestRun[]
  runtime: RuntimeSummary
  storage: StorageStatus
  runtime_poc_status: string
  generated_at: string
}

export interface ListResponse<T> {
  items: T[]
  total: number
  limit?: number
  offset?: number
}

function qs(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

function modelPath(modelRef: string, suffix = ''): string {
  return `/models/${encodeURIComponent(modelRef)}${suffix}`
}

export interface RegisterModelPayload {
  name: string
  description?: string
  family?: string
  source?: string
  version: string
  storage_ref: string
  architecture?: string
  quantization?: string
  context_length?: number
  expected_sha256?: string
  capabilities?: string[]
  project_ref?: string
}

export interface UpdateModelPayload {
  name?: string
  description?: string
  family?: string
  source?: string
}

export interface CreateInstancePayload {
  version_ref?: string
  project_ref?: string
  runtime_config?: RuntimeConfig
}

export interface CreateTestRunPayload {
  instance_ref?: string
  version_ref?: string
  project_ref?: string
  test_type?: string
  prompt: string
  max_tokens?: number
  temperature?: number
  system_prompt?: string
  capability_key?: string
}

export function listModels(
  params: { q?: string; project_id?: string; status?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ListResponse<ModelArtifact>> {
  return apiRequest<ListResponse<ModelArtifact>>(`/models${qs(params)}`, { signal, timeoutMs: 20000 })
}

export function getModel(modelRef: string, signal?: AbortSignal): Promise<ModelArtifact> {
  return apiRequest<ModelArtifact>(modelPath(modelRef), { signal, timeoutMs: 20000 })
}

export function registerModel(payload: RegisterModelPayload): Promise<ModelArtifact> {
  return apiRequest<ModelArtifact>('/models', { method: 'POST', body: payload, timeoutMs: 60000 })
}

export function updateModel(modelRef: string, payload: UpdateModelPayload): Promise<ModelArtifact> {
  return apiRequest<ModelArtifact>(modelPath(modelRef), { method: 'PATCH', body: payload })
}

export function deleteModel(modelRef: string): Promise<{ deleted: boolean; model_ref: string; file_removed: boolean }> {
  return apiRequest(`/models/${encodeURIComponent(modelRef)}`, { method: 'DELETE' })
}

export function scanModels(): Promise<ModelScanResult> {
  return apiRequest<ModelScanResult>('/models/scan', { method: 'POST', timeoutMs: 60000 })
}

export function getModelsOverview(signal?: AbortSignal): Promise<ModelsOverview> {
  return apiRequest<ModelsOverview>('/models/overview', { signal, timeoutMs: 20000 })
}

export function listVersions(
  params: { model_ref?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ListResponse<ModelVersion>> {
  return apiRequest<ListResponse<ModelVersion>>(`/models/versions${qs(params)}`, { signal, timeoutMs: 20000 })
}

export function listCapabilities(
  params: { model_ref?: string } = {},
  signal?: AbortSignal,
): Promise<ListResponse<ModelCapability>> {
  return apiRequest<ListResponse<ModelCapability>>(`/models/capabilities${qs(params)}`, { signal, timeoutMs: 20000 })
}

export function listTestRuns(
  params: { model_ref?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ListResponse<ModelTestRun>> {
  return apiRequest<ListResponse<ModelTestRun>>(`/models/test-runs${qs(params)}`, { signal, timeoutMs: 20000 })
}

export function listInstances(
  params: { model_ref?: string; project_id?: string; status?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ListResponse<ModelInstance>> {
  return apiRequest<ListResponse<ModelInstance>>(`/models/instances${qs(params)}`, { signal, timeoutMs: 20000 })
}

export function createInstance(modelRef: string, payload: CreateInstancePayload): Promise<ModelInstance> {
  return apiRequest<ModelInstance>(modelPath(modelRef, '/instances'), { method: 'POST', body: payload })
}

export function loadInstance(instanceRef: string): Promise<ModelInstance> {
  return apiRequest<ModelInstance>(`/models/instances/${encodeURIComponent(instanceRef)}/load`, {
    method: 'POST',
    // 模型加载可能等待启动/健康检查超时（默认 60s），前端超时更宽
    timeoutMs: 90000,
  })
}

export function stopInstance(instanceRef: string): Promise<ModelInstance> {
  return apiRequest<ModelInstance>(`/models/instances/${encodeURIComponent(instanceRef)}/stop`, {
    method: 'POST',
    timeoutMs: 30000,
  })
}

export function getInstanceStatus(instanceRef: string, signal?: AbortSignal): Promise<ModelInstance> {
  return apiRequest<ModelInstance>(`/models/instances/${encodeURIComponent(instanceRef)}/status`, {
    signal,
    timeoutMs: 20000,
  })
}

export function healthCheckInstance(instanceRef: string): Promise<ModelInstance> {
  return apiRequest<ModelInstance>(`/models/instances/${encodeURIComponent(instanceRef)}/health-check`, {
    method: 'POST',
    timeoutMs: 20000,
  })
}

export function createTestRun(modelRef: string, payload: CreateTestRunPayload): Promise<ModelTestRun> {
  return apiRequest<ModelTestRun>(modelPath(modelRef, '/test-runs'), {
    method: 'POST',
    body: payload,
    // 真实推理默认超时 120s，前端留出余量
    timeoutMs: 150000,
  })
}

export function getRuntimeStatus(signal?: AbortSignal): Promise<RuntimeStatus> {
  return apiRequest<RuntimeStatus>('/models/runtime/status', { signal, timeoutMs: 20000 })
}

export function getRuntimeCapabilities(signal?: AbortSignal): Promise<RuntimeCapabilities> {
  return apiRequest<RuntimeCapabilities>('/models/runtime/capabilities', { signal, timeoutMs: 20000 })
}