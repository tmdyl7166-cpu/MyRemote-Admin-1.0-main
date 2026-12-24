import { describe, expect, it, vi, beforeEach } from 'vitest'
import { clearStoredAuth, writeStoredAuth } from './http'
import { createProject, deleteProject, updateProject } from './projects'
import { checkEnvironment, createEnvironment, registerTarget } from './environments'
import { approveTask, executeTask, rejectTask, submitTask } from './tasks'
import { verifyEvidence } from './evidence'

function lastCall(fetchMock: ReturnType<typeof vi.fn>) {
  const call = fetchMock.mock.calls[fetchMock.mock.calls.length - 1] as unknown[]
  return { url: call[0] as string, init: call[1] as RequestInit }
}

function mockJson(payload: unknown, status = 200) {
  const body = status === 204 || payload === null ? null : JSON.stringify(payload)
  const fn = vi.fn(async () => new Response(body, { status }))
  vi.stubGlobal('fetch', fn)
  return fn
}

describe('业务服务层与后端真实接口对齐', () => {
  beforeEach(() => {
    clearStoredAuth()
    vi.unstubAllGlobals()
    writeStoredAuth({
      access_token: 'token-abc',
      user: { id: 'u1', username: 'admin', email: 'a@test.local', is_superuser: true, is_active: true, roles: [] },
      loginAt: '',
      remember: true,
    })
  })

  it('项目 CRUD 使用真实路径与请求方法', async () => {
    let fetchMock = mockJson({ id: 'p1', campaign_id: 'ART-2026-001', name: '测试项目' }, 201)
    await createProject({ campaign_id: 'ART-2026-001', name: '测试项目' })
    let { url, init } = lastCall(fetchMock)
    expect(url).toContain('/projects')
    expect(init.method).toBe('POST')
    expect(JSON.parse(String(init.body))).toMatchObject({ campaign_id: 'ART-2026-001' })

    fetchMock = mockJson({ id: 'p1' })
    await updateProject('p1', { name: '新名称' })
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/projects/p1')
    expect(init.method).toBe('PUT')

    fetchMock = mockJson(null, 204)
    await deleteProject('p1')
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/projects/p1')
    expect(init.method).toBe('DELETE')
  })

  it('环境 CRUD、目标登记与环境检查使用真实接口', async () => {
    let fetchMock = mockJson({ id: 'e1', environment_id: 'ENV-1' }, 201)
    await createEnvironment({
      project_id: 'p1',
      name: '隔离环境',
      env_type: 'container',
      isolation_level: 'strict',
      network_cidr: '10.20.40.0/24',
    })
    let { url, init } = lastCall(fetchMock)
    expect(url).toContain('/environments')
    expect(init.method).toBe('POST')

    fetchMock = mockJson({ id: 't1', target_id: 'TGT-1' }, 201)
    await registerTarget('e1', { name: '靶场', target_type: 'web_service', address: '10.20.40.10' })
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/environments/e1/targets')
    expect(init.method).toBe('POST')

    fetchMock = mockJson({ environment: { id: 'e1' }, check: { status: 'passed' } })
    const res = await checkEnvironment('e1')
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/environments/e1/check')
    expect(init.method).toBe('POST')
    expect(res.check.status).toBe('passed')
  })

  it('任务提交 / 批准 / 拒绝 / 执行使用真实审批与执行接口', async () => {
    let fetchMock = mockJson({ id: 't1', task_id: 'TASK-1', status: 'SUBMITTED' })
    await submitTask('t1', '提交说明')
    let { url, init } = lastCall(fetchMock)
    expect(url).toContain('/tasks/t1/submit')
    expect(init.method).toBe('POST')

    fetchMock = mockJson({ id: 't1', task_id: 'TASK-1', status: 'APPROVED' })
    await approveTask('t1')
    ;({ url } = lastCall(fetchMock))
    expect(url).toContain('/tasks/t1/approve')

    fetchMock = mockJson({ id: 't1', task_id: 'TASK-1', status: 'REJECTED' })
    await rejectTask('t1', '不满足授权')
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/tasks/t1/reject')
    expect(JSON.parse(String(init.body))).toMatchObject({ comment: '不满足授权' })

    fetchMock = mockJson({ task: { id: 't1', status: 'EXECUTED' }, execution: { execution_id: 'EX-1', status: 'success' } })
    const exec = await executeTask('t1')
    ;({ url, init } = lastCall(fetchMock))
    expect(url).toContain('/tasks/t1/execute')
    expect(exec.execution.execution_id).toBe('EX-1')
  })

  it('证据完整性校验调用只读 verify 接口', async () => {
    const fetchMock = mockJson({
      evidence_id: 'EV-1',
      verification: { evidence_id: 'EV-1', exists: true, match: true, status: 'verified', detail: 'ok', current_hash: 'h', original_hash: 'h' },
      read_only: true,
    })
    const res = await verifyEvidence('EV-1')
    const { url, init } = lastCall(fetchMock)
    expect(url).toContain('/evidence/EV-1/verify')
    expect(init.method ?? 'GET').toBe('GET')
    expect(res.verification.match).toBe(true)
    expect(res.read_only).toBe(true)
  })
})
