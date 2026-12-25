import type { ReactNode } from 'react'
import { Alert, Tag, Typography } from 'antd'
import { CONNECTION_STATUS_COLOR, DEFENSE_LOG_COLOR } from '../services/range'

/** 连通状态标签（数值全部来自后端检查结果） */
export function ConnectionTag({ status, label }: { status?: string | null; label?: string | null }) {
  if (!status) return <Tag>未检查</Tag>
  return <Tag color={CONNECTION_STATUS_COLOR[status] ?? 'default'}>{label ?? status}</Tag>
}

/** 防御日志接入状态标签 */
export function DefenseLogTag({ status, label }: { status?: string | null; label?: string | null }) {
  if (!status) return <Tag>未接入</Tag>
  return <Tag color={DEFENSE_LOG_COLOR[status] ?? 'default'}>{label ?? status}</Tag>
}

/** 结果五分类口径：实际获取 / 识别结果 / 推测结果 / 未发现 / 执行失败 */
export const RESULT_CLASSES: { key: string; title: string; color: string; rule: string }[] = [
  { key: 'obtained', title: '实际获取', color: 'green', rule: '有真实请求与响应原文/字节作为证据，可直接复核' },
  { key: 'identified', title: '识别结果', color: 'blue', rule: '根据响应特征识别出的技术信息，例如响应头、框架指纹' },
  { key: 'inferred', title: '推测结果', color: 'gold', rule: '尚未经过验证的判断，不能当结论使用' },
  { key: 'not_found', title: '未发现', color: 'default', rule: '本次检查执行了，但没有得到对应结果' },
  { key: 'failed', title: '执行失败', color: 'red', rule: '没有完成对应检查，原因是连接、授权或执行错误' },
]

/** 一个统一说明块：哪些是真做过的、哪些还没接 */
export function RealityNote({ items }: { items: { label: string; state: 'done' | 'partial' | 'not_done'; detail: string }[] }) {
  const color = { done: 'success', partial: 'warning', not_done: 'default' } as const
  const text = { done: '已落地', partial: '部分落地', not_done: '未落地' } as const
  return (
    <div className="kv-grid">
      {items.map((item) => (
        <div key={item.label}>
          <div className="muted" style={{ fontSize: 12 }}>
            {item.label} <Tag color={color[item.state]}>{text[item.state]}</Tag>
          </div>
          <Typography.Text style={{ fontSize: 13 }}>{item.detail}</Typography.Text>
        </div>
      ))}
    </div>
  )
}

/** 未接入能力的统一提示，禁止用假数据填充 */
export function NotConnected({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Alert
      type="warning"
      showIcon
      message={title}
      description={<span style={{ fontSize: 13 }}>{children}</span>}
      style={{ marginBottom: 12 }}
    />
  )
}
