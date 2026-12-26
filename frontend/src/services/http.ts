// 统一 HTTP 请求层：JWT 注入、错误归一化、401 失效处理。
import { API_BASE } from './api'
import type { BackendUser } from '../types/api'

export const AUTH_STORAGE_KEY = 'art_auth_session'
const REQUEST_TIMEOUT_MS = 10000

export interface StoredAuth {
  access_token: string
  user: BackendUser
  loginAt: string
  remember: boolean
}

export class ApiError extends Error {
  readonly status: number
  readonly detail: string
  /** 请求被调用方主动取消（AbortSignal）时为 true，不属于后端错误 */
  readonly canceled: boolean

  constructor(status: number, detail: string, canceled = false) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.canceled = canceled
  }
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.detail
  if (err instanceof Error) return err.message
  return '未知错误'
}

export function readStoredAuth(): StoredAuth | null {
  try {
    for (const storage of [window.localStorage, window.sessionStorage]) {
      const raw = storage.getItem(AUTH_STORAGE_KEY)
      if (!raw) continue
      const parsed = JSON.parse(raw) as Partial<StoredAuth>
      if (parsed && typeof parsed.access_token === 'string' && parsed.user && typeof parsed.user.username === 'string') {
        return {
          access_token: parsed.access_token,
          user: parsed.user as BackendUser,
          loginAt: typeof parsed.loginAt === 'string' ? parsed.loginAt : '',
          remember: parsed.remember === true,
        }
      }
    }
  } catch {
    // 存储内容损坏时按未登录处理
  }
  return null
}

export function writeStoredAuth(auth: StoredAuth): void {
  clearStoredAuth()
  const storage = auth.remember ? window.localStorage : window.sessionStorage
  storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth))
}

export function clearStoredAuth(): void {
  try {
    window.localStorage.removeItem(AUTH_STORAGE_KEY)
    window.sessionStorage.removeItem(AUTH_STORAGE_KEY)
  } catch {
    // ignore storage errors
  }
}

type UnauthorizedHandler = (detail: string) => void
let unauthorizedHandler: UnauthorizedHandler | null = null

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

interface RequestOptions {
  method?: string
  body?: unknown
  /** 是否附带 Authorization 头，默认 true */
  auth?: boolean
  /** 401 时是否触发全局登出处理，默认 true */
  notifyUnauthorized?: boolean
  /** 超时毫秒数，默认 10s；真实抓取类接口需要更长 */
  timeoutMs?: number
  /** 调用方取消信号（组件卸载 / 快速切换页面时中止过期请求） */
  signal?: AbortSignal
}

function extractDetail(payload: unknown, fallback: string): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail?: unknown }).detail
    if (typeof detail === 'string' && detail) return detail
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item) => (item && typeof item === 'object' && 'msg' in item ? String((item as { msg?: unknown }).msg) : ''))
        .filter(Boolean)
      if (parts.length) return parts.join('；')
    }
    // 策略拒绝：detail = { message, policy: { reasons: [...] } }
    if (detail && typeof detail === 'object' && 'message' in detail) {
      const message = String((detail as { message?: unknown }).message ?? '')
      const policy = (detail as { policy?: { reasons?: unknown } }).policy
      const reasons = policy && Array.isArray(policy.reasons) ? policy.reasons.map((r) => String(r)).filter(Boolean) : []
      if (message) return reasons.length ? `${message}：${reasons.join('；')}` : message
    }
  }
  return fallback
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = true, notifyUnauthorized = true, timeoutMs = REQUEST_TIMEOUT_MS, signal } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (auth) {
    const stored = readStoredAuth()
    if (stored?.access_token) headers.Authorization = `Bearer ${stored.access_token}`
  }

  const controller = new AbortController()
  let timedOut = false
  let externallyCanceled = Boolean(signal?.aborted)
  const onExternalAbort = () => {
    externallyCanceled = true
    controller.abort()
  }
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', onExternalAbort, { once: true })
  }
  const timer = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })
  } catch {
    if (timedOut) {
      throw new ApiError(0, '后端 API 请求超时，请检查后端服务状态')
    }
    if (externallyCanceled || signal?.aborted) {
      throw new ApiError(0, '请求已取消', true)
    }
    throw new ApiError(0, '无法连接后端 API，请确认后端服务已启动')
  } finally {
    window.clearTimeout(timer)
    signal?.removeEventListener('abort', onExternalAbort)
  }

  const raw = res.status === 204 ? '' : await res.text()
  let payload: unknown = null
  if (raw) {
    try {
      payload = JSON.parse(raw)
    } catch {
      payload = null
    }
  }

  if (res.status === 401) {
    const detail = extractDetail(payload, '未认证或凭据无效')
    if (notifyUnauthorized && unauthorizedHandler) unauthorizedHandler(detail)
    throw new ApiError(401, detail)
  }

  if (!res.ok) {
    throw new ApiError(res.status, extractDetail(payload, `请求失败（HTTP ${res.status}）`))
  }

  return payload as T
}
