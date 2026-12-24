import { Alert, Space, Tag, Typography } from 'antd'
import { BulbOutlined, CheckCircleOutlined, ExperimentOutlined, StopOutlined } from '@ant-design/icons'
import type { Interpretation } from '../types/api'

interface InterpretationPanelProps {
  data: Interpretation | null
  loading?: boolean
}

/** 把"拿到的东西"翻译成"能如何"：所有条目都对应真实证据。 */
export default function InterpretationPanel({ data, loading }: InterpretationPanelProps) {
  if (!data || typeof data !== 'object') {
    return (
      <Alert
        type="info"
        showIcon
        message={loading ? '正在根据证据生成解读…' : '还没有可解读的结果'}
      />
    )
  }
  // 后端字段可能因历史数据缺失而缺席，缺就按空处理，不让页面崩
  const got = data.what_you_got ?? []
  const canDo = data.what_you_can_do ?? []
  const limits = data.limits ?? []
  const nextSteps = data.next_steps ?? []
  if (!data.headline && got.length === 0 && canDo.length === 0) {
    return <Alert type="info" showIcon message="还没有可解读的结果" />
  }
  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Alert
        type={limits.length > 0 ? 'warning' : 'success'}
        showIcon
        icon={<BulbOutlined />}
        message={data.headline || '本次结果解读'}
        description={data.result_fingerprint ? `结果指纹 ${data.result_fingerprint.slice(0, 16)}…` : undefined}
      />
      <Space direction="vertical" size={4} style={{ width: '100%' }}>
        <Typography.Text strong>
          <CheckCircleOutlined /> 这次拿到了什么
        </Typography.Text>
        {got.map((item, index) => (
          <Typography.Text key={`got-${index}`} style={{ fontSize: 13 }}>
            · {item}
          </Typography.Text>
        ))}
      </Space>
      <Space direction="vertical" size={4} style={{ width: '100%' }}>
        <Typography.Text strong>
          <ExperimentOutlined /> 拿这些能做什么
        </Typography.Text>
        {canDo.map((item, index) => (
          <Typography.Text key={`can-${index}`} style={{ fontSize: 13 }}>
            · {item}
          </Typography.Text>
        ))}
      </Space>
      {limits.length > 0 && (
        <Space direction="vertical" size={4} style={{ width: '100%' }}>
          <Typography.Text strong>
            <StopOutlined /> 现在做不到的部分
          </Typography.Text>
          {limits.map((item, index) => (
            <Typography.Text key={`limit-${index}`} type="warning" style={{ fontSize: 13 }}>
              · {item}
            </Typography.Text>
          ))}
        </Space>
      )}
      {nextSteps.length > 0 && (
        <Space direction="vertical" size={4} style={{ width: '100%' }}>
          <Typography.Text strong>下一步建议</Typography.Text>
          <Space wrap size={6}>
            {nextSteps.map((item, index) => (
              <Tag key={`next-${index}`} color="blue">
                {item}
              </Tag>
            ))}
          </Space>
        </Space>
      )}
    </Space>
  )
}
