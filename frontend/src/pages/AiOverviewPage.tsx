import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, Typography, type TableColumnsType } from 'antd'
import {
  ApiOutlined,
  AppstoreOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  ReloadOutlined,
  RobotOutlined,
  ThunderboltOutlined,
  ToolOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import { useAuth, isAdminUser } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import { useProjectContext } from '../contexts/ProjectContext'
import { findModuleById } from '../config/navigation'
import { findPageCapability } from '../config/pageCapabilities'
import { mapBackendStatus } from '../config/status'
import { listTools } from '../services/tools'
import { listCapabilities, getCapabilityInventory } from '../services/capabilities'
import { listWorkflows, listWorkflowRuns, type WorkflowRun, type WorkflowDefinition } from '../services/workflowEngine'
import { listTasks } from '../services/tasks'
import { getQueueSummary, listWorkers, type QueueSummary, type Worker, type WorkerListResponse } from '../services/taskQueue'
import { listEvents } from '../services/events'
import { getAdminDashboard, getAdminSystem } from '../services/admin'
import { errorMessage } from '../services/http'
import { formatDateTime } from '../utils/project'
import type { AdminDashboard, AdminSystemOverview, ApiTask, ApiTaskEvent, CapabilityCatalogItem, CapabilityInventory } from '../types/api'

type OverviewSection = 'platform' | 'runtime' | 'workers' | 'executions' | 'resources' | 'issues'

const SECTION_META: Record<OverviewSection, { title: string; subtitle: string }> = {
  platform: { title: '平台总览', subtitle: 'Local AI Development & Research Platform 真实运行概况与模块接入状态' },
  runtime: { title: '运行状态', subtitle: '后端健康、数据库、用户与系统聚合真实状态' },
  workers: { title: 'Worker 状态', subtitle: '任务队列汇总与 Worker 在线状态（真实接口）' },
  executions: { title: '最近执行', subtitle: '最近任务、事件与工作流运行记录' },
  resources: { title: '资源状态', subtitle: '宿主机与推理资源监测入口（后端指标尚未接入）' },
  issues: { title: '异常与待办', subtitle: '待审批任务、失败运行与异常事件' },
}

function sectionFromPath(pathname: string): OverviewSection {
  if (pathname.includes('/runtime')) return 'runtime'
  if (pathname.includes('/workers')) return 'workers'
  if (pathname.includes('/executions')) return 'executions'
  if (pathname.includes('/resources')) return 'resources'
  if (pathname.includes('/issues')) return 'issues'
  return 'platform'
}

interface OverviewData {
  adminSystem?: AdminSystemOverview
  adminDashboard?: AdminDashboard
  tools?: unknown[]
  capabilities?: CapabilityCatalogItem[]
  inventory?: CapabilityInventory
  workflows?: { total: number; items: WorkflowDefinition[] }
  workflowRuns?: { total: number; items: WorkflowRun[] }
  tasks?: ApiTask[]
  queue?: QueueSummary
  workers?: WorkerListResponse
  events?: ApiTaskEvent[]
}

const STATUS_LABEL_FALLBACK: Record<OverviewSection, string> = {
  platform: '平台运行概况基于现有真实 API；模型 / Provider / Agent / 知识库 / 资源指标接口尚未接入时明确显示“尚未接入”。',
  runtime: '后端健康检查与管理聚合 API 来自真实后端；非管理员无权访问的接口显示真实无权限错误。',
  workers: '队列和 Worker 数据来自既有 Task Queue / Worker API，不建立第二套调度。',
  executions: '最近执行数据来自既有任务、事件与工作流 API。',
  resources: '系统资源监测 API 尚未接入（规划于 P10），本页不显示任何虚构的 CPU / 内存 / 显存数字。',
  issues: '待办与异常从真实任务和工作流运行状态中聚合，不生成演示告警。',
}

export default function AiOverviewPage() {
  const location = useLocation()
  const section = sectionFromPath(location.pathname)
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)
  const { state: backend, refresh: refreshBackend, checking: backendChecking } = useBackend()
  const { selectedProjectId, selectedCampaignId, project, refresh: refreshProjects } = useProjectContext()
  const page = findPageCapability(location.pathname)
  const meta = SECTION_META[section]

  const [data, setData] = useState<OverviewData>({})
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const requestSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = requestSeq.current + 1
    requestSeq.current = seq
    setLoading(true)
    const next: OverviewData = {}
    const nextErrors: Record<string, string> = {}
    const campaignId = selectedCampaignId ?? undefined

    const settle = async (key: string, task: Promise<unknown>, assign: (value: unknown) => void) => {
      try {
        const value = await task
        if (requestSeq.current !== seq) return
        assign(value)
      } catch (err) {
        if (requestSeq.current !== seq) return
        nextErrors[key] = errorMessage(err)
      }
    }

    const tasks: Array<Promise<void>> = [
      settle('tools', listTools(), (v) => { next.tools = v as unknown[] }),
      settle('capabilities', listCapabilities(), (v) => { next.capabilities = v as CapabilityCatalogItem[] }),
      settle('inventory', getCapabilityInventory(), (v) => { next.inventory = v as CapabilityInventory }),
      settle('workflows', listWorkflows({ limit: 100 }), (v) => { next.workflows = v as { total: number; items: WorkflowDefinition[] } }),
      settle('workflowRuns', listWorkflowRuns({ limit: 10 }), (v) => { next.workflowRuns = v as { total: number; items: WorkflowRun[] } }),
      settle('tasks', listTasks({ campaign_id: campaignId }), (v) => { next.tasks = v as ApiTask[] }),
      settle('queue', getQueueSummary(), (v) => { next.queue = v as QueueSummary }),
      settle('workers', listWorkers({ limit: 10 }), (v) => { next.workers = v as WorkerListResponse }),
      settle('events', listEvents({ campaign_id: campaignId, limit: 10 }), (v) => { next.events = v as ApiTaskEvent[] }),
    ]

    if (admin) {
      tasks.push(
        settle('adminSystem', getAdminSystem(), (v) => { next.adminSystem = v as AdminSystemOverview }),
        settle('adminDashboard', getAdminDashboard(), (v) => { next.adminDashboard = v as AdminDashboard }),
      )
    }

    await Promise.all(tasks)
    if (requestSeq.current !== seq) return
    setData(next)
    setErrors(nextErrors)
    setLoading(false)
  }, [admin, selectedCampaignId])

  useEffect(() => {
    void load()
    return () => {
      requestSeq.current += 1
    }
  }, [load, selectedProjectId])

  const tools = data.tools ?? []
  const inventory = data.inventory
  const tasks = data.tasks ?? []
  const runningTaskCount = tasks.filter((t) => mapBackendStatus(t.status) === 'RUNNING').length
  const pendingApprovalCount = tasks.filter((t) => ['submitted', 'pending', 'pending_approval'].includes(String(t.status).toLowerCase())).length
  const failedTaskCount = tasks.filter((t) => mapBackendStatus(t.status) === 'FAILED').length
  const workerSummary = data.workers?.summary ?? data.queue?.workers
  const onlineWorkers = workerSummary?.by_status?.online ?? 0
  const totalWorkers = data.workers?.total ?? workerSummary?.total ?? data.queue?.workers_total

  const realText = (loaded: boolean, hasError: boolean, value: number | string) => {
    if (hasError) return '—'
    if (!loaded || loading) return '—'
    return value
  }

  const recentEvents = data.events ?? []
  const recentRuns = data.workflowRuns?.items ?? []

  const eventColumns: TableColumnsType<ApiTaskEvent> = [
    { title: '时间', dataIndex: 'created_at', width: 170, render: (v: string | null) => formatDateTime(v) },
    { title: '事件类型', dataIndex: 'event_type', width: 170, render: (v: string | null) => v || '—' },
    { title: '任务', dataIndex: 'task_id', render: (v: string | null) => (v ? <span className="mono">{v}</span> : '—') },
    { title: '状态', dataIndex: 'status', width: 140, render: (v: string | null) => (v ? <UnifiedStatusTag raw={v} /> : '—') },
    { title: '信息', dataIndex: 'message', render: (v: string | null) => v || '—' },
  ]

  const taskColumns: TableColumnsType<ApiTask> = [
    { title: '任务', dataIndex: 'task_id', render: (v: string, row) => <Link to="/execution/tasks">{v} · {row.name}</Link> },
    { title: '项目', dataIndex: 'campaign_name', render: (v: string | null, row) => v || row.campaign_code || row.campaign_id || '—' },
    { title: '状态', dataIndex: 'status', width: 150, render: (v: string) => <UnifiedStatusTag raw={v} /> },
    { title: '更新时间', dataIndex: 'updated_at', width: 170, render: (v: string | null) => formatDateTime(v) },
  ]

  const workerColumns: TableColumnsType<Worker> = [
    { title: 'Worker', dataIndex: 'name', render: (v: string, row) => <span>{v} <span className="mono muted">{row.worker_ref}</span></span> },
    { title: '状态', dataIndex: 'status', width: 160, render: (v: string) => <UnifiedStatusTag raw={v} /> },
    { title: '运行中', dataIndex: 'running_tasks', width: 100 },
    { title: '可用槽位', dataIndex: 'available_slots', width: 110 },
    { title: '最近心跳', dataIndex: 'last_heartbeat_at', width: 170, render: (v: string | null) => formatDateTime(v) },
  ]

  const errorEntries = Object.entries(errors)
  const moduleStatusRows = useMemo(
    () =>
      ['ai-overview', 'models', 'providers', 'agents', 'workflows', 'capabilities', 'knowledge', 'ai-workbench', 'research', 'execution', 'evaluations', 'system'].map(
        (id) => findModuleById(id),
      ),
    [],
  )

  const badgeForMissing = <Tag color="gold">尚未接入</Tag>

  return (
    <div className="page-wrap ai-overview-page" data-section={section}>
      <PageHeader
        title={meta.title}
        subtitle={`${findModuleById('ai-overview')?.label ?? 'AI 系统总览'} · ${meta.subtitle}`}
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => { void refreshBackend(); void refreshProjects(); void load() }}>
              刷新真实状态
            </Button>
          </Space>
        }
      />

      <div className="overview-context-bar">
        <span>
          当前项目上下文：<b>{project ? `${project.name}（${project.campaign_id}）` : '全部可见项目'}</b>
        </span>
        <span className="muted">项目列表来自真实 GET /api/v1/projects；切换顶部项目选择器会刷新受项目作用域影响的统计。</span>
      </div>

      {errorEntries.length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="部分真实接口请求失败（不使用演示数据替代）"
          description={
            <div className="overview-error-list">
              {errorEntries.map(([key, msg]) => (
                <div key={key}>
                  <span className="mono">{key}</span>：{msg}
                </div>
              ))}
            </div>
          }
        />
      ) : null}

      {section === 'resources' ? (
        <PanelCard title="系统资源状态" hint={<Tag color="gold">P10 规划</Tag>}>
          <Alert
            type="warning"
            showIcon
            message="尚未接入系统资源监测 API"
            description="宿主机 CPU / 内存 / 磁盘与 GPU 显存占用需要后端观测指标接口（规划于 P10）。当前阶段不采样浏览器本机数据、不生成随机数字，也不伪造资源占用。"
          />
          <div style={{ marginTop: 16 }}>
            <PageEmpty description="尚未接入 · 系统资源指标接口（GET /api/v1/observability/resources）" />
          </div>
        </PanelCard>
      ) : null}

      {loading && !data.tools && !data.tasks && !data.queue ? <PageLoading label="正在加载平台真实运行数据…" /> : null}

      {section === 'platform' || section === 'runtime' ? (
        <>
          <div className="stat-grid p2-stat-grid">
            <StatCard
              title="本地模型数量"
              value={badgeForMissing}
              icon={<AppstoreOutlined />}
              color="#8b5cf6"
              foot="P3 · GET /api/v1/models 尚未接入"
            />
            <StatCard
              title="已配置 Provider 数量"
              value={badgeForMissing}
              icon={<ApiOutlined />}
              color="#06b6d4"
              foot="P4 · GET /api/v1/providers 尚未接入"
            />
            <StatCard
              title="Agent 数量"
              value={badgeForMissing}
              icon={<RobotOutlined />}
              color="#f59e0b"
              foot="P5 · GET /api/v1/agents 尚未接入"
            />
            <StatCard
              title="知识库数量"
              value={badgeForMissing}
              icon={<DatabaseOutlined />}
              color="#10b981"
              foot="P6 · GET /api/v1/knowledge-bases 尚未接入"
            />
            <StatCard
              title="工具与能力"
              value={
                errors.tools && errors.inventory
                  ? '—'
                  : `${realText(data.tools !== undefined, Boolean(errors.tools), tools.length)} 工具 / ${realText(inventory !== undefined, Boolean(errors.inventory), inventory?.available ?? '尚未接入')} 可用能力`
              }
              icon={<ToolOutlined />}
              color="#2563eb"
              foot={
                errors.tools || errors.inventory
                  ? `接口错误：${errors.tools ?? errors.inventory}`
                  : `能力总数 ${inventory?.total ?? '—'} · 规划 ${inventory?.planned ?? '—'}`
              }
            />
            <StatCard
              title="工作流数量"
              value={realText(data.workflows !== undefined, Boolean(errors.workflows), data.workflows?.total ?? '—')}
              icon={<ThunderboltOutlined />}
              color="#ec4899"
              foot={errors.workflows ? `GET /workflows 失败：${errors.workflows}` : '来自真实 GET /api/v1/workflows'}
            />
            <StatCard
              title="正在执行的任务"
              value={realText(data.tasks !== undefined, Boolean(errors.tasks), runningTaskCount)}
              icon={<ExperimentOutlined />}
              color="#14b8a6"
              foot={errors.tasks ? `GET /tasks 失败：${errors.tasks}` : `待审批 ${pendingApprovalCount} · 失败 ${failedTaskCount}`}
            />
            <StatCard
              title="Worker 状态"
              value={
                errors.queue && errors.workers
                  ? '—'
                  : `${realText(data.workers !== undefined, Boolean(errors.workers), onlineWorkers)} 在线 / ${realText(totalWorkers !== undefined, Boolean(errors.queue && errors.workers), totalWorkers ?? 0)}`
              }
              icon={<ApiOutlined />}
              color="#0ea5e9"
              foot={
                workerSummary
                  ? `队列等待 ${data.queue?.waiting ?? '—'} · 运行任务 ${workerSummary.running_tasks ?? '—'}`
                  : errors.queue ?? errors.workers ?? '来自真实任务队列 API'
              }
            />
            <StatCard
              title="系统资源状态"
              value={badgeForMissing}
              icon={<DatabaseOutlined />}
              color="#f97316"
              foot="P10 · 观测指标接口尚未接入"
            />
          </div>

          <div className="two-col">
            <PanelCard
              title="平台运行状态"
              hint={<Tag color={backend.connected ? 'green' : 'red'}>{backend.connected ? 'READY' : 'FAILED'}</Tag>}
              extra={
                <Button size="small" loading={backendChecking} onClick={() => void refreshBackend()}>
                  刷新健康检查
                </Button>
              }
            >
              <div className="kv-grid">
                <div>
                  <span className="muted">后端连接</span>
                  <div>
                    <UnifiedStatusTag status={backend.connected ? 'READY' : 'FAILED'} />
                  </div>
                </div>
                <div>
                  <span className="muted">健康检查时间</span>
                  <div>{backend.checkedAt || '—'}</div>
                </div>
                <div>
                  <span className="muted">数据库</span>
                  <div>{backend.database ?? '—'}</div>
                </div>
                <div>
                  <span className="muted">后端消息</span>
                  <div>{backend.message}</div>
                </div>
                {admin ? (
                  <>
                    <div>
                      <span className="muted">用户总数 / 管理员 / 观察者</span>
                      <div>
                        {data.adminSystem
                          ? `${data.adminSystem.users.total} / ${data.adminSystem.users.admins} / ${data.adminSystem.users.observers}`
                          : errors.adminSystem ? `加载失败：${errors.adminSystem}` : '—'}
                      </div>
                    </div>
                    <div>
                      <span className="muted">Schema 版本</span>
                      <div className="mono">{data.adminSystem?.schema_revision_note ?? (errors.adminSystem ? '—' : '—')}</div>
                    </div>
                    <div>
                      <span className="muted">项目总数（Admin 聚合）</span>
                      <div>{data.adminDashboard ? data.adminDashboard.projects.total : errors.adminDashboard ? '—' : '—'}</div>
                    </div>
                    <div>
                      <span className="muted">Worker 模式</span>
                      <div>{data.adminDashboard?.system.worker_mode ?? '—'}</div>
                    </div>
                  </>
                ) : null}
              </div>
              {!admin ? (
                <Alert
                  style={{ marginTop: 12 }}
                  type="info"
                  showIcon
                  message="管理聚合接口仅管理员可见"
                  description="当前账号为非管理员，/admin/system 与 /admin/dashboard 的管理员统计不会显示；系统将按现有 RBAC 与项目权限返回可见数据。"
                />
              ) : null}
            </PanelCard>

            <PanelCard title="模块接入状态" hint={<Tag>12 个一级模块</Tag>}>
              <div className="module-readiness-list">
                {moduleStatusRows.map((mod) =>
                  mod ? (
                    <div className="module-readiness-row" key={mod.id}>
                      <span className="mono">{mod.code}</span>
                      <Link to={mod.route}>{mod.label}</Link>
                      <FeatureStatusTag status={mod.feature_status} compact />
                    </div>
                  ) : null,
                )}
              </div>
            </PanelCard>
          </div>
        </>
      ) : null}

      {section === 'runtime' ? (
        <PanelCard title="运行说明">
          <Typography.Paragraph>{STATUS_LABEL_FALLBACK.runtime}</Typography.Paragraph>
          <PageError
            title="管理聚合接口状态"
            message={
              admin
                ? errors.adminSystem ?? errors.adminDashboard ?? '管理员聚合接口读取正常（见上方真实字段）。'
                : '非管理员账号不请求管理聚合接口。'
            }
            onRetry={() => void load()}
          />
        </PanelCard>
      ) : null}

      {section === 'workers' || section === 'platform' ? (
        <PanelCard
          title="队列与 Worker 真实状态"
          hint={<Tag>{data.queue?.generated_at ? `生成于 ${formatDateTime(data.queue.generated_at)}` : '真实接口'}</Tag>}
          extra={<Link to="/execution/workers">进入 Worker 管理</Link>}
        >
          {errors.queue && errors.workers ? (
            <PageError message={errors.queue ?? errors.workers ?? '队列与 Worker 接口加载失败'} onRetry={() => void load()} />
          ) : (
            <>
              <div className="kv-grid" style={{ marginBottom: 16 }}>
                <div><span className="muted">队列总数</span><div>{data.queue ? data.queue.total : '—'}</div></div>
                <div><span className="muted">等待中</span><div>{data.queue ? data.queue.waiting : '—'}</div></div>
                <div><span className="muted">租约过期</span><div>{data.queue ? data.queue.expired_leases : '—'}</div></div>
                <div><span className="muted">取消请求</span><div>{data.queue ? data.queue.cancel_requested : '—'}</div></div>
              </div>
              {data.workers?.items?.length ? (
                <Table rowKey="worker_ref" size="small" pagination={false} columns={workerColumns} dataSource={data.workers.items} />
              ) : (
                <PageEmpty description={errors.workers ?? '暂无真实 Worker 记录'} />
              )}
            </>
          )}
        </PanelCard>
      ) : null}

      {section === 'executions' || section === 'platform' ? (
        <div className="two-col">
          <PanelCard
            title="最近执行记录"
            hint={<Tag>GET /events</Tag>}
            extra={<Link to="/execution/tasks">查看任务管理</Link>}
          >
            {errors.events ? (
              <PageError message={errors.events} onRetry={() => void load()} />
            ) : recentEvents.length ? (
              <Table rowKey="event_id" size="small" pagination={false} columns={eventColumns} dataSource={recentEvents} />
            ) : (
              <PageEmpty description={loading ? '加载中…' : '暂无真实执行事件'} />
            )}
          </PanelCard>

          <PanelCard title="工作流运行与任务" hint={<Tag>GET /workflows/runs · /tasks</Tag>} extra={<Link to="/workflows">进入工作流中心</Link>}>
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div><span className="muted">工作流运行总数</span><div>{data.workflowRuns?.total ?? '—'}</div></div>
              <div><span className="muted">任务总数（当前项目范围）</span><div>{data.tasks ? data.tasks.length : '—'}</div></div>
            </div>
            {recentRuns.length ? (
              <Table
                rowKey="run_ref"
                size="small"
                pagination={false}
                dataSource={recentRuns.slice(0, 5)}
                columns={[
                  { title: '运行', dataIndex: 'run_ref', render: (v: string) => <span className="mono">{v}</span> },
                  { title: '状态', dataIndex: 'status', render: (v: string) => <UnifiedStatusTag raw={v} /> },
                  { title: '创建时间', dataIndex: 'created_at', render: (v: string) => formatDateTime(v) },
                ]}
              />
            ) : (
              <PageEmpty description={errors.workflowRuns ?? '暂无真实工作流运行记录'} />
            )}
          </PanelCard>
        </div>
      ) : null}

      {section === 'executions' ? (
        <PanelCard title="任务明细（当前项目范围）" hint={<Tag>{project ? project.campaign_id : '全部可见项目'}</Tag>}>
          {errors.tasks ? (
            <PageError message={errors.tasks} onRetry={() => void load()} />
          ) : tasks.length ? (
            <Table rowKey="id" size="small" pagination={{ pageSize: 8 }} columns={taskColumns} dataSource={tasks} />
          ) : (
            <PageEmpty description={loading ? '加载中…' : '当前项目范围内暂无真实任务'} />
          )}
        </PanelCard>
      ) : null}

      {section === 'issues' || section === 'platform' ? (
        <PanelCard
          title="异常与待处理事项"
          hint={<Tag>{pendingApprovalCount + failedTaskCount > 0 ? `${pendingApprovalCount + failedTaskCount} 项待处理` : '真实状态'}</Tag>}
        >
          {errors.tasks && errors.workflowRuns ? (
            <PageError message={errors.tasks ?? errors.workflowRuns ?? '待办数据加载失败'} onRetry={() => void load()} />
          ) : (
            <div className="issue-list">
              <div className="issue-row">
                <span>待审批任务</span>
                <b>{data.tasks ? pendingApprovalCount : '—'}</b>
                <Link to="/execution/approvals">去执行审批</Link>
              </div>
              <div className="issue-row">
                <span>失败任务</span>
                <b>{data.tasks ? failedTaskCount : '—'}</b>
                <Link to="/execution/tasks">查看任务</Link>
              </div>
              <div className="issue-row">
                <span>失败或超时工作流运行</span>
                <b>{data.workflowRuns ? recentRuns.filter((run) => ['FAILED', 'TIMEOUT', 'PARTIAL'].includes(String(run.status))).length : '—'}</b>
                <Link to="/workflows/failures">查看失败记录</Link>
              </div>
              <div className="issue-row">
                <span>系统资源告警</span>
                <b>{badgeForMissing}</b>
                <span className="muted">P10 观测指标尚未接入</span>
              </div>
            </div>
          )}
        </PanelCard>
      ) : null}

      {section === 'platform' ? (
        <PanelCard title="兼容入口与页面说明" hint={<Tag>P2 信息架构</Tag>}>
          <Space wrap>
            <Link to="/ai-overview/workspace-overview">旧版工作区总览（兼容保留）</Link>
            <Link to="/ai-overview/project-dashboard">旧版项目运营仪表盘（兼容保留）</Link>
            <Link to="/system/developer-center">Developer Center</Link>
            <Link to="/research">专业研究能力</Link>
          </Space>
          <Typography.Paragraph className="muted" style={{ marginTop: 12, marginBottom: 0 }}>
            {STATUS_LABEL_FALLBACK.platform} 所有数值均来自页面实际请求；失败时显示错误或“—”，不使用演示数据。
          </Typography.Paragraph>
        </PanelCard>
      ) : null}
    </div>
  )
}