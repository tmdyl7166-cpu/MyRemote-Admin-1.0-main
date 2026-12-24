import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  subtitle?: string
  extra?: ReactNode
}

export default function PageHeader({ title, subtitle, extra }: PageHeaderProps) {
  return (
    <div className="page-heading">
      <div>
        <h2>{title}</h2>
        {subtitle && <div className="page-sub">{subtitle}</div>}
      </div>
      {extra && <div className="page-actions">{extra}</div>}
    </div>
  )
}
