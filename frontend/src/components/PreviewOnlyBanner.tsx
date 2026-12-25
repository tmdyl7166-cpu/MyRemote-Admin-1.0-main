import type { ReactNode } from 'react'
import { Alert, Space, Tag } from 'antd'
import { EyeOutlined } from '@ant-design/icons'

interface PreviewOnlyBannerProps {
  /** 一句话说清这一页现在是什么 */
  title?: string
  /** 页面结构已经定了，但还没有真实业务数据的原因 */
  children: ReactNode
  /** 缺什么（缺表 / 缺接口 / 缺通道） */
  gaps?: string[]
  /** 预览级别：STRUCTURE 只有结构；PARTIAL 部分字段可来自真实来源 */
  level?: 'STRUCTURE' | 'PARTIAL'
}

/**
 * 统一「仅界面预览」声明。
 * 规则：页面可以有完整的结构、字段、状态与流程，但只要没有真实业务数据，
 * 就必须在页面顶部说清楚，不允许把空表当"暂无数据"含糊过去。
 */
export default function PreviewOnlyBanner({ title = '当前页面仅作界面与字段结构预览', children, gaps, level = 'STRUCTURE' }: PreviewOnlyBannerProps) {
  return (
    <Alert
      type="warning"
      showIcon
      icon={<EyeOutlined />}
      style={{ marginBottom: 12 }}
      message={
        <Space size={6} wrap>
          <span>{title}</span>
          <Tag color="gold">{level === 'STRUCTURE' ? '结构预览' : '部分数据真实'}</Tag>
          <Tag>未接入</Tag>
        </Space>
      }
      description={
        <div style={{ fontSize: 13 }}>
          <div>{children}</div>
          {gaps?.length ? (
            <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
              {gaps.map((gap) => (
                <li key={gap}>{gap}</li>
              ))}
            </ul>
          ) : null}
        </div>
      }
    />
  )
}
