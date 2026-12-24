// 内容匹配（后端 /api/v1/content）：上传图片找相似 / 输入名称做匹配
import { apiRequest } from './http'
import type {
  ContentJob,
  ContentModesResponse,
  ContentPreview,
  Interpretation,
} from '../types/api'

export interface ContentJobPayload {
  mode: 'image' | 'keyword'
  environment_id: string
  query_text?: string | null
  scope?: string | null
  region?: string | null
  threshold?: number | null
  image_base64?: string | null
}

/** GET /api/v1/content/modes —— 两种模式怎么用、结果是什么、上限多少 */
export function listContentModes(): Promise<ContentModesResponse> {
  return apiRequest<ContentModesResponse>('/content/modes')
}

/** POST /api/v1/content/preview —— 只做闸门检查与计划预览，不发抓取请求 */
export function previewContentJob(
  payload: Omit<ContentJobPayload, 'image_base64'>,
): Promise<ContentPreview> {
  return apiRequest<ContentPreview>('/content/preview', { method: 'POST', body: payload })
}

/** POST /api/v1/content/jobs —— 创建并真实执行（管理员）；真实抓取耗时，超时放宽到 120s */
export function createContentJob(payload: ContentJobPayload): Promise<ContentJob> {
  return apiRequest<ContentJob>('/content/jobs', { method: 'POST', body: payload, timeoutMs: 120000 })
}

/** GET /api/v1/content/jobs —— 最近任务 */
export function listContentJobs(limit = 20): Promise<ContentJob[]> {
  return apiRequest<ContentJob[]>(`/content/jobs?limit=${limit}`)
}

/** GET /api/v1/content/jobs/{ref} —— 任务详情（含命中明细） */
export function getContentJob(ref: string): Promise<ContentJob> {
  return apiRequest<ContentJob>(`/content/jobs/${encodeURIComponent(ref)}`)
}

/** GET /api/v1/content/jobs/{ref}/interpretation —— 自然语言解读 */
export function getContentJobInterpretation(ref: string): Promise<Interpretation> {
  return apiRequest<Interpretation>(`/content/jobs/${encodeURIComponent(ref)}/interpretation`)
}
