import type { ApiProject, ProjectScope } from '../types/api'

/** 从后端 scope JSON 中读取授权范围条目 */
export function scopeItems(scope: ProjectScope | null | undefined): string[] {
  if (!scope || !Array.isArray(scope.items)) return []
  return scope.items.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
}

export function scopeEnvironment(scope: ProjectScope | null | undefined): string {
  return scope && typeof scope.environment === 'string' ? scope.environment : ''
}

export function scopeOwner(scope: ProjectScope | null | undefined): string {
  return scope && typeof scope.owner === 'string' ? scope.owner : ''
}

/** 格式化后端时间字符串（SQLite 存储为无时区 UTC） */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const iso = /[zZ]|[+-]\d{2}:?\d{2}$/.test(value) ? value : `${value.replace(' ', 'T')}Z`
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}

/** 根据现有项目编号生成下一个建议编号（仅作为表单默认值，可修改） */
export function suggestCampaignId(projects: ApiProject[]): string {
  const year = new Date().getFullYear()
  const prefix = `ART-${year}-`
  const max = projects.reduce((acc, project) => {
    if (!project.campaign_id.startsWith(prefix)) return acc
    const n = Number(project.campaign_id.slice(prefix.length))
    return Number.isFinite(n) && n > acc ? n : acc
  }, 0)
  return `${prefix}${String(max + 1).padStart(3, '0')}`
}
