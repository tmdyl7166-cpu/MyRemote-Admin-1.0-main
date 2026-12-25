import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import TaskQueuePage from '../pages/TaskQueuePage'

/**
 * 任务队列与 Worker 页（TASK-QUEUE-001 / 迁移 0031）前端契约测试。
 *
 * 验证页面按 /api/v1/task-queue 与 /api/v1/workers 的真实返回语义渲染：
 * - 队列条目、尝试次数、租约过期与失败原因如实显示，不补默认值；
 * - 执行中的条目取消按钮可用但语义是"登记请求"，排队中条目才真取消（由后端 effective 决定）；
 * - Worker 在线态与"最后心跳"来自后端计算，停用/轮换需管理员；
 * - 空队列不显示为"成功"，而是明确的空态文案。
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

const now = '2026-12-25T22:00:00+00:00'

const QUEUED_JOB = {
  job_ref: 'JOB-AAAA1111',
  task_id: 'TASK-Q-1',
  task_pk: 'pk-1',
  task_name: '队列探针任务',
  task_status: 'QUEUED',
  campaign_id: 'camp-1',
  requested_by: 'u1',
  status: 'QUEUED',
  priority: 5,
  attempt: 1,
  max_attempts: 3,
  available_at: now,
  lease_expires_at: null,
  lease_expired: false,
  worker_ref: null,
  execution_id: null,
  cancel_requested: false,
  timeout_seconds: 300,
  last_error: null,
  started_at: null,
  finished_at: null,
  created_at: now,
  updated_at: now,
}

const FAILED_JOB = {
  ...QUEUED_JOB,
  job_ref: 'JOB-BBBB2222',
  task_id: 'TASK-Q-2',
  task_pk: 'pk-2',
  task_name: '失败的任务',
  task_status: 'BLOCKED',
  status: 'FAILED',
  attempt: 2,
  max_attempts: 3,
  worker_ref: 'WRK-AAAA1111',
  lease_expires_at: now,
  lease_expired: true,
  last_error: '策略拒绝：execution_isolation: 环境尚未通过隔离验证',
  finished_at: now,
}

const SUMMARY = {
  total: 2,
  by_status: { QUEUED: 1, FAILED: 1 },
  waiting: 1,
  expired_leases: 1,
  cancel_requested: 0,
  workers_total: 1,
  workers: {
    total: 1,
    by_status: { online: 1 },
    max_concurrency: 2,
    running_tasks: 0,
    available_slots: 2,
    heartbeat_timeout_seconds: 90,
    generated_at: now,
  },
  generated_at: now,
}

const WORKER = {
  worker_ref: 'WRK-AAAA1111',
  name: '本机 Worker',
  host: 'DESKTOP-N6KDEMN',
  process_id: 4242,
  version: '1.0.0',
  node_ref: 'NODE-AAAA1111',
  configured_status: 'online',
  status: 'online',
  status_reason: '心跳在阈值内',
  heartbeat_age_seconds: 7,
  stale: false,
  last_heartbeat_at: now,
  capability_tags: ['local'],
  max_concurrency: 2,
  running_tasks: 1,
  available_slots: 1,
  started_at: now,
  token_hint: '…abcdef',
  token_rotated_at: null,
  notes: null,
  created_by: 'u1',
  created_at: now,
  updated_at: now,
}

const WORKER_DETAIL = {
  ...WORKER,
  events: [
    {
      event_id: 'WEV-1',
      event_type: 'registered',
      actor_id: 'u1',
      actor_name: 'yeling',
      detail: {},
      created_at: now,
    },
  ],
  open_jobs: [QUEUED_JOB],
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

function mockApi(options: { empty?: boolean } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/workers/') && method === 'GET') return json(WORKER_DETAIL)
    if (url.includes('/workers')) {
      return json({
        total: 1,
        summary: SUMMARY.workers,
        items: [WORKER],
        heartbeat_timeout_seconds: 90,
      })
    }
    if (url.includes('/task-queue/summary')) return json(SUMMARY)
    if (url.includes('/task-queue/jobs/') && method === 'GET') return json(QUEUED_JOB)
    if (url.includes('/task-queue/jobs')) {
      const items = options.empty ? [] : [QUEUED_JOB, FAILED_JOB]
      return json({
        total: items.length,
        summary: { ...SUMMARY, total: items.length },
        items,
      })
    }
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
          <MemoryRouter initialEntries={['/range/queue']}>
            <Routes>
              <Route path="/range/queue" element={<TaskQueuePage />} />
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

describe('任务队列与 Worker 页', () => {
  it('渲染真实队列条目：尝试次数、租约过期与失败原因都来自后端', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('JOB-AAAA1111')).toBeTruthy())
    expect(screen.getByText('JOB-BBBB2222')).toBeTruthy()

    // 尝试次数是 attempt/max_attempts 原文
    expect(screen.getByText('1/3')).toBeTruthy()
    expect(screen.getByText('2/3')).toBeTruthy()

    // 状态标签：排队 / 失败；租约过期必须单独提示，不能只看状态
    expect(screen.getAllByText('排队中').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('失败').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('租约已过期')).toBeTruthy()

    // 失败原因原样显示
    expect(
      screen.getByText(/策略拒绝：execution_isolation: 环境尚未通过隔离验证/),
    ).toBeTruthy()

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/task-queue/jobs'))).toBe(true)
    expect(urls.some((u) => u.includes('/workers'))).toBe(true)
  })

  it('Worker 台账显示在线态、并发占用与令牌摘要', async () => {
    mockApi()
    renderPage()

    fireEvent.click(screen.getByRole('tab', { name: /Worker/ }))
    // 队列页签的 Worker 列与 Worker 台账都会出现该编号，两处都必须来自后端
    await waitFor(() => expect(screen.getAllByText('WRK-AAAA1111').length).toBeGreaterThanOrEqual(2))
    expect(screen.getByText('1/2（余 1）')).toBeTruthy()
    expect(screen.getByText('7s 前心跳')).toBeTruthy()
    expect(screen.getByText('…abcdef')).toBeTruthy()
  })

  it('空队列显示明确空态，不把无数据当成执行成功', async () => {
    mockApi({ empty: true })
    renderPage()

    await waitFor(() =>
      expect(screen.getByText('当前没有队列条目（新任务执行时才会入队）')).toBeTruthy(),
    )
    expect(screen.queryByText('成功')).toBeNull()
  })
})
