import { ApiOutlined, ExperimentOutlined } from '@ant-design/icons'
import { Tag, Tooltip } from 'antd'

export type DataSource = 'real' | 'demo'

/**
 * 数据来源标识：
 * - Real：数据来自真实后端 API（读取/写入后端数据库）
 * - Demo：前端演示数据（对应模块尚未接入后端 API）
 */
export default function DataSourceTag({ source, text }: { source: DataSource; text?: string }) {
  if (source === 'real') {
    return (
      <Tooltip title="数据来自真实后端 API，已读取/写入后端数据库">
        <Tag icon={<ApiOutlined />} color="success" style={{ marginInlineEnd: 0 }}>
          {text ?? 'Real · 真实后端数据'}
        </Tag>
      </Tooltip>
    )
  }
  return (
    <Tooltip title="前端演示数据，尚未接入后端 API">
      <Tag icon={<ExperimentOutlined />} color="gold" style={{ marginInlineEnd: 0 }}>
        {text ?? 'Demo · 演示数据'}
      </Tag>
    </Tooltip>
  )
}
