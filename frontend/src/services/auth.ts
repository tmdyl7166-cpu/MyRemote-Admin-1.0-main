import { apiRequest } from './http'
import type { BackendUser, LoginResponse } from '../types/api'

/** 真实登录：POST /api/v1/auth/login */
export function loginRequest(username: string, password: string): Promise<LoginResponse> {
  return apiRequest<LoginResponse>('/auth/login', {
    method: 'POST',
    body: { username, password },
    auth: false,
    notifyUnauthorized: false,
  })
}

/** 获取当前登录用户：GET /api/v1/auth/me */
export function fetchCurrentUser(): Promise<BackendUser> {
  return apiRequest<BackendUser>('/auth/me')
}
