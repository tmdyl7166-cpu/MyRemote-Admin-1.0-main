// 真实后端 API 数据类型（与 backend/api/v1/*.py 响应保持一致）

export type UserRole = 'admin' | 'observer' | 'operator'

export interface BackendUser {
  id: string
  username: string
  email: string
  is_superuser: boolean
  is_active: boolean
  roles: string[]
  /** 后端 users.role：admin 管理员 / observer 只读观察者 / operator 普通测试用户（迁移 0018） */
  role?: UserRole
  /** 模块权限（迁移 0018）：admin/superuser 不受限；operator 只在这些模块内可写 */
  permissions?: string[]
  /** 展示名（迁移 0017，如「夜灵」）；为空时界面回退 username */
  display_name?: string | null
}

/** GET /api/v1/admin/dashboard —— 全部为后端真实表计数 */
export interface AdminDashboard {
  generated_at: string
  viewer: { user_id: string; username: string; role: UserRole }
  system: { database: string; schema_revision_note: string; worker_mode: string }
  projects: { total: number }
  environments: {
    total: number
    by_status: Record<string, number>
    isolation_verified: number
    targets: number
    last_checks: number
  }
  capabilities: {
    tools_total: number
    tools_by_status: Record<string, number>
    credentials_total: number
    credentials_by_status: Record<string, number>
  }
  tasks: { total: number; by_status: Record<string, number>; pending_approval: number }
  evidence: { total: number; hash_verification: Record<string, number> }
  findings: { implemented: boolean; total: number; note?: string }
  reports: { implemented: boolean; total: number; note?: string }
  defense: { implemented: boolean; note?: string }
  recent_events: {
    event_id: string | null
    task_id: string | null
    event_type: string | null
    status: string | null
    message: string | null
    created_at: string | null
  }[]
  data_sources: string[]
}

/** GET /api/v1/admin/system —— 用户/管理员/观察者真实计数 */
export interface AdminSystemOverview {
  generated_at: string
  users: { total: number; admins: number; observers: number }
  schema_revision_note: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: BackendUser
}

/**
 * 后端 TestCampaigns.scope 为自由 JSON 对象。
 * 项目管理页面使用 items / environment / owner 字段保存授权范围与元数据。
 */
export interface ProjectScope {
  items?: string[]
  environment?: string
  owner?: string
  [key: string]: unknown
}

export interface ApiProject {
  id: string
  campaign_id: string
  name: string
  description: string | null
  scope: ProjectScope | null
  status: string
  start_date: string | null
  end_date: string | null
  created_by: string | null
  created_at: string
}

export interface ProjectCreatePayload {
  campaign_id: string
  name: string
  description?: string
  scope?: ProjectScope
  start_date?: string
  end_date?: string
}

export interface ProjectUpdatePayload {
  name?: string
  description?: string
  scope?: ProjectScope
  status?: string
  start_date?: string
  end_date?: string
}

/** 项目授权信息（写入 scope.authorization，Policy Engine 校验依据） */
export interface ProjectAuthorization {
  status: 'authorized' | 'pending' | 'expired'
  expires_at?: string
  reference?: string
  [key: string]: unknown
}

// --- 测试环境（backend/api/v1/environments.py）---

export interface ApiEnvironmentTarget {
  id: string
  target_id: string
  environment_id: string
  name: string
  target_type: string
  address: string
  port: number | null
  path: string | null
  protocol: string
  enabled: boolean
  notes: string | null
  created_by: string | null
  created_at: string
  /** 环境检查通过后固定的解析地址列表（后端 EnvironmentTargets.verified_ips） */
  verified_ips: string[]
  /** 最近一次通过环境检查并固定目标地址的时间 */
  verified_at: string | null
}

export interface ApiPolicyCheckItem {
  name: string
  passed: boolean
  detail: string
}

export interface ApiEnvironmentCheck {
  id: string
  check_id: string
  environment_id: string
  status: string
  checks: ApiPolicyCheckItem[]
  results: Array<Record<string, unknown>>
  checked_by: string | null
  checked_at: string
}

