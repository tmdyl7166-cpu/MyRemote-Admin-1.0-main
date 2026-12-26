import { beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { findPageCapability } from '../config/pageCapabilities'
import { setUnauthorizedHandler } from '../services/http'
import {
  NOW,
  P2_ADMIN,
  P2_PROJECT,
  installApiMock,
  jsonResponse,
  loginAs,
  renderP2App,
} from './p2TestUtils'

const LONG_WAIT = { timeout: 4000 }

function statCardValue(title: string): string {
  const card = [...document.querySelectorAll('.stat-card')].find(
    (node) => node.querySelector('.stat-card-head')?.textContent?.trim() === title,
  )
  if (!card) throw new Error(`未找到统计卡片：${title}`)
  return card.querySelector('.stat-card-value')?.textContent?.trim() ?? ''
}

async function waitForAppReady() {
  await waitFor(() => {
    expect(document.querySelector('.p2-layout')).not.toBeNull()
    expect(document.querySelector('.p2-header-title')).not.toBeNull()
    expect(screen.queryByText('正在加载页面…')).toBeNull()
  }, LONG_WAIT)
}

describe('P2 AI 系统总览：真实数据与缺口明确呈现', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    setUnauthorizedHandler(null)
    loginAs(P2_ADMIN)
  })

  it('模型/Provider/Agent/知识库/资源显示“尚未接入”，真实接口失败显示错误与“—”，绝不请求不存在的接口', async () => {
    const { calls } = installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/tools') return jsonResponse({ detail: '模拟工具接口 500' }, 500)
      if (path === '/tasks') return jsonResponse({ detail: '模拟任务接口 500' }, 500)
      return undefined
    })
    renderP2App(['/ai-overview'])
    await waitFor(() => {
      expect(screen.getByText('部分真实接口请求失败（不使用演示数据替代）')).toBeInTheDocument()
    }, LONG_WAIT)

    expect(statCardValue('本地模型数量')).toBe('尚未接入')
    expect(statCardValue('已配置 Provider 数量')).toBe('尚未接入')
    expect(statCardValue('Agent 数量')).toBe('尚未接入')
    expect(statCardValue('知识库数量')).toBe('尚未接入')
    expect(statCardValue('系统资源状态')).toBe('尚未接入')
    expect(statCardValue('正在执行的任务')).toBe('—')
    expect(statCardValue('工具与能力')).toContain('— 工具')
    expect(document.body.textContent).toContain('tools：模拟工具接口 500')
    expect(document.body.textContent).toContain('tasks：模拟任务接口 500')

    // 不向尚未实现的后端模块伪造请求；也不产生任何写操作
    const forbidden = ['/models', '/providers', '/agents', '/knowledge-bases', '/resources', '/evaluations']
    expect(calls.some((call) => forbidden.some((prefix) => call.path === prefix || call.path.startsWith(`${prefix}/`)))).toBe(false)
    expect(calls.some((call) => call.method !== 'GET')).toBe(false)
  })

  it('统计数字全部来自真实 API 返回值（不注入随机/演示数字）', async () => {
    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/tools') return jsonResponse([{ tool_id: 't1' }, { tool_id: 't2' }])
      if (path === '/workflows') return jsonResponse({ total: 3, items: [] })
      if (path === '/tasks') {
        return jsonResponse([
          {
            id: 'task-1',
            task_id: 'TASK-P2-1',
            name: '真实运行任务',
            status: 'RUNNING',
            campaign_id: P2_PROJECT.id,
            campaign_name: P2_PROJECT.name,
            created_at: NOW,
            updated_at: NOW,
          },
          {
            id: 'task-2',
            task_id: 'TASK-P2-2',
            name: '待审批任务',
            status: 'FAILED',
            campaign_id: P2_PROJECT.id,
            campaign_name: P2_PROJECT.name,
            created_at: NOW,
            updated_at: NOW,
          },
        ])
      }
      return undefined
    })
    renderP2App(['/ai-overview'])
    await waitFor(() => {
      expect(statCardValue('工作流数量')).toBe('3')
    }, LONG_WAIT)
    expect(statCardValue('工具与能力')).toBe('2 工具 / 0 可用能力')
    expect(statCardValue('正在执行的任务')).toBe('1')
    expect(statCardValue('本地模型数量')).toBe('尚未接入')

    // 任务明细在执行记录子页展示，同样来自真实 GET /tasks
    cleanup()
    renderP2App(['/ai-overview/executions'])
    await waitFor(() => {
      expect(document.body.textContent).toContain('真实运行任务')
      expect(document.body.textContent).toContain('TASK-P2-1')
      expect(document.body.textContent).toContain('TASK-P2-2')
    }, LONG_WAIT)
  })

  it('资源状态子页明确标记 INTERFACE_ONLY / P10 规划，不显示虚构 CPU/内存/显存数字，也不请求未实现接口', async () => {
    const { calls } = installApiMock(P2_ADMIN)
    renderP2App(['/ai-overview/resources'])
    await waitForAppReady()
    const root = await waitFor(() => {
      const el = document.querySelector('[data-page-id="ai-overview-resources"]')
      expect(el).not.toBeNull()
      return el as HTMLElement
    }, LONG_WAIT)
    expect(root.getAttribute('data-feature-status')).toBe('INTERFACE_ONLY')
    expect(within(root).getByText('资源状态')).toBeInTheDocument()
    expect(within(root).getByText('当前功能尚未接入后端 API（P2 仅建立页面入口与信息架构）')).toBeInTheDocument()
    expect(root.textContent).toContain('尚未接入')
    expect(root.textContent).toContain('GET /api/v1/observability/resources')
    expect(root.textContent).toContain('规划功能范围')
    expect(root.textContent).not.toContain('CPU 使用率 3')
    expect(screen.queryByText(/%/)).toBeNull()
    expect(calls.some((call) => call.path.includes('resources'))).toBe(false)
  })
})

