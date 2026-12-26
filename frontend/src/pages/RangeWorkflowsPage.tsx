import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Timeline,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  BranchesOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  StopOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import DataSourceTag from '../components/DataSourceTag'
import { errorMessage } from '../services/http'
import { useAuth } from '../contexts/AuthContext'
import { listProjects } from '../services/projects'
import { listEnvironments } from '../services/environments'
import type { ApiEnvironment, ApiProject } from '../types/api'
import { formatDateTime } from '../utils/project'
import {
  CANCELLABLE_RUN_STATUSES,
  FAILURE_POLICY_META,
  NODE_STATUS_META,
  NODE_TYPE_META,
  RUN_STATUS_META,
  createWorkflow,
  decideWorkflowApproval,
  freezeVersion,
  getNodeTypes,
  getWorkflow,
  getWorkflowRun,
  listWorkflowRuns,
  listWorkflows,
  publishWorkflow,
  startWorkflowRun,
} from '../services/workflowEngine'
import type {
  WorkflowApproval,
  WorkflowDefinition,
  WorkflowNodeRun,
  WorkflowRun,
} from '../services/workflowEngine'
import {
  BUDGET_LEVEL_META,
  BUDGET_METRIC_META,
  budgetPercent,
  cancelExecution,
  listBudgets,
  listExecutionEvents,
  listExecutionProcesses,
} from '../services/executionControl'
import type {
  BudgetRecord,
  ExecutionEventRecord,
  ExecutionProcessRecord,
} from '../services/executionControl'

const DEFAULT_GRAPH = {
  nodes: [
    { key: 'start', type: 'start', title: '开始' },
    { key: 'probe', type: 'tool', title: '本机信息采集', tool_key: 'host_audit', on_failure: 'block' },
    { key: 'end', type: 'end', title: '结束' },
  ],
  edges: [
    { from: 'start', to: 'probe' },
    { from: 'probe', to: 'end' },
  ],
}

function RunStatusTag({ status }: { status: string }) {
  const meta = RUN_STATUS_META[status] ?? { label: status, color: 'default' }
  return <Tag color={meta.color}>{meta.label}</Tag>
}

function NodeStatusTag({ status }: { status: string }) {
  const meta = NODE_STATUS_META[status] ?? { label: status, color: 'default' }
  return <Tag color={meta.color}>{meta.label}</Tag>
}

function NodeTypeTag({ type }: { type: string }) {
  const meta = NODE_TYPE_META[type] ?? { label: type, color: 'default' }
  return <Tag color={meta.color}>{meta.label}</Tag>
}

