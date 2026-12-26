import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PRIMARY_NAV_DATA, findModuleById } from '../config/navigationData'
import { findPageCapability } from '../config/pageCapabilities'
import { setUnauthorizedHandler } from '../services/http'
import {
  P2_ADMIN,
  P2_OPERATOR,
  P2_PROJECT,
  installApiMock,
  jsonResponse,
  loginAs,
  renderP2App,
} from './p2TestUtils'

const LONG_WAIT = { timeout: 4000 }

async function waitForPageLoaded() {
  await waitFor(() => {
    expect(document.querySelector('.p2-layout')).not.toBeNull()
    expect(document.querySelector('.p2-header-title')).not.toBeNull()
    expect(screen.queryByText('正在校验登录状态…')).toBeNull()
    expect(screen.queryByText('正在加载页面…')).toBeNull()
  }, LONG_WAIT)
}

describe('P2 全局路由、布局与权限', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    setUnauthorizedHandler(null)
    loginAs(null)
  })

  it('未登录访问受保护页面会被拦截并跳转登录页，登录后回到原路径（保留查询串与 hash）', async () => {
    const { calls } = installApiMock(P2_ADMIN)
    renderP2App(['/execution/tasks?tab=pending#top'], { probe: true })

    await waitFor(() => {
      expect(screen.getByRole('button', { name: '登录平台' })).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.getByText('Local AI Development & Research Platform')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('location-probe')).toHaveTextContent('/login'), LONG_WAIT)
    // 未登录时不请求受保护业务接口
    expect(calls.some((call) => call.path === '/tasks' || call.path === '/projects')).toBe(false)

    const inputs = screen.getAllByPlaceholderText('请输入密码')
    await userEvent.type(inputs[0], 'secret-pass')
    await userEvent.click(screen.getByRole('button', { name: '登录平台' }))

    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent('/execution/tasks?tab=pending#top')
    }, LONG_WAIT)
    await waitForPageLoaded()
    expect(document.querySelector('.p2-header-title')?.textContent).toContain('执行与实验环境')
    expect(document.querySelector('.p2-header-title')?.textContent).toContain('任务管理')
    expect(window.localStorage.getItem('art_auth_session')).toContain('p2-login-jwt')
  })

  it('登录页默认跳转 /ai-overview，且根路由重定向到 /ai-overview', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN)
    renderP2App(['/'], { probe: true })
    await waitFor(() => expect(screen.getByTestId('location-probe')).toHaveTextContent('/ai-overview'), LONG_WAIT)
    await waitForPageLoaded()
    expect(screen.getByRole('heading', { name: '平台总览' })).toBeInTheDocument()
  })

  it.each(PRIMARY_NAV_DATA.map((module) => [module.code, module.label, module.route, module.children?.[0]?.label ?? module.label]))(
    '一级导航 %s %s (%s) 路由可正常加载',
    async (_code, label, route, firstChildLabel) => {
      loginAs(P2_ADMIN)
      installApiMock(P2_ADMIN)
      renderP2App([route], { probe: true })
      await waitForPageLoaded()
      await waitFor(() => {
        const title = document.querySelector('.p2-header-title')
        expect(title?.textContent).toContain(label)
        expect(title?.textContent).toContain(firstChildLabel)
      }, LONG_WAIT)
      expect(screen.getByTestId('location-probe')).toHaveTextContent(route)
      expect(screen.queryByText('页面能力未登记')).toBeNull()
      expect(findModuleById(findPageCapability(route)!.moduleId)?.label).toBe(label)
    },
  )

  it('侧边栏渲染 12 个一级模块，支持全局搜索与右侧面板按需显示/隐藏', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN)
    renderP2App(['/ai-overview'], { probe: true })
    await waitForPageLoaded()

    for (const module of PRIMARY_NAV_DATA) {
      expect(screen.getAllByText(module.label).length).toBeGreaterThan(0)
    }
    expect(screen.getByTestId('project-selector')).toBeInTheDocument()
    expect(screen.getByTestId('task-status-entry')).toBeInTheDocument()
    expect(screen.getByTestId('system-status-entry')).toBeInTheDocument()

    // 全局搜索导航：输入“Worker 管理”后点击结果跳转
    const search = screen.getByLabelText('全局搜索')
    await userEvent.type(search, 'Worker 管理')
    const results = await screen.findByRole('listbox', { name: '导航搜索结果' })
    const link = within(results).getByRole('link', { name: /Worker 管理/ })
    await userEvent.click(link)
    await waitFor(() => expect(screen.getByTestId('location-probe')).toHaveTextContent('/execution/workers'), LONG_WAIT)
    await waitForPageLoaded()

    // 右侧面板默认隐藏，点击后显示当前页面上下文
    expect(document.querySelector('.p2-right-panel')).toBeNull()
    await userEvent.click(screen.getByTestId('right-panel-toggle'))
    await waitFor(() => expect(document.querySelector('.p2-right-panel')).not.toBeNull())
    expect(document.querySelector('.p2-right-panel')?.textContent).toContain('当前页面能力')
  })

  it('非管理员不能访问管理员专属页面，菜单隐藏管理员项且不请求管理员接口', async () => {
    loginAs(P2_OPERATOR)
    const { calls } = installApiMock(P2_OPERATOR)
    renderP2App(['/system/users'], { probe: true })
    await waitFor(() => {
      expect(screen.getByTestId('permission-denied')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.getByText('无权限访问')).toBeInTheDocument()
    expect(screen.getByText(/当前账号无权访问管理员专属页面「用户管理」/)).toBeInTheDocument()
    expect(screen.queryByText('系统管理用户列表')).toBeNull()
    expect(calls.some((call) => call.path === '/admin/users' || call.path === '/admin/dashboard' || call.path === '/admin/system')).toBe(false)

    // 非管理员菜单不渲染管理员专属子项，但仍保留全部 12 个一级模块
    for (const module of PRIMARY_NAV_DATA) {
      expect(screen.getAllByText(module.label).length).toBeGreaterThan(0)
    }
    const menu = document.querySelector('.p2-nav-menu') as HTMLElement
    expect(menu).not.toBeNull()
    expect(within(menu).queryByText('用户管理')).toBeNull()
    expect(within(menu).queryByText('角色管理')).toBeNull()
    expect(within(menu).queryByText('Provider 凭据管理')).toBeNull()
    // 全局搜索也不暴露管理员页面
    const search = screen.getByLabelText('全局搜索')
    await userEvent.type(search, '用户管理')
    await waitFor(() => expect(screen.getByText('无匹配页面')).toBeInTheDocument())
  })

  it('非管理员可访问普通受保护页面（AI 系统总览）且不请求管理员聚合接口', async () => {
    loginAs(P2_OPERATOR)
    const { calls } = installApiMock(P2_OPERATOR)
    renderP2App(['/ai-overview'])
    await waitForPageLoaded()
    expect(screen.getByRole('heading', { name: '平台总览' })).toBeInTheDocument()
    expect(screen.getByText(/当前账号为非管理员/)).toBeInTheDocument()
    expect(screen.getByText('管理聚合接口仅管理员可见')).toBeInTheDocument()
    expect(calls.some((call) => call.path.startsWith('/admin/'))).toBe(false)
  })

  it('未匹配路由重定向到 /ai-overview，已登录用户停留在布局内', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN)
    renderP2App(['/not-a-real-p2-route'], { probe: true })
    await waitFor(() => expect(screen.getByTestId('location-probe')).toHaveTextContent('/ai-overview'), LONG_WAIT)
    await waitForPageLoaded()
  })
})

