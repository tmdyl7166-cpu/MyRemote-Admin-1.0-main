import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import FindingsPage from '../pages/FindingsPage'
import { getFinding, listFindings, updateFinding } from '../services/findings'

/**
 * 统一发现项页（TASK-FIND-001）前端契约测试。
 *
 * 只验证"页面按 /api/v1/findings 的真实返回语义取数与渲染"：
 * - 列表展示真实状态 / 严重级 / 复现次数，不补默认值；
 * - 详情含历史事件与允许流转，非法流转由后端 422 报错并显示；
 * - 后端 404（跨项目）时显示错误，不伪造结果。
 */

const ADMIN = {
  id: 'u1',
  username: 'yeling',
  email: 'y@local',
  is_superuser: true,
  is_active: true,
  roles: [],
  role: 'admin' as const,
  display_name: '夜灵',
}

const now = '2026-12-25T21:00:00+00:00'

const FINDING = {
  id: 'f1',
  finding_id: 'FIND-AAAAAAAAAAAA',
  project_id: 'p1',
  project_code: 'ACC-CONSOLE-001',
  environment_id: 'env-1',
  environment_code: 'ENV-D003D8BE',
  target_id: 'TGT-AF9BB41C',
  task_id: null,
  task_code: null,
  execution_id: 'EXE-1',
  tool_key: 'nmap',
  tool_version: '7.94',
  fingerprint: 'a'.repeat(64),
  kind: 'open_port',
  title: '开放端口 8020/tcp',
  severity: 'medium' as const,
  status: 'open' as const,
  status_label: '待确认',
  subject: '127.0.0.1:8020',
  detail: 'nmap 报告该端口处于 open 状态',
  recommendation: '确认是否需要对外暴露该端口',
  occurrences: 2,
  first_seen_at: now,
  last_seen_at: now,
  resolved_at: null,
  verified_at: null,
  assignee_id: null,
  assignee_name: null,
  resolution_note: null,
  ignored_reason: null,
  evidence_ids: ['EV-1'],
  source: 'executor',
  created_at: now,
  updated_at: now,
  allowed_transitions: ['triaged', 'ignored'] as const,
}

const LIST = {
  total: 1,
  counts: {
    total: 1,
    open_total: 1,
    occurrences_total: 2,
    by_severity: { critical: 0, high: 0, medium: 1, low: 0, info: 0 },
    by_status: {
      open: 1,
      triaged: 0,
      accepted: 0,
      fixed: 0,
      verified: 0,
      ignored: 0,
      false_positive: 0,
    },
  },
  items: [FINDING],
}

