import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Progress, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import {
  BUDGET_METRIC_META,
  budgetPercent,
  listBudgets,
  listCancelRequests,
  listExecutionEvents,
  listExecutionProcesses,
  type BudgetRecord,
  type CancelRequestRecord,
  type ExecutionEventRecord,
  type ExecutionProcessRecord,
} from '../services/executionControl'
import { errorMessage } from '../services/http'

export default function ExecutionControlPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const isLogs = location.pathname === '/execution/logs'
  const { selectedProjectId, project } = useProjectContext()

  const [budgets, setBudgets] = useState<BudgetRecord[]>([])
  const [budgetTotals, setBudgetTotals] = useState<{ total: number; hard_caps: Record<string, number> } | null>(null)
  const [processes, setProcesses] = useState<ExecutionProcessRecord[]>([])
  const [liveProcesses, setLiveProcesses] = useState<number | null>(null)
  const [events, setEvents] = useState<ExecutionEventRecord[]>([])
  const [cancelRequests, setCancelRequests] = useState<CancelRequestRecord[]>([])
  const [cancelTotal, setCancelTotal] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    setLoading(true)
    const nextErrors: Record<string, string> = {}
    const settle = async <T,>(key: string, promise: Promise<T>, assign: (value: T) => void) => {
      try {
        assign(await promise)
      } catch (err) {
        nextErrors[key] = errorMessage(err)
      }
    }

    if (isLogs) {
      await Promise.all([
        settle('events', listExecutionEvents({ limit: 50 }), (v) => { setEvents(Array.isArray(v.items) ? v.items : []) }),
        settle('cancelRequests', listCancelRequests({ limit: 50 }), (v) => {
          setCancelRequests(Array.isArray(v.items) ? v.items : [])
          setCancelTotal(v.total)
        }),
      ])
    } else {
      await Promise.all([
        settle('budgets', listBudgets({ project_id: selectedProjectId ?? undefined }), (v) => {
          setBudgets(Array.isArray(v.items) ? v.items : [])
          setBudgetTotals({ total: v.total, hard_caps: v.hard_caps ?? {} })
        }),
        settle('processes', listExecutionProcesses({ limit: 50 }), (v) => {
          setProcesses(Array.isArray(v.items) ? v.items : [])
          setLiveProcesses(v.live)
        }),
      ])
    }
    setErrors(nextErrors)
    setLoading(false)
  }, [isLogs, selectedProjectId])

  useEffect(() => {
    void load()
  }, [load])

  const budgetColumns: TableColumnsType<BudgetRecord> = [
    { title: '预算范围', dataIndex: 'budget_ref', render: (value: string, row) => <span><Tag>{row.level}</Tag><span className="mono">{value}</span></span> },
    { title: '作用域', dataIndex: 'scope', render: (value: string) => <span className="mono">{value}</span> },
    { title: '启用', dataIndex: 'enabled', width: 80, render: (value: boolean) => (value ? <Tag color="green">是</Tag> : <Tag>否</Tag>) },
    { title: '运行中', dataIndex: 'active_runs', width: 90 },
    {
      title: '指标使用',
      render: (_, row) => (
        <Space wrap size={[12, 4]}>
          {Object.entries(row.metrics ?? {}).map(([key, metric]) => {
            const meta = BUDGET_METRIC_META[key]
            const label = meta?.label ?? key
            const percent = budgetPercent(metric)
            return (
              <div key={key} style={{ minWidth: 150 }}>
                <div className="muted" style={{ fontSize: 12 }}>{label}：{metric.used + (metric.reserved ?? 0)}{metric.limit !== null ? ` / ${metric.limit}` : '（无上限）'}</div>
                {metric.limit !== null ? <Progress percent={percent} size="small" status={row.exhausted_at ? 'exception' : 'normal'} showInfo={false} /> : null}
              </div>
            )
          })}
        </Space>
      ),
    },
    {
      title: '状态',
      width: 150,
      render: (_, row) =>
        row.exhausted_at ? (
          <Tag color="red">已耗尽</Tag>
        ) : row.enabled ? (
          <Tag color="green">生效中</Tag>
        ) : (
          <Tag>停用</Tag>
        ),
    },
  ]

  const processColumns: TableColumnsType<ExecutionProcessRecord> = [
    { title: '进程', dataIndex: 'process_ref', render: (value: string, row) => <span><span className="mono">{value}</span><div className="muted">PID {row.pid ?? '—'} · {row.job_name ?? row.command_key ?? '—'}</div></span> },
    { title: '目标', dataIndex: 'target_ref', render: (value: string, row) => <span><Tag>{row.target_kind}</Tag><span className="mono">{value}</span></span> },
    { title: '状态', dataIndex: 'state', width: 130, render: (value: string) => <UnifiedStatusTag raw={value} /> },
    { title: '退出码', dataIndex: 'exit_code', width: 90, render: (value: number | null) => value ?? '—' },
    { title: '耗时(ms)', dataIndex: 'elapsed_ms', width: 110, render: (value: number | null) => value ?? '—' },
    { title: '终止原因', dataIndex: 'kill_reason', render: (value: string | null) => value || '—' },
  ]

  const eventColumns: TableColumnsType<ExecutionEventRecord> = [
    { title: '时间', dataIndex: 'created_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) || '—' },
    { title: '事件类型', dataIndex: 'event_type', width: 150, render: (value: string) => <Tag>{value}</Tag> },
    { title: '目标', dataIndex: 'execution_ref', render: (value: string | null, row) => <span className="mono">{value ?? row.run_ref ?? row.workflow_ref ?? '—'}</span> },
    { title: '节点', dataIndex: 'node_ref', width: 130, render: (value: string | null) => value || '—' },
    { title: '操作人', dataIndex: 'actor_name', width: 130, render: (value: string | null) => value || '—' },
    { title: '详情', dataIndex: 'detail', render: (value: Record<string, unknown>) => <span className="mono muted" style={{ fontSize: 12 }}>{JSON.stringify(value ?? {})}</span> },
  ]

  const cancelColumns: TableColumnsType<CancelRequestRecord> = [
    { title: '请求', dataIndex: 'request_ref', render: (value: string, row) => <span><span className="mono">{value}</span><div className="muted">{row.target_kind} / {row.target_ref}</div></span> },
    { title: '状态', dataIndex: 'status', width: 130, render: (value: string) => <UnifiedStatusTag raw={value} /> },
    { title: '生效', dataIndex: 'effective', width: 90, render: (value: boolean) => (value ? <Tag color="green">是</Tag> : <Tag>否</Tag>) },
    { title: '原因', dataIndex: 'reason', render: (value: string | null) => value || '—' },
    { title: '请求人 / 时间', dataIndex: 'requested_at', width: 200, render: (value: string, row) => <span>{row.actor_name ?? row.requested_by ?? '—'}<div className="muted">{value?.replace('T', ' ').slice(0, 19)}</div></span> },
  ]

  return (
    <div className="page-wrap execution-control-page" data-page-id={page?.id ?? (isLogs ? 'execution-logs' : 'execution-budgets')}>
      <PageHeader
        title={isLogs ? '执行日志' : '资源预算'}
        subtitle={
          isLogs
            ? '执行事件与取消请求留痕（真实 /api/v1/executions/events 与 /cancel-requests）'
            : 'Execution Control 三级预算台账与受监督进程（真实 /api/v1/executions/budgets 与 /processes）'
        }
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            {isLogs ? <Link to="/execution/budgets">查看资源预算与进程</Link> : <Link to="/execution/logs">查看执行日志</Link>}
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
        message="复用现有 Execution Control，不新建第二套控制链路"
        description="本页仅只读展示真实预算台账、受监督进程、执行事件与取消请求。实际取消/审批等控制动作继续在现有工作流运行页（/workflows/runtime）与工具生命周期页（/capabilities/lifecycle）中执行，后端负责权限、项目隔离、取消留痕与进程终止。"
      />

      <div className="overview-context-bar">
        <span>当前项目：<b>{project?.name ?? '全部可见项目'}</b></span>
        {Object.keys(errors).length > 0 ? (
          <span className="text-danger">部分接口失败：{Object.entries(errors).map(([k, v]) => `${k}=${v}`).join('；')}</span>
        ) : (
          <span className="muted">数据来源均为真实后端接口，失败或空值不填充演示数据。</span>
        )}
      </div>

      {isLogs ? (
        <>
          <PanelCard
            title="执行事件"
            hint={<Tag>GET /api/v1/executions/events · 最近 50 条</Tag>}
            extra={<span className="muted">返回 {errors.events ? '—' : events.length} 条</span>}
          >
            {errors.events ? (
              <PageError message={errors.events} onRetry={() => void load()} />
            ) : loading && events.length === 0 ? (
              <PageLoading label="加载执行事件…" />
            ) : events.length > 0 ? (
              <Table rowKey="event_ref" size="small" pagination={{ pageSize: 10 }} columns={eventColumns} dataSource={events} />
            ) : (
              <div className="muted">暂无执行事件记录（真实接口返回空列表）。</div>
            )}
          </PanelCard>

          <PanelCard
            title="取消请求记录"
            hint={<Tag>GET /api/v1/executions/cancel-requests · 最近 50 条</Tag>}
            extra={<span className="muted">总数 {errors.cancelRequests ? '—' : cancelTotal ?? '—'}</span>}
          >
            {errors.cancelRequests ? (
              <PageError message={errors.cancelRequests} onRetry={() => void load()} />
            ) : loading && cancelRequests.length === 0 ? (
              <PageLoading label="加载取消请求…" />
            ) : cancelRequests.length > 0 ? (
              <Table rowKey="request_ref" size="small" pagination={{ pageSize: 10 }} columns={cancelColumns} dataSource={cancelRequests} />
            ) : (
              <div className="muted">暂无取消请求记录（真实接口返回空列表）。</div>
            )}
          </PanelCard>
        </>
      ) : (
        <>
          <PanelCard
            title="预算台账"
            hint={<Tag>项目作用域：{project?.name ?? '全部可见项目'}</Tag>}
            extra={<span className="muted">台账 {errors.budgets ? '—' : budgetTotals?.total ?? '—'} 条</span>}
          >
            {errors.budgets ? (
              <PageError message={errors.budgets} onRetry={() => void load()} />
            ) : loading && budgets.length === 0 ? (
              <PageLoading label="加载预算台账…" />
            ) : budgets.length > 0 ? (
              <Table rowKey="budget_ref" size="small" pagination={{ pageSize: 8 }} columns={budgetColumns} dataSource={budgets} />
            ) : (
              <div className="muted">暂无预算台账记录（真实接口返回空列表）。</div>
            )}
            {budgetTotals?.hard_caps && Object.keys(budgetTotals.hard_caps).length > 0 ? (
              <div className="muted" style={{ marginTop: 10 }}>
                后端硬上限：{Object.entries(budgetTotals.hard_caps).map(([k, v]) => `${BUDGET_METRIC_META[k]?.label ?? k}=${v}`).join(' / ')}
              </div>
            ) : null}
          </PanelCard>

          <PanelCard
            title="受监督执行进程"
            hint={<Tag>GET /api/v1/executions/processes · 最近 50 条</Tag>}
            extra={<span className="muted">存活进程 {errors.processes ? '—' : liveProcesses ?? '—'} 个</span>}
          >
            {errors.processes ? (
              <PageError message={errors.processes} onRetry={() => void load()} />
            ) : loading && processes.length === 0 ? (
              <PageLoading label="加载执行进程…" />
            ) : processes.length > 0 ? (
              <Table rowKey="process_ref" size="small" pagination={{ pageSize: 8 }} columns={processColumns} dataSource={processes} />
            ) : (
              <div className="muted">暂无受监督执行进程记录（真实接口返回空列表）。</div>
            )}
          </PanelCard>

          <PanelCard title="执行控制操作入口" hint={<Tag>现有真实控制能力</Tag>}>
            <Space wrap>
              <Link to="/workflows/runtime">工作流运行与取消（含 Execution Control 真实动作）</Link>
              <Link to="/capabilities/lifecycle">工具生命周期（工具运行取消与记录）</Link>
              <Link to="/execution/logs">查看执行事件与取消请求留痕</Link>
            </Space>
          </PanelCard>
        </>
      )}
    </div>
  )
}