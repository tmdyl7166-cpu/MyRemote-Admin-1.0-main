import { Timeline, Tag, Typography } from 'antd'

export interface SessionStage {
  key: string
  label: string
  /** 该阶段现在是否有真实数据支撑 */
  reached: boolean
  /** 说明：为什么还没到，或者到了之后是什么 */
  note: string
  /** 该阶段未来对应哪张表/哪个对象 */
  target: string
}

interface SessionTimelineProps {
  stages: SessionStage[]
}

/**
 * 测试会话时间线：访问 → 授权确认 → 系统权限 → 测试执行 → 结果回传。
 * 没有回传的环节一律写「未回传」，不用页面打开时间冒充执行时间。
 */
export default function SessionTimeline({ stages }: SessionTimelineProps) {
  return (
    <Timeline
      className="timeline-compact"
      items={stages.map((stage) => ({
        color: stage.reached ? 'green' : 'gray',
        children: (
          <div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <Typography.Text strong style={{ fontSize: 13 }}>{stage.label}</Typography.Text>
              <Tag color={stage.reached ? 'green' : 'default'}>{stage.reached ? '已有数据' : '未回传'}</Tag>
              <Typography.Text type="secondary" className="mono" style={{ fontSize: 11 }}>
                {stage.target}
              </Typography.Text>
            </div>
            <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>{stage.note}</div>
          </div>
        ),
      }))}
    />
  )
}
