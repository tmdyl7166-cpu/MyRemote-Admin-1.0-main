import type { ReactNode } from 'react'

export interface KvItem {
  label: string
  value: ReactNode
}

export default function KvGrid({ items }: { items: KvItem[] }) {
  return (
    <div className="kv-grid">
      {items.map((item, idx) => (
        <div className="kv-item" key={`${item.label}-${idx}`}>
          <div className="kv-label">{item.label}</div>
          <div className="kv-value">{item.value}</div>
        </div>
      ))}
    </div>
  )
}
