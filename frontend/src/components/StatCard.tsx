import type { ReactNode } from 'react'

interface StatCardProps {
  title: string
  value: ReactNode
  icon?: ReactNode
  color?: string
  foot?: ReactNode
  onClick?: () => void
}

export default function StatCard({ title, value, icon, color = '#2563eb', foot, onClick }: StatCardProps) {
  return (
    <div
      className="stat-card"
      onClick={onClick}
      style={onClick ? { cursor: 'pointer' } : undefined}
      role={onClick ? 'button' : undefined}
    >
      <div className="stat-card-head">
        <span>{title}</span>
        {icon && (
          <span className="stat-icon" style={{ color, background: `${color}1a` }}>
            {icon}
          </span>
        )}
      </div>
      <div className="stat-card-value">{value}</div>
      {foot && <div className="stat-card-foot">{foot}</div>}
    </div>
  )
}