describe('P2 未来功能入口：状态真实、不伪造操作', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    setUnauthorizedHandler(null)
    loginAs(P2_ADMIN)
  })

  it.each(['/models', '/providers/configuration', '/agents/create', '/knowledge/documents', '/evaluations/benchmarks'])(
    '规划页面 %s 显示能力注册信息与禁用按钮，不触发真实操作或写请求',
    async (route) => {
      const capability = findPageCapability(route)
      expect(capability).toBeDefined()
      expect(['PLANNED', 'INTERFACE_ONLY']).toContain(capability!.featureStatus)
      const { calls } = installApiMock(P2_ADMIN)
      renderP2App([route])
      await waitForAppReady()
      const root = await waitFor(() => {
        const el = document.querySelector(`[data-page-id="${capability!.id}"]`)
        expect(el).not.toBeNull()
        return el as HTMLElement
      }, LONG_WAIT)
      expect(root.getAttribute('data-feature-status')).toBe(capability!.featureStatus)
      expect(within(root).getAllByText(capability!.title).length).toBeGreaterThan(0)
      const blockedButton = within(root).getByRole('button', { name: /当前不可操作/ })
      expect(blockedButton).toBeDisabled()
      const before = calls.length
      await userEvent.click(blockedButton)
      expect(calls.length).toBe(before)
      expect(calls.some((call) => call.method !== 'GET')).toBe(false)
      expect(screen.queryByText('页面能力未登记')).toBeNull()
    },
  )

  it('工作流节点配置页面区分后端真实支持（start/tool/approval/end）与未来 PLANNED 节点', async () => {
    installApiMock(P2_ADMIN)
    renderP2App(['/workflows/node-config'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: '节点配置与节点类型' })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByText('当前后端真实支持的节点类型')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.getAllByText('当前后端已支持').length).toBe(4)
    expect(screen.getAllByText('PLANNED · 尚未支持执行').length).toBeGreaterThanOrEqual(9)
    for (const label of ['Agent', 'Condition', 'Parallel', 'Loop', 'Human Approval (approval)', 'Validation', 'Transform']) {
      expect(document.body.textContent).toContain(label)
    }
    expect(screen.getByText(/不代表后端已经支持执行/)).toBeInTheDocument()
  })

  it('Provider 凭据页面只展示脱敏状态，不输出完整密钥/引用值，可用性检查仅调用只读 GET', async () => {
    const secretRef = 'env://TOP_SECRET_VALUE_MUST_NOT_APPEAR'
    const { calls } = installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/credentials') {
        return jsonResponse([
          {
            id: 'cred-1',
            credential_id: 'CRED-1',
            name: '本地 Provider 凭据',
            kind: 'api_key',
            provider: 'openai-compatible',
            reference: secretRef,
            reference_masked: true,
            status: 'active',
          },
        ])
      }
      if (path === '/credentials/CRED-1/availability') {
        return jsonResponse({
          credential_id: 'CRED-1',
          provider: 'openai-compatible',
          status: 'available',
          secret_never_returned: true,
          availability: true,
        })
      }
      return undefined
    })
    renderP2App(['/system/credentials'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: 'Provider 凭据管理' })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('本地 Provider 凭据')).toBeInTheDocument(), LONG_WAIT)
    expect(document.body.textContent).not.toContain(secretRef)
    expect(document.body.textContent).not.toContain('TOP_SECRET_VALUE_MUST_NOT_APPEAR')
    expect(screen.getByText('已脱敏')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '检查可用性' }))
    await waitFor(() => expect(screen.getByText('可用')).toBeInTheDocument(), LONG_WAIT)
    expect(calls.some((call) => call.path === '/credentials/CRED-1/availability' && call.method === 'GET')).toBe(true)
    expect(calls.some((call) => call.method !== 'GET')).toBe(false)
  })
})

