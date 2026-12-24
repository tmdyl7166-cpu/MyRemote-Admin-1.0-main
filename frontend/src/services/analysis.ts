// 目标分析 → 方案 → 执行 → 结果（后端 /api/v1/analysis）
import { apiRequest } from './http'
import type { AnalysisInputGuide, AnalysisPlan, AnalysisRun, Interpretation } from '../types/api'

/** GET /api/v1/analysis/inputs —— 支持哪几类输入（自然语言说明 + 示例） */
export function listAnalysisInputs(): Promise<AnalysisInputGuide[]> {
  return apiRequest<AnalysisInputGuide[]>('/analysis/inputs')
}

export interface PlanPayload {
  input_value: string
  input_type?: string
  environment_id?: string
}

/** POST /api/v1/analysis/plans —— 只出方案，不发任何网络请求 */
export function createAnalysisPlan(payload: PlanPayload): Promise<AnalysisPlan> {
  return apiRequest<AnalysisPlan>('/analysis/plans', { method: 'POST', body: payload })
}

/** POST /api/v1/analysis/runs —— 生成方案并真实执行可执行步骤（管理员） */
export function createAnalysisRun(payload: PlanPayload & { environment_id: string }): Promise<AnalysisRun> {
  return apiRequest<AnalysisRun>('/analysis/runs', { method: 'POST', body: payload })
}

/** GET /api/v1/analysis/runs —— 最近的运行记录 */
export function listAnalysisRuns(limit = 20): Promise<AnalysisRun[]> {
  return apiRequest<AnalysisRun[]>(`/analysis/runs?limit=${limit}`)
}

/** GET /api/v1/analysis/runs/{ref} —— 单次运行详情 */
export function getAnalysisRun(runRef: string): Promise<AnalysisRun> {
  return apiRequest<AnalysisRun>(`/analysis/runs/${encodeURIComponent(runRef)}`)
}

/** GET /api/v1/analysis/runs/{ref}/interpretation —— 用自然语言说明"拿到了什么、能用来做什么" */
export function getAnalysisRunInterpretation(runRef: string): Promise<Interpretation> {
  return apiRequest<Interpretation>(`/analysis/runs/${encodeURIComponent(runRef)}/interpretation`)
}
