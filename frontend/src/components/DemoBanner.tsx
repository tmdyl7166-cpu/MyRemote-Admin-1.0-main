import { ExperimentOutlined, InfoCircleOutlined, WarningOutlined } from '@ant-design/icons'
import { DEMO_NOTICE } from '../services/api'

export function DemoBadge({ text = '演示数据' }: { text?: string }) {
  return (
    <span className="demo-badge">
      <ExperimentOutlined /> {text}
    </span>
  )
}

interface DemoBannerProps {
  text?: string
  type?: 'warning' | 'danger' | 'info'
}

export default function DemoBanner({ text, type = 'warning' }: DemoBannerProps) {
  const icon = type === 'info' ? <InfoCircleOutlined /> : <WarningOutlined />
  return (
    <div className={`demo-banner ${type === 'warning' ? '' : type}`}>
      {icon}
      <div>
        {text ?? DEMO_NOTICE} <DemoBadge />
      </div>
    </div>
  )
}
