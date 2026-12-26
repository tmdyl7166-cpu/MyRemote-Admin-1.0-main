import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import { listTasks } from '../services/tasks'
import { getQueueSummary, listWorkers, type QueueSummary, type WorkerListResponse } from '../services/taskQueue'
import { listExecutionNodes, type ExecutionNodeListResponse } from '../services/executionNodes'
import { listBudgets } from '../services/executionControl'
import { listEvidence } from '../services/evidence'
import { listReports } from '../services/reports'
import { errorMessage } from '../services/http'
import type { ApiEvidence, ApiReport, ApiTask } from '../types/api'

interface ExecutionOverviewData {
  tasks: ApiTask[]
  queue: QueueSummary | null
  workers: WorkerListResponse | null
  nodes: ExecutionNodeListResponse | null
  evidence: ApiEvidence[]
  reports: ApiReport[]
  budgetsTotal: number | null
  exhaustedBudgets: number | null
}

const EMPTY: ExecutionOverviewData = {
  tasks: [],
  queue: null,
  workers: null,
  nodes: null,
  evidence: [],
  reports: [],
  budgetsTotal: null,
  exhaustedBudgets: null,
}

export default function ExecutionOverviewPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { selectedCampaignId, selectedProjectId, project } = useProjectContext()
  const [data, setData] = useState<ExecutionOverviewData>(EMPTY)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    const nextErrors: Record<string, string> = {}
    const next: ExecutionOverviewData = { ...EMPTY, tasks: [], evidence: [], reports: [] }
    const settle = async <T,>(key: string, promise: Promise<T>, assign: (value: T) => void) => {
      try {
        assign(await promise)
      } catch (err) {
        nextErrors[key] = errorMessage(err)
      }
    }
    await Promise.all([
      settle('tasks', listTasks({ campaign_id: selectedCampaignId ?? undefined }), (v) => { next.tasks = Array.isArray(v) ? v : [] }),
      settle('queue', getQueueSummary(), (v) => { next.queue = v }),
      settle('workers', listWorkers({ limit: 50 }), (v) => { next.workers = v }),
      settle('nodes', listExecutionNodes({ limit: 50 }), (v) => { next.nodes = v }),
      settle('evidence', listEvidence({ campaign_id: selectedCampaignId ?? undefined, limit: 50 }), (v) => { next.evidence = Array.isArray(v) ? v : [] }),
      settle('reports', listReports({ project_id: selectedProjectId ?? undefined, limit: 50 }), (v) => { next.reports = Array.isArray(v) ? v : [] }),
      settle('budgets', listBudgets({ project_id: selectedProjectId ?? undefined }), (v) => {
        next.budgetsTotal = v.total
        next.exhaustedBudgets = v.items.filter((item) => Boolean(item.exhausted_at)).length
      }),
    ])
    setData(next)
    setErrors(nextErrors)
    setLoading(false)
  }, [selectedCampaignId, selectedProjectId])

  useEffect(() => {
    void load()
  }, [load])

  const workerOnline = data.workers ? data.workers.items.filter((item) => item.status === 'online').length : null
  const nodeOnline = data.nodes ? data.nodes.items.filter((item) => item.status === 'online').length : null
  const failedJobs = data.queue?.by_status?.FAILED ?? 0
  const deadLetterJobs = data.queue?.by_status?.DEAD_LETTER ?? 0
  const cancelledJobs = data.queue?.by_status?.CANCELLED ?? 0

  const taskColumns: TableColumnsType<ApiTask> = [
    { title: '任务', dataIndex: 'name', render: (value: string, row) => <Link to="/execution/tasks">{value} <span className="mono muted">{row.task_id}</span></Link> },
    { title: '状态', dataIndex: 'status', width: 150, render: (value: string) => <UnifiedStatusTag raw={value} /> },
    { title: '工具', dataIndex: 'tool_name', width: 160, render: (value: string | null) => value || '—' },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) || '—' },
  ]

  const subRoutes = [
    ['/execution/tasks', '任务管理'],
    ['/execution/queue', '任务队列'],
    ['/execution/workers', 'Worker 管理'],
    ['/execution/nodes', '执行节点'],
    ['/execution/environments', '执行环境'],
    ['/execution/budgets', '资源预算 / 执行控制'],
    ['/execution/logs', '执行日志'],
    ['/execution/results', '结果管理'],
    ['/execution/evidence', '证据中心'],
    ['/execution/reports', '报告中心'],
    ['/execution/retry', '失败重试'],
    ['/execution/approvals', '执行审批'],
    ['/execution/sandbox', '沙箱管理'],
  ] as const

  return (
    <div className="page-wrap execution-overview-page" data-page-id={page?.id ?? 'execution-overview'}>
      <PageHeader
        title="执行总览"
        subtitle="执行与实验环境 · 整合现有 Task Queue、Worker、Execution Control、执行节点、审批、Evidence 与 Reports"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新真实数据
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="不新建第二套任务调度或执行控制系统"
        description="本页仅聚合现有真实接口数据，所有执行、取消、重试与审批操作仍由既有任务、队列、Worker、Execution Control 与策略页面完成，并受原 RBAC、项目隔离与审批策略约束。"
      />

      {Object.keys(errors).length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="部分执行数据加载失败"
          description={Object.entries(errors).map(([k, v]) => `${k}：${v}`).join('；')}
        />
      ) : null}

      <div className="overview-context-bar">
        <span>当前项目：<b>{project?.name ?? '全部可见项目'}</b></span>
        {selectedCampaignId ? <span className="mono muted">campaign_id：{selectedCampaignId}</span> : null}
        <span className="muted">加载中失败的指标显示为“—”，不使用演示数据替代。</span>
      </div>

      <div className="stat-grid p2-stat-grid">
        <StatCard
          title="任务总数"
          value={errors.tasks ? '—' : data.tasks.length}
          color="#2563eb"
          foot={errors.tasks ? `加载失败：${errors.tasks}` : 'GET /api/v1/tasks（按当前项目作用域）'}
        />
        <StatCard
          title="队列等待 / 总数"
          value={errors.queue ? '—' : `${data.queue?.waiting ?? 0} / ${data.queue?.total ?? 0}`}
          color="#f59e0b"
          foot={errors.queue ? `加载失败：${errors.queue}` : `失败 ${failedJobs} · 死信 ${deadLetterJobs} · 取消 ${cancelledJobs}`}
        />
        <StatCard
          title="在线 Worker"
          value={errors.workers ? '—' : workerOnline ?? '—'}
          color="#10b981"
          foot={errors.workers ? `加载失败：${errors.workers}` : `Worker 总数 ${data.workers?.total ?? '—'}`}
        />
        <StatCard
          title="在线执行节点"
          value={errors.nodes ? '—' : nodeOnline ?? '—'}
          color="#06b6d4"
          foot={errors.nodes ? `加载失败：${errors.nodes}` : `节点总数 ${data.nodes?.total ?? '—'}`}
        />
        <StatCard
          title="证据 / 报告"
          value={errors.evidence || errors.reports ? '—' : `${data.evidence.length} / ${data.reports.length}`}
          color="#8b5cf6"
          foot={errors.evidence || errors.reports ? `加载失败：${errors.evidence ?? errors.reports}` : '真实 GET /evidence 与 /reports（最多各 50 条）'}
        />
        <StatCard
          title="预算台账"
          value={errors.budgets ? '—' : data.budgetsTotal ?? '—'}
          color="#ef4444"
          foot={errors.budgets ? `加载失败：${errors.budgets}` : `已耗尽预算 ${data.exhaustedBudgets ?? 0} 条`}
        />
      </div>

      <div className="two-col">
        <PanelCard title="执行子域入口" hint={<Tag>统一导航归属</Tag>}>
          <div className="entry-link-grid compact-grid">
            {subRoutes.map(([to, label]) => {
              const cap = findPageCapability(to)
              return (
                <Link key={to} to={to} className="entry-link-card">
                  <b>{label}</b>
                  <span className="entry-link-foot">
                    {cap ? <FeatureStatusTag status={cap.featureStatus} compact /> : null}
                    {cap?.featureStatus === 'PLANNED' ? <span className="muted">后续阶段实现</span> : <span className="muted">进入页面</span>}
                  </span>
                </Link>
              )
            })}
          </div>
        </PanelCard>

        <PanelCard title="运行状态摘要（真实数据）" hint={<Tag>只读聚合</Tag>}>
          {loading && !data.queue && !data.tasks.length ? (
            <PageLoading label="加载执行摘要…" />
          ) : (
            <ul className="p2-list">
              <li>队列：等待 <b>{errors.queue ? '—' : data.queue?.waiting ?? '—'}</b>，过期租约 <b>{errors.queue ? '—' : data.queue?.expired_leases ?? '—'}</b>，取消请求 <b>{errors.queue ? '—' : data.queue?.cancel_requested ?? '—'}</b>。</li>
              <li>Worker：总数 <b>{errors.workers ? '—' : data.workers?.total ?? '—'}</b>，状态分布 <b>{errors.workers ? '—' : Object.entries(data.workers?.summary.by_status ?? {}).map(([k, v]) => `${k}=${v}`).join(' / ') || '—'}</b>。</li>
              <li>执行节点：总数 <b>{errors.nodes ? '—' : data.nodes?.total ?? '—'}</b>，状态分布 <b>{errors.nodes ? '—' : Object.entries(data.nodes?.summary.by_status ?? {}).map(([k, v]) => `${k}=${v}`).join(' / ') || '—'}</b>。</li>
              <li>证据列表返回 <b>{errors.evidence ? '—' : data.evidence.length}</b> 条；报告列表返回 <b>{errors.reports ? '—' : data.reports.length}</b> 条（上限 50，不代表全量）。</li>
              <li>预算台账 <b>{errors.budgets ? '—' : data.budgetsTotal ?? '—'}</b> 条，已耗尽 <b>{errors.budgets ? '—' : data.exhaustedBudgets ?? '—'}</b> 条。</li>
            </ul>
          )}
          <Space wrap style={{ marginTop: 12 }}>
            <Button type="link" style={{ paddingLeft: 0 }} onClick={() => void load()}>重新读取真实数据</Button>
            <Link to="/system/projects">当前项目：{project?.name ?? '未选择'}</Link>
          </Space>
        </PanelCard>
      </div>

      <PanelCard title="最近任务（真实）" hint={<Tag>GET /api/v1/tasks</Tag>} extra={<Link to="/execution/tasks">打开任务管理</Link>}>
        {errors.tasks ? (
          <PageError message={errors.tasks} onRetry={() => void load()} />
        ) : data.tasks.length ? (
          <Table rowKey="id" size="small" pagination={false} columns={taskColumns} dataSource={data.tasks.slice(0, 6)} />
        ) : loading ? (
          <PageLoading label="加载任务…" />
        ) : (
          <div className="muted">当前项目作用域下暂无任务记录（真实接口返回空列表）。</div>
        )}
      </PanelCard>
    </div>
  )
}