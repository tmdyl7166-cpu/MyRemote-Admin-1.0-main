import type { Gaps, MonitorEvent, Overview } from './types'

const base = ''

async function getJson<T>(path: string): Promise<T> {
  const resp = await fetch(`${base}${path}`, { headers: { accept: 'application/json' } })
  if (!resp.ok) {
    throw new Error(`${path} 返回 ${resp.status}`)
  }
  return (await resp.json()) as T
}

export const api = {
  overview: () => getJson<Overview>('/api/overview'),
  gaps: () => getJson<Gaps>('/api/gaps'),
  events: (afterId = 0, limit = 300) =>
    getJson<{ events: MonitorEvent[]; count: number; last_id: number }>(
      `/api/events?after_id=${afterId}&limit=${limit}`,
    ),
  health: () => getJson<Record<string, any>>('/api/health'),
}

export function wsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws`
}

export function hhmmss(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleTimeString('zh-CN', { hour12: false })
}

export function relTime(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso).getTime()
  if (Number.isNaN(d)) return iso
  const diff = Math.max(0, Date.now() - d)
  const s = Math.floor(diff / 1000)
  if (s < 60) return `${s} 秒前`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} 分钟前`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} 小时前`
  return `${Math.floor(h / 24)} 天前`
}

export function elapsed(startIso?: string | null): string {
  if (!startIso) return '—'
  const start = new Date(startIso).getTime()
  if (Number.isNaN(start)) return '—'
  const s = Math.max(0, Math.floor((Date.now() - start) / 1000))
  const mm = String(Math.floor(s / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${mm}:${ss}`
}
