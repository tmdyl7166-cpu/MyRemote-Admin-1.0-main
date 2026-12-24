// 爬虫采集（后端 /api/v1/crawler）：入口地址 → 真实抓取 → 页面/图片/命中清单
import { apiRequest } from './http'
import type { CrawlRun, CrawlerGuide, CrawlerPreview, Interpretation } from '../types/api'

export interface CrawlRunPayload {
  environment_id: string
  seed_url: string
  keyword?: string | null
  max_pages?: number
  max_depth?: number
  delay_ms?: number
  respect_robots?: boolean
}

/** GET /api/v1/crawler/guide —— 这个爬虫能干什么、结果是什么、边界在哪 */
export function getCrawlerGuide(): Promise<CrawlerGuide> {
  return apiRequest<CrawlerGuide>('/crawler/guide')
}

/** POST /api/v1/crawler/preview —— 只做闸门检查与计划预览，不发抓取请求 */
export function previewCrawlRun(payload: CrawlRunPayload): Promise<CrawlerPreview> {
  return apiRequest<CrawlerPreview>('/crawler/preview', { method: 'POST', body: payload })
}

/** POST /api/v1/crawler/runs —— 创建并真实执行采集（管理员）；多页抓取耗时，超时放宽到 180s */
export function createCrawlRun(payload: CrawlRunPayload): Promise<CrawlRun> {
  return apiRequest<CrawlRun>('/crawler/runs', { method: 'POST', body: payload, timeoutMs: 180000 })
}

/** GET /api/v1/crawler/runs —— 最近采集任务 */
export function listCrawlRuns(limit = 20): Promise<CrawlRun[]> {
  return apiRequest<CrawlRun[]>(`/crawler/runs?limit=${limit}`)
}

/** GET /api/v1/crawler/runs/{ref} —— 任务详情（页面 / 图片 / 命中 / robots） */
export function getCrawlRun(ref: string): Promise<CrawlRun> {
  return apiRequest<CrawlRun>(`/crawler/runs/${encodeURIComponent(ref)}`)
}

/** GET /api/v1/crawler/runs/{ref}/interpretation —— 自然语言解读 */
export function getCrawlRunInterpretation(ref: string): Promise<Interpretation> {
  return apiRequest<Interpretation>(`/crawler/runs/${encodeURIComponent(ref)}/interpretation`)
}
