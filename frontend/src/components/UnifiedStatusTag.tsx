import { Tag, Tooltip } from 'antd'
import {
  FEATURE_STATUS_META,
  UNIFIED_STATUS_META,
  mapBackendStatus,
  unifiedStatusOfFeature,
  type FeatureStatus,
  type UnifiedStatus,
} from '../config/status'

/** 页面/能力真实实现状态标签（REAL_IMPLEMENTED / PARTIAL / INTERFACE_ONLY / PLANNED / DISABLED / BLOCKED） */
export function FeatureStatusTag({ status, compact = false }: { status: FeatureStatus; compact?: boolean }) {
  const meta = FEATURE_STATUS_META[status]
  return (
    <Tooltip title={meta.description}>
      <Tag color={meta.color} data-status={status} className="unified-status-tag">
        {compact ? meta.shortLabel : `${meta.shortLabel} · ${meta.label}`}
      </Tag>
    </Tooltip>
  )
}

/** 统一运行时状态标签（READY / RUNNING / ... / PERMISSION_DENIED） */
export default function UnifiedStatusTag({
  status,
  text,
  raw,
}: {
  status?: UnifiedStatus
  text?: string
  /** 现有后端原始状态（不篡改原值，仅映射展示） */
  raw?: string | null
}) {
  const resolved: UnifiedStatus | null =
    status ?? mapBackendStatus(raw)
  if (!resolved) {
    return <Tag data-status={raw ?? 'UNKNOWN'}>{text ?? raw ?? '未知'}</Tag>
  }
  const meta = UNIFIED_STATUS_META[resolved]
  return (
    <Tag color={meta.color} data-status={resolved} className="unified-status-tag">
      {text ?? `${resolved} · ${meta.label}`}
    </Tag>
  )
}

export function UnifiedStatusOfFeatureTag({ status }: { status: FeatureStatus }) {
  return <UnifiedStatusTag status={unifiedStatusOfFeature(status)} />
}

export function featureStatusDisplay(status: FeatureStatus): string {
  return `${status}（${FEATURE_STATUS_META[status].label}）`
}