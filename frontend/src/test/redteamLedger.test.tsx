import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RedteamActivityLedgerPage from '../pages/RedteamActivityLedgerPage'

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

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const DEVICE_ROW = {
  activity_id: 'LAB-LT-0001',
  source: 'device_task' as const,
  source_label: '设备合成样本任务',
  technique_category: '合成样本 · 文件',
  project: {
    code: null,
    name: null,
    authorization: { basis: 'none' as const, summary: '设备任务不绑定项目' },
  },
  device: {
    ref: 'RT-AAAA1111',
    os_family: 'windows',
    model: 'Lab VM',
    status: 'ONLINE',
    last_heartbeat: '2026-12-25T09:00:00+00:00',
    online_rule: '以最后一次心跳 + 在线判定为准',
  },
  device_impact: { recorded: false, summary: '未上报' },
  status: {
    code: 'QUEUED',
    label: '已下发',
    reached: ['计划执行', '申请获批', '已下发'],
    flags: { planned: true, approved: true, dispatched: true, executed: false, result_received: false, evidence_saved: false },
  },
  data_produced: { evidence_count: 0, data_types: [], result_present: false },
  retention: {
    evidence_stored: 0,
    storage_locations: [],
    hash_status: null,
    summary: '结果只保存在 lab_tasks.result，未进入证据库',
  },
  authorization: {
    basis: 'device_consent' as const,
    summary: '设备 RT-AAAA1111 当前生效授权 file_sample',
    active_scopes: ['file_sample'],
    revoked_scopes: ['photo_sample'],
    history: [
      { scope: 'file_sample', action: 'grant', actor: 'redteam', reason: '设备持有人同意', at: '2026-12-25T08:00:00+00:00' },
    ],
  },
  timeline: [{ event_type: 'task_queued', message: '已下发合成文件样本任务', at: '2026-12-25T08:30:00+00:00' }],
  missing_dimensions: ['设备影响未上报（result 中没有 device_impact/impact 字段）'],
}

const PROJECT_ROW = {
  ...DEVICE_ROW,
  activity_id: 'T-0002',
  source: 'project_task' as const,
  source_label: '项目测试任务',
  technique_category: 'SQL 注入验证',
  project: {
    code: 'PRJ-0001',
    name: '台账测试项目',
    authorization: {
      basis: 'project_authorization' as const,
      summary: '项目 PRJ-0001 授权状态 authorized，授权人 业务负责人，凭证 AUTH-1，到期 2099-12-31',
      status: 'authorized',
      authorized_by: '业务负责人',
      reference: 'AUTH-1',
      expires_at: '2099-12-31',
      authorized_targets: ['127.0.0.1'],
    },
  },
  device: { ref: null, target: '127.0.0.1', platform: 'web' },
  authorization: {
    basis: 'project_authorization' as const,
    summary: '项目 PRJ-0001 授权状态 authorized，授权人 业务负责人，凭证 AUTH-1，到期 2099-12-31',
    status: 'authorized',
    authorized_by: '业务负责人',
    reference: 'AUTH-1',
    expires_at: '2099-12-31',
    authorized_targets: ['127.0.0.1'],
    approvals: [{ action: 'approved', actor_id: 'u1', comment: '人工审核通过', at: '2026-12-25T08:20:00+00:00' }],
  },
  data_produced: { evidence_count: 1, data_types: ['synthetic_file'], result_present: true },
  retention: {
    evidence_stored: 1,
    storage_locations: ['evidence/synthetic'],
    hash_status: ['verified'],
    summary: '已保存 1 条证据，哈希校验状态 verified',
  },
  status: {
    code: 'COMPLETED',
    label: '已保存证据',
    reached: ['计划执行', '申请获批', '已下发', '已执行', '已获得结果', '已保存证据'],
    flags: { planned: true, approved: true, dispatched: true, executed: true, result_received: true, evidence_saved: true },
  },
  timeline: [],
  missing_dimensions: [],
}

const LEDGER = {
  total: 2,
  limit: 100,
  offset: 0,
  items: [DEVICE_ROW, PROJECT_ROW],
  summary: {
    by_source: { device_task: 1, project_task: 1 },
    by_status: { QUEUED: 1, COMPLETED: 1 },
    with_evidence: 1,
    with_authorization_basis: 2,
    stage_counts: {
      计划执行: 2,
      申请获批: 2,
      已下发: 2,
      已执行: 1,
      已获得结果: 1,
      已保存证据: 1,
    },
  },
  dimension_gaps: ['设备影响：只有设备侧上报 result.device_impact 才会显示，未上报显示“未上报”'],
  note: '六态严格分开：计划执行 / 申请获批 / 已下发 / 已执行 / 已获得结果 / 已保存证据；本接口只读，不修改任何状态',
  generated_at: '2026-12-25T10:00:00+00:00',
}

const POLICY = {
  policy_version: 'APPROVAL-POLICY-v1',
  precedence: ['DENY', 'MANUAL_REVIEW', 'AUTO_APPROVE'],
  precedence_note: '拒绝优先于人工审核，人工审核优先于自动批准',
  rules: [
    { id: 'R1', name: '敏感数据类别必须人工审核', decision: 'MANUAL_REVIEW', detail: '照片、联系人等敏感类别不允许预授权放行' },
    { id: 'R7', name: '范围之内且不涉敏自动批准', decision: 'AUTO_APPROVE', detail: '授权有效、目标在范围内、不含敏感类别时自动批准' },
  ],
  sensitive_categories: [{ key: 'photo', label: '私人照片/相册' }],
  boundary: ['自动批准只对‘已有项目授权 + 目标在范围内 + 不含敏感类别 + 非新对象’生效'],
}

