// 工具台账（攻方 / 防御 / 靶场 / 逆向）——状态只来自后端真实探测
import { apiRequest } from './http'
import type { AttackToolDetectResult, AttackToolItem, AttackToolSummary } from '../types/api'

/** GET /api/v1/attack-tools —— 全部工具（自然语言说明 + 真实探测状态） */
export function listAttackTools(params?: { group?: string; status?: string }): Promise<AttackToolItem[]> {
  const query = new URLSearchParams()
  if (params?.group) query.set('group', params.group)
  if (params?.status) query.set('status', params.status)
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return apiRequest<AttackToolItem[]>(`/attack-tools${suffix}`)
}

/** GET /api/v1/attack-tools/summary —— 按组统计装了多少、缺多少 */
export function getAttackToolSummary(): Promise<AttackToolSummary> {
  return apiRequest<AttackToolSummary>('/attack-tools/summary')
}

/** POST /api/v1/attack-tools/detect —— 管理员触发一次真实探测（只探测，不安装） */
export function detectAttackTools(group?: string): Promise<AttackToolDetectResult> {
  const suffix = group ? `?group=${encodeURIComponent(group)}` : ''
  return apiRequest<AttackToolDetectResult>(`/attack-tools/detect${suffix}`, { method: 'POST' })
}