describe('P2 旧路由兼容重定向', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    loginAs(P2_ADMIN)
  })

  it.each([
    ['/control/overview', '/ai-overview'],
    ['/tasks?tab=pending#top', '/execution/tasks?tab=pending#top'],
    ['/range/queue?status=queued', '/execution/queue?status=queued'],
    ['/tools', '/capabilities/registry'],
    ['/developer-center', '/system/developer-center'],
    ['/redteam/info-capabilities/website?lang=zh', '/research/red-blue/info-capabilities/website?lang=zh'],
    ['/blueteam/logs', '/research/red-blue/blueteam/logs'],
    ['/range', '/research/network-system/range'],
    ['/vulnerability', '/research/vulnerability/analysis'],
    ['/access-control', '/system/users'],
  ])('旧路由 %s 重定向到 %s 并保留参数', async (from, expected) => {
    installApiMock(P2_ADMIN)
    renderP2App([from], { probe: true })
    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent(expected)
    }, LONG_WAIT)
    await waitForPageLoaded()
    // 不再二次重定向（无循环）
    expect(screen.getByTestId('location-probe')).toHaveTextContent(expected)
  })

  it('旧动态路由 /projects/:id 重定向到 /ai-workbench/repositories/:id 且项目上下文不丢失', async () => {
    window.localStorage.setItem('art_current_project', P2_PROJECT.id)
    const { calls } = installApiMock(P2_ADMIN)
    renderP2App(['/projects/p1?tab=files#assets'], { probe: true })
    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent('/ai-workbench/repositories/p1?tab=files#assets')
    }, LONG_WAIT)
    await waitForPageLoaded()
    await waitFor(() => {
      expect(window.localStorage.getItem('art_current_project')).toBe(P2_PROJECT.id)
    }, LONG_WAIT)
    // 当前项目选择保留，未因为重定向被清空
    await waitFor(() => {
      expect(calls.some((call) => call.path === '/projects')).toBe(true)
    })
    expect(window.localStorage.getItem('art_current_project')).toBe(P2_PROJECT.id)
    const selector = screen.getByTestId('project-selector')
    await waitFor(() => expect(selector.textContent).toContain(P2_PROJECT.name), LONG_WAIT)
  })

  it('保留路径 /capabilities 不重定向，直接进入工具与能力中心总览；旧能力中心位于 /capabilities/catalog', async () => {
    installApiMock(P2_ADMIN)
    renderP2App(['/capabilities'], { probe: true })
    await waitForPageLoaded()
    expect(screen.getByTestId('location-probe')).toHaveTextContent(/^\/capabilities$/)
    expect(screen.getByRole('heading', { name: '工具总览' })).toBeInTheDocument()
    expect(screen.getByText(/复用现有 Tool Registry 与能力目录/)).toBeInTheDocument()
  })

  it('旧路由权限检查继续生效：非管理员访问旧 /access-control 仍被拒绝', async () => {
    loginAs(P2_OPERATOR)
    const { calls } = installApiMock(P2_OPERATOR)
    renderP2App(['/access-control'], { probe: true })
    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent('/system/users')
    }, LONG_WAIT)
    await waitFor(() => {
      expect(screen.getByTestId('permission-denied')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(calls.some((call) => call.path === '/admin/users')).toBe(false)
  })

  it('旧路由目标 API 404 时走统一错误呈现，不伪造成功数据', async () => {
    installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/workflows' && method === 'GET') return jsonResponse({ detail: '模拟工作流接口 404' }, 404)
      return undefined
    })
    renderP2App(['/range/workflows'], { probe: true })
    await waitFor(() => {
      expect(screen.getByTestId('location-probe')).toHaveTextContent('/workflows')
    }, LONG_WAIT)
    await waitForPageLoaded()
    await waitFor(() => {
      expect(document.body.textContent).toMatch(/模拟工作流接口 404|工作流.*失败|无法加载/)
    }, LONG_WAIT)
  })
})