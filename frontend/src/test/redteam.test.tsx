import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { writeStoredAuth } from '../services/http'
import { AuthProvider } from '../contexts/AuthContext'
import { BackendProvider } from '../contexts/BackendContext'
import RedteamDevicesPage from '../pages/RedteamDevicesPage'
import AccessControlPage from '../pages/AccessControlPage'
import { createLabTask, registerLabDevice } from '../services/redteam'
import { updateLimits } from '../services/admin'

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
  id: 'u3',
  username: 'yeling-user',
  email: 'u@local',
  is_superuser: false,
  is_active: true,
  roles: [],
  role: 'operator' as const,
  display_name: '普通测试用户',
}

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })

const GUIDE = {
  label: '红方设备测试中心（同意优先）',
  what_it_does: '登记你自己的测试设备，设备主动心跳上线。',
  what_you_get: ['设备台账'],
  what_it_wont_do: ['不做远控'],
  scopes: { photo: '照片样本', contact: '联系人样本', file: '文件样本' },
}

const DEVICE = {
  device_ref: 'LD-C0600CBA',
  os_family: 'windows',
  model: 'DESKTOP-N6KDEMN',
  os_version: 'Windows 11',
  agent_version: 'agent-1.0',
  status: 'ONLINE',
  online: true,
  last_heartbeat: '2026-12-24T10:28:24',
  seconds_since_heartbeat: 3,
  scopes: ['photo'],
  owner: 'yeling-user',
  environment_id: null,
  note: '真机联调',
  created_at: '2026-12-24T10:28:00',
}

const LIMITS = {
  items: [
    {
      key: 'maintenance.read_only',
      label: '只读维护模式',
      description: '开启后除登录与改密外，所有写操作被拒绝',
      group: '平台',
      value: false,
      default: false,
      source: 'default',
      updated_by: null,
      updated_at: null,
    },
    {
      key: 'redteam.max_queued_tasks_per_device',
      label: '单设备排队上限',
      description: '同一设备 QUEUED 任务上限',
      group: '红方设备',
      value: 3,
      default: 3,
      source: 'db',
      updated_by: 'yeling',
      updated_at: '2026-12-24T10:00:00',
    },
  ],
  note: 'source=default 表示还没被改过',
}

const USERS = {
  total: 1,
  items: [
    {
      username: 'yeling-user',
      display_name: '普通测试用户',
      email: 'u@local',
      role: 'operator',
      is_superuser: false,
      is_active: true,
      permissions: ['redteam'],
      date_joined: '2026-12-24T10:20:00',
      last_login: null,
    },
  ],
  note: '',
}

const PERMISSIONS = { items: [{ key: 'redteam', label: '红方设备测试中心', what: '登记设备、授予范围、下发任务' }] }

function mockApi(handler: (url: string, init?: RequestInit) => Response | undefined, user: typeof ADMIN | typeof OBSERVER = ADMIN) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.includes('/auth/me')) return json(user)
    if (url.includes('/health')) return json({ status: 'ok', database: 'ok' })
    const res = handler(url, init)
    if (res) return res
    return json({})
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function renderPage(ui: React.ReactNode) {
  return render(
    <AntdApp>
      <AuthProvider>
        <BackendProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </BackendProvider>
      </AuthProvider>
    </AntdApp>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  writeStoredAuth({ access_token: 't', user: ADMIN, loginAt: '', remember: false })
})

