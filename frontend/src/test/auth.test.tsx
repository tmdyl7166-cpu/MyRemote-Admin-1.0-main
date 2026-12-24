import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App as AntdApp } from 'antd'
import { AuthProvider, useAuth } from '../contexts/AuthContext'
import { apiRequest } from '../services/http'

function Probe() {
  const { session, login } = useAuth()
  return (
    <AntdApp>
      <div>当前用户：{session?.user.username ?? '未登录'}</div>
      <button onClick={() => void login('admin', 'secret')}>登录</button>
    </AntdApp>
  )
}

function ProbeInner() {
  const { session, login } = useAuth()
  return (
    <div>
      <div>当前用户：{session?.user.username ?? '未登录'}</div>
      <button onClick={() => void login('admin', 'secret')}>登录</button>
    </div>
  )
}

describe('AuthContext 真实认证流程', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
  })

  it('登录写入真实 JWT，401 时清除失效会话', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/auth/login')) {
          return new Response(
            JSON.stringify({
              access_token: 'real-jwt',
              token_type: 'bearer',
              expires_in: 3600,
              user: { id: 'u1', username: 'admin', email: 'a@test.local', is_superuser: true, is_active: true, roles: [] },
            }),
            { status: 200 },
          )
        }
        if (url.includes('/auth/me')) {
          return new Response(JSON.stringify({ id: 'u1', username: 'admin', email: 'a@test.local', is_superuser: true, is_active: true, roles: [] }), { status: 200 })
        }
        return new Response(JSON.stringify({ detail: 'Token invalid' }), { status: 401 })
      }),
    )

    render(
      <AntdApp>
        <AuthProvider>
          <ProbeInner />
        </AuthProvider>
      </AntdApp>,
    )

    expect(screen.getByText(/当前用户：未登录/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '登录' }))
    await waitFor(() => expect(screen.getByText(/当前用户：admin/)).toBeInTheDocument())
    expect(localStorage.getItem('art_auth_session')).toContain('real-jwt')

    // 后端返回 401：会话被清除，回到未登录状态
    await expect(apiRequest('/projects')).rejects.toMatchObject({ status: 401 })
    await waitFor(() => expect(screen.getByText(/当前用户：未登录/)).toBeInTheDocument())
    expect(localStorage.getItem('art_auth_session')).toBeNull()
  })
})

// 保留未使用的 Probe 以避免误删（TypeScript noUnusedLocals=false）
void Probe
