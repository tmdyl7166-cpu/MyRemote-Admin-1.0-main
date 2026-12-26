import { beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { findPageCapability, PAGE_CAPABILITIES } from '../config/pageCapabilities'
import { setUnauthorizedHandler } from '../services/http'
import {
  NOW,
  P2_ADMIN,
  P2_OPERATOR,
  installApiMock,
  jsonResponse,
  loginAs,
  renderP2App,
} from './p2TestUtils'

const LONG_WAIT = { timeout: 5000 }
const SHA_A = 'a'.repeat(64)
const SHA_B = 'b'.repeat(64)
const SHA_C = 'c'.repeat(64)

function bodyOf(init?: RequestInit): Record<string, unknown> {
  try {
    return JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>
  } catch {
    return {}
  }
}

function makeVersion(overrides: Record<string, unknown> = {}) {
  return {
    version_ref: 'MDV-AAA',
    version: '1.0',
    format: 'GGUF',
    storage_ref: 'demo/model.gguf',
    file_name: 'model.gguf',
    file_size: 1048576,
    sha256: SHA_A,
    architecture: 'llama',
    quantization: 'Q4_K_M',
    context_length: 4096,
    source: 'local',
    model_metadata: null,
    status: 'AVAILABLE',
    file_status: 'VALID',
    validated_at: NOW,
    created_at: NOW,
    updated_at: NOW,
    capabilities: [
      {
        capability_key: 'chat',
        capability_value: { declared: true },
        verified: false,
        verification_ref: null,
        created_at: NOW,
        updated_at: NOW,
      },
    ],
    unified_status: 'READY',
    instance_count: 1,
    ...overrides,
  }
}

function makeModel(overrides: Record<string, unknown> = {}) {
  const version = makeVersion()
  return {
    model_ref: 'MDL-AAA',
    artifact_ref: 'MDL-AAA',
    name: 'Qwen 测试模型',
    description: '合成测试模型，仅用于前端自动化测试 Mock',
    family: 'qwen',
    source: 'local',
    format: 'GGUF',
    status: 'AVAILABLE',
    project_ref: null,
    project_name: null,
    created_at: NOW,
    updated_at: NOW,
    version_count: 1,
    latest_version: version,
    versions: [version],
    can_load: true,
    file_status: 'VALID',
    quantization: 'Q4_K_M',
    context_length: 4096,
    file_size: 1048576,
    sha256: SHA_A,
    storage_ref: 'demo/model.gguf',
    capabilities_declared: 1,
    capabilities_verified: 0,
    unified_status: 'READY',
    instances: [],
    ...overrides,
  }
}

function makeInstance(status: string, overrides: Record<string, unknown> = {}) {
  const active = status === 'READY'
  return {
    instance_ref: 'MDI-AAA',
    model_ref: 'MDL-AAA',
    model_name: 'Qwen 测试模型',
    version_ref: 'MDV-AAA',
    version: '1.0',
    project_ref: null,
    project_name: null,
    runtime: 'llama.cpp',
    host: active ? '127.0.0.1' : null,
    port: active ? 18080 : null,
    pid: active ? 12345 : null,
    status,
    runtime_config: { context_length: 4096, threads: 4, gpu_layers: 0, parallel: 1 },
    resource_summary: {
      available: true,
      memory_rss_bytes: 104857600,
      cpu_time_seconds: 2.5,
      gpu_available: false,
      gpu_memory_bytes: null,
      detail: 'resource summary',
    },
    error_code: null,
    error_message: null,
    started_at: active ? NOW : null,
    stopped_at: null,
    last_health_check: NOW,
    created_at: NOW,
    updated_at: NOW,
    unified_status: 'READY',
    ...overrides,
  }
}

function makeRuntimeStatus(overrides: Record<string, unknown> = {}) {
  return {
    runtime: 'llama.cpp',
    status: 'NOT_CONFIGURED',
    available: false,
    version: null,
    executable_configured: false,
    executable_available: false,
    executable_name: 'llama-server',
    host: '127.0.0.1',
    port_range: '18080-18099',
    detail_code: 'RUNTIME_NOT_CONFIGURED',
    detail: '未配置 llama-server 可执行文件，当前环境未安装模型运行时',
    storage: { configured: true, available: true, error_code: null, detail: '模型存储目录可用' },
    active_instances: 1,
    running_instances: 1,
    unhealthy_instances: 0,
    checked_at: NOW,
    runtime_poc_status: 'RUNTIME_NOT_TESTED',
    ...overrides,
  }
}

function makeCapability(overrides: Record<string, unknown> = {}) {
  return {
    capability_key: 'chat',
    capability_value: { declared: true },
    verified: false,
    verification_ref: null,
    created_at: NOW,
    updated_at: NOW,
    version_ref: 'MDV-AAA',
    version: '1.0',
    model_ref: 'MDL-AAA',
    model_name: 'Qwen 测试模型',
    ...overrides,
  }
}

function makeTestRun(overrides: Record<string, unknown> = {}) {
  return {
    test_run_ref: 'MTR-OLD1',
    trace_id: 'TRC-OLD1',
    test_type: 'chat_completion',
    status: 'SUCCEEDED',
    latency_ms: 120,
    first_token_latency_ms: null,
    tokens_per_second: 15.5,
    prompt_tokens: 8,
    completion_tokens: 16,
    memory_usage: { available: true, memory_rss_bytes: 104857600, cpu_time_seconds: 1.2, gpu_available: false, gpu_memory_bytes: null, detail: 'ok' },
    result_summary: { reply_preview: '历史测试回复', finish_reason: 'stop', prompt_chars: 4 },
    error_code: null,
    error_message: null,
    evidence_ref: null,
    created_at: NOW,
    started_at: NOW,
    finished_at: NOW,
    project_ref: null,
    project_name: null,
    model_ref: 'MDL-AAA',
    model_name: 'Qwen 测试模型',
    version_ref: 'MDV-AAA',
    version: '1.0',
    instance_ref: 'MDI-AAA',
    ...overrides,
  }
}

const OBSERVER = {
  ...P2_OPERATOR,
  id: 'u-observer',
  username: 'observer',
  email: 'observer@test.local',
  role: 'observer' as const,
  roles: ['observer'],
  display_name: '观察者',
}

beforeEach(() => {
  vi.unstubAllGlobals()
  setUnauthorizedHandler(null)
  window.localStorage.clear()
  window.sessionStorage.clear()
})

describe('P3-A 前端模型中心：页面注册与真实路由', () => {
  it('9 个模型子页均登记真实组件、真实后端 API 与 PARTIAL 状态，不再回退 PlannedModulePage', () => {
    const expected: Array<[string, string, string]> = [
      ['/models', 'models-overview', 'ModelsOverviewPage'],
      ['/models/library', 'models-library', 'ModelsLibraryPage'],
      ['/models/files', 'models-files', 'ModelsFilesPage'],
      ['/models/versions', 'models-versions', 'ModelsVersionsPage'],
      ['/models/instances', 'models-instances', 'ModelsInstancesPage'],
      ['/models/runtime', 'models-runtime', 'ModelsRuntimePage'],
      ['/models/capabilities', 'models-capabilities', 'ModelsCapabilitiesPage'],
      ['/models/test-runs', 'models-test-runs', 'ModelsTestRunsPage'],
      ['/models/resources', 'models-resources', 'ModelsResourcesPage'],
    ]
    for (const [route, id, component] of expected) {
      const capability = findPageCapability(route)
      expect(capability, route).toBeDefined()
      expect(capability!.id).toBe(id)
      expect(capability!.component).toBe(component)
      expect(capability!.featureStatus).toBe('PARTIAL')
      expect(capability!.backendApis.length).toBeGreaterThan(0)
      expect(capability!.plannedApis).toEqual([])
      expect(capability!.backendApis.every((api) => api.includes('/api/v1/models'))).toBe(true)
    }
    const modelsPages = PAGE_CAPABILITIES.filter((page) => page.moduleId === 'models')
    expect(modelsPages).toHaveLength(9)
    expect(modelsPages.every((page) => page.component !== 'PlannedModulePage')).toBe(true)
    expect(modelsPages.some((page) => page.allowOperations)).toBe(true)
  })
})

describe('P3-A 模型总览页', () => {
  it('展示真实统计、运行时未配置与 RUNTIME_NOT_TESTED，不伪造运行中模型', async () => {
    loginAs(P2_ADMIN)
    const model = makeModel()
    const overview = {
      total_models: 2,
      registered_models: 2,
      available_models: 1,
      loaded_models: 1,
      running_instances: 1,
      abnormal_instances: 0,
      active_instances: 1,
      total_instances: 2,
      total_test_runs: 1,
      recent_test_runs: [makeTestRun()],
      runtime: {
        runtime: 'llama.cpp',
        status: 'NOT_CONFIGURED',
        available: false,
        version: null,
        detail_code: 'RUNTIME_NOT_CONFIGURED',
        detail: '未配置 llama-server 可执行文件，当前环境未安装模型运行时',
        host: '127.0.0.1',
      },
      storage: { configured: true, available: true, error_code: null, detail: '模型存储目录可用' },
      runtime_poc_status: 'RUNTIME_NOT_TESTED',
      generated_at: NOW,
    }
    const { calls } = installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/models/overview' && method === 'GET') return jsonResponse(overview)
      if (path === '/models' && method === 'GET') return jsonResponse({ items: [model], total: 1, limit: 200, offset: 0 })
      return undefined
    })
    renderP2App(['/models'])
    await waitFor(() => {
      expect(screen.getByText('NOT_CONFIGURED')).toBeInTheDocument()
      expect(screen.getAllByText('RUNTIME_NOT_TESTED')[0]).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.getByRole('heading', { name: '模型总览' })).toBeInTheDocument()
    expect(screen.getByText('可用模型 1 个')).toBeInTheDocument()
    expect(screen.getByText('运行中 1 / 活跃 1')).toBeInTheDocument()
    expect(document.body.textContent).toContain('MTR-OLD1')
    expect(screen.queryByText('当前不可操作')).toBeNull()
    expect(calls.some((call) => call.path === '/models/overview' && call.method === 'GET')).toBe(true)
    expect(calls.some((call) => call.method !== 'GET' && call.method !== 'HEAD')).toBe(false)
  })

  it('总览接口失败时显示真实错误与重试，不用演示数据替代', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/overview') return jsonResponse({ detail: '模型统计数据库暂时不可用' }, 500)
      return undefined
    })
    renderP2App(['/models'])
    await waitFor(() => {
      expect(screen.getByText('模型总览加载失败')).toBeInTheDocument()
      expect(screen.getByText('模型统计数据库暂时不可用')).toBeInTheDocument()
    }, LONG_WAIT)
  })
})

describe('P3-A 模型库与模型文件页', () => {
  it('模型库列表/详情/注销调用真实 API，注销不删除权重文件', async () => {
    loginAs(P2_ADMIN)
    const model = makeModel({ instances: [makeInstance('READY')] })
    const { calls } = installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/models' && method === 'GET') return jsonResponse({ items: [model], total: 1, limit: 200, offset: 0 })
      if (path === '/models/MDL-AAA' && method === 'GET') return jsonResponse(model)
      if (path === '/models/MDL-AAA' && method === 'DELETE') {
        return jsonResponse({ deleted: true, model_ref: 'MDL-AAA', file_removed: false })
      }
      return undefined
    })
    renderP2App(['/models/library'])
    await waitFor(() => expect(screen.getByText('Qwen 测试模型')).toBeInTheDocument(), LONG_WAIT)
    expect(screen.getByRole('button', { name: /登记模型/ })).toBeInTheDocument()
    expect(document.body.textContent).toContain('1 / 0')
    expect(screen.queryByText('当前不可操作')).toBeNull()

    fireEvent.click(screen.getByText('Qwen 测试模型'))
    await waitFor(() => {
      expect(screen.getByText('模型详情 · Qwen 测试模型')).toBeInTheDocument()
      expect(screen.getByText('MDV-AAA')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(calls.some((call) => call.path === '/models/MDL-AAA' && call.method === 'GET')).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: '注销登记' }))
    const confirm = await screen.findByRole('button', { name: '确认注销' })
    fireEvent.click(confirm)
    await waitFor(() => {
      expect(calls.some((call) => call.path === '/models/MDL-AAA' && call.method === 'DELETE')).toBe(true)
    }, LONG_WAIT)
  })

  it('模型文件页手动触发扫描、展示校验结果并以选中文件预填登记表单', async () => {
    loginAs(P2_ADMIN)
    const scanResult = {
      storage_available: true,
      error_code: null,
      detail: '模型存储目录可读',
      truncated: false,
      skipped_symlinks: 1,
      scanned_at: NOW,
      items: [
        {
          storage_ref: 'demo/new.gguf', file_name: 'new.gguf', file_size: 2048, sha256: SHA_B,
          format: 'GGUF', format_version: 3, tensor_count: null, metadata_count: null,
          supported: true, valid: true, registered: false, duplicate: false, duplicate_of: null,
          error_code: null, error_message: null,
        },
        {
          storage_ref: 'demo/old.gguf', file_name: 'old.gguf', file_size: 4096, sha256: SHA_A,
          format: 'GGUF', format_version: 3, tensor_count: null, metadata_count: null,
          supported: true, valid: true, registered: true, duplicate: false, duplicate_of: null,
          error_code: null, error_message: null,
        },
        {
          storage_ref: 'demo/dup.gguf', file_name: 'dup.gguf', file_size: 4096, sha256: SHA_A,
          format: 'GGUF', format_version: 3, tensor_count: null, metadata_count: null,
          supported: true, valid: true, registered: false, duplicate: true, duplicate_of: { artifact_ref: 'MDL-AAA' },
          error_code: null, error_message: null,
        },
        {
          storage_ref: 'demo/bad.gguf', file_name: 'bad.gguf', file_size: 10, sha256: null,
          format: 'GGUF', format_version: null, tensor_count: null, metadata_count: null,
          supported: true, valid: false, registered: false, duplicate: false, duplicate_of: null,
          error_code: 'MODEL_FORMAT_INVALID', error_message: 'GGUF 文件头无效',
        },
      ],
    }
    const { calls } = installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/models/scan' && method === 'POST') return jsonResponse(scanResult)
      if (path === '/models' && method === 'POST') return jsonResponse(makeModel({ name: '新登记模型' }))
      return undefined
    })
    renderP2App(['/models/files'])
    await waitFor(() => expect(screen.getAllByRole('button', { name: /扫描受控存储目录/ })[0]).toBeInTheDocument(), LONG_WAIT)
    expect(calls.some((call) => call.path === '/models/scan')).toBe(false)

    fireEvent.click(screen.getAllByRole('button', { name: /扫描受控存储目录/ })[0])
    await waitFor(() => {
      expect(screen.getByText('new.gguf')).toBeInTheDocument()
      expect(screen.getAllByText('已登记').length).toBeGreaterThanOrEqual(1)
      expect(screen.getByText('不可登记')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(document.body.textContent).toContain('MODEL_FORMAT_INVALID')
    expect(document.body.textContent).toContain('跳过 1 个符号链接')
    expect(calls.filter((call) => call.path === '/models/scan' && call.method === 'POST')).toHaveLength(1)

    const registerButtons = screen.getAllByRole('button', { name: '登记此文件' })
    expect(registerButtons).toHaveLength(2)
    fireEvent.click(registerButtons[0])
    await waitFor(() => expect(screen.getByText('登记本地模型（GGUF）')).toBeInTheDocument(), LONG_WAIT)
    const storageInput = screen.getByLabelText('存储相对路径（storage_ref）') as HTMLInputElement
    expect(storageInput.value).toBe('demo/new.gguf')
    fireEvent.change(screen.getByLabelText('模型名称'), { target: { value: '新登记模型' } })
    fireEvent.click(screen.getByRole('button', { name: '确认登记' }))

    await waitFor(() => {
      const post = calls.find((call) => call.path === '/models' && call.method === 'POST')
      expect(post).toBeTruthy()
      expect(JSON.parse(String(post!.body))).toMatchObject({
        name: '新登记模型',
        version: '1.0',
        storage_ref: 'demo/new.gguf',
        expected_sha256: SHA_B,
        capabilities: [],
      })
    }, LONG_WAIT)
    await waitFor(() => {
      expect(calls.filter((call) => call.path === '/models/scan' && call.method === 'POST').length).toBeGreaterThanOrEqual(2)
    }, LONG_WAIT)
  })

  it('只读观察者不能扫描/登记，页面不发起写请求', async () => {
    loginAs(OBSERVER)
    const { calls } = installApiMock(OBSERVER)
    renderP2App(['/models/files'])
    await waitFor(() => expect(screen.getByText(/当前账号没有扫描权限/) ).toBeInTheDocument(), LONG_WAIT)
    expect(screen.queryByRole('button', { name: /扫描受控存储目录/ })).toBeNull()
    expect(calls.some((call) => call.method !== 'GET' && call.method !== 'HEAD')).toBe(false)
  })

  it('无 model.read 权限时展示后端 403 真实错误，不显示空列表冒充成功', async () => {
    loginAs(P2_OPERATOR)
    installApiMock(P2_OPERATOR, ({ path, method }) => {
      if (path === '/models' && method === 'GET') return jsonResponse({ detail: '缺少模型读取权限（model.read）' }, 403)
      return undefined
    })
    renderP2App(['/models/library'])
    await waitFor(() => {
      expect(screen.getByText('模型库加载失败')).toBeInTheDocument()
      expect(screen.getByText('缺少模型读取权限（model.read）')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.queryByText('尚未登记模型')).toBeNull()
  })
})

describe('P3-A 模型实例与运行时页', () => {
  it('实例支持只读刷新状态、健康核实落库、重新加载与停止，全部走真实 API', async () => {
    loginAs(P2_ADMIN)
    const ready = makeInstance('READY')
    const readOnly = makeInstance('READY', {
      effective_status: 'FAILED',
      live_status: 'FAILED',
      needs_attention: true,
      effective_error_code: 'PROCESS_EXITED',
      pid: null,
      port: null,
      live: {
        alive: false,
        identity_matches: false,
        healthy: false,
        detail: '进程已退出',
        error_code: 'PROCESS_EXITED',
        metrics: null,
        checked_at: NOW,
      },
    })
    const failed = makeInstance('FAILED', {
      pid: null,
      port: null,
      error_code: 'PROCESS_EXITED',
      error_message: '进程已退出',
      effective_status: 'FAILED',
    })
    const stopped = makeInstance('STOPPED', {
      pid: null,
      port: null,
      host: null,
      stop_result: { stopped: true, forced: false, already_exited: false, exit_code: 0, detail: '已正常停止' },
    })
    const { calls } = installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/models/instances' && method === 'GET') return jsonResponse({ items: [ready], total: 1 })
      if (path === '/models' && method === 'GET') return jsonResponse({ items: [makeModel()], total: 1 })
      if (path === '/models/instances/MDI-AAA/status' && method === 'GET') return jsonResponse(readOnly)
      if (path === '/models/instances/MDI-AAA/health-check' && method === 'POST') return jsonResponse(failed)
      if (path === '/models/instances/MDI-AAA/load' && method === 'POST') return jsonResponse(ready)
      if (path === '/models/instances/MDI-AAA/stop' && method === 'POST') return jsonResponse(stopped)
      return undefined
    })
    renderP2App(['/models/instances'])
    await waitFor(() => {
      expect(screen.getByText('MDI-AAA')).toBeInTheDocument()
      expect(screen.getByText('127.0.0.1:18080')).toBeInTheDocument()
    }, LONG_WAIT)
    const loadButton = screen.getByRole('button', { name: /加\s*载/ }) as HTMLButtonElement
    expect(loadButton.disabled).toBe(true)
    expect((screen.getByRole('button', { name: /停\s*止/ }) as HTMLButtonElement).disabled).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: '刷新状态' }))
    await waitFor(() => {
      expect(screen.getByText(/数据库记录：READY · 待核实/)).toBeInTheDocument()
      expect(screen.getByText('PROCESS_EXITED')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(calls.some((call) => call.path === '/models/instances/MDI-AAA/status' && call.method === 'GET')).toBe(true)
    // 只读刷新不修改数据库状态：数据库仍为 READY，加载按钮仍禁用
    expect((screen.getByRole('button', { name: /加\s*载/ }) as HTMLButtonElement).disabled).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: '健康核实' }))
    await waitFor(() => {
      expect(calls.some((call) => call.path === '/models/instances/MDI-AAA/health-check' && call.method === 'POST')).toBe(true)
    }, LONG_WAIT)
    await waitFor(() => {
      expect((screen.getByRole('button', { name: /加\s*载/ }) as HTMLButtonElement).disabled).toBe(false)
    }, LONG_WAIT)

    fireEvent.click(screen.getByRole('button', { name: /加\s*载/ }))
    await waitFor(() => {
      expect(calls.some((call) => call.path === '/models/instances/MDI-AAA/load' && call.method === 'POST')).toBe(true)
    }, LONG_WAIT)
    await waitFor(() => {
      expect(document.body.textContent).toContain('实例已加载：MDI-AAA')
    }, LONG_WAIT)

    await waitFor(() => {
      expect((screen.getByRole('button', { name: /停\s*止/ }) as HTMLButtonElement).disabled).toBe(false)
    }, LONG_WAIT)
    fireEvent.click(screen.getByRole('button', { name: /停\s*止/ }))
    await waitFor(() => {
      expect(calls.some((call) => call.path === '/models/instances/MDI-AAA/stop' && call.method === 'POST')).toBe(true)
    }, LONG_WAIT)
  })

  it('加载失败（无 llama.cpp 运行时）时展示真实 503 错误，不伪造 READY', async () => {
    loginAs(P2_ADMIN)
    const stopped = makeInstance('STOPPED')
    const { calls } = installApiMock(P2_ADMIN, ({ path, method }) => {
      if (path === '/models/instances' && method === 'GET') return jsonResponse({ items: [stopped], total: 1 })
      if (path === '/models' && method === 'GET') return jsonResponse({ items: [makeModel()], total: 1 })
      if (path === '/models/instances/MDI-AAA/load' && method === 'POST') {
        return jsonResponse({ detail: { code: 'RUNTIME_NOT_CONFIGURED', message: 'llama-server 未配置，无法加载模型' } }, 503)
      }
      return undefined
    })
    renderP2App(['/models/instances'])
    await waitFor(() => expect(screen.getByText('MDI-AAA')).toBeInTheDocument(), LONG_WAIT)
    fireEvent.click(await screen.findByRole('button', { name: /加\s*载/ }))
    await waitFor(() => {
      expect(screen.getByText('模型实例操作失败')).toBeInTheDocument()
      expect(screen.getByText(/llama-server 未配置/)).toBeInTheDocument()
    }, LONG_WAIT)
    expect(calls.some((call) => call.path === '/models/instances/MDI-AAA/load' && call.method === 'POST')).toBe(true)
    expect(document.body.textContent).not.toContain('实例已加载')
  })

  it('运行时页如实展示 NOT_CONFIGURED、能力参数与 RUNTIME_NOT_TESTED，不显示绝对路径', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/runtime/status') return jsonResponse(makeRuntimeStatus())
      if (path === '/models/runtime/capabilities') {
        return jsonResponse({
          runtime: 'llama.cpp',
          available: false,
          detected_version: null,
          supported_formats: ['GGUF'],
          supported_inference_types: ['chat_completion'],
          default_host: '127.0.0.1',
          port_range: '18080-18099',
          supported_parameters: {
            context_length: { min: 128, max: 131072, default: 4096 },
            threads: { min: 1, max: 64, default: 4 },
            gpu_layers: { min: 0, max: 200, default: 0 },
            parallel: { min: 1, max: 4, default: 1 },
          },
          inference_limits: { prompt_max_chars: 8000 },
          gpu_acceleration: '未验证（当前环境未执行真实模型推理）',
          notes: 'Windows 阶段未执行真实模型推理',
          storage: { configured: true, available: true, error_code: null, detail: '模型存储目录可用' },
          runtime_poc_status: 'RUNTIME_NOT_TESTED',
        })
      }
      return undefined
    })
    renderP2App(['/models/runtime'])
    await waitFor(() => {
      expect(screen.getByText('llama.cpp 运行时尚未配置（NOT_CONFIGURED）')).toBeInTheDocument()
      expect(screen.getByText('context_length')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(screen.getAllByText('RUNTIME_NOT_TESTED')[0]).toBeInTheDocument()
    expect(document.body.textContent).toContain('GGUF')
    expect(document.body.textContent).toContain('chat_completion')
    expect(document.body.textContent).not.toContain('llama.cpp 运行时检测就绪')
    expect(document.body.textContent).not.toContain('C:\\')
    expect(document.body.textContent).not.toContain('/usr/')
  })
})

describe('P3-A 版本、能力、推理测试与资源页', () => {
  it('版本页与能力页区分“仅声明”与“已核验”，能力来自真实 API', async () => {
    loginAs(P2_ADMIN)
    const declared = makeCapability()
    const verified = makeCapability({
      capability_key: 'completion',
      capability_value: { prompt_tokens: 8, completion_tokens: 16, tokens_per_second: 15.5 },
      verified: true,
      verification_ref: 'MTR-OLD1',
    })
    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/versions') {
        return jsonResponse({ items: [{ ...makeVersion(), model_ref: 'MDL-AAA', model_name: 'Qwen 测试模型' }], total: 1, limit: 200, offset: 0 })
      }
      if (path === '/models/capabilities') return jsonResponse({ items: [declared, verified], total: 2 })
      return undefined
    })
    renderP2App(['/models/versions'])
    await waitFor(() => {
      expect(screen.getByText('MDV-AAA')).toBeInTheDocument()
      expect(screen.getByText('0 / 1')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(document.body.textContent).toContain('Qwen 测试模型')
    cleanup()

    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/capabilities') return jsonResponse({ items: [declared, verified], total: 2 })
      return undefined
    })
    renderP2App(['/models/capabilities'])
    await waitFor(() => {
      expect(screen.getAllByText('仅声明').length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText('已核验').length).toBeGreaterThanOrEqual(2)
      expect(screen.getByText('MTR-OLD1')).toBeInTheDocument()
    }, LONG_WAIT)
    expect(document.body.textContent).toContain('completion（文本补全）')
    expect(document.body.textContent).not.toContain('verified 全部为 true')
  })

  it('测试记录页展示真实历史，并在 READY 实例上发起 chat_completion 请求，首 token 延迟如实未采集', async () => {
    loginAs(P2_ADMIN)
    const ready = makeInstance('READY', { instance_ref: 'MDI-RUN-1' })
    const createdRun = makeTestRun({
      test_run_ref: 'MTR-NEW1',
      latency_ms: 88,
      first_token_latency_ms: null,
      tokens_per_second: 12.5,
      prompt_tokens: 5,
      completion_tokens: 10,
      result_summary: { reply_preview: '你好，我是测试回复', finish_reason: 'stop', prompt_chars: 3 },
      instance_ref: 'MDI-RUN-1',
    })
    const { calls } = installApiMock(P2_ADMIN, ({ path, method, init }) => {
      if (path === '/models/test-runs' && method === 'GET') return jsonResponse({ items: [makeTestRun()], total: 1, limit: 200, offset: 0 })
      if (path === '/models/instances' && method === 'GET') return jsonResponse({ items: [ready], total: 1 })
      if (path === '/models/MDL-AAA/test-runs' && method === 'POST') {
        expect(bodyOf(init)).toMatchObject({
          instance_ref: 'MDI-RUN-1',
          test_type: 'chat_completion',
          prompt: '你好',
          max_tokens: 64,
          temperature: 0.2,
        })
        expect(bodyOf(init)).not.toHaveProperty('capability_key')
        return jsonResponse(createdRun, 201)
      }
      return undefined
    })
    renderP2App(['/models/test-runs'])
    await waitFor(() => {
      expect(screen.getByText('MTR-OLD1')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /发起推理测试/ })).toBeInTheDocument()
    }, LONG_WAIT)
    expect(document.body.textContent).toContain('未采集（非流式）')

    const combo = document.getElementById('instance_ref')
    expect(combo).not.toBeNull()
    fireEvent.mouseDown(combo as HTMLElement)
    await waitFor(() => expect(screen.getAllByText(/MDI-RUN-1/).length).toBeGreaterThan(0), LONG_WAIT)
    const options = screen.getAllByText(/MDI-RUN-1/)
    fireEvent.click(options[options.length - 1])
    fireEvent.change(screen.getByLabelText('测试 Prompt'), { target: { value: '你好' } })
    fireEvent.click(screen.getByRole('button', { name: /发起推理测试/ }))

    await waitFor(() => {
      expect(calls.some((call) => call.path === '/models/MDL-AAA/test-runs' && call.method === 'POST')).toBe(true)
    }, LONG_WAIT)
    await waitFor(() => {
      expect(document.body.textContent).toContain('推理测试成功 · MTR-NEW1')
      expect(document.body.textContent).toContain('未采集（非流式请求）')
      expect(document.body.textContent).toContain('你好，我是测试回复')
    }, LONG_WAIT)
  })

  it('没有 READY 实例时明确提示无法发起测试；资源页展示真实采样数值与 GPU 未采集', async () => {
    loginAs(P2_ADMIN)
    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/test-runs') return jsonResponse({ items: [], total: 0, limit: 200, offset: 0 })
      if (path === '/models/instances') return jsonResponse({ items: [], total: 0 })
      return undefined
    })
    renderP2App(['/models/test-runs'])
    await waitFor(() => {
      expect(screen.getByText('当前没有 READY 状态的模型实例，无法发起推理测试')).toBeInTheDocument()
      expect(screen.getByText('暂无模型推理测试记录；只有真实发起测试后才产生记录（失败也会如实保留错误码）。')).toBeInTheDocument()
    }, LONG_WAIT)
    cleanup()

    installApiMock(P2_ADMIN, ({ path }) => {
      if (path === '/models/instances') {
        return jsonResponse({ items: [makeInstance('READY')], total: 1 })
      }
      if (path === '/models/runtime/status') return jsonResponse(makeRuntimeStatus({ status: 'READY', available: true, version: 'b4900', executable_configured: true, executable_available: true, detail_code: null, detail: '检测到 llama-server' }))
      if (path === '/models/instances/MDI-AAA/status') {
        return jsonResponse({
          ...makeInstance('READY'),
          effective_status: 'READY',
          live_status: 'RUNNING',
          live: {
            alive: true,
            identity_matches: true,
            healthy: true,
            detail: 'healthy',
            error_code: null,
            metrics: { available: true, memory_rss_bytes: 2048, cpu_time_seconds: 1.5, gpu_available: false, gpu_memory_bytes: null, detail: 'GPU 不可用' },
            checked_at: NOW,
          },
        })
      }
      return undefined
    })
    renderP2App(['/models/resources'])
    await waitFor(() => {
      expect(screen.getByText('MDI-AAA')).toBeInTheDocument()
      expect(screen.getAllByText('2.00 KB').length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText('1.50 s').length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText('未采集（GPU 不可用）').length).toBeGreaterThanOrEqual(1)
    }, LONG_WAIT)
    expect(document.body.textContent).toContain('已实时采样 1 个')
  })
})

describe('P3-A 响应式/交互基础', () => {
  it('观察者访问模型实例页只看到状态刷新，不显示加载/停止/创建按钮', async () => {
    loginAs(OBSERVER)
    installApiMock(OBSERVER, ({ path }) => {
      if (path === '/models/instances') return jsonResponse({ items: [makeInstance('READY')], total: 1 })
      if (path === '/models') return jsonResponse({ items: [makeModel()], total: 1 })
      return undefined
    })
    renderP2App(['/models/instances'])
    await waitFor(() => expect(screen.getByText('MDI-AAA')).toBeInTheDocument(), LONG_WAIT)
    expect(screen.queryByRole('button', { name: /创建模型实例/ })).toBeNull()
    expect((screen.getByRole('button', { name: /加\s*载/ }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: /停\s*止/ }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: '健康核实' }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: '刷新状态' }) as HTMLButtonElement).disabled).toBe(false)
  })
})