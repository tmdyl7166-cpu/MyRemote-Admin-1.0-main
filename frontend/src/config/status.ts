/**
 * Local AI Development & Research Platform · P2 统一状态定义
 *
 * 两套状态严格区分、互不改写后端状态值：
 * 1. FeatureStatus —— 页面/能力真实实现程度（任务书 2.2 / 5.3）
 * 2. UnifiedStatus —— 运行时统一状态展示（任务书 4.3）
 *
 * 本文件为纯 TypeScript（无 React / JSX 依赖），可被前端、测试与审计脚本共同读取。
 */

export type FeatureStatus =
  | 'REAL_IMPLEMENTED'
  | 'PARTIAL'
  | 'INTERFACE_ONLY'
  | 'PLANNED'
  | 'DISABLED'
  | 'BLOCKED'

export type UnifiedStatus =
  | 'READY'
  | 'RUNNING'
  | 'STOPPED'
  | 'FAILED'
  | 'DEGRADED'
  | 'NOT_CONFIGURED'
  | 'NOT_IMPLEMENTED'
  | 'PLANNED'
  | 'PERMISSION_DENIED'

export const FEATURE_STATUSES: FeatureStatus[] = [
  'REAL_IMPLEMENTED',
  'PARTIAL',
  'INTERFACE_ONLY',
  'PLANNED',
  'DISABLED',
  'BLOCKED',
]

export const UNIFIED_STATUSES: UnifiedStatus[] = [
  'READY',
  'RUNNING',
  'STOPPED',
  'FAILED',
  'DEGRADED',
  'NOT_CONFIGURED',
  'NOT_IMPLEMENTED',
  'PLANNED',
  'PERMISSION_DENIED',
]

export interface FeatureStatusMeta {
  label: string
  shortLabel: string
  color: string
  unifiedStatus: UnifiedStatus
  description: string
}

export const FEATURE_STATUS_META: Record<FeatureStatus, FeatureStatusMeta> = {
  REAL_IMPLEMENTED: {
    label: '真实实现',
    shortLabel: 'REAL_IMPLEMENTED',
    color: 'green',
    unifiedStatus: 'READY',
    description: '已有真实后端 API 与可用前端功能，数据来自真实后端。',
  },
  PARTIAL: {
    label: '部分实现',
    shortLabel: 'PARTIAL',
    color: 'gold',
    unifiedStatus: 'DEGRADED',
    description: '已有部分真实能力，仍有能力缺口或尚未接入的后续阶段功能。',
  },
  INTERFACE_ONLY: {
    label: '仅界面',
    shortLabel: 'INTERFACE_ONLY',
    color: 'blue',
    unifiedStatus: 'NOT_IMPLEMENTED',
    description: '已建立页面入口与信息结构，但对应后端能力尚未实现。',
  },
  PLANNED: {
    label: '规划中',
    shortLabel: 'PLANNED',
    color: 'default',
    unifiedStatus: 'PLANNED',
    description: '属于后续阶段计划，仅保留导航与能力说明，不提供可用操作。',
  },
  DISABLED: {
    label: '已停用',
    shortLabel: 'DISABLED',
    color: 'default',
    unifiedStatus: 'STOPPED',
    description: '功能存在但因配置/策略主动关闭，当前不可用。',
  },
  BLOCKED: {
    label: '受阻',
    shortLabel: 'BLOCKED',
    color: 'red',
    unifiedStatus: 'NOT_CONFIGURED',
    description: '依赖条件（配置、环境或前置能力）不满足，当前不可用。',
  },
}

export interface UnifiedStatusMeta {
  label: string
  color: string
}

export const UNIFIED_STATUS_META: Record<UnifiedStatus, UnifiedStatusMeta> = {
  READY: { label: '就绪', color: 'green' },
  RUNNING: { label: '运行中', color: 'processing' },
  STOPPED: { label: '已停止', color: 'default' },
  FAILED: { label: '失败', color: 'red' },
  DEGRADED: { label: '降级', color: 'orange' },
  NOT_CONFIGURED: { label: '未配置', color: 'gold' },
  NOT_IMPLEMENTED: { label: '尚未接入', color: 'default' },
  PLANNED: { label: '已计划', color: 'blue' },
  PERMISSION_DENIED: { label: '无权限', color: 'red' },
}

export function unifiedStatusOfFeature(status: FeatureStatus): UnifiedStatus {
  return FEATURE_STATUS_META[status].unifiedStatus
}

const BACKEND_STATUS_MAP: Record<string, UnifiedStatus> = {
  // 就绪 / 成功 / 在线
  ready: 'READY',
  online: 'READY',
  active: 'READY',
  available: 'READY',
  authorized: 'READY',
  authorized_env: 'READY',
  approved: 'READY',
  completed: 'READY',
  succeeded: 'READY',
  success: 'READY',
  passed: 'READY',
  verified: 'READY',
  built: 'READY',
  executed: 'READY',
  isolated: 'READY',
  allow: 'READY',
  supported: 'READY',
  'not-required': 'READY',

  // 运行中 / 排队中
  running: 'RUNNING',
  executing: 'RUNNING',
  processing: 'RUNNING',
  generating: 'RUNNING',
  queued: 'RUNNING',
  leased: 'RUNNING',
  pending: 'RUNNING',
  submitted: 'RUNNING',
  waiting_approval: 'RUNNING',
  cancelling: 'RUNNING',
  attempted: 'RUNNING',

  // 停止 / 取消 / 停用
  stopped: 'STOPPED',
  paused: 'STOPPED',
  cancelled: 'STOPPED',
  canceled: 'STOPPED',
  disabled: 'STOPPED',
  archived: 'STOPPED',
  offline: 'STOPPED',
  skipped: 'STOPPED',
  uninstalled: 'STOPPED',
  closed: 'STOPPED',

  // 失败
  failed: 'FAILED',
  error: 'FAILED',
  timeout: 'FAILED',
  rejected: 'FAILED',
  dead_letter: 'FAILED',
  mismatch: 'FAILED',
  check_failed: 'FAILED',
  denied: 'FAILED',
  exhausted: 'FAILED',

  // 降级
  degraded: 'DEGRADED',
  heartbeat_timeout: 'DEGRADED',
  partial: 'DEGRADED',
  stale: 'DEGRADED',
  maintenance: 'DEGRADED',

  // 未配置 / 草稿
  not_configured: 'NOT_CONFIGURED',
  draft: 'NOT_CONFIGURED',
  planning: 'PLANNED',
  planned: 'PLANNED',
  pending_check: 'NOT_CONFIGURED',
  not_implemented: 'NOT_IMPLEMENTED',
  unavailable: 'NOT_IMPLEMENTED',
  permission_denied: 'PERMISSION_DENIED',
  forbidden: 'PERMISSION_DENIED',
}

/**
 * 将现有后端状态值映射为统一展示状态；不改写后端原始值。
 * 未知状态返回 null，调用方应回退显示原始状态标签，避免误标。
 */
export function mapBackendStatus(value: string | null | undefined): UnifiedStatus | null {
  if (!value) return null
  const key = String(value).trim().toLowerCase()
  return BACKEND_STATUS_MAP[key] ?? null
}