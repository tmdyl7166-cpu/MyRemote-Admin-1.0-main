import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { App } from 'antd'
import { fetchCurrentUser, loginRequest } from '../services/auth'
import {
  ApiError,
  clearStoredAuth,
  readStoredAuth,
  setUnauthorizedHandler,
  writeStoredAuth,
  type StoredAuth,
} from '../services/http'
import type { BackendUser } from '../types/api'

export interface AuthSession {
  token: string
  user: BackendUser
  loginAt: string
  remember: boolean
  /** 真实后端认证会话（JWT） */
  mode: 'real'
}

interface AuthContextValue {
  session: AuthSession | null
  /** 启动时正在用本地 token 向后端校验身份（GET /auth/me） */
  initializing: boolean
  /** 真实登录：POST /api/v1/auth/login，成功后将 JWT 持久化 */
  login: (username: string, password: string, remember?: boolean) => Promise<AuthSession>
  logout: () => void
  refreshUser: () => Promise<BackendUser | null>
}

const LEGACY_DEMO_KEY = 'art_demo_session'

const AuthContext = createContext<AuthContextValue | null>(null)

function toSession(stored: StoredAuth): AuthSession {
  return {
    token: stored.access_token,
    user: stored.user,
    loginAt: stored.loginAt,
    remember: stored.remember,
    mode: 'real',
  }
}

export function describeUserRole(user: BackendUser | null | undefined): string {
  if (!user) return '未登录'
  if (user.role === 'observer') return '观察者（只读）'
  if (user.role === 'admin' || user.is_superuser) return '管理员'
  return user.roles.length ? user.roles.join(' / ') : '普通用户'
}

/**
 * 是否管理员：后端 `users.role` 为权威，`is_superuser` 兼容历史账号。
 * 仅用于体验层（隐藏写入口）；真正的拦截在后端中间件，前端隐藏不具备安全意义。
 */
export function isAdminUser(user: BackendUser | null | undefined): boolean {
  if (!user) return false
  if (user.role) return user.role === 'admin'
  return user.is_superuser
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const { message } = App.useApp()
  const initialStored = useRef<StoredAuth | null>(readStoredAuth())
  const [session, setSession] = useState<AuthSession | null>(() =>
    initialStored.current ? toSession(initialStored.current) : null,
  )
  const [initializing, setInitializing] = useState<boolean>(() => initialStored.current !== null)
  const lastUnauthorizedAt = useRef(0)

  // 清理旧版演示会话：演示登录不再被接受
  useEffect(() => {
    try {
      window.localStorage.removeItem(LEGACY_DEMO_KEY)
    } catch {
      // ignore
    }
  }, [])

  // 全局 401 处理：token 失效/被吊销时清除会话并回到登录页
  useEffect(() => {
    setUnauthorizedHandler((detail: string) => {
      const now = Date.now()
      if (now - lastUnauthorizedAt.current < 1000) return
      lastUnauthorizedAt.current = now
      const hadSession = readStoredAuth() !== null
      clearStoredAuth()
      setSession(null)
      if (hadSession) {
        message.warning(`登录状态已失效：${detail}，请重新登录`)
      }
    })
    return () => setUnauthorizedHandler(null)
  }, [message])

  // 启动时校验本地 token：GET /api/v1/auth/me
  useEffect(() => {
    const stored = initialStored.current
    if (!stored) return
    let cancelled = false
    void (async () => {
      try {
        const user = await fetchCurrentUser()
        if (cancelled) return
        const next: StoredAuth = { ...stored, user }
        writeStoredAuth(next)
        setSession(toSession(next))
      } catch (err) {
        if (cancelled) return
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          // 401 已由全局处理器清理；403（账户被禁用）在此清理
          clearStoredAuth()
          setSession(null)
          if (err.status === 403) message.error(`账户不可用：${err.detail}`)
        }
        // 网络错误/后端未启动：保留本地会话，由页面显示真实连接失败状态
      } finally {
        if (!cancelled) setInitializing(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [message])

  const login = useCallback(async (username: string, password: string, remember = true) => {
    const res = await loginRequest(username, password)
    const stored: StoredAuth = {
      access_token: res.access_token,
      user: res.user,
      loginAt: new Date().toLocaleString('zh-CN', { hour12: false }),
      remember,
    }
    writeStoredAuth(stored)
    const next = toSession(stored)
    setSession(next)
    return next
  }, [])

  const logout = useCallback(() => {
    clearStoredAuth()
    setSession(null)
  }, [])

  const refreshUser = useCallback(async () => {
    if (!readStoredAuth()) return null
    try {
      const user = await fetchCurrentUser()
      const stored = readStoredAuth()
      if (stored) {
        const next: StoredAuth = { ...stored, user }
        writeStoredAuth(next)
        setSession(toSession(next))
      }
      return user
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) return null
      throw err
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ session, initializing, login, logout, refreshUser }),
    [session, initializing, login, logout, refreshUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
