// 后端 API 连接探测与数据模式说明。
// 原则：
// 1. 已接入真实后端 API 的模块（认证、项目管理）只展示真实数据；
// 2. 尚未接入后端的模块明确显示“尚未接入”，不展示演示业务数据；
// 3. 不伪造“真实成功”状态，后端不可用时显示真实连接失败；
// 4. 后端连接状态通过真实 HTTP 健康检查获取，不做假。

export const API_BASE: string = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export interface BackendState {
  /** 是否真实连接到 Local AI Development & Research Platform 后端 API */
  connected: boolean
  /** 后端未连接时视为演示模式（已接入模块会直接显示连接失败，不回退伪造数据） */
  demoMode: boolean
  message: string
  checkedAt: string
  endpoint: string
  /** 后端健康检查报告的真实数据库状态 */
  database: 'ok' | 'unavailable' | null
}

export const DEMO_NOTICE =
  '当前页面展示的数据为前端演示数据（对应模块尚未接入后端 API），不代表真实测试任务、真实攻击结果或真实防御检测结果。'

function parseDatabaseState(data: Record<string, unknown>): 'ok' | 'unavailable' | null {
  const value = data.database
  if (value === 'ok') return 'ok'
  if (value === 'unavailable') return 'unavailable'
  return null
}

export async function checkBackend(): Promise<BackendState> {
  const endpoint = `${API_BASE}/health`
  const checkedAt = new Date().toLocaleString('zh-CN', { hour12: false })
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 2500)
  try {
    const res = await fetch(endpoint, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
    if (!res.ok) {
      return {
        connected: false,
        demoMode: true,
        message: `后端健康检查返回 HTTP ${res.status}`,
        checkedAt,
        endpoint,
        database: null,
      }
    }
    const contentType = res.headers.get('content-type') || ''
    if (!contentType.includes('application/json')) {
      return {
        connected: false,
        demoMode: true,
        message: '未检测到后端 JSON API（可能返回了前端静态页面）',
        checkedAt,
        endpoint,
        database: null,
      }
    }
    const data = (await res.json()) as Record<string, unknown>
    if (data && data.demo === true) {
      return {
        connected: false,
        demoMode: true,
        message: '后端声明为占位/演示服务，业务 API 不可用',
        checkedAt,
        endpoint,
        database: null,
      }
    }
    const status = String(data?.status ?? '').toLowerCase()
    if (status === 'ok' || status === 'healthy' || status === 'operational') {
      const database = parseDatabaseState(data)
      return {
        connected: true,
        demoMode: false,
        message: `已连接后端 API：${API_BASE}（数据库：${database ?? '未知'}）`,
        checkedAt,
        endpoint,
        database,
      }
    }
    return {
      connected: false,
      demoMode: true,
      message: '后端健康检查响应格式未识别，按未连接处理',
      checkedAt,
      endpoint,
      database: null,
    }
  } catch {
    return {
      connected: false,
      demoMode: true,
      message: '无法连接后端 API，请确认后端服务已启动',
      checkedAt,
      endpoint,
      database: null,
    }
  } finally {
    window.clearTimeout(timer)
  }
}