describe('P2 AI 开发工作台与专业研究整合', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    setUnauthorizedHandler(null)
    loginAs(P2_ADMIN)
  })

  it('AI 开发工作台复用真实项目与任务，展示已整合真实入口，不请求模型/Agent 执行接口', async () => {
    window.localStorage.setItem('art_current_project', P2_PROJECT.id)
    const { calls } = installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/tasks') {
        return jsonResponse([
          {
            id: 'task-1',
            task_id: 'TASK-WB-1',
            name: '工作台真实任务',
            status: 'SUCCEEDED',
            campaign_id: P2_PROJECT.id,
            campaign_name: P2_PROJECT.name,
            created_at: NOW,
            updated_at: NOW,
          },
        ])
      }
      return undefined
    })
    renderP2App(['/ai-workbench'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: 'AI 开发工作台' })).toBeInTheDocument()
    expect(screen.getByText('已整合的真实能力')).toBeInTheDocument()
    expect(screen.getByText('当前项目源码画像')).toBeInTheDocument()
    expect(document.querySelector('a[href="/system/developer-center"]')).not.toBeNull()
    expect(document.querySelector('a[href="/workflows/designer"]')).not.toBeNull()
    await waitFor(() => expect(screen.getByText('工作台真实任务')).toBeInTheDocument(), LONG_WAIT)
    expect(screen.getByText('统一生成式开发能力尚未实现')).toBeInTheDocument()
    expect(calls.some((call) => ['/models', '/providers', '/agents'].includes(call.path))).toBe(false)
    expect(calls.some((call) => call.method !== 'GET')).toBe(false)
  })

  it('专业研究总览展示 9 个研究领域与真实迁移统计', async () => {
    installApiMock(P2_ADMIN)
    renderP2App(['/research'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: '专业研究总览' })).toBeInTheDocument()
    const categories = [...document.querySelectorAll('.research-category-card')].map((node) => node.getAttribute('data-category'))
    expect(categories).toEqual([
      'red-blue',
      'network-security',
      'vulnerability',
      'reverse-engineering',
      'automation-testing',
      'data-analysis',
      'financial-risk',
      'network-system',
      'custom-projects',
    ])
    expect(document.body.textContent).toContain('既有专业研究模块全部保留并按研究领域归位')
  })

  it('专业研究分类页复用旧页面归属并保留旧链接；规划分类明确标记 INTERFACE_ONLY', async () => {
    installApiMock(P2_ADMIN)
    renderP2App(['/research/network-system'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: '网络与系统分析' })).toBeInTheDocument()
    expect(document.querySelector('a[href="/research/network-system/range"]')).not.toBeNull()
    expect(document.querySelector('a[href="/research/network-system/crawler"]')).not.toBeNull()
    expect(screen.getByText(/后端 API 未被重写或删除/)).toBeInTheDocument()

    cleanup()
    renderP2App(['/research/reverse-engineering'])
    await waitForAppReady()
    expect(screen.getByRole('heading', { name: '逆向工程研究' })).toBeInTheDocument()
    expect(screen.getByText('该研究领域当前仅建立分类入口（INTERFACE_ONLY）')).toBeInTheDocument()
    expect(screen.getByText('规划能力范围')).toBeInTheDocument()
    expect(document.body.textContent).not.toContain('REAL_IMPLEMENTED')
  })
})

describe('P2 旧真实业务页面迁移回归（路由归属 + 原组件复用）', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
    setUnauthorizedHandler(null)
    loginAs(P2_ADMIN)
  })

  it.each([
    ['/system/developer-center', 'Developer Center', 'DeveloperCenterPage'],
    ['/workflows', '工作流总览', 'RangeWorkflowsPage'],
    ['/workflows/designer', '工作流设计器', 'RangeWorkflowsPage'],
    ['/capabilities/registry', '工具注册表', 'ToolRegistryPage'],
    ['/capabilities/lifecycle', '工具生命周期', 'ToolLifecyclePage'],
    ['/execution/tasks', '任务管理', 'TasksPage'],
    ['/execution/queue', '任务队列', 'TaskQueuePage'],
    ['/execution/workers', 'Worker 管理', 'TaskQueuePage'],
    ['/execution/nodes', '执行节点', 'RangeNodesPage'],
    ['/execution/budgets', '资源预算', 'ExecutionControlPage'],
    ['/execution/evidence', '证据中心', 'EvidenceCenterPage'],
    ['/execution/reports', '报告中心', 'ReportsPage'],
    ['/research/network-system/range', '远程靶场总览', 'RangeOverviewPage'],
    ['/research/red-blue/overview', '红方运营总览', 'RedteamOverviewPage'],
    ['/research/red-blue/info-capabilities', '情报能力中心', 'RedteamInfoCapabilityPage'],
  ])('旧真实页面迁移路由 %s 指向原组件 %s 并可加载', async (route, title, component) => {
    expect(findPageCapability(route)?.component).toBe(component)
    installApiMock(P2_ADMIN)
    renderP2App([route])
    await waitForAppReady()
    await waitFor(() => {
      const headerTitle = document.querySelector('.p2-header-title')?.textContent ?? ''
      expect(headerTitle).toContain(title)
    }, LONG_WAIT)
    expect(screen.queryByText('页面能力未登记')).toBeNull()
    expect(document.querySelector('.p2-header-title')).not.toBeNull()
    expect(document.body.textContent).not.toContain('正在加载页面…')
  })
})