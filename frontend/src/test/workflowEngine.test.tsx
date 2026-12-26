import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RangeWorkflowsPage from '../pages/RangeWorkflowsPage'
import { getNodeTypes, listWorkflowRuns, listWorkflows } from '../services/workflowEngine'

/**
 * 工作流引擎（TASK-WORKFLOW-001 / 迁移 0034）前端契约测试。
 *
 * 只验证“页面严格按后端真实语义取数与呈现”：
 * - 定义列表按 GET /workflows、运行列表按 GET /workflows/runs 真实返回渲染；
 * - FAILED / WAITING_APPROVAL 不被显示成成功；
 * - 详情抽屉按 GET /workflows/{ref} 渲染版本与哈希，草案版本不给“发布”，已发布版本不给重复发布；
 * - 运行详情里 tool 节点的 tool_run_ref 原样展示（可回溯统一执行引擎记录）；
 * - 审批决定走 POST /workflows/runs/{run}/approvals/{ref}，采用后端返回的运行态；
 * - 服务层严格按接口语义发请求。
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

const GUIDE = {
  node_types: [
    { type: 'start', description: '起点，不做任何动作', required_fields: ['key', 'type'] },
    { type: 'tool', description: '调用已登记工具', required_fields: ['key', 'type', 'tool_key'] },
    { type: 'approval', description: '暂停整条运行，等审批', required_fields: ['key', 'type'] },
    { type: 'end', description: '终点', required_fields: ['key', 'type'] },
  ],
  failure_policies: ['block', 'skip_downstream', 'continue'],
  run_statuses: ['QUEUED', 'RUNNING', 'WAITING_APPROVAL', 'SUCCEEDED', 'PARTIAL', 'FAILED'],
}

const DEF = {
  workflow_ref: 'WF-AAAA1111',
  project_id: 'p1',
  name: '本机基线采集',
  description: '验收用流程',
  status: 'PUBLISHED',
  current_version: 1,
  enabled: true,
  created_at: now,
  updated_at: now,
}

const RUN_FAILED = {
  run_ref: 'WFR-BBBB2222',
  workflow_ref: DEF.workflow_ref,
  version_no: 1,
  project_id: 'p1',
  environment_id: 'env-1',
  status: 'FAILED',
  idempotency_key: 'k-1',
  idempotent_replay: false,
  node_total: 3,
  node_succeeded: 1,
  node_failed: 1,
  node_skipped: 1,
  error: '节点 probe 执行失败：目标端口不可达',
  started_at: now,
  finished_at: now,
  duration_ms: 1234,
  created_at: now,
}

const RUN_WAITING = {
  ...RUN_FAILED,
  run_ref: 'WFR-CCCC3333',
  status: 'WAITING_APPROVAL',
  node_total: 4,
  node_succeeded: 2,
  node_failed: 0,
  node_skipped: 0,
  error: null,
}

const DETAIL = {
  ...DEF,
  versions: [
    {
      version: 1,
      status: 'FROZEN',
      content_hash: 'a'.repeat(64),
      node_count: 3,
      frozen_at: now,
      created_at: now,
      graph: { nodes: [], edges: [] },
    },
    {
      version: 2,
      status: 'DRAFT',
      content_hash: 'b'.repeat(64),
      node_count: 4,
      frozen_at: null,
      created_at: now,
      graph: { nodes: [], edges: [] },
    },
  ],
  runs: [RUN_FAILED],
}

const RUN_DETAIL = {
  ...RUN_WAITING,
  input: {},
  output: { nodes: { start: 'SUCCEEDED', probe: 'SUCCEEDED', gate: 'WAITING_APPROVAL' } },
  nodes: [
    {
      node_run_ref: 'WFN-1',
      node_key: 'start',
      node_type: 'start',
      title: '开始',
      status: 'SUCCEEDED',
      attempt: 1,
      depends_on: [],
      on_failure: null,
      tool_key: null,
      tool_run_ref: null,
      approval_ref: null,
      requires_approval: false,
      result: null,
      error: null,
      started_at: now,
      finished_at: now,
      duration_ms: 1,
    },
    {
      node_run_ref: 'WFN-2',
      node_key: 'probe',
      node_type: 'tool',
      title: '本机信息采集',
      status: 'SUCCEEDED',
      attempt: 1,
      depends_on: ['start'],
      on_failure: 'block',
      tool_key: 'host_audit',
      tool_run_ref: 'TRUN-DONE0001',
      approval_ref: null,
      requires_approval: false,
      result: { exit_code: 0 },
      error: null,
      started_at: now,
      finished_at: now,
      duration_ms: 30,
    },
    {
      node_run_ref: 'WFN-3',
      node_key: 'gate',
      node_type: 'approval',
      title: '人工确认',
      status: 'WAITING_APPROVAL',
      attempt: 1,
      depends_on: ['probe'],
      on_failure: 'block',
      tool_key: null,
      tool_run_ref: null,
      approval_ref: 'WFA-1',
      requires_approval: true,
      result: null,
      error: null,
      started_at: now,
      finished_at: null,
      duration_ms: null,
    },
  ],
  approvals: [
    {
      approval_ref: 'WFA-1',
      node_key: 'gate',
      status: 'PENDING',
      title: '人工确认',
      instruction: '确认采集结果后继续',
      decision_reason: null,
      requested_at: now,
      decided_at: null,
    },
  ],
  events: [
    {
      event_ref: 'WFE-1',
      event_type: 'run.started',
      node_key: null,
      message: '开始执行',
      actor_name: 'yeling',
      created_at: now,
    },
    {
      event_ref: 'WFE-2',
      event_type: 'node.waiting_approval',
      node_key: 'gate',
      message: '等待审批',
      actor_name: null,
      created_at: now,
    },
  ],
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const PROJECT = {
  id: 'p1',
  campaign_id: 'c1',
  name: '验收项目',
  description: null,
  scope: null,
  status: 'ACTIVE',
  start_date: null,
  end_date: null,
  created_by: null,
  created_at: now,
}

function mockApi(options: { decideStatus?: number; decideError?: string } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/workflows/node-types')) return json(GUIDE)
    if (url.includes('/workflows/runs/')) {
      if (method === 'POST' && url.includes('/approvals/')) {
        if (options.decideStatus && options.decideStatus !== 200) {
          return json({ detail: options.decideError ?? '该审批已决定过' }, options.decideStatus)
        }
        return json({
          ...RUN_DETAIL,
          status: 'SUCCEEDED',
          node_succeeded: 3,
          approvals: RUN_DETAIL.approvals.map((a) => ({ ...a, status: 'APPROVED', decided_at: now })),
        })
      }
      return json(RUN_DETAIL)
    }
    if (url.includes('/workflows/runs')) return json({ total: 2, items: [RUN_WAITING, RUN_FAILED] })
    if (url.includes('/workflows/WF-AAAA1111')) return json(DETAIL)
    if (url.endsWith('/workflows') || url.includes('/workflows?')) {
      if (method === 'POST') return json({ ...DEF, draft_version: DETAIL.versions[1] }, 201)
      return json({ total: 1, items: [DEF] })
    }
    if (url.includes('/projects')) return json([PROJECT])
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

describe('工作流编排页面与真实接口契约', () => {
  it('定义与运行列表按后端返回渲染，FAILED 不被显示成成功', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('本机基线采集')).toBeTruthy())
    await waitFor(() => expect(screen.getByText('WFR-BBBB2222')).toBeTruthy())
    expect(screen.getAllByText('失败').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('等待审批').length).toBeGreaterThanOrEqual(1)
    // 失败运行的节点进度必须显示失败与跳过数，不能伪装成全成功
    expect(screen.getByText(/成功 1\/3，失败 1，跳过 1/)).toBeTruthy()
    expect(screen.queryByText(/成功 3\/3/)).toBeNull()
  })

  it('详情抽屉按版本状态给出正确按钮：DRAFT 只能冻结、当前发布版本不能重复发布', async () => {
    mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('本机基线采集')).toBeTruthy())
    fireEvent.click(screen.getAllByText('详情')[0])

    await waitFor(() => expect(screen.getByText(/工作流 本机基线采集/)).toBeTruthy())
    await waitFor(() => expect(screen.getByText('内容哈希')).toBeTruthy())
    // v2 是草案 → 有“冻结”；v1 已冻结且是当前版本 → “发布”按钮被禁用
    const freeze = await screen.findByRole('button', { name: /冻\s*结/ })
    expect(freeze).toBeTruthy()
    const publish = screen.getByRole('button', { name: /发\s*布/ })
    expect((publish as HTMLButtonElement).disabled).toBe(true)
  })

  it('运行详情展示 tool 节点的真实执行记录引用，并在等待审批时给出通过/驳回', async () => {
    mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-CCCC3333')).toBeTruthy())
    fireEvent.click(screen.getByText('WFR-CCCC3333'))

    await waitFor(() => expect(screen.getByText(/运行 WFR-CCCC3333/)).toBeTruthy())
    await waitFor(() => expect(screen.getByText('TRUN-DONE0001')).toBeTruthy())
    expect(screen.getByText('host_audit')).toBeTruthy()
    await waitFor(() => expect(screen.getByRole('button', { name: /通\s*过/ })).toBeTruthy())
    expect(screen.getByRole('button', { name: /驳\s*回/ })).toBeTruthy()
  })

  it('审批通过走 POST 审批接口并采用后端返回的运行态', async () => {
    const fn = mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-CCCC3333')).toBeTruthy())
    fireEvent.click(screen.getByText('WFR-CCCC3333'))

    await waitFor(() => expect(screen.getByRole('button', { name: /通\s*过/ })).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /通\s*过/ }))
    // Modal.confirm 的确定按钮
    const ok = await screen.findAllByRole('button', { name: /通\s*过/ })
    fireEvent.click(ok[ok.length - 1])

    await waitFor(() => {
      const posts = fn.mock.calls.filter(
        (c) =>
          String(c[0]).includes('/workflows/runs/WFR-CCCC3333/approvals/WFA-1') &&
          (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
      )
      expect(posts).toHaveLength(1)
      expect(String(posts[0][1]?.body)).toContain('approve')
    })
  })

  it('审批被拒（409）时如实报错，不把界面改成已通过', async () => {
    mockApi({ decideStatus: 409, decideError: '该审批已决定过，不能重复决定' })
    renderPage()
    await waitFor(() => expect(screen.getByText('WFR-CCCC3333')).toBeTruthy())
    fireEvent.click(screen.getByText('WFR-CCCC3333'))

    await waitFor(() => expect(screen.getByRole('button', { name: /通\s*过/ })).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /通\s*过/ }))
    const ok = await screen.findAllByRole('button', { name: /通\s*过/ })
    fireEvent.click(ok[ok.length - 1])

    await waitFor(() => expect(screen.getAllByText(/该审批已决定过/).length).toBeGreaterThanOrEqual(1))
    // 后端没变，界面仍应是等待审批，而不是成功
    expect(screen.queryByText(/状态 成功/)).toBeNull()
  })

  it('图结构不是合法 JSON 时本地拦截，不发创建请求', async () => {
    const fn = mockApi()
    renderPage()
    await waitFor(() => expect(screen.getByText('新建工作流')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: /新建工作流/ }))

    await waitFor(() => expect(screen.getByText('图结构（JSON）')).toBeTruthy())

    // 必填项先满足，确保走到 JSON 解析这一步（否则会先被表单校验拦下）
    fireEvent.change(screen.getByLabelText('名称'), { target: { value: '非法图测试' } })
    const combo = screen.getByLabelText('所属项目')
    fireEvent.mouseDown(combo)
    fireEvent.click(await screen.findByTitle('验收项目（p1）'))

    const graphArea = document.getElementById('graph') as HTMLTextAreaElement
    expect(graphArea).toBeTruthy()
    fireEvent.change(graphArea, { target: { value: '{ not json' } })
    fireEvent.click(screen.getByRole('button', { name: /创\s*建/ }))

    await waitFor(() => expect(screen.getAllByText(/不是合法 JSON/).length).toBeGreaterThanOrEqual(1))
    const creates = fn.mock.calls.filter(
      (c) => String(c[0]).endsWith('/workflows') && (c[1]?.method ?? 'GET').toUpperCase() === 'POST',
    )
    expect(creates).toHaveLength(0)
  })

  it('服务层严格按接口语义发请求', async () => {
    const fn = mockApi()

    const guide = await getNodeTypes()
    expect(guide.node_types.map((n) => n.type)).toEqual(['start', 'tool', 'approval', 'end'])
    expect(guide.failure_policies).toEqual(['block', 'skip_downstream', 'continue'])

    const defs = await listWorkflows({ limit: 200 })
    expect(defs.items[0].workflow_ref).toBe(DEF.workflow_ref)

    const runs = await listWorkflowRuns({ limit: 100 })
    expect(runs.items[0].status).toBe('WAITING_APPROVAL')

    const urls = fn.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.endsWith('/workflows/node-types'))).toBe(true)
    expect(urls.some((u) => u.includes('/workflows?limit=200'))).toBe(true)
    expect(urls.some((u) => u.includes('/workflows/runs?limit=100'))).toBe(true)
  })
})