const jsonText = (value: unknown) => {
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

/**
 * 工作流编排（真实页面）
 *
 * 数据全部来自 `/api/v1/workflows`：
 * - 图结构在创建时就做校验（节点类型白名单、边引用、环、必须 start/end、工具必须已登记）；
 * - 冻结后 content_hash 固定，改图只能新增版本，草案版本不允许运行（409）；
 * - 运行是真实执行：tool 节点落到 `/api/v1/tools/runs/{run_ref}`，可回溯退出码与产物哈希；
 * - 审批节点会真的把整条运行挂起，只有 task.approve 的人决定后才继续。
 */
export default function RangeWorkflowsPage() {
  const { message, modal } = App.useApp()
  const { session } = useAuth()

  const [definitions, setDefinitions] = useState<WorkflowDefinition[]>([])
  const [runs, setRuns] = useState<WorkflowRun[]>([])
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [nodeGuide, setNodeGuide] = useState<{
    node_types: Array<{ type: string; description: string }>
    failure_policies: string[]
  } | null>(null)

  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [form] = Form.useForm<{ project_id: string; name: string; description?: string; graph: string }>()

  const [detail, setDetail] = useState<WorkflowDefinition | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [acting, setActing] = useState(false)

  const [runDetail, setRunDetail] = useState<WorkflowRun | null>(null)
  const [runLoading, setRunLoading] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const [runBudgets, setRunBudgets] = useState<BudgetRecord[]>([])
  const [runProcesses, setRunProcesses] = useState<ExecutionProcessRecord[]>([])
  const [runControlEvents, setRunControlEvents] = useState<ExecutionEventRecord[]>([])
  const [cancelling, setCancelling] = useState<string | null>(null)

  const [startOpen, setStartOpen] = useState(false)
  const [starting, setStarting] = useState(false)
  const [startError, setStartError] = useState<string | null>(null)
  const [startForm] = Form.useForm<{ environment_id: string; version?: number; idempotency_key?: string }>()

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [defs, runList, guide] = await Promise.all([
        listWorkflows({ limit: 200 }),
        listWorkflowRuns({ limit: 100 }),
        getNodeTypes(),
      ])
      setDefinitions(defs.items)
      setRuns(runList.items)
      setNodeGuide({ node_types: guide.node_types, failure_policies: guide.failure_policies })
    } catch (err) {
      setDefinitions([])
      setRuns([])
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    let alive = true
    void (async () => {
      try {
        const [proj, envs] = await Promise.all([listProjects(), listEnvironments({})])
        if (!alive) return
        setProjects(proj)
        setEnvironments(envs)
      } catch {
        // 项目/环境拉不到只影响“新建”与“发起运行”的下拉，不影响列表展示
      }
    })()
    return () => {
      alive = false
    }
  }, [])

  const openDetail = useCallback(async (workflowRef: string) => {
    setDetailLoading(true)
    setDetailError(null)
    try {
      setDetail(await getWorkflow(workflowRef))
    } catch (err) {
      setDetail(null)
      setDetailError(errorMessage(err))
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const openRun = useCallback(async (runRef: string) => {
    setRunLoading(true)
    setRunError(null)
    try {
      const run = await getWorkflowRun(runRef)
      setRunDetail(run)
      // 预算 / 进程 / 执行控制事件都来自后端真实台账；取不到只影响这几块展示，不影响运行详情
      const [budgets, processes, events] = await Promise.all([
        listBudgets({ run_ref: runRef }).catch(() => null),
        listExecutionProcesses({ target_ref: runRef, limit: 50 }).catch(() => null),
        listExecutionEvents({ run_ref: runRef, limit: 100 }).catch(() => null),
      ])
      setRunBudgets(
        (budgets?.items ?? []).filter(
          (item) => item.level !== 'node' || item.scope.startsWith(`${runRef}:`),
        ),
      )
      const toolRefs = new Set(
        (run.nodes ?? []).map((node) => node.tool_run_ref).filter((ref): ref is string => Boolean(ref)),
      )
      setRunProcesses((processes?.items ?? []).filter((item) => !toolRefs.size || toolRefs.has(item.target_ref)))
      setRunControlEvents(events?.items ?? [])
    } catch (err) {
      setRunDetail(null)
      setRunError(errorMessage(err))
      setRunBudgets([])
      setRunProcesses([])
      setRunControlEvents([])
    } finally {
      setRunLoading(false)
    }
  }, [])

  const submitCreate = useCallback(async () => {
    let values: { project_id: string; name: string; description?: string; graph: string }
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    let graph: unknown
    try {
      graph = JSON.parse(values.graph)
    } catch (err) {
      setCreateError(`图结构不是合法 JSON：${(err as Error).message}`)
      return
    }
    setCreating(true)
    setCreateError(null)
    try {
      const created = await createWorkflow({
        project_id: values.project_id,
        name: values.name,
        description: values.description ?? null,
        graph: graph as never,
      })
      setCreateOpen(false)
      form.resetFields()
      message.success(`工作流 ${created.workflow_ref} 已创建（草案版本 v${created.draft_version?.version ?? 1}）`)
      await load()
    } catch (err) {
      setCreateError(errorMessage(err))
    } finally {
      setCreating(false)
    }
  }, [form, load, message])

  const doFreeze = useCallback(
    (workflowRef: string, versionNo: number) => {
      modal.confirm({
        title: `冻结 ${workflowRef} 的 v${versionNo}？`,
        content: '冻结后该版本的图与 content_hash 固定，不能再改；要改只能新增版本。',
        okText: '冻结',
        onOk: async () => {
          setActing(true)
          try {
            const frozen = await freezeVersion(workflowRef, versionNo)
            message.success(`v${frozen.version} 已冻结（hash ${frozen.content_hash.slice(0, 12)}…）`)
            await openDetail(workflowRef)
            await load()
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setActing(false)
          }
        },
      })
    },
    [load, message, modal, openDetail],
  )

  const doPublish = useCallback(
    (workflowRef: string, versionNo: number) => {
      modal.confirm({
        title: `发布 ${workflowRef} v${versionNo}？`,
        content: '发布后 current_version 指向该冻结版本，之后发起的运行默认执行它。',
        okText: '发布',
        onOk: async () => {
          setActing(true)
          try {
            await publishWorkflow(workflowRef, versionNo)
            message.success(`v${versionNo} 已发布`)
            await openDetail(workflowRef)
            await load()
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setActing(false)
          }
        },
      })
    },
    [load, message, modal, openDetail],
  )

  const submitStart = useCallback(async () => {
    if (!detail) return
    let values: { environment_id: string; idempotency_key?: string }
    try {
      values = await startForm.validateFields()
    } catch {
      return
    }
    setStarting(true)
    setStartError(null)
    try {
      const res = await startWorkflowRun(detail.workflow_ref, {
        environment_id: values.environment_id,
        idempotency_key: values.idempotency_key?.trim() || undefined,
      })
      setStartOpen(false)
      startForm.resetFields()
      message.success(
        res.idempotent_replay
          ? `命中幂等键，返回已有运行 ${res.run_ref}（未重复执行）`
          : `运行 ${res.run_ref} 已发起，状态 ${res.status}`,
      )
      await load()
      await openRun(res.run_ref)
    } catch (err) {
      setStartError(errorMessage(err))
    } finally {
      setStarting(false)
    }
  }, [detail, load, message, openRun, startForm])

  const cancelRun = useCallback(
    (run: WorkflowRun) => {
      modal.confirm({
        title: `取消运行 ${run.run_ref}？`,
        content:
          '取消请求会先落库，再由 Worker 终止真实执行进程及其子进程并等待退出。终态以接口返回为准，页面不会自己改状态。',
        okText: '发出取消',
        okButtonProps: { danger: true },
        onOk: async () => {
          setCancelling(run.run_ref)
          try {
            const result = await cancelExecution({
              target_kind: 'workflow_run',
              target_ref: run.run_ref,
              reason: '工作流页面手动取消',
            })
            if (result.effective) {
              message.success(`取消已生效，后端状态 ${result.status}${result.replay ? '（重复请求，已回放）' : ''}`)
            } else {
              message.warning(`取消请求已记录，但后端状态仍是 ${result.status}：${result.detail}`)
            }
            await load()
            await openRun(run.run_ref)
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setCancelling(null)
          }
        },
      })
    },
    [load, message, modal, openRun],
  )

  const decide = useCallback(
    (run: WorkflowRun, approval: WorkflowApproval, decision: 'approve' | 'reject') => {
      modal.confirm({
        title: `${decision === 'approve' ? '通过' : '驳回'}审批节点 ${approval.node_key}？`,
        content:
          decision === 'approve'
            ? '通过后整条运行会从挂起处继续执行剩余节点。'
            : '驳回后该节点判失败，下游节点全部跳过，运行判失败。',
        okText: decision === 'approve' ? '通过' : '驳回',
        okButtonProps: decision === 'reject' ? { danger: true } : undefined,
        onOk: async () => {
          setActing(true)
          try {
            const updated = await decideWorkflowApproval(run.run_ref, approval.approval_ref, {
              decision,
              reason: null,
            })
            message.success(`审批已${decision === 'approve' ? '通过' : '驳回'}，运行状态 ${updated.status}`)
            setRunDetail(updated)
            await load()
            if (detail) await openDetail(detail.workflow_ref)
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setActing(false)
          }
        },
      })
    },
    [detail, load, message, modal, openDetail],
  )

  const envOptions = useMemo(
    () =>
      environments
        .filter((env) => !detail || env.project_id === detail.project_id)
        .map((env) => ({
          value: env.environment_id,
          label: `${env.name}（${env.environment_id}）`,
        })),
    [detail, environments],
  )

  const projectOptions = useMemo(
    () => projects.map((p) => ({ value: p.id, label: `${p.name}（${p.id}）` })),
    [projects],
  )

  const stats = useMemo(() => {
    const waiting = runs.filter((r) => r.status === 'WAITING_APPROVAL').length
    const failed = runs.filter((r) => r.status === 'FAILED').length
    const succeeded = runs.filter((r) => r.status === 'SUCCEEDED' || r.status === 'PARTIAL').length
    const cancelled = runs.filter((r) => r.status === 'CANCELLED' || r.status === 'CANCELLING').length
    const timedOut = runs.filter((r) => r.status === 'TIMEOUT').length
    return { waiting, failed, succeeded, cancelled, timedOut }
  }, [runs])

  const columns: TableColumnsType<WorkflowDefinition> = [
    {
      title: '工作流',
      dataIndex: 'name',
      render: (_, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{row.name}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.workflow_ref}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string, row) => (
        <Space size={4}>
          <Tag color={value === 'PUBLISHED' ? 'green' : 'default'}>{value}</Tag>
          {!row.enabled && <Tag color="red">已停用</Tag>}
        </Space>
      ),
    },
    {
      title: '当前版本',
      dataIndex: 'current_version',
      width: 100,
      render: (value: number | null) => (value ? `v${value}` : '—'),
    },
    {
      title: '版本数',
      width: 90,
      render: (_, row) => row.versions?.length ?? '—',
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: '操作',
      width: 160,
      render: (_, row) => (
        <Space size={4}>
          <Button size="small" type="link" onClick={() => void openDetail(row.workflow_ref)}>
            详情
          </Button>
          <Button
            size="small"
            type="link"
            icon={<PlayCircleOutlined />}
            onClick={() => {
              setDetail(row)
              setStartOpen(true)
            }}
          >
            发起
          </Button>
        </Space>
      ),
    },
  ]

  const runColumns: TableColumnsType<WorkflowRun> = [
    {
      title: '运行',
      dataIndex: 'run_ref',
      render: (value: string) => (
        <Button size="small" type="link" onClick={() => void openRun(value)}>
          {value}
        </Button>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string) => <RunStatusTag status={value} />,
    },
    {
      title: '版本',
      dataIndex: 'version_no',
      width: 80,
      render: (value: number) => `v${value}`,
    },
    {
      title: '节点进度',
      width: 140,
      render: (_, row) => `成功 ${row.node_succeeded}/${row.node_total}，失败 ${row.node_failed}，跳过 ${row.node_skipped}`,
    },
    {
      title: '耗时',
      dataIndex: 'duration_ms',
      width: 100,
      render: (value: number | null) => (value === null || value === undefined ? '—' : `${value} ms`),
    },
    {
      title: '发起时间',
      dataIndex: 'created_at',
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: '操作',
      width: 110,
      render: (_, row) =>
        CANCELLABLE_RUN_STATUSES.includes(row.status) ? (
          <Button
            size="small"
            type="link"
            danger
            icon={<StopOutlined />}
            loading={cancelling === row.run_ref}
            onClick={() => cancelRun(row)}
          >
            取消
          </Button>
        ) : (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            终态
          </Typography.Text>
        ),
    },
  ]

  const nodeColumns: TableColumnsType<WorkflowNodeRun> = [
    {
      title: '节点',
      dataIndex: 'node_key',
      render: (value: string, row) => (
        <Space size={6}>
          <Typography.Text strong>{value}</Typography.Text>
          <NodeTypeTag type={row.node_type} />
        </Space>
      ),
    },
    { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <NodeStatusTag status={v} /> },
    {
      title: '策略',
      dataIndex: 'on_failure',
      width: 110,
      render: (value: string | null) =>
        value ? (
          <Tooltip title={FAILURE_POLICY_META[value]?.hint}>
            <Tag>{FAILURE_POLICY_META[value]?.label ?? value}</Tag>
          </Tooltip>
        ) : (
          '—'
        ),
    },
    {
      title: '工具 / 执行记录',
      width: 260,
      render: (_, row) =>
        row.tool_key ? (
          <Space direction="vertical" size={0}>
            <Typography.Text>{row.tool_key}</Typography.Text>
            {row.tool_run_ref ? (
              <Typography.Text copyable style={{ fontSize: 12 }} type="secondary">
                {row.tool_run_ref}
              </Typography.Text>
            ) : (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                未产生执行记录
              </Typography.Text>
            )}
          </Space>
        ) : (
          '—'
        ),
    },
    {
      title: '失败原因',
      dataIndex: 'error',
      render: (value: string | null) =>
        value ? (
          <Typography.Text type="danger" style={{ fontSize: 12 }}>
            {value}
          </Typography.Text>
        ) : (
          '—'
        ),
    },
    {
      title: '耗时',
      dataIndex: 'duration_ms',
      width: 90,
      render: (value: number | null) => (value === null || value === undefined ? '—' : `${value} ms`),
    },
  ]

  return (
    <div className="page-stack">
      <PageHeader
        title="工作流编排"
        subtitle="把工具调用按依赖串起来：图校验 → 版本冻结 → 发布 → 真实运行 → 人工审批"
        extra={
          <Space>
            <DataSourceTag source="real" />
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<BranchesOutlined />}
              onClick={() => {
                form.setFieldsValue({ graph: JSON.stringify(DEFAULT_GRAPH, null, 2) })
                setCreateOpen(true)
              }}
            >
              新建工作流
            </Button>
          </Space>
        }
      />

      {loadError && (
        <Alert
          type="error"
          showIcon
          message="工作流列表读取失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <div className="stat-grid">
        <StatCard
          title="工作流定义"
          value={definitions.length}
          icon={<BranchesOutlined />}
          foot="含草案与已发布"
        />
        <StatCard
          title="运行总数"
          value={runs.length}
          color="#0891b2"
          icon={<ThunderboltOutlined />}
          foot={`成功/部分完成 ${stats.succeeded}`}
        />
        <StatCard
          title="等待审批"
          value={stats.waiting}
          color="#d97706"
          icon={<SafetyCertificateOutlined />}
          foot="运行已挂起，等人决定"
        />
        <StatCard
          title="失败运行"
          value={stats.failed}
          color="#dc2626"
          icon={<CloseCircleOutlined />}
          foot="失败原因逐节点可查"
        />
        <StatCard
          title="取消 / 超时"
          value={`${stats.cancelled} / ${stats.timedOut}`}
          color="#7c3aed"
          icon={<StopOutlined />}
          foot="硬取消与超时分别留痕"
        />
      </div>

      <PanelCard
        title="工作流定义"
        hint="读 task.read；建改冻结发布需 task.create / task.update"
        extra={
          nodeGuide ? (
            <Space size={4} wrap>
              {nodeGuide.node_types.map((item) => (
                <Tooltip key={item.type} title={item.description}>
                  <Tag>{NODE_TYPE_META[item.type]?.label ?? item.type}</Tag>
                </Tooltip>
              ))}
            </Space>
          ) : null
        }
      >
        {definitions.length === 0 && !loading ? (
          <Empty description="还没有工作流，点右上角「新建工作流」" />
        ) : (
          <Table
            rowKey="workflow_ref"
            size="small"
            loading={loading}
            columns={columns}
            dataSource={definitions}
            pagination={{ pageSize: 10, hideOnSinglePage: true }}
          />
        )}
      </PanelCard>

      <PanelCard title="最近运行" hint="真实执行记录；tool 节点链接到统一执行引擎的运行">
        {runs.length === 0 && !loading ? (
          <Empty description="还没有运行记录" />
        ) : (
          <Table
            rowKey="run_ref"
            size="small"
            loading={loading}
            columns={runColumns}
            dataSource={runs}
            pagination={{ pageSize: 10, hideOnSinglePage: true }}
          />
        )}
      </PanelCard>

      {/* 新建 */}
      <Modal
        title="新建工作流"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void submitCreate()}
        okText="创建"
        confirmLoading={creating}
        width={760}
        destroyOnClose
      >
        {createError && <Alert type="error" showIcon message={createError} style={{ marginBottom: 12 }} />}
        <Form form={form} layout="vertical" initialValues={{ graph: JSON.stringify(DEFAULT_GRAPH, null, 2) }}>
          <Form.Item name="project_id" label="所属项目" rules={[{ required: true, message: '请选择项目' }]}>
            <Select options={projectOptions} showSearch optionFilterProp="label" placeholder="选择项目" />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="例如：本机基线采集流程" maxLength={120} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} placeholder="可选：这条流程用于什么场景" />
          </Form.Item>
          <Form.Item
            name="graph"
            label="图结构（JSON）"
            rules={[{ required: true, message: '请填写图结构' }]}
            extra="节点类型：start / tool / approval / end；tool 节点必须引用已登记的 tool_key；必须能拓扑排序且含 start 与 end"
          >
            <Input.TextArea rows={14} style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12 }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* 发起运行 */}
      <Modal
        title={`发起运行 · ${detail?.name ?? ''}`}
        open={startOpen}
        onCancel={() => setStartOpen(false)}
        onOk={() => void submitStart()}
        okText="发起"
        confirmLoading={starting}
        destroyOnClose
      >
        {startError && <Alert type="error" showIcon message={startError} style={{ marginBottom: 12 }} />}
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="只能运行已冻结并发布的版本；草案版本会被 409 拒绝"
        />
        <Form form={startForm} layout="vertical">
          <Form.Item name="environment_id" label="执行环境" rules={[{ required: true, message: '请选择执行环境' }]}>
            <Select options={envOptions} placeholder="仅列出同一项目下的环境" showSearch optionFilterProp="label" />
          </Form.Item>
          <Form.Item
            name="idempotency_key"
            label="幂等键（可选）"
            extra="同一个键重复提交会返回同一条运行，不会重复执行"
          >
            <Input placeholder="例如 batch-2026-12-26-01" maxLength={120} />
          </Form.Item>
        </Form>
      </Modal>

      {/* 工作流详情 */}
      <Drawer
        title={detail ? `工作流 ${detail.name}` : '工作流详情'}
        width={860}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        destroyOnClose
      >
        {detailLoading && <Typography.Text type="secondary">读取中…</Typography.Text>}
        {detailError && <Alert type="error" showIcon message={detailError} />}
        {detail && !detailLoading && (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="引用" span={2}>
                <Typography.Text copyable>{detail.workflow_ref}</Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="状态">{detail.status}</Descriptions.Item>
              <Descriptions.Item label="当前版本">
                {detail.current_version ? `v${detail.current_version}` : '未发布'}
              </Descriptions.Item>
              <Descriptions.Item label="项目" span={2}>
                {detail.project_id}
              </Descriptions.Item>
              <Descriptions.Item label="说明" span={2}>
                {detail.description || '—'}
              </Descriptions.Item>
            </Descriptions>

            <Space>
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                disabled={!detail.current_version}
                onClick={() => setStartOpen(true)}
              >
                发起运行
              </Button>
              {!detail.current_version && (
                <Typography.Text type="secondary">先冻结并发布一个版本才能运行</Typography.Text>
              )}
            </Space>

            <PanelCard title="版本" hint="冻结后图与哈希不可改；重复冻结 409">
              <Table
                rowKey="version"
                size="small"
                pagination={false}
                dataSource={detail.versions ?? []}
                columns={[
                  { title: '版本', dataIndex: 'version', width: 70, render: (v: number) => `v${v}` },
                  {
                    title: '状态',
                    dataIndex: 'status',
                    width: 100,
                    render: (v: string) => <Tag color={v === 'FROZEN' ? 'green' : 'default'}>{v}</Tag>,
                  },
                  { title: '节点数', dataIndex: 'node_count', width: 80 },
                  {
                    title: '内容哈希',
                    dataIndex: 'content_hash',
                    render: (v: string) => (
                      <Typography.Text copyable style={{ fontSize: 12 }}>
                        {v.slice(0, 16)}…
                      </Typography.Text>
                    ),
                  },
                  {
                    title: '操作',
                    width: 170,
                    render: (_, row) => (
                      <Space size={4}>
                        {row.status === 'DRAFT' && (
                          <Button
                            size="small"
                            type="link"
                            disabled={acting}
                            onClick={() => doFreeze(detail.workflow_ref, row.version)}
                          >
                            冻结
                          </Button>
                        )}
                        {row.status === 'FROZEN' && (
                          <Button
                            size="small"
                            type="link"
                            disabled={acting || detail.current_version === row.version}
                            onClick={() => doPublish(detail.workflow_ref, row.version)}
                          >
                            发布
                          </Button>
                        )}
                      </Space>
                    ),
                  },
                ]}
              />
            </PanelCard>

            <PanelCard title="最近运行">
              <Table
                rowKey="run_ref"
                size="small"
                pagination={false}
                dataSource={detail.runs ?? []}
                columns={[
                  {
                    title: '运行',
                    dataIndex: 'run_ref',
                    render: (v: string) => (
                      <Button size="small" type="link" onClick={() => void openRun(v)}>
                        {v}
                      </Button>
                    ),
                  },
                  { title: '状态', dataIndex: 'status', width: 110, render: (v: string) => <RunStatusTag status={v} /> },
                  { title: '版本', dataIndex: 'version_no', width: 70, render: (v: number) => `v${v}` },
                  {
                    title: '发起时间',
                    dataIndex: 'created_at',
                    width: 170,
                    render: (v: string) => formatDateTime(v),
                  },
                ]}
              />
            </PanelCard>
          </Space>
        )}
      </Drawer>

      {/* 运行详情 */}
      <Drawer
        title={runDetail ? `运行 ${runDetail.run_ref}` : '运行详情'}
        width={900}
        open={Boolean(runDetail)}
        onClose={() => setRunDetail(null)}
        destroyOnClose
      >
        {runLoading && <Typography.Text type="secondary">读取中…</Typography.Text>}
        {runError && <Alert type="error" showIcon message={runError} />}
        {runDetail && !runLoading && (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="状态">
                <RunStatusTag status={runDetail.status} />
              </Descriptions.Item>
              <Descriptions.Item label="版本">v{runDetail.version_no}</Descriptions.Item>
              <Descriptions.Item label="节点进度" span={2}>
                成功 {runDetail.node_succeeded} / 失败 {runDetail.node_failed} / 跳过 {runDetail.node_skipped} / 共{' '}
                {runDetail.node_total}
              </Descriptions.Item>
              <Descriptions.Item label="执行环境" span={2}>
                {runDetail.environment_id ?? '—'}
              </Descriptions.Item>
              <Descriptions.Item label="幂等键" span={2}>
                {runDetail.idempotency_key || '—'}
                {runDetail.idempotent_replay && <Tag color="blue" style={{ marginLeft: 8 }}>幂等重放</Tag>}
              </Descriptions.Item>
              <Descriptions.Item label="耗时" span={2}>
                {runDetail.duration_ms === null || runDetail.duration_ms === undefined
                  ? '—'
                  : `${runDetail.duration_ms} ms`}
              </Descriptions.Item>
              {runDetail.error && (
                <Descriptions.Item label="失败原因" span={2}>
                  <Typography.Text type="danger">{runDetail.error}</Typography.Text>
                </Descriptions.Item>
              )}
            </Descriptions>

            <Space wrap>
              {CANCELLABLE_RUN_STATUSES.includes(runDetail.status) ? (
                <Button
                  danger
                  icon={<StopOutlined />}
                  loading={cancelling === runDetail.run_ref}
                  onClick={() => cancelRun(runDetail)}
                >
                  取消运行（终止真实进程）
                </Button>
              ) : (
                <Tag color="default">已是终态，不可取消</Tag>
              )}
              <Button icon={<ReloadOutlined />} onClick={() => void openRun(runDetail.run_ref)}>
                刷新状态
              </Button>
              {runDetail.status === 'TIMEOUT' && (
                <Typography.Text type="secondary">
                  超时已按节点期限终止进程，下游节点不启动
                </Typography.Text>
              )}
            </Space>

            <PanelCard
              title="执行预算"
              hint="三级预算（节点 / 单次运行 / 项目）真实用量，数字由后端台账给出"
            >
              {runBudgets.length === 0 ? (
                <Empty description="没有预算记录（可能是历史运行，迁移前发起）" />
              ) : (
                <Space direction="vertical" size="small" style={{ width: '100%' }}>
                  {runBudgets.map((budget) => (
                    <div key={budget.budget_ref}>
                      <Space size={6} wrap>
                        <Tag color={budget.level === 'project' ? 'purple' : budget.level === 'run' ? 'blue' : 'cyan'}>
                          {BUDGET_LEVEL_META[budget.level]?.label ?? budget.level}
                        </Tag>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {budget.scope}
                        </Typography.Text>
                        {budget.exhausted_at && <Tag color="red">已耗尽</Tag>}
                      </Space>
                      <Space size={16} wrap style={{ marginTop: 4 }}>
                        {Object.entries(budget.metrics)
                          .filter(([, metric]) => metric.limit !== null || metric.used > 0)
                          .map(([key, metric]) => (
                            <Tooltip
                              key={key}
                              title={`上限 ${metric.limit ?? '不限'} · 已用 ${metric.used} · 预留 ${metric.reserved} · 剩余 ${
                                metric.remaining ?? '不限'
                              }`}
                            >
                              <Typography.Text style={{ fontSize: 12 }}>
                                {BUDGET_METRIC_META[key]?.label ?? key}：{metric.used}
                                {metric.limit !== null ? ` / ${metric.limit}` : ''}
                                {metric.limit !== null ? `（${budgetPercent(metric)}%）` : ''}
                              </Typography.Text>
                            </Tooltip>
                          ))}
                      </Space>
                      {budget.exhausted_reason && (
                        <Typography.Text type="danger" style={{ fontSize: 12, display: 'block' }}>
                          耗尽原因：{budget.exhausted_reason}
                        </Typography.Text>
                      )}
                    </div>
                  ))}
                </Space>
              )}
            </PanelCard>

            <PanelCard title="受监督进程" hint="PID / 子进程 / 终止原因由进程控制层写入，取消与超时都会留痕">
              {runProcesses.length === 0 ? (
                <Empty description="没有进程记录（本机执行或历史运行）" />
              ) : (
                <Table
                  rowKey="process_ref"
                  size="small"
                  pagination={false}
                  dataSource={runProcesses}
                  columns={[
                    { title: '进程', dataIndex: 'process_ref', render: (v: string) => <Typography.Text copyable>{v}</Typography.Text> },
                    { title: '命令', dataIndex: 'command_key', width: 110 },
                    { title: 'PID', dataIndex: 'pid', width: 80 },
                    {
                      title: '子进程',
                      dataIndex: 'child_pids',
                      width: 110,
                      render: (v: number[]) => (v && v.length ? v.join(', ') : '—'),
                    },
                    { title: '状态', dataIndex: 'state', width: 90, render: (v: string) => <Tag>{v}</Tag> },
                    {
                      title: '终止原因',
                      dataIndex: 'kill_reason',
                      width: 110,
                      render: (v: string | null) => (v ? <Tag color="volcano">{v}</Tag> : '—'),
                    },
                    {
                      title: '整树终止',
                      dataIndex: 'tree_killed',
                      width: 90,
                      render: (v: boolean) => (v ? <Tag color="red">是</Tag> : '—'),
                    },
                    {
                      title: '退出',
                      dataIndex: 'exited_at',
                      width: 160,
                      render: (v: string | null) => (v ? formatDateTime(v) : '未退出'),
                    },
                  ]}
                />
              )}
            </PanelCard>

            <PanelCard title="执行控制事件" hint="取消请求、进程终止、超时、预算消耗/耗尽的后端留痕">
              {runControlEvents.length === 0 ? (
                <Empty description="无执行控制事件" />
              ) : (
                <Timeline
                  items={runControlEvents.map((event) => ({
                    color: event.event_type.includes('failed') || event.event_type.includes('exhausted')
                      ? 'red'
                      : event.event_type.includes('cancel')
                        ? 'orange'
                        : 'blue',
                    children: (
                      <Space direction="vertical" size={0}>
                        <Typography.Text>
                          <Tag>{event.event_type}</Tag>
                          {event.node_ref ? `节点 ${event.node_ref}` : ''} {event.run_ref ?? ''}
                        </Typography.Text>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {formatDateTime(event.created_at)} · {event.actor_name ?? '系统'} ·{' '}
                          {jsonText(event.detail).slice(0, 180)}
                        </Typography.Text>
                      </Space>
                    ),
                  }))}
                />
              )}
            </PanelCard>

            {runDetail.status === 'WAITING_APPROVAL' && (              <PanelCard title="待审批" hint="需 task.approve；重复决定会 409">
                {(runDetail.approvals ?? [])
                  .filter((a) => a.status === 'PENDING')
                  .map((approval) => (
                    <div key={approval.approval_ref} style={{ marginBottom: 12 }}>
                      <Space direction="vertical" size={4} style={{ width: '100%' }}>
                        <Space>
                          <Tag color="gold">{approval.node_key}</Tag>
                          <Typography.Text strong>{approval.title || '人工审批'}</Typography.Text>
                        </Space>
                        <Typography.Text type="secondary">{approval.instruction || '确认后继续执行'}</Typography.Text>
                        <Space>
                          <Button
                            type="primary"
                            size="small"
                            icon={<CheckCircleOutlined />}
                            disabled={acting}
                            onClick={() => decide(runDetail, approval, 'approve')}
                          >
                            通过
                          </Button>
                          <Button
                            danger
                            size="small"
                            disabled={acting}
                            onClick={() => decide(runDetail, approval, 'reject')}
                          >
                            驳回
                          </Button>
                        </Space>
                      </Space>
                    </div>
                  ))}
              </PanelCard>
            )}

            <PanelCard title="节点执行明细">
              <Table
                rowKey="node_run_ref"
                size="small"
                pagination={false}
                columns={nodeColumns}
                dataSource={runDetail.nodes ?? []}
                expandable={{
                  expandedRowRender: (row) => (
                    <pre style={{ margin: 0, fontSize: 12, whiteSpace: 'pre-wrap' }}>
                      {jsonText({ result: row.result, error: row.error, depends_on: row.depends_on })}
                    </pre>
                  ),
                }}
              />
            </PanelCard>

            <PanelCard title="事件">
              {(runDetail.events ?? []).length === 0 ? (
                <Empty description="无事件" />
              ) : (
                <Timeline
                  items={(runDetail.events ?? []).map((event) => ({
                    color: event.event_type.includes('failed') ? 'red' : 'blue',
                    children: (
                      <Space direction="vertical" size={0}>
                        <Typography.Text>
                          <Tag>{event.event_type}</Tag>
                          {event.node_key ? `节点 ${event.node_key}` : ''} {event.message ?? ''}
                        </Typography.Text>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {formatDateTime(event.created_at)} · {event.actor_name ?? '系统'}
                        </Typography.Text>
                      </Space>
                    ),
                  }))}
                />
              )}
            </PanelCard>
          </Space>
        )}
      </Drawer>
    </div>
  )
}
