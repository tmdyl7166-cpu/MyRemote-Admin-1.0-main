import { apiRequest } from './http'
import type { ApiTaskEvent } from '../types/api'

export interface EventQuery {
  task_id?: string
  campaign_id?: string
  status_filter?: string
  event_type?: string
  limit?: number
}

/** 统一事件列表：GET /api/v1/events（只读，按时间倒序） */
export function listEvents(query: EventQuery = {}): Promise<ApiTaskEvent[]> {
  const search = new URLSearchParams()
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== '') search.set(key, String(value))
  })
  const text = search.toString()
  return apiRequest<ApiTaskEvent[]>(`/events${text ? `?${text}` : ''}`)
}

/** 单条事件详情：GET /api/v1/events/{ref} */
export function getEvent(eventRef: string): Promise<ApiTaskEvent> {
  return apiRequest<ApiTaskEvent>(`/events/${encodeURIComponent(eventRef)}`)
}
