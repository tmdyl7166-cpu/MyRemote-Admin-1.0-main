import { Tag } from 'antd'

type TagColor = string

interface StatusMeta {
  label: string
  color: TagColor
}

// 统一状态 + 各业务域状态的中文展示映射。
// 注意：DETECTED（已检测）与 BLOCKED（已拦截）严格区分，不混用。
const STATUS_MAP: Record<string, StatusMeta> = {
  // 统一状态（PROJECT_ARCHITECTURE 第九章）
  PLANNED: { label: '已计划', color: 'default' },
  APPROVED: { label: '已批准', color: 'blue' },
  ATTEMPTED: { label: '已尝试', color: 'cyan' },
  EXECUTED: { label: '已执行', color: 'geekblue' },
  DETECTED: { label: '已检测', color: 'gold' },
  BLOCKED: { label: '已拦截', color: 'red' },
  RECEIVED: { label: '已接收', color: 'purple' },
  FAILED: { label: '执行失败', color: 'red' },
  UNKNOWN: { label: '结果未知', color: 'default' },
  PAUSED: { label: '已暂停', color: 'orange' },
  SUBMITTED: { label: '已提交审批', color: 'blue' },
  REJECTED: { label: '已拒绝', color: 'red' },
  CANCELLED: { label: '已取消', color: 'default' },

  // 测试环境状态（backend/api/v1/environments.py）
  pending_check: { label: '待检查', color: 'gold' },
  check_failed: { label: '检查未通过', color: 'red' },
  disabled: { label: '已停用', color: 'default' },
  isolated: { label: '隔离沙箱', color: 'green' },
  available: { label: '可用', color: 'green' },
  unavailable: { label: '不可用', color: 'default' },
  authorized_env: { label: '环境已授权', color: 'green' },

  // 后端项目状态（小写，来自 /api/v1/projects）
  attempted: { label: '已尝试', color: 'cyan' },
  executed: { label: '已执行', color: 'geekblue' },
  detected: { label: '已检测', color: 'gold' },
  blocked: { label: '已拦截', color: 'red' },
  received: { label: '已接收', color: 'purple' },
  failed: { label: '执行失败', color: 'red' },

  // 项目
  active: { label: '进行中', color: 'green' },
  planning: { label: '规划中', color: 'blue' },
  paused: { label: '已暂停', color: 'orange' },
  archived: { label: '已归档', color: 'default' },
  authorized: { label: '已授权', color: 'green' },
  pending: { label: '待审批', color: 'gold' },
  expired: { label: '已过期', color: 'red' },
  'not-required': { label: '无需授权', color: 'default' },

  // 场景 / 应用 / 钱包用例 / 报告
  draft: { label: '草稿', color: 'default' },
  ready: { label: '就绪', color: 'blue' },
  running: { label: '执行中', color: 'processing' },
  completed: { label: '已完成', color: 'green' },
  generating: { label: '生成中', color: 'processing' },
  built: { label: '已构建', color: 'blue' },
  uninstalled: { label: '已卸载', color: 'default' },
  passed: { label: '通过', color: 'green' },
  planned: { label: '计划中', color: 'default' },

  // 环境 / 防御产品
  online: { label: '在线', color: 'green' },
  offline: { label: '离线', color: 'default' },
  maintenance: { label: '维护中', color: 'orange' },
  degraded: { label: '降级', color: 'orange' },
  strict: { label: '严格隔离', color: 'green' },
  standard: { label: '标准隔离', color: 'blue' },

  // 证据完整性
  verified: { label: '校验通过', color: 'green' },
  mismatch: { label: '哈希不一致', color: 'red' },

  // 漏洞严重度
  critical: { label: '严重', color: 'red' },
  high: { label: '高', color: 'volcano' },
  medium: { label: '中', color: 'gold' },
  low: { label: '低', color: 'blue' },
  info: { label: '信息', color: 'default' },

  // 漏洞状态
  suspected: { label: '疑似漏洞', color: 'gold' },
  confirmed: { label: '已确认', color: 'red' },
  'not-reproducible': { label: '无法复现', color: 'default' },
  fixed: { label: '已修复', color: 'green' },
  retest: { label: '待复测', color: 'blue' },
  closed: { label: '已关闭', color: 'default' },

  // 工具
  builtin: { label: '内置', color: 'blue' },
  external: { label: '外部', color: 'green' },
  custom: { label: '自定义', color: 'purple' },
  mcp: { label: 'MCP', color: 'cyan' },
  none: { label: '无需额外审批', color: 'default' },
  'task-approval': { label: '任务级审批', color: 'gold' },
  'super-admin': { label: '超级管理员审批', color: 'red' },

  // 策略
  allow: { label: '允许', color: 'green' },
  deny: { label: '拒绝', color: 'red' },
  'require-approval': { label: '需人工审批', color: 'gold' },
  requires_approval: { label: '需人工审批', color: 'gold' },

  // 防御能力
  supported: { label: '支持', color: 'green' },
  partial: { label: '部分支持', color: 'gold' },
  unknown: { label: '未知', color: 'default' },

  // 优先级
  P0: { label: 'P0', color: 'red' },
  P1: { label: 'P1', color: 'volcano' },
  P2: { label: 'P2', color: 'blue' },
  P3: { label: 'P3', color: 'default' },

  // 审批
  approved: { label: '已批准', color: 'green' },
  rejected: { label: '已拒绝', color: 'red' },
}

export function statusLabel(status: string): string {
  return STATUS_MAP[status]?.label ?? status
}

export default function StatusTag({ status, text }: { status: string; text?: string }) {
  const meta = STATUS_MAP[status]
  return <Tag color={meta?.color ?? 'default'}>{text ?? meta?.label ?? status}</Tag>
}