const PREVIEW = {
  policy_version: 'APPROVAL-POLICY-v1',
  decision: 'AUTO_APPROVE' as const,
  decision_label: '自动批准（范围内）',
  reason: '全部条件落在既有授权范围内，且不涉及敏感数据与新对象',
  matched_rules: [{ rule: 'R7', decision: 'AUTO_APPROVE', reason: '全部条件落在既有授权范围内' }],
  evidence: {
    project_found: true,
    project_code: 'PRJ-0001',
    authorization_status: 'authorized',
    expires_at: '2099-12-31',
    authorized_targets: ['127.0.0.1'],
    requested_targets: ['127.0.0.1'],
    outside_targets: [],
    sensitive_categories: [],
    revoked_scopes: [],
    device_found: false,
  },
  requested: { project_id: 'PRJ-0001', targets: ['127.0.0.1'], data_categories: ['system_info'], is_new_subject: false, device_ref: null },
  writes_performed: false,
  write_path_note: '本接口只评估，不写 task_approvals / 不改任务状态',
  generated_at: '2026-12-25T10:00:00+00:00',
}

function mockApi() {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/platform/approval-policy/preview') && init?.method === 'POST') return json(PREVIEW)
    if (url.includes('/platform/approval-policy')) return json(POLICY)
    if (url.includes('/redteam/activity-ledger')) return json(LEDGER)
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
          <MemoryRouter>
            <RedteamActivityLedgerPage />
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

describe('红方测试活动全链路台账', () => {
  it('七个维度同屏可见：手段、设备、设备影响、状态、产出数据、留存、授权依据', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('活动总数')).toBeInTheDocument())
    expect(screen.getAllByText('LAB-LT-0001').length).toBeGreaterThan(0)
    expect(screen.getAllByText('T-0002').length).toBeGreaterThan(0)
    expect(screen.getByText('合成样本 · 文件')).toBeInTheDocument()
    expect(screen.getByText('SQL 注入验证')).toBeInTheDocument()
    // 设备影响未上报就显示未上报，不能伪装成已获取
    expect(screen.getAllByText('未上报').length).toBeGreaterThan(0)
    // 六态：已下发 ≠ 已保存证据
    expect(screen.getAllByText('已下发').length).toBeGreaterThan(0)
    expect(screen.getAllByText('已保存证据').length).toBeGreaterThan(0)
    // 授权依据两类分开
    expect(screen.getAllByText('设备逐项同意').length).toBeGreaterThan(0)
    expect(screen.getAllByText('项目授权').length).toBeGreaterThan(0)
    // 已知口径缺口如实列出
    expect(screen.getByText(/设备影响：只有设备侧上报/)).toBeInTheDocument()
  })

  it('打开一行全链路详情：六态步骤、设备生效授权项、缺口与事件时间线', async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(screen.getAllByText('LAB-LT-0001').length).toBeGreaterThan(0))
    fireEvent.click(screen.getAllByRole('button', { name: '全链路' })[0])

    await waitFor(() => expect(screen.getByText('设备生效授权项')).toBeInTheDocument())
    expect(screen.getByText('授权变更历史（grant / revoke）')).toBeInTheDocument()
    expect(screen.getByText('设备持有人同意')).toBeInTheDocument()
    expect(screen.getByText(/这一条还有缺口/)).toBeInTheDocument()
    expect(screen.getByText(/设备影响未上报/)).toBeInTheDocument()
    expect(screen.getByText(/已下发合成文件样本任务/)).toBeInTheDocument()
  })

  it('自动批准预演：规则表 + 评估结果，并说明只评估不落库', async () => {
    const fetchMock = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByRole('tab', { name: /预先授权自动批准/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('tab', { name: /预先授权自动批准/ }))

    await waitFor(() => expect(screen.getByText('APPROVAL-POLICY-v1')).toBeInTheDocument())
    expect(screen.getByText('敏感数据类别必须人工审核')).toBeInTheDocument()
    expect(screen.getByText('范围之内且不涉敏自动批准')).toBeInTheDocument()

    fireEvent.change(screen.getByPlaceholderText('例如 PRJ-XXXXXXXX，留空表示没有项目授权'), {
      target: { value: 'PRJ-0001' },
    })
    fireEvent.change(screen.getByPlaceholderText('例如 127.0.0.1, demo.local'), {
      target: { value: '127.0.0.1' },
    })
    fireEvent.click(screen.getByRole('button', { name: /评\s*估/ }))

    await waitFor(() => expect(screen.getByText(/自动批准（范围内）/)).toBeInTheDocument())
    expect(screen.getByText(/本接口只评估，不写 task_approvals/)).toBeInTheDocument()
    expect(screen.getByText('授权到期')).toBeInTheDocument()

    const previewCall = fetchMock.mock.calls.find((call) => String(call[0]).includes('/platform/approval-policy/preview'))
    expect(previewCall).toBeTruthy()
    const body = JSON.parse(String((previewCall?.[1] as RequestInit).body))
    expect(body).toMatchObject({ project_id: 'PRJ-0001', targets: ['127.0.0.1'], is_new_subject: false })
  })

  it('台账读取失败时保留错误与重试，不用示例数据填充', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/auth/me')) return json(ADMIN)
        if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
        if (url.includes('/platform/approval-policy')) return json(POLICY)
        if (url.includes('/redteam/activity-ledger')) return json({ detail: '内部错误' }, 500)
        return json({})
      }),
    )
    renderPage()

    await waitFor(() => expect(screen.getByText('活动台账读取失败')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /重\s*试/ })).toBeInTheDocument()
    expect(screen.queryByText('活动总数')).toBeNull()
  })
})