export interface ApiEnvironment {
  id: string
  environment_id: string
  name: string
  env_type: string
  isolation_level: string
  project_id: string
  project_code: string | null
  project_name: string | null
  status: string
  network_cidr: string
  description: string | null
  config: Record<string, unknown>
  authorization_status: string
  authorized_by: string | null
  authorization_reference: string | null
  authorization_expires_at: string | null
  isolation_verified: boolean
  /** 后端保存的真实隔离证据（检查通过后写入，修改配置/目标会清空） */
  isolation_evidence: Record<string, unknown> | null
  isolation_verified_at: string | null
  last_check_status: string | null
  last_check_at: string | null
  created_by: string | null
  created_at: string
  updated_at: string | null
  target_count: number
  targets?: ApiEnvironmentTarget[]
  latest_check?: ApiEnvironmentCheck | null
  /** A2 环境识别快照（POST /environments/{id}/recognize 写入） */
  recognition?: EnvironmentRecognition | null
  recognized_at?: string | null
}

export interface RecognitionHttpProbe {
  reachable: boolean
  url: string
  status_code: number | null
  server: string | null
  powered_by: string | null
  content_type: string | null
  title: string | null
  detail: string
}

export interface RecognitionTarget {
  target_id: string
  name: string
  target_type: string
  address: string
  port: number | null
  verified_ips: string[]
  reachable: boolean
  transport: string | null
  service: string | null
  banner: string | null
  http: RecognitionHttpProbe | null
  os_hint: string | null
  notes: string[]
}

export interface RecognitionCapability {
  capability_key: string
  name: string
  status: string
  runner_key: string | null
  runner_available: boolean
  supported_target_types: string[]
  matched_targets: string[]
  executable: boolean
  reason: string
}

export interface RecognitionDependency {
  name: string
  ok: boolean
  detail: string
}

export interface EnvironmentRecognition {
  environment_id: string
  environment_name: string
  env_type: string
  isolation_level: string
  generated_at: string
  target_count: number
  targets: RecognitionTarget[]
  services: string[]
  os_hints: string[]
  capabilities: RecognitionCapability[]
  executable_capabilities: string[]
  dependencies: RecognitionDependency[]
  warnings: string[]
  method: string
}

export interface EnvironmentCreatePayload {
  name: string
  environment_id?: string
  env_type: string
  isolation_level: string
  project_id: string
  network_cidr: string
  description?: string
  config?: Record<string, unknown>
  authorization_status?: string
  authorized_by?: string
  authorization_reference?: string
  authorization_expires_at?: string
}

export interface EnvironmentUpdatePayload {
  name?: string
  env_type?: string
  isolation_level?: string
  network_cidr?: string
  description?: string
  config?: Record<string, unknown>
  authorization_status?: string
  authorized_by?: string
  authorization_reference?: string
  authorization_expires_at?: string
}

export interface TargetCreatePayload {
  name: string
  target_type: string
  address: string
  port?: number
  path?: string
  protocol?: string
  notes?: string
}

// --- 场景库（backend/api/v1/scenarios.py）---

export interface ApiScenario {
  id: string
  scenario_id: string
  name: string
  category: string
  version: string
  description: string | null
  execution_conditions: Record<string, unknown>
  allowed_tools: string[]
  authorization_requirement: string
  expected_result: string | null
  evidence_requirements: Record<string, unknown>
  risk_level: string
  status: string
  created_by: string | null
  created_at: string
  updated_at: string | null
}

export interface ScenarioCreatePayload {
  scenario_id?: string
  name: string
  category: string
  version?: string
  description?: string
  execution_conditions?: Record<string, unknown>
  allowed_tools?: string[]
  authorization_requirement?: string
  expected_result?: string
  evidence_requirements?: Record<string, unknown>
  risk_level?: string
  status?: string
}

export interface ApiScenarioCategorySummary {
  category: string
  total: number
  active: number
  draft: number
  archived: number
}

// --- 工具注册表（backend/api/v1/tools.py）---

export interface ApiTool {
  id: string
  tool_id: string
  name: string
  category: string
  purpose: string | null
  version: string
  plugin_key: string
  runtime: string
  environment_requirements: Record<string, unknown>
  authorization_requirement: string
  resource_limits: Record<string, unknown>
  timeout_seconds: number
  execution_status: string
  enabled: boolean
  risk_level: string
  executor_available: boolean
  runnable: boolean
  created_at: string
  updated_at: string | null
}

