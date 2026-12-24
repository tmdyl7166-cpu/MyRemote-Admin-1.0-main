import type { ReactNode } from 'react'

interface PanelCardProps {
  title?: ReactNode
  hint?: ReactNode
  extra?: ReactNode
  children: ReactNode
  className?: string
}

export default function PanelCard({ title, hint, extra, children, className }: PanelCardProps) {
  return (
    <div className={`panel-card ${className ?? ''}`}>
      {(title || extra) && (
        <div className="panel-card-title">
          <span>
            {title} {hint && <span className="panel-hint">{hint}</span>}
          </span>
          {extra}
        </div>
      )}
      {children}
    </div>
  )
}