describe('红方设备中心', () => {
  it('渲染设备台账、在线状态与已授予范围', async () => {
    mockApi((url) => {
      if (url.includes('/redteam/guide')) return json(GUIDE)
      if (url.includes('/redteam/portal/catalog')) {
        return json({
          items: [
            {
              os_family: 'windows',
              label: 'Windows Security Agent',
              available: true,
              filename: 'agent.py',
              size_bytes: 9142,
              download_path: '/api/v1/redteam/portal/download/windows',
              accepted_suffixes: ['.py'],
              build_hint: '放到 clients/windows/dist/',
            },
            {
              os_family: 'android',
              label: 'Android Security Agent',
              available: false,
              filename: null,
              size_bytes: null,
              download_path: null,
              accepted_suffixes: ['.apk'],
              build_hint: '构建 APK 后放到 clients/android/dist/',
            },
          ],
          clients_root: 'clients',
        })
      }
      if (url.includes('/redteam/events')) return json({ items: [{ event_type: 'task_done', message: 'LT-1 执行完成', created_at: '2026-12-24T10:28:25' }] })
      if (url.includes('/redteam/devices')) return json({ items: [DEVICE], total: 1 })
      return undefined
    })
    renderPage(<RedteamDevicesPage />)
    await waitFor(() => expect(screen.getByText('LD-C0600CBA')).toBeInTheDocument())
    expect(screen.getByText('在线')).toBeInTheDocument()
    expect(screen.getByText('照片样本')).toBeInTheDocument()
    expect(screen.getByText('这套设备中心不是远控')).toBeInTheDocument()
    expect(screen.getByText('agent.py')).toBeInTheDocument()
    expect(screen.getByText('未构建')).toBeInTheDocument()
  })

  it('服务层：下发任务走 POST /redteam/devices/{ref}/tasks，登记走 POST /redteam/devices', async () => {
    const fn = mockApi((url, init) => {
      if (url.includes('/tasks') && init?.method === 'POST') {
        return json({ task_ref: 'LT-1', kind: 'photo_sample', status: 'QUEUED' }, 201)
      }
      if (url.endsWith('/redteam/devices') && init?.method === 'POST') {
        return json({ device_ref: 'LD-1', device_token: 'tok', status: 'PENDING' }, 201)
      }
      return undefined
    })
    const task = await createLabTask('LD-1', 'photo_sample')
    expect(task.task_ref).toBe('LT-1')
    const device = await registerLabDevice({ os_family: 'windows', model: 'x' })
    expect(device.device_token).toBe('tok')
    const calls = fn.mock.calls.map((call) => String(call[0]))
    expect(calls.some((url) => url.endsWith('/redteam/devices/LD-1/tasks'))).toBe(true)
  })
})

describe('限制中心与权限分配', () => {
  it('超级管理员能看到限制开关、重置按钮与普通用户的模块权限', async () => {
    mockApi((url) => {
      if (url.includes('/admin/limits')) return json(LIMITS)
      if (url.includes('/admin/permissions')) return json(PERMISSIONS)
      if (url.includes('/admin/users')) return json(USERS)
      return undefined
    })
    renderPage(<AccessControlPage />)
    await waitFor(() => expect(screen.getByText('只读维护模式')).toBeInTheDocument())
    expect(screen.getByText('解除全部限制')).toBeInTheDocument()
    expect(screen.getAllByText('普通测试用户').length).toBeGreaterThan(0)
    expect(screen.getAllByText('红方设备测试中心').length).toBeGreaterThan(0)
  })

  it('非超级管理员看到无权限提示，不渲染开关', async () => {
    writeStoredAuth({ access_token: 't', user: OBSERVER, loginAt: '', remember: false })
    mockApi(() => undefined, OBSERVER)
    renderPage(<AccessControlPage />)
    await waitFor(() => expect(screen.getByText('当前账号没有权限')).toBeInTheDocument())
    expect(screen.queryByText('解除全部限制')).not.toBeInTheDocument()
  })

  it('服务层：更新限制走 PATCH /admin/limits', async () => {
    const fn = mockApi(() => json({ changed: [] }))
    await updateLimits({ 'maintenance.read_only': true })
    const [url, init] = fn.mock.calls[0]
    expect(String(url)).toContain('/admin/limits')
    expect(init?.method).toBe('PATCH')
    expect(String(init?.body)).toContain('maintenance.read_only')
  })
})
