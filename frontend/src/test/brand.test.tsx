import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import BrandPromo, { DEV_SERVICES, DEV_SLOGAN, displayNameOf } from '../components/BrandPromo'
import LoginPage from '../pages/LoginPage'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'

describe('品牌广告位与展示名', () => {
  it('广告位渲染口号、三条业务与开发者链接', () => {
    render(<AntdApp><BrandPromo /></AntdApp>)
    expect(screen.getByText(DEV_SLOGAN)).toBeInTheDocument()
    for (const item of DEV_SERVICES) {
      expect(screen.getByText(`· ${item}`)).toBeInTheDocument()
    }
    const link = screen.getByRole('link', { name: /开发者：http:\/\/t\.me\/lygg666/ })
    expect(link).toHaveAttribute('href', 'https://t.me/lygg666')
    expect(link).toHaveAttribute('target', '_blank')
  })

  it('展示名优先于用户名，缺失时回退用户名', () => {
    expect(displayNameOf({ username: 'yeling', display_name: '夜灵' })).toBe('夜灵')
    expect(displayNameOf({ username: 'yeling', display_name: '   ' })).toBe('yeling')
    expect(displayNameOf({ username: 'yeling', display_name: null })).toBe('yeling')
    expect(displayNameOf(null)).toBe('未登录')
  })

  it('登录页也展示同一份广告文案（避免两处不一致）', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ database: 'ok', services: [] }), { status: 200 })),
    )
    render(
      <AntdApp>
        <MemoryRouter>
          <AuthProvider>
            <BackendProvider>
              <LoginPage />
            </BackendProvider>
          </AuthProvider>
        </MemoryRouter>
      </AntdApp>,
    )
    expect(screen.getByText(DEV_SLOGAN)).toBeInTheDocument()
    expect(screen.getByText('· 美区数据，发信，通道代收')).toBeInTheDocument()
  })
})
