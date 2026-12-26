import { describe, expect, it, vi, beforeEach } from 'vitest'
import {
  AUTH_STORAGE_KEY,
  ApiError,
  apiRequest,
  clearStoredAuth,
  errorMessage,
  setUnauthorizedHandler,
  writeStoredAuth,
} from './http'

function mockFetch(status: number, body: unknown, headers: Record<string, string> = {}) {
  const fn = vi.fn(async () => new Response(body === null ? '' : JSON.stringify(body), { status, headers }))
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('http 统一请求层', () => {
  beforeEach(() => {
    clearStoredAuth()
    setUnauthorizedHandler(null)
    vi.unstubAllGlobals()
  })

  it('自动附加真实 JWT Bearer 认证头', async () => {
    writeStoredAuth({
      access_token: 'jwt-token-123',
      user: { id: 'u1', username: 'admin', email: 'a@test.local', is_superuser: true, is_active: true, roles: [] },
      loginAt: '2026-12-22 00:00:00',
      remember: true,
    })
    const fetchMock = mockFetch(200, { ok: true })
    await apiRequest('/projects')
    const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer jwt-token-123')
  })

  it('401 触发全局失效处理并抛出 ApiError', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    mockFetch(401, { detail: 'Token 已过期' })
    await expect(apiRequest('/tasks')).rejects.toMatchObject({ status: 401, detail: 'Token 已过期' })
    expect(handler).toHaveBeenCalledWith('Token 已过期')
  })

  it('401 在未注册全局处理器时仍抛出明确 ApiError', async () => {
    mockFetch(401, null)
    await expect(apiRequest('/projects')).rejects.toMatchObject({ status: 401, detail: '未认证或凭据无效' })
  })

  it('404 返回统一 ApiError，detail 缺省时回退 HTTP 状态说明', async () => {
    mockFetch(404, { detail: '项目不存在' })
    await expect(apiRequest('/projects/missing')).rejects.toMatchObject({ status: 404, detail: '项目不存在' })
    mockFetch(404, null)
    await expect(apiRequest('/projects/missing')).rejects.toMatchObject({
      status: 404,
      detail: '请求失败（HTTP 404）',
    })
  })

  it('调用方 AbortSignal 取消请求时返回 canceled=true 的 ApiError，不误报为后端错误', async () => {
    let capturedSignal: AbortSignal | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init?: RequestInit) => {
        capturedSignal = init?.signal ?? undefined
        if (init?.signal?.aborted) {
          return Promise.reject(new DOMException('Aborted', 'AbortError'))
        }
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        })
      }),
    )
    const controller = new AbortController()
    const pending = apiRequest('/tasks', { signal: controller.signal })
    controller.abort()
    const err = await pending.catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 0, detail: '请求已取消', canceled: true })
    expect(capturedSignal?.aborted).toBe(true)

    const preAborted = new AbortController()
    preAborted.abort()
    await expect(apiRequest('/tasks', { signal: preAborted.signal })).rejects.toMatchObject({
      status: 0,
      canceled: true,
    })
  })

  it('403 / 422 / 500 返回明确错误信息', async () => {
    mockFetch(403, { detail: '仅超级管理员可审批' })
    await expect(apiRequest('/tasks/x/approve', { method: 'POST' })).rejects.toMatchObject({
      status: 403,
      detail: '仅超级管理员可审批',
    })

    mockFetch(422, { detail: [{ msg: '字段缺失' }, { msg: '字段非法' }] })
    await expect(apiRequest('/tasks', { method: 'POST', body: {} })).rejects.toMatchObject({
      status: 422,
      detail: '字段缺失；字段非法',
    })

    mockFetch(500, null)
    await expect(apiRequest('/tasks')).rejects.toMatchObject({ status: 500, detail: '请求失败（HTTP 500）' })
  })

  it('网络异常转换为 status=0 的明确错误', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('network') }))
    const err = await apiRequest('/projects').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(0)
    expect(errorMessage(err)).toContain('无法连接后端 API')
  })

  it('策略拒绝 detail 对象转换为可读错误', async () => {
    mockFetch(403, {
      detail: { message: '策略检查未通过', policy: { reasons: ['环境未验证隔离', '目标不在授权范围'] } },
    })
    await expect(apiRequest('/tasks', { method: 'POST', body: {} })).rejects.toMatchObject({
      detail: '策略检查未通过：环境未验证隔离；目标不在授权范围',
    })
  })

  it('存储键名保持一致', () => {
    expect(AUTH_STORAGE_KEY).toBe('art_auth_session')
  })
})
