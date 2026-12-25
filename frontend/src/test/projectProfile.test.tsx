import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import ProjectProfilePage from '../pages/ProjectProfilePage'
import { createProjectSourceScan, getProjectProfile, saveProjectProfile } from '../services/projectProfile'

/**
 * 项目档案页（TASK-PI-001）前端契约测试。
 *
 * 只验证"页面是否按现有后端接口语义取数与渲染真实返回"：
 * - 档案 / 扫描历史 / 业务计数 / 成员四组接口都真的被请求；
 * - 未实现能力必须在页面上显式显示 NOT_IMPLEMENTED；
 * - 非管理员看到的写入口是禁用状态（真正拦截仍在后端）。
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

const OBSERVER = {
  id: 'u2',
  username: 'yeling-view',
  email: 'v@local',
  is_superuser: false,
  is_active: true,
  roles: ['observer'],
  role: 'observer' as const,
  display_name: '只读访客',
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const PROFILE = {
  project: { id: 'p1', campaign_id: 'PRJ-PI-A', name: '本机隔离项目', status: 'planned' },
  exists: true,
  source_kind: 'local_repo',
  repo_url: null,
  repo_path: 'D:\\repo\\demo',
  branch: 'main',
  commit_sha: '8bdac5b5a12879f4b04b8609ca272b62db6579c2',
  has_credential_ref: true,
  tech_stack: ['web_frontend', 'react', 'vite'],
  entrypoints: [{ kind: 'web', path: 'src/main.tsx', note: '' }],
  build_hint: null,
  run_hint: null,
  profile_status: 'scanned',
  pending_reason: null,
  last_scan_id: 'PSS-AAAA1111',
  last_scanned_at: '2026-12-25T19:00:00+00:00',
  updated_at: '2026-12-25T19:00:00+00:00',
  capabilities: {
    implemented: [
      { key: 'source_association', label: '项目源码关联（项目 → 仓库/目录）', evidence: 'project_profiles' },
      { key: 'static_scan', label: '静态扫描（语言/依赖/配置/入口/模块/风险）', evidence: 'project_source_scans' },
    ],
    not_implemented: [
      { key: 'ai_inference', label: 'llama.cpp / AI 模型推理接入', status: 'NOT_IMPLEMENTED' },
      { key: 'deploy', label: '部署与回滚', status: 'NOT_IMPLEMENTED' },
    ],
  },
}

const SCAN_LIST = {
  project_id: 'p1',
  total: 1,
  items: [
    {
      id: 's1',
      scan_id: 'PSS-AAAA1111',
      project_id: 'p1',
      trigger: 'manual',
      status: 'SUCCEEDED',
      source_path: 'D:\\repo\\demo',
      branch: 'main',
      commit_sha: '8bdac5b5a12879f4b04b8609ca272b62db6579c2',
      file_total: 7,
      evidence_id: 'EV-123',
      error: null,
      created_by: 'yeling',
      started_at: '2026-12-25T19:00:00+00:00',
      finished_at: '2026-12-25T19:00:03+00:00',
      created_at: '2026-12-25T19:00:00+00:00',
    },
  ],
}

const SCAN_DETAIL = {
  ...SCAN_LIST.items[0],
  languages: [{ name: 'TypeScript', files: 2, share: 0.5 }],
  dependencies: [{ manager: 'npm', file: 'package.json', count: 3, packages: ['react@^18.2.0', 'vite@^5.0.0'] }],
  configs: ['Dockerfile', 'package.json'],
  entrypoints: [{ kind: 'web', path: 'src/main.tsx', note: '' }],
  modules: [{ name: 'src', files: 2 }],
  risks: [
    { type: 'sensitive_file_committed', severity: 'high', count: 1, evidence: ['.env'], note: '仓库内存在密钥/凭据类文件' },
  ],
}

const OVERVIEW = {
  generated_at: '2026-12-25T19:00:00+00:00',
  campaign_id: 'p1',
  scope: 'project',
  counts: { tasks: 2, analysis_runs: 14, crawl_runs: 5, evidence: 1, reports: 0 },
  recent_events: [],
  recent_audits: [],
  data_sources: { tasks: 'test_tasks.campaign_id' },
  not_available: [],
  note: '项目业务监控只统计该项目真实存在的记录。',
}

const MEMBERS = {
  total: 1,
  items: [
    {
      id: 'm1',
      campaign_id: 'p1',
      campaign_code: 'PRJ-PI-A',
      project_name: '本机隔离项目',
      username: 'red-a',
      display_name: '红方甲',
      role_code: 'redteam',
      role_name: '红方',
      is_active: true,
      assigned_by: 'yeling',
    },
  ],
}

function mockApi(options: { profileStatus?: number; profileDetail?: string; me?: typeof ADMIN | typeof OBSERVER } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(options.me ?? ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/projects/p1/profile')) {
      if (options.profileStatus && options.profileStatus !== 200) {
        return json({ detail: options.profileDetail ?? 'Not Found' }, options.profileStatus)
      }
      if (method === 'PUT') return json(PROFILE)
      return json(PROFILE)
    }
    if (url.includes('/projects/p1/source-scans/')) return json(SCAN_DETAIL)
    if (url.includes('/projects/p1/source-scans')) {
      if (method === 'POST') return json(SCAN_DETAIL, 201)
      return json(SCAN_LIST)
    }
    if (url.includes('/developer-center/project/overview')) return json(OVERVIEW)
    if (url.includes('/admin/members')) return json(MEMBERS)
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
          <MemoryRouter initialEntries={['/projects/p1']}>
            <Routes>
              <Route path="/projects/:id" element={<ProjectProfilePage />} />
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

describe('项目档案页', () => {
  it('渲染真实档案、扫描历史、业务计数与成员，并显式标注未实现能力', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getAllByText(/PRJ-PI-A/).length).toBeGreaterThan(0))
    // 档案卡
    expect(screen.getAllByText('D:\\repo\\demo').length).toBeGreaterThan(0)
    expect(screen.getAllByText('8bdac5b5a128').length).toBeGreaterThan(0)
    expect(screen.getAllByText('web_frontend').length).toBeGreaterThan(0)
    expect(screen.getByText('已配置（引用形式，不回显）')).toBeTruthy()
    // 扫描历史行 + 档案里回指的最近扫描编号（两处都来自后端真实字段）
    await waitFor(() => expect(screen.getAllByText('PSS-AAAA1111').length).toBeGreaterThan(0))
    // 业务计数
    expect(screen.getByText('analysis_runs:')).toBeTruthy()
    // 成员
    await waitFor(() => expect(screen.getByText('red-a')).toBeTruthy())
    // 未实现能力必须显式显示
    expect(screen.getAllByText('NOT_IMPLEMENTED').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('部署与回滚')).toBeTruthy()

    const urls = fn.mock.calls.map((call) => String(call[0]))
    expect(urls.some((u) => u.includes('/projects/p1/profile'))).toBe(true)
    expect(urls.some((u) => u.includes('/projects/p1/source-scans'))).toBe(true)
    expect(urls.some((u) => u.includes('/developer-center/project/overview?campaign_id=p1'))).toBe(true)
    expect(urls.some((u) => u.includes('/admin/members?campaign_id=p1'))).toBe(true)
  })

  it('跨项目访问时展示后端 404，而不是伪造空档案', async () => {
    mockApi({ profileStatus: 404, profileDetail: 'Not Found' })
    renderPage()

    await waitFor(() => expect(screen.getByText('项目档案加载失败')).toBeTruthy())
    expect(screen.getByText(/后端会直接返回 404/)).toBeTruthy()
  })

  it('服务层严格按接口语义发请求（PUT 档案 / POST 扫描）', async () => {
    const fn = mockApi()

    const profile = await getProjectProfile('p1')
    expect(profile.project.campaign_id).toBe('PRJ-PI-A')

    await saveProjectProfile('p1', { source_kind: 'local_repo', repo_path: 'D:\\repo\\demo', branch: 'main' })
    await createProjectSourceScan('p1', { trigger: 'manual' })

    const calls = fn.mock.calls.map((call) => {
      const url = String(call[0])
      const init = call[1] as RequestInit | undefined
      return { url, method: (init?.method ?? 'GET').toUpperCase(), body: init?.body }
    })
    const put = calls.find((c) => c.url.includes('/projects/p1/profile') && c.method === 'PUT')
    expect(put).toBeTruthy()
    expect(JSON.parse(String(put?.body))).toEqual({ source_kind: 'local_repo', repo_path: 'D:\\repo\\demo', branch: 'main' })

    const post = calls.find((c) => c.url.includes('/projects/p1/source-scans') && c.method === 'POST')
    expect(post).toBeTruthy()
    expect(JSON.parse(String(post?.body))).toEqual({ trigger: 'manual' })
  })

  it('非管理员看不到可用的写入口（真实拦截仍在后端）', async () => {
    writeStoredAuth({ access_token: 't', user: OBSERVER, loginAt: '', remember: false })
    mockApi({ me: OBSERVER })
    renderPage()

    await waitFor(() => expect(screen.getByText('配置源码档案')).toBeTruthy())
    const configButton = screen.getByText('配置源码档案').closest('button')
    const scanButton = screen.getByText('立即静态扫描').closest('button')
    expect(configButton?.disabled).toBe(true)
    expect(scanButton?.disabled).toBe(true)
  })
})