const DETAIL = {
  ...FINDING,
  events: [
    {
      event_id: 'e1',
      event_type: 'created',
      from_status: null,
      to_status: 'open',
      actor_name: 'system',
      note: null,
      payload: {},
      created_at: now,
    },
    {
      event_id: 'e2',
      event_type: 'reproduced',
      from_status: 'open',
      to_status: 'open',
      actor_name: 'pytest',
      note: '第二次扫描仍然开放',
      payload: {},
      created_at: now,
    },
  ],
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

function mockApi(options: { detailStatus?: number; patchStatus?: number; patchError?: string } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (method === 'PATCH') {
      if (options.patchStatus && options.patchStatus !== 200) {
        return json({ detail: options.patchError ?? '非法流转' }, options.patchStatus)
      }
      return json({ ...FINDING, status: 'triaged', status_label: '已确认', allowed_transitions: ['in_progress', 'fixed'] })
    }
    if (url.includes('/findings/')) {
      if (options.detailStatus && options.detailStatus !== 200) {
        return json({ detail: '发现项不存在' }, options.detailStatus)
      }
      return json(DETAIL)
    }
    if (url.includes('/findings')) return json(LIST)
    return json({})
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function renderPage() {
  return render(
    <AntdApp>
      <AuthProvider>
        <BackendProvider>
          <MemoryRouter initialEntries={['/findings']}>
            <Routes>
              <Route path="/findings" element={<FindingsPage />} />
            </Routes>
          </MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('统一发现项页', () => {
  it('渲染真实发现项：状态、严重级、复现次数、工具与项目', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('开放端口 8020/tcp')).toBeTruthy())
    expect(screen.getAllByText('待确认').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('中').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/FIND-AAAAAAAAAAAA · open_port/)).toBeTruthy()
    expect(screen.getByText('ACC-CONSOLE-001')).toBeTruthy()
    expect(screen.getByText('7.94')).toBeTruthy()
    expect(screen.getByText('累计复现')).toBeTruthy()

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/findings'))).toBe(true)
  })

  it('详情展示历史事件，提交流转时 PATCH 真实请求并刷新列表', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('开放端口 8020/tcp')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])

    await waitFor(() => expect(screen.getAllByText('首次发现').length).toBeGreaterThanOrEqual(1))
    expect(screen.getAllByText('再次复现').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('第二次扫描仍然开放')).toBeTruthy()
    expect(screen.getByText(/只允许后端白名单内的流转/)).toBeTruthy()

    fireEvent.mouseDown(screen.getByText('目标状态'))
    await waitFor(() => expect(screen.getByText('已确认')).toBeTruthy())
    const optionEls = screen.getAllByText('已确认'); fireEvent.click(optionEls[optionEls.length - 1])
    fireEvent.click(screen.getByRole('button', { name: /提\s*交/ }))

    await waitFor(() => {
      const patch = fn.mock.calls.find((c) => ((c[1] as RequestInit | undefined)?.method ?? '').toUpperCase() === 'PATCH')
      expect(patch).toBeTruthy()
      expect(JSON.parse(String((patch![1] as RequestInit).body))).toMatchObject({ status: 'triaged' })
    })
  })

  it('后端拒绝非法流转时显示错误原因，不假装成功', async () => {
    mockApi({ patchStatus: 422, patchError: '不允许从 open 流转到 verified' })
    renderPage()

    await waitFor(() => expect(screen.getByText('开放端口 8020/tcp')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])
    await waitFor(() => expect(screen.getByText(/只允许后端白名单内的流转/)).toBeTruthy())

    fireEvent.mouseDown(screen.getByText('目标状态'))
    await waitFor(() => expect(screen.getByText('已确认')).toBeTruthy())
    const optionEls = screen.getAllByText('已确认'); fireEvent.click(optionEls[optionEls.length - 1])
    fireEvent.click(screen.getByRole('button', { name: /提\s*交/ }))

    await waitFor(() => expect(screen.getByText('处置失败')).toBeTruthy())
    expect(screen.getByText('不允许从 open 流转到 verified')).toBeTruthy()
  })

  it('跨项目 404 时显示详情读取失败', async () => {
    mockApi({ detailStatus: 404 })
    renderPage()

    await waitFor(() => expect(screen.getByText('开放端口 8020/tcp')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])
    await waitFor(() => expect(screen.getByText('详情读取失败')).toBeTruthy())
    expect(screen.getByText('发现项不存在')).toBeTruthy()
  })

  it('服务层严格按接口语义发请求', async () => {
    const fn = mockApi()

    const list = await listFindings({ status: 'open', severity: 'high', limit: 50 })
    expect(list.counts.total).toBe(1)

    const one = await getFinding('FIND-AAAAAAAAAAAA')
    expect(one.events).toHaveLength(2)

    const patched = await updateFinding('FIND-AAAAAAAAAAAA', { status: 'triaged', note: '确认' })
    expect(patched.status).toBe('triaged')

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/findings?status=open&severity=high&limit=50'))).toBe(true)
    expect(urls.some((u) => u.endsWith('/findings/FIND-AAAAAAAAAAAA'))).toBe(true)
  })
})