export interface ApiRunner {
  runner_key: string
  name: string
  version: string
  purpose: string
  category: string
  authorization_requirement: string
  default_max_requests: number
  default_max_file_bytes: number
  runtime: string
}

export interface ToolUpdatePayload {
  enabled?: boolean
  execution_status?: string
  timeout_seconds?: number
  authorization_requirement?: string
}

// --- 测试任务（backend/api/v1/tasks.py）---

export interface ApiPolicyResult {
  evaluation_id: string
  stage: string
  decision: 'allow' | 'deny' | 'requires_approval' | string
  requires_approval: boolean
  checks: ApiPolicyCheckItem[]
  reasons: string[]
}

export interface ApiTask {
  id: string
  task_id: string
  name: string
  description: string | null
  campaign_id: string
  campaign_code: string | null
  campaign_name: string | null
  environment_id: string
  environment_code: string | null
  environment_name: string | null
  scenario_id: string
  scenario_code: string | null
  scenario_name: string | null
  tool_id: string
  tool_code: string | null
  tool_name: string | null
  plugin_key: string | null
  target: string
  priority: number
  status: string
  policy_decision: string | null
  evidence_requirements: Record<string, unknown>
  created_by: string | null
  created_at: string
  updated_at: string | null
  submitted_at: string | null
  approved_at: string | null
  approved_by: string | null
  paused_at: string | null
  reject_reason: string | null
  started_at: string | null
  completed_at: string | null
  policy?: ApiPolicyResult
}

export interface TaskCreatePayload {
  name: string
  description?: string
  campaign_id: string
  environment_id: string
  scenario_id: string
  tool_id: string
  target: string
  priority?: number
  evidence_requirements?: Record<string, unknown>
}

export interface TaskUpdatePayload {
  name?: string
  description?: string
  environment_id?: string
  scenario_id?: string
  tool_id?: string
  target?: string
  priority?: number
}

export interface ApiTaskExecution {
  id: string
  execution_id: string
  task_id: string
  runner_key: string
  status: string
  attempt_number: number
  started_at: string | null
  finished_at: string | null
  output_summary: string | null
  output: Record<string, unknown>
  error: string | null
  created_at: string
}

export interface ApiEvidence {
  id: string
  evidence_id: string
  task_id: string | null
  task_code: string | null
  campaign_code: string | null
  event_id: string | null
  marker_id: string | null
  data_type: string
  file_hash: string
  original_hash_at_capture: string
  file_size: number
  hash_verification_status: string
  source_platform: string
  source_device_id: string
  captured_at: string
  captured_by: string
  storage_location: string
  storage_path: string
  access_status: string
  transfer_status: string
  received_at: string | null
}

export interface ApiEvidenceVerification {
  evidence_id: string
  exists: boolean
  original_hash: string
  current_hash: string | null
  match: boolean
  status: string
  detail: string
}

export interface ApiEvidenceVerifyResponse {
  evidence_id: string
  storage_path: string
  recorded_hash_at_capture: string
  recorded_file_hash: string
  recorded_hash_verification_status: string
  verification: ApiEvidenceVerification
  read_only: boolean
}

export interface ApiTaskEvent {
  id: string
  event_id: string
  task_id: string | null
  campaign_id: string | null
  event_category: string
  event_type: string
  source: string
  action: string
  status: string
  message: string | null
  payload: Record<string, unknown>
  evidence_ids: string[]
  created_at: string
}

export interface ApiTaskApproval {
  id: string
  approval_id: string
  task_id: string
  action: string
  actor_id: string | null
  comment: string | null
  created_at: string
}

export interface ApiPolicyEvaluationRecord {
  id: string
  evaluation_id: string
  task_id: string | null
  campaign_id: string | null
  stage: string
  decision: string
  checks: ApiPolicyCheckItem[]
  reasons: string[]
  evaluated_by: string | null
  created_at: string
}

export interface ApiTaskStatus {
  task_id: string
  status: string
  policy_decision: string | null
  approved_by: string | null
  approved_at: string | null
  started_at: string | null
  completed_at: string | null
  latest_execution: ApiTaskExecution | null
  execution_count: number
  evidence_count: number
  timeline: ApiTaskEvent[]
}

export interface ApiTaskResult {
  task_id: string
  status: string
  executed: boolean
  message: string | null
  execution: ApiTaskExecution | null
  attempts?: number
  evidence: ApiEvidence[]
}

export interface ApiTaskExecutionResponse {
  task: ApiTask
  execution: ApiTaskExecution
}

// ===== 攻方能力统一接口（A1）=====

/** GET /api/v1/capabilities */
export interface CapabilityCatalogItem {
  capability_key: string
  name: string
  category: string
  attack_stage: string
  /** static_check 静态检查 / behavior_sim 行为模拟 / isolated_validation 隔离验证 */
  kind: string
  risk_level: string | null
  runner_key: string | null
  runner_available: boolean
  /** 内置只读探针键（dns_profile / tls_certificate / …）；计划中的能力为 null */
  probe_key: string | null
  probe_available: boolean
  status: 'available' | 'planned'
  executable: boolean
  description: string | null
  /** 自然语言：这个能力做什么（执行页面只显示这句话） */
  plain_purpose: string | null
  /** 自然语言：能拿到什么结果 */
  plain_results: string | null
  requires_tools: string[] | null
  plan_hint: string | null
  input_contract: Record<string, unknown>
  output_contract: Record<string, unknown>
  evidence_types: string[]
  requires_authorization: boolean
  updated_at: string
}

/** GET /api/v1/capabilities/inventory */
export interface CapabilityInventory {
  total: number
  available: number
  planned: number
  by_category: Record<string, { available: number; planned: number }>
  runners_registered: string[]
  /** 后端已注册的只读探针键 */
  probes_registered: string[]
  /** 声明 available 却找不到 runner 的能力（配置错误，必须为 0） */
  misconfigured_available_capabilities: string[]
}

export interface CapabilityInvokePayload {
  environment_id: string
  target_url?: string
  dry_run?: boolean
}

/** 所有能力（含未实现）都返回这一结构 */
export interface CapabilityResult {
  capability_key: string
  status: 'executed' | 'blocked' | 'not_implemented' | 'error' | 'dry_run'
  summary: string
  findings: Array<{ kind: string; detail: string; severity: string }>
  evidence: Array<{ type: string; content: string; note?: string }>
  metrics: Record<string, number | string>
  constraints: Record<string, unknown>
  error: string | null
  finished_at: string
}

// ===== 工具接入中心（A3 第一层）=====

export interface ToolImportRiskFlag {
  code: string
  detail: string
  severity: string
}

export interface ToolHealthCheck {
  status: 'adapter_ok' | 'no_runner' | 'not_adaptable' | 'adapter_problem'
  checked_at: string
  plugin_key: string | null
  runner_name?: string | null
  runner_version?: string | null
  response_cap_bytes?: number
  problems: string[]
  note: string
}

export interface ToolImportItem {
  import_id: string
  filename: string
  stored_path: string
  size_bytes: number
  sha256: string
  language: string
  entrypoint: string | null
  dependencies: string[]
  risk_flags: ToolImportRiskFlag[]
  capability_tags: string[]
  declared_plugin_key: string | null
  declared_category: string | null
  status: 'pending_review' | 'approved' | 'rejected'
  health_check: ToolHealthCheck | null
  reviewer: string | null
  reviewed_at: string | null
  notes: string | null
  created_at: string
}

export interface ToolImportAnalysis extends ToolImportItem {
  /** 导入接口额外返回的提示信息（如"二进制只登记哈希"） */
  warnings?: string[]
}

// ===== 第 10 步：测试报告（reports） =====
export interface ReportStepItem {
  step_id: string | null
  step_no: number
  name: string | null
  status: string
  duration_ms: number | null
  started_at: string | null
  finished_at: string | null
  log_ref: string | null
  error: string | null
}

export interface ReportEvidenceItem {
  evidence_id: string
  data_type: string
  file_hash: string
  file_size: number | null
  hash_verification_status: string | null
  captured_at: string | null
  captured_by: string | null
  execution_id: string | null
}

export interface ReportIntegrity {
  task_status: string
  task_executed: boolean
  execution_status: string
  execution_recorded: boolean
  execution_linked_to_task: boolean
  step_count: number
  steps_all_finished: boolean
  evidence_count: number
  evidence_hashes_present: boolean
  evidence_linked_to_execution: boolean
  passed: boolean
}

export interface ReportFindingGroup {
  total: number
  failed: number
  passed: number
  items: Array<Record<string, unknown>>
}

export interface ReportContent {
  report_type: string
  format_version: string
  generated_at: string
  generated_by: string
  project: {
    project_id: string | null
    name: string | null
    status: string | null
    authorization: { status?: string; reference?: string; authorized_by?: string; expires_at?: string } | null
  }
  environment: {
    environment_id: string | null
    name: string | null
    env_type: string | null
    isolation_level: string | null
    isolation_verified: boolean | null
    network_cidr: string | null
    status: string | null
  }
  target: {
    target_id: string | null
    name: string | null
    target_type: string | null
    address: string | null
    port: number | null
    verified_ips: string[]
  }
  task: {
    task_id: string
    name: string | null
    status: string
    priority: number | null
    created_at: string | null
    approved_at: string | null
    completed_at: string | null
  }
  scenario: { scenario_id: string | null; name: string | null }
  tool: { tool_id: string | null; name: string | null; plugin_key: string | null }
  execution: {
    execution_id: string
    runner_key: string
    status: string
    attempt_number: number | null
    started_at: string | null
    finished_at: string | null
    summary: string | null
    error: string | null
  }
  steps: ReportStepItem[]
  findings: ReportFindingGroup
  evidence: ReportEvidenceItem[]
  integrity: ReportIntegrity
  data_sources: string[]
  limitations: string[]
}

export interface ApiReport {
  report_id: string
  report_type: string
  format_version: string
  project_id: string | null
  environment_id: string | null
  task_id: string | null
  execution_id: string | null
  title: string
  status: 'generated' | 'failed'
  content_hash: string
  evidence_count: number
  step_count: number
  generated_by: string
  generated_at: string
  notes: string | null
  /** 列表接口不返回；详情接口返回 */
  content?: ReportContent | null
}


// --- 三级攻防模式控制器（Alembic 0013 / GET /api/v1/operation-modes） ---

export type OperationMode = 'L1' | 'L2' | 'L3'

export interface ApiModePolicy {
  mode: OperationMode
  label: string
  rank: number
  purpose: string
  requires_laboratory: boolean
  requires_environment_active: boolean
  requires_snapshot_backend: boolean
  requires_restore_verified_within_hours: number | null
  allowed_isolation_kinds: string[]
  max_parallel_executions: number
  max_steps_per_task: number
  evidence_policy: string
  defense_correlation: string
  requires_reason: boolean
  requires_budget: boolean
  format_version?: number
}

export interface ApiModeCheck {
  name: string
  passed: boolean
  detail: string
}

export interface ApiModeAvailability {
  mode: OperationMode
  label: string
  available: boolean
  blockers: Array<{ name: string; detail: string }>
  policy: ApiModePolicy
}

export interface ApiLaboratory {
  id: string
  laboratory_id: string
  name: string
  description: string | null
  environment_id: string
  environment_ref: string | null
  environment_name: string | null
  isolation_kind: string
  max_mode: number
  snapshot_backend: string
  snapshot_reference: string | null
  restore_verified_at: string | null
  restore_verified_by: string | null
  restore_evidence: Record<string, unknown> | null
  budget: Record<string, number> | null
  status: string
  current_mode: OperationMode | null
  mode_policy_version: string | null
  mode_since: string | null
  mode_reason: string | null
  created_at: string | null
  available_modes?: Record<OperationMode, ApiModeAvailability>
}

export interface ApiOperationModeOverview {
  total: number
  modes: ApiModePolicy[]
  items: ApiLaboratory[]
  operator: { username: string; is_superuser: boolean; can_switch: boolean }
}

export interface ApiModeHistoryItem {
  history_id: string
  laboratory_id: string | null
  laboratory_name: string | null
  from_mode: OperationMode | null
  to_mode: OperationMode
  reason: string | null
  actor_name: string | null
  policy_version: string | null
  checks: ApiModeCheck[]
  created_at: string | null
}

export interface ApiModeSwitchResult {
  laboratory_id: string
  from_mode: OperationMode | null
  current_mode: OperationMode
  policy_version: string
  policy: ApiModePolicy
  history_id: string
  checks: ApiModeCheck[]
  laboratory: ApiLaboratory
}

export interface LaboratoryCreatePayload {
  name: string
  description?: string | null
  environment_id: string
  isolation_kind: string
  max_mode: number
  snapshot_backend: string
  snapshot_reference?: string | null
  budget?: Record<string, number> | null
}

// ===== 工具台账（Alembic 0014 / GET /api/v1/attack-tools）=====

export type AttackToolStatus = 'installed' | 'not_installed'

export interface AttackToolItem {
  tool_key: string
  name: string
  group_key: string
  group_label: string
  phase: string
  /** 自然语言：这个工具用来干什么 */
  plain_purpose: string
  /** 自然语言：装上后能拿到什么 */
  plain_results: string
  exec_mode: string
  status: AttackToolStatus
  detected_path: string | null
  detected_version: string | null
  probe_command: string | null
  last_probe_at: string | null
  safety_note: string | null
  doc_source: string | null
  binary_candidates: string[]
}

export interface AttackToolGroupStat {
  label: string
  total: number
  installed: number
}

export interface AttackToolSummary {
  total: number
  installed: number
  installed_keys: string[]
  not_installed: number
  by_group: Record<string, AttackToolGroupStat>
  last_probe_at: string | null
}

export interface AttackToolDetectResult {
  checked: number
  installed: string[]
  not_installed: string[]
  probed_at: string
}

// ===== 目标分析 → 执行 → 结果（Alembic 0014 / /api/v1/analysis）=====

export interface AnalysisInputGuide {
  input_type: string
  label: string
  example: string
  plain: string
}

export interface AnalysisGate {
  env_ok: boolean
  env_reason: string
  target: boolean
  target_reason: string
  target_registered: boolean | null
}

export interface AnalysisStep {
  step_no: number
  capability_key: string
  title: string
  plain_purpose: string
  plain_results: string
  executable: boolean
  blocked_reason: string | null
  requires_tools: string[]
  note: string | null
}

export interface AnalysisPlan {
  input_type: string
  input_value: string
  normalized?: {
    host: string | null
    scheme: string | null
    port: number | null
    url: string | null
    cidr: string | null
  }
  environment: {
    environment_id: string
    name: string
    status: string
    authorization_status: string
    isolation_level: string
    isolation_verified: boolean
  } | null
  gate?: AnalysisGate
  summary: string
  steps: AnalysisStep[]
  step_total: number
  executable_steps: number
  blocked_steps?: number
  probes_available?: string[]
}

export interface AnalysisFinding {
  kind?: string
  detail?: string
  severity?: string
  [key: string]: unknown
}

export interface AnalysisEvidence {
  type?: string
  content?: string
  [key: string]: unknown
}

export interface AnalysisStepResult {
  step_no: number
  capability_key: string
  title: string
  status: 'executed' | 'blocked' | 'error' | string
  summary: string
  findings: AnalysisFinding[]
  findings_count?: number
  evidence: AnalysisEvidence[]
  metrics?: Record<string, unknown>
  error?: string | null
  probe?: string
}

export interface AnalysisRun {
  run_id: string
  input_type: string
  input_value: string
  environment_ref: string | null
  operation_mode: string | null
  status: 'PLANNED' | 'EXECUTED' | 'PARTIAL' | 'BLOCKED' | 'ERROR' | string
  summary: string
  step_total: number
  step_executed: number
  step_blocked: number
  results_hash: string
  created_at: string
  finished_at: string | null
  plan: AnalysisPlan
  results: AnalysisStepResult[]
}

// --------------------------------------------------------------------- 出口网络配置

export interface EgressProfile {
  profile_id: string
  name: string
  kind: 'proxy' | 'proxy_pool_api' | 'ip_lookup' | 'certificate' | string
  kind_label: string
  endpoint: string | null
  auth_ref: string | null
  auth_configured: boolean
  ca_bundle_path: string | null
  client_cert_path: string | null
  client_key_path: string | null
  verify_tls: boolean
  waiver_acknowledged: boolean
  is_active: boolean
  status: 'unverified' | 'passed' | 'failed' | string
  notes: string | null
  last_test_at: string | null
  last_test_result: Record<string, unknown> | null
  created_at: string | null
}

export interface EgressSummary {
  total: number
  active_proxy: EgressProfile | null
  active_certificate: EgressProfile | null
  ip_lookup_configured: boolean
  kinds: { kind: string; label: string; count: number }[]
}

export interface EgressListResponse {
  profiles: EgressProfile[]
  summary: EgressSummary
  kinds: { kind: string; label: string }[]
}

export interface ExitIpResponse {
  configured: boolean
  ip: string | null
  detail: string
  active_proxy: EgressProfile | null
}

// --------------------------------------------------------------------- 内容匹配

export interface ContentModeGuide {
  mode: string
  label: string
  need: string
  result: string
  threshold: string
}

export interface ContentModesResponse {
  modes: ContentModeGuide[]
  limits: Record<string, number>
  region_note: string
  gate_note: string
}

export interface ContentPlanStep {
  step: number
  what: string
  ok: boolean
}

export interface ContentPreview {
  can_execute: boolean
  reason: string
  scope_host: string | null
  steps: ContentPlanStep[]
}

export interface ContentMatchRow {
  match_id: string
  match_type: 'image' | 'text' | string
  source_url: string | null
  image_url: string | null
  similarity: number | null
  snippet: string | null
  width: number | null
  height: number | null
}

export interface ContentJob {
  job_id: string
  mode: 'image' | 'keyword' | string
  query_text: string | null
  scope: string | null
  region: string | null
  threshold: number | null
  environment_ref: string | null
  image_sha256?: string | null
  image_hash: string | null
  status: 'PLANNED' | 'EXECUTED' | 'PARTIAL' | 'BLOCKED' | 'ERROR' | string
  summary: string | null
  coverage: Record<string, unknown> | null
  results: {
    mode?: string
    scope?: string | null
    region?: string | null
    threshold?: number | null
    pages?: { url: string; status?: number; bytes?: number; images?: number; error?: string }[]
    matches?: ContentMatchRow[]
    coverage?: Record<string, unknown>
    query_image_hash?: string | null
  } | null
  results_hash: string | null
  error: string | null
  created_at: string
  finished_at: string | null
  match_rows?: ContentMatchRow[]
  interpretation?: Interpretation
}

export interface Interpretation {
  headline: string
  what_you_got: string[]
  what_you_can_do: string[]
  limits: string[]
  next_steps: string[]
  evidence_steps?: { capability?: string; status?: string; reason?: string }[]
  result_fingerprint?: string | null
}

// ---------------------------------------------------------------- 爬虫采集（/api/v1/crawler）

export interface CrawlerGuide {
  label: string
  what_it_does: string
  what_you_get: string[]
  what_it_wont_do: string[]
  limits: {
    max_pages: number
    max_depth: number
    max_page_bytes: number
    max_images: number
    max_delay_ms: number
    default_delay_ms: number
  }
  gate_note: string
  region_note: string
}

export interface CrawlerPreview {
  can_execute: boolean
  reason: string
  scope_host: string | null
  seed_url: string
  limits: {
    max_pages: number
    max_depth: number
    delay_ms: number
    respect_robots: boolean
  }
  steps: ContentPlanStep[]
  what_you_will_get: string[]
}

export interface CrawlPageRow {
  url: string
  depth: number
  status: number
  bytes: number
  elapsed_ms?: number
  content_type?: string
  title?: string
  description?: string
  text_length?: number
  links?: number
  images?: number
  error?: string
}

export interface CrawlSkippedRow {
  url: string
  reason: string
  depth: number
}

export interface CrawlImageRow {
  url: string
  alt: string
  page: string
  depth: number
}

export interface CrawlHitRow {
  type: 'text' | 'image_alt' | 'link_text' | string
  url: string
  page?: string
  title?: string
  snippet: string
}

export interface CrawlRun {
  run_id: string
  seed_url: string
  keyword: string | null
  environment_ref: string | null
  status: 'PLANNED' | 'EXECUTED' | 'BLOCKED' | 'ERROR' | string
  summary: string | null
  limits: {
    max_pages: number
    max_depth: number
    delay_ms: number
    respect_robots: boolean
  }
  robots: {
    url?: string
    status?: number | null
    mode?: string
    reason?: string
    disallow?: string[]
    allow?: string[]
    sitemaps?: string[]
  } | null
  pages: CrawlPageRow[] | null
  skipped: CrawlSkippedRow[] | null
  images: CrawlImageRow[] | null
  hits: CrawlHitRow[] | null
  coverage: Record<string, unknown> | null
  results_hash: string | null
  error: string | null
  created_by?: string | null
  created_at: string
  finished_at: string | null
  interpretation?: Interpretation
}
