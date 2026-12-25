import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import ProjectMembersPage from '../pages/ProjectMembersPage'
import {
  assignProjectMember,
  assignScopeOwner,
  listProjectMembers,
  removeProjectMember,
  setProjectMemberActive,
} from '../services/admin'

/**
 * 项目成员与角色管理页（TASK-AUTH-002）前端契约测试。
 *
 * 只验证"页面与服务层是否真的按现有后端接口语义发请求 / 渲染真实返回"，
 * 不 mock 权限判断：403 分支用的是后端返回的真实 detail 文本。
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

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const ROLES = {
  total: 4,
  scope_note: 'GLOBAL 只有 superadmin',
  items: [
    { id: 'r1', code: 'superadmin', name: '超级管理员', scope: 'GLOBAL', is_system_role: true, permissions: ['user.manage'], permission_count: 46 },
    { id: 'r2', code: 'redteam', name: '红方', scope: 'PROJECT', is_system_role: true, permissions: ['workspace.redteam.read', 'workspace.redteam.write'], permission_count: 19 },
    { id: 'r3', code: 'blueteam', name: '蓝方', scope: 'PROJECT', is_system_role: true, permissions: ['workspace.blueteam.read'], permission_count: 14 },
    { id: 'r4', code: 'observer', name: '观察方', scope: 'PROJECT', is_system_role: true, permissions: ['project.read'], permission_count: 14 },
  ],
}

const MEMBERS = {
  total: 1,
  items: [
    {
      id: 'm1',
      campaign_id: 'camp-1',
      campaign_code: 'CAMP-1',
      project_name: '本机隔离项目',
      username: 'red-a',
      display_name: '红方甲',
      role_code: 'redteam',
      role_name: '红方',
      is_active: true,
      assigned_by: 'yeling',
      created_at: '2026-12-25T18:00:00',
      updated_at: '2026-12-25T18:00:00',
    },
  ],
}

const HANDOVER = {
  projects: [{ campaign_id: 'camp-1', campaign_code: 'CAMP-1', name: '本机隔离项目', status: 'ACTIVE', member_count: 1 }],
  users: [],
  memberships: [],
  users_without_project: [
    { user_id: 'u2', username: 'yeling-view', display_name: '只读访客', legacy_role: 'observer', is_superuser: false, is_active: true },
  ],
  auto_assignment: false,
  note: '只输出清单',
}

const UNASSIGNED = {
  total_unassigned: 1,
  policy: '历史数据不自动猜测归属',
  groups: [
    {
      resource: 'analysis_run',
      table: 'analysis_runs',
      unassigned: 14,
      items: [
        {
          ref: 'RUN-AAA111',
          label: 'http://127.0.0.1:8020/',
          environment_id: 'ENV-D003D8BE',
          derivable_project_hint: { campaign_id: 'camp-1', campaign_code: 'CAMP-1', project_name: '本机隔离项目', note: '来自环境' },
        },
      ],
    },
  ],
}

const AUDITS = {
  total: 1,
  items: [
    {
      audit_id: 'a1',
      action: 'member.assign',
      target_type: 'project_membership',
      target_ref: 'm1',
      actor_name: 'yeling',
      result: 'success',
      created_at: '2026-12-25T18:00:00',
    },
  ],
}

function mockApi(options: { rolesStatus?: number; rolesDetail?: string } = {}) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()
    if (url.includes('/auth/me')) return json(ADMIN)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    if (url.includes('/admin/roles')) {
      if (options.rolesStatus && options.rolesStatus !== 200) {
        return json({ detail: options.rolesDetail ?? '需要超级管理员权限' }, options.rolesStatus)
      }
      return json(ROLES)
    }
    if (url.includes('/admin/members')) {
      if (method === 'GET') return json(MEMBERS)
      if (method === 'POST') return json(MEMBERS.items[0], 201)
      if (method === 'PATCH') return json({ id: 'm1', is_active: false })
      if (method === 'DELETE') return new Response(null, { status: 204 })
    }
    if (url.includes('/admin/project-scope/handover')) return json(HANDOVER)
    if (url.includes('/admin/project-scope/unassigned')) return json(UNASSIGNED)
    if (url.includes('/admin/project-scope/assign')) {
      return json({ resource: 'analysis_run', ref: 'RUN-AAA111', project_id: 'camp-1', campaign_code: 'CAMP-1' })
    }
    if (url.includes('/developer-center/audit')) return json(AUDITS)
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
            <ProjectMembersPage />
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

describe('项目成员与角色管理页', () => {
  it('用真实接口渲染成员、角色矩阵、待归属与操作记录', async () => {
    const fn = mockApi()
    renderPage()

    await waitFor(() => expect(screen.getByText('red-a')).toBeTruthy())
    expect(screen.getByText('本机隔离项目')).toBeTruthy()
    expect(screen.getAllByText('红方').length).toBeGreaterThan(0)
    expect(screen.getByText('待归属 14 条')).toBeTruthy()
    expect(screen.getByText('member.assign')).toBeTruthy()
    expect(screen.getByText('yeling-view')).toBeTruthy()

    const urls = fn.mock.calls.map((call) => String(call[0]))
    expect(urls.some((u) => u.includes('/admin/roles'))).toBe(true)
    expect(urls.some((u) => u.includes('/admin/members'))).toBe(true)
    expect(urls.some((u) => u.includes('/admin/project-scope/handover'))).toBe(true)
    expect(urls.some((u) => u.includes('/admin/project-scope/unassigned'))).toBe(true)
    expect(urls.some((u) => u.includes('/developer-center/audit?action=member'))).toBe(true)
  })

  it('非超级管理员展示后端真实 403 文案，不自己编权限提示', async () => {
    mockApi({ rolesStatus: 403, rolesDetail: '需要超级管理员权限' })
    renderPage()

    await waitFor(() => expect(screen.getByText('403 · 当前账号没有权限')).toBeTruthy())
    expect(screen.getByText(/后端返回：需要超级管理员权限/)).toBeTruthy()
  })

  it('成员写操作严格按现有接口语义发请求（POST / PATCH / DELETE / 归属 POST）', async () => {
    const fn = mockApi()

    const created = await assignProjectMember({ campaign_id: 'camp-1', username: 'red-a', role_code: 'redteam' })
    expect(created.username).toBe('red-a')

    await setProjectMemberActive('m1', false)
    await removeProjectMember('m1')
    const assigned = await assignScopeOwner({ resource: 'analysis_run', ref: 'RUN-AAA111', campaign_id: 'camp-1' })
    expect(assigned.project_id).toBe('camp-1')
    const listed = await listProjectMembers('camp-1')
    expect(listed.total).toBe(1)

    const calls = fn.mock.calls.map((call) => {
      const url = String(call[0])
      const init = call[1] as RequestInit | undefined
      return { url, method: (init?.method ?? 'GET').toUpperCase(), body: init?.body }
    })

    const post = calls.find((c) => c.url.includes('/admin/members') && c.method === 'POST')
    expect(post).toBeTruthy()
    expect(JSON.parse(String(post?.body))).toEqual({ campaign_id: 'camp-1', username: 'red-a', role_code: 'redteam' })

    const patch = calls.find((c) => c.url.includes('/admin/members/m1') && c.method === 'PATCH')
    expect(patch).toBeTruthy()
    expect(JSON.parse(String(patch?.body))).toEqual({ is_active: false })

    expect(calls.some((c) => c.url.includes('/admin/members/m1') && c.method === 'DELETE')).toBe(true)

    const scopePost = calls.find((c) => c.url.includes('/admin/project-scope/assign') && c.method === 'POST')
    expect(scopePost).toBeTruthy()
    expect(JSON.parse(String(scopePost?.body))).toEqual({
      resource: 'analysis_run',
      ref: 'RUN-AAA111',
      campaign_id: 'camp-1',
    })

    expect(calls.some((c) => c.url.includes('/admin/members?campaign_id=camp-1'))).toBe(true)
  })
})
