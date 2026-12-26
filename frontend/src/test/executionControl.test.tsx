import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RangeWorkflowsPage from '../pages/RangeWorkflowsPage'
import {
  budgetExhausted,
  budgetPercent,
  cancelExecution,
  listBudgets,
  listExecutionEvents,
  listExecutionProcesses,
} from '../services/executionControl'
import { CANCELLABLE_RUN_STATUSES, NODE_STATUS_META, RUN_STATUS_META } from '../services/workflowEngine'

/**
 * 执行控制（TASK-EXECUTION-004 / 迁移 0035）前端契约测试。
 *
 * 只验证“页面严格按后端真实语义取数与呈现”，不伪造终态：
 * - 运行中才有取消按钮，取消走 POST /executions/cancel 并采用后端返回状态；
 * - 取消失败（409/403）如实报错，界面不被改成已取消；
 * - CANCELLED / TIMEOUT 是独立显示，不并入失败；
 * - 预算面板显示后端台账的已用/上限/耗尽原因。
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
const now = '2026-12-26T02:00:00+00:00'

const DEF = {
  workflow_ref: 'WF-CONTROL01',
  project_id: 'p1',
  name: '执行控制验收流程',
  description: null,
  status: 'PUBLISHED',
  current_version: 1,
  enabled: true,
  created_at: now,
  updated_at: now,
}

const RUN_RUNNING = {
  run_ref: 'WFR-RUNNING01',
  workflow_ref: DEF.workflow_ref,
  version_no: 1,
  project_id: 'p1',
  environment_id: 'env-1',
  status: 'RUNNING',
  idempotency_key: null,
  idempotent_replay: false,
  node_total: 3,
  node_succeeded: 1,
  node_failed: 0,
  node_skipped: 0,
  error: null,
  started_at: now,
  finished_at: null,
  duration_ms: null,
  created_at: now,
}

const RUN_DONE = {
  ...RUN_RUNNING,
  run_ref: 'WFR-DONE00001',
  status: 'SUCCEEDED',
  node_succeeded: 3,
  finished_at: now,
  duration_ms: 800,
}

const RUN_TIMEOUT = {
  ...RUN_RUNNING,
  run_ref: 'WFR-TIMEOUT01',
  status: 'TIMEOUT',
  node_failed: 1,
  node_skipped: 1,
  error: '节点 slow TIMEOUT，运行收口',
  finished_at: now,
  duration_ms: 2000,
}

const RUN_DETAIL_RUNNING = {
  ...RUN_RUNNING,
  nodes: [
    {
      node_run_ref: 'WFN-1',
      node_key: 'slow',
      node_type: 'tool',
      title: '慢探针',
      status: 'RUNNING',
      attempt: 1,
      depends_on: [],
      on_failure: 'block',
      tool_key: 'proc_probe',
      tool_run_ref: 'TRUN-SLOW0001',
      approval_ref: null,
      requires_approval: false,
      result: null,
      error: null,
      started_at: now,
      finished_at: null,
      duration_ms: null,
    },
  ],
  approvals: [],
  events: [],
}

const BUDGETS = {
  total: 2,
  items: [
    {
      budget_ref: 'BUD-RUN0001',
      level: 'run',
      scope: 'WFR-RUNNING01',
      project_id: 'p1',
      limits: { max_runtime_ms: 60000, max_operations: 5 },
      enabled: true,
      window_seconds: 3600,
      window_start: now,
      metrics: {
        runtime_ms: { limit: 60000, used: 2000, reserved: 0, remaining: 58000 },
        output_bytes: { limit: null, used: 0, reserved: 0, remaining: null },
        operations: { limit: 5, used: 5, reserved: 0, remaining: 0 },
        concurrent_runs: { limit: null, used: 1, reserved: 0, remaining: null },
      },
      runs_started: 1,
      active_runs: 1,
      exhausted_at: now,
      exhausted_reason: 'run 预算不足以继续：operations 已用 5 / 上限 5',
    },
  ],
  hard_caps: { max_runtime_ms: 1800000 },
}

const PROCS = {
  total: 1,
  items: [
    {
      process_ref: 'PROC-1',
      target_kind: 'tool_run',
      target_ref: 'TRUN-SLOW0001',
      project_id: 'p1',
      pid: 4321,
      parent_pid: null,
      job_name: 'exec-PROC-1',
      command_key: 'sleep_probe',
      argv: ['python', 'sleep_probe.py', '60'],
      state: 'EXITED',
      kill_reason: 'CANCEL',
      tree_killed: true,
      child_pids: [4322],
      exit_code: 1,
      started_at: now,
      deadline_at: now,
      exited_at: now,
      elapsed_ms: 500,
    },
  ],
  live: 0,
}

const CONTROL_EVENTS = {
  total: 2,
  items: [
    {
      event_ref: 'EV-1',
      event_type: 'execution.cancel.requested',
      project_id: 'p1',
      workflow_ref: DEF.workflow_ref,
      run_ref: 'WFR-RUNNING01',
      node_ref: null,
      execution_ref: null,
      actor_id: 'u1',
      actor_name: 'yeling',
      detail: { reason: '工作流页面手动取消' },
      created_at: now,
    },
    {
      event_ref: 'EV-2',
      event_type: 'execution.process.terminated',
      project_id: 'p1',
      workflow_ref: DEF.workflow_ref,
      run_ref: 'WFR-RUNNING01',
      node_ref: 'slow',
      execution_ref: 'PROC-1',
      actor_id: null,
      actor_name: 'system',
      detail: { pid: 4321, kill_reason: 'CANCEL', tree_killed: true },
      created_at: now,
    },
  ],
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

function mockApi(options: { cancelStatus?: number; cancelBody?: unknown; cancelEffective?: boolean } = {}) {
  let runStatus = 'RUNNING'
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/executions/cancel')) {
      if (options.cancelStatus && options.cancelStatus !== 202) {
        return json(options.cancelBody ?? { detail: '该运行已是终态，不能取消' }, options.cancelStatus)
      }
      runStatus = options.cancelEffective === false ? 'RUNNING' : 'CANCELLED'
      return json({
        target_kind: 'workflow_run',
        target_ref: 'WFR-RUNNING01',
        request: {
          request_ref: 'CXL-1',
          target_kind: 'workflow_run',
          target_ref: 'WFR-RUNNING01',
          project_id: 'p1',
          status: 'APPLIED',
          reason: '工作流页面手动取消',
          requested_by: 'u1',
          actor_name: 'yeling',
          requested_at: now,
          applied_at: now,
          effective: options.cancelEffective !== false,
          detail: {},
        },
        status: runStatus,
        effective: options.cancelEffective !== false,
        replay: false,
        detail: '受监督进程已被终止，终态已收敛为 CANCELLED',
      }, 202)
    }
    if (url.includes('/executions/budgets')) return json(BUDGETS)
    if (url.includes('/executions/processes')) return json(PROCS)
    if (url.includes('/executions/events')) return json(CONTROL_EVENTS)
    if (url.includes('/workflows/node-types')) {
      return json({
        node_types: [],
        failure_policies: ['block'],
        run_statuses: ['QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED'],
      })
    }
    if (url.includes('/workflows/runs/')) {
      return json({ ...RUN_DETAIL_RUNNING, status: runStatus })
    }
    if (url.includes('/workflows/runs')) return json({ total: 3, items: [RUN_RUNNING, RUN_TIMEOUT, RUN_DONE] })
    if (url.includes(`/workflows/${DEF.workflow_ref}`)) return json({ ...DEF, versions: [], runs: [] })
    if (url.endsWith('/workflows') || url.includes('/workflows?')) return json({ total: 1, items: [DEF] })
    if (url.includes('/projects')) return json([])
    if (url.includes('/environments')) return json([])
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
          <MemoryRouter initialEntries={['/range/workflows']}>
            <Routes>
              <Route path="/range/workflows" element={<RangeWorkflowsPage />} />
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

describe('执行控制：状态语义与取消', () => {
  it('CANCELLED / TIMEOUT 是独立状态，不和失败混同', () => {
    expect(RUN_STATUS_META.CANCELLED.label).toBe('已取消')
    expect(RUN_STATUS_META.TIMEOUT.label).toBe('执行超时')
    expect(NODE_STATUS_META.TIMEOUT.label).toBe('超时')
    expect(CANCELLABLE_RUN_STATUSES).toEqual(['QUEUED', 'RUNNING', 'WAITING_APPROVAL'])
    expect(CANCELLABLE_RUN_STATUSES).not.toContain('CANCELLED')
    expect(CANCELLABLE_RUN_STATUSES).not.toContain('TIMEOUT')
  })

  it('运行列表只给非终态提供取消按钮，超时运行显示“执行超时”', async () => {
    mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-RUNNING01')).toBeTruthy())
    expect(screen.getAllByText('执行超时').length).toBeGreaterThanOrEqual(1)
    // 运行中 1 个可取消；已完成 / 超时都是终态 → 页面显示“终态”
    expect(screen.getAllByRole('button', { name: /取\s*消/ }).length).toBe(1)
    expect(screen.getAllByText('终态').length).toBe(2)
  })

  it('取消走真实接口并采用后端返回的 CANCELLED', async () => {
    const fn = mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-RUNNING01')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /取\s*消/ }))

    // Modal.confirm 的确定按钮
    const ok = await screen.findAllByRole('button', { name: /发出取消/ })
    fireEvent.click(ok[ok.length - 1])

    await waitFor(() => {
      const posts = fn.mock.calls.filter(
        (c) => String(c[0]).includes('/executions/cancel') && (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
      )
      expect(posts).toHaveLength(1)
      const body = String(posts[0][1]?.body)
      expect(body).toContain('workflow_run')
      expect(body).toContain('WFR-RUNNING01')
    })
    await waitFor(() => expect(screen.getAllByText('已取消').length).toBeGreaterThanOrEqual(1))
  })

  it('取消失败（409）如实报错，不把界面改成已取消', async () => {
    mockApi({ cancelStatus: 409, cancelBody: { detail: '该运行已是终态，不能取消' } })
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-RUNNING01')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /取\s*消/ }))
    const ok = await screen.findAllByRole('button', { name: /发出取消/ })
    fireEvent.click(ok[ok.length - 1])

    await waitFor(() => expect(screen.getAllByText(/该运行已是终态/).length).toBeGreaterThanOrEqual(1))
    expect(screen.queryByText('已取消')).toBeNull()
  })

  it('运行详情展示预算额度、耗尽原因、受监督进程与执行控制事件', async () => {
    mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-RUNNING01')).toBeTruthy())
    fireEvent.click(screen.getByText('WFR-RUNNING01'))

    await waitFor(() => expect(screen.getByText(/运行 WFR-RUNNING01/)).toBeTruthy())
    await waitFor(() => expect(screen.getByText('执行预算')).toBeTruthy())
    expect(screen.getByText('已耗尽')).toBeTruthy()
    expect(screen.getByText(/operations 已用 5 \/ 上限 5/)).toBeTruthy()
    await waitFor(() => expect(screen.getByText('受监督进程')).toBeTruthy())
    expect(screen.getByText('4321')).toBeTruthy()
    expect(screen.getByText('4322')).toBeTruthy()
    expect(screen.getByText('CANCEL')).toBeTruthy()
    await waitFor(() => expect(screen.getByText('执行控制事件')).toBeTruthy())
    expect(screen.getAllByText('execution.cancel.requested').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByRole('button', { name: /取消运行（终止真实进程）/ })).toBeTruthy()
  })

  it('服务层严格按接口语义发请求', async () => {
    const fn = mockApi()

    const result = await cancelExecution({ target_kind: 'tool_run', target_ref: 'TRUN-X', reason: '测试' })
    expect(result.effective).toBe(true)
    const budgets = await listBudgets({ run_ref: 'WFR-RUNNING01' })
    expect(budgets.items[0].level).toBe('run')
    const procs = await listExecutionProcesses({ target_ref: 'TRUN-SLOW0001' })
    expect(procs.items[0].child_pids).toEqual([4322])
    const events = await listExecutionEvents({ run_ref: 'WFR-RUNNING01' })
    expect(events.items.map((e) => e.event_type)).toContain('execution.process.terminated')

    const calls = fn.mock.calls.map((c) => ({ url: String(c[0]), method: (c[1]?.method ?? 'GET').toUpperCase() }))
    expect(calls.some((c) => c.url.endsWith('/executions/cancel') && c.method === 'POST')).toBe(true)
    expect(calls.some((c) => c.url.includes('/executions/budgets?run_ref=WFR-RUNNING01'))).toBe(true)
    expect(calls.some((c) => c.url.includes('/executions/processes?target_ref=TRUN-SLOW0001'))).toBe(true)
    expect(calls.some((c) => c.url.includes('/executions/events?run_ref=WFR-RUNNING01'))).toBe(true)
  })

  it('预算展示工具按后端台账换算，不自行推断', () => {
    expect(budgetPercent({ limit: 10, used: 4, reserved: 1, remaining: 5 })).toBe(50)
    expect(budgetPercent({ limit: null, used: 4, reserved: 0, remaining: null })).toBe(0)
    const exhausted = BUDGETS.items[0]
    expect(budgetExhausted(exhausted, 'operations')).toBe(true)
    expect(budgetExhausted(exhausted, 'runtime_ms')).toBe(true) // exhausted_at 已置位
    expect(
      budgetExhausted(
        { ...exhausted, exhausted_at: null, metrics: { operations: { limit: 5, used: 1, reserved: 0, remaining: 4 } } },
        'operations',
      ),
    ).toBe(false)
  })
})
