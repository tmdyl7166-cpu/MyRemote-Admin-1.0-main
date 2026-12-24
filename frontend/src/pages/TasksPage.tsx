import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Timeline,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  CheckCircleOutlined,
  EditOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  UnorderedListOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag, { statusLabel } from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { getEnvironment, listEnvironments } from '../services/environments'
import { listEvents } from '../services/events'
import { listProjects } from '../services/projects'
import { listScenarios } from '../services/scenarios'
import { listTools } from '../services/tools'
import {
  approveTask,
  cancelTask,
  createTask,
  executeTask,
  listTaskApprovals,
  listTaskEvidence,
  listTaskEvents,
  listTaskExecutions,
  listTaskPolicyEvaluations,
  listTasks,
  pauseTask,
  rejectTask,
  resumeTask,
  submitTask,
  updateTask,
} from '../services/tasks'
import { formatDateTime } from '../utils/project'
import type {
  ApiEnvironment,
  ApiEvidence,
  ApiPolicyEvaluationRecord,
  ApiProject,
  ApiScenario,
  ApiTask,
  ApiTaskApproval,
  ApiTaskEvent,
  ApiTaskExecution,
  ApiTool,
  TaskCreatePayload,
  TaskUpdatePayload,
} from '../types/api'

interface TaskFormValues {
  name: string
  description?: string
  campaignId: string
  environmentId: string
  target: string
  scenarioId: string
  toolId: string
  priority: number
}

const TASK_STATUSES = ['PLANNED', 'SUBMITTED', 'APPROVED', 'REJECTED', 'PAUSED', 'ATTEMPTED', 'EXECUTED', 'FAILED', 'BLOCKED', 'CANCELLED']
const CANCELLABLE = new Set(['PLANNED', 'SUBMITTED', 'APPROVED', 'PAUSED', 'REJECTED'])

const EVENT_CATEGORY_LABELS: Record<string, string> = {
  task_lifecycle: '任务生命周期',
  attack_simulation: '攻击模拟',
  defense_response: '防御响应',
  evidence: '证据',
  approval: '审批',
  policy: '策略',
  wallet_security: '钱包安全',
  link_simulation: '链接模拟',
}

const POLICY_DECISION_LABELS: Record<string, string> = {
  allow: '允许',
  deny: '拒绝',
  requires_approval: '需人工审批',
}

const APPROVAL_ACTION_LABELS: Record<string, string> = {
  submitted: '提交审批',
  approved: '批准',
  rejected: '拒绝',
}

const ENV_STATUS_LABELS: Record<string, string> = {
  pending_check: '待检查',
  active: '已激活',
  check_failed: '检查未通过',
  disabled: '已停用',
}

export default function TasksPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isSuperuser = session?.user.is_superuser === true

  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [scenarios, setScenarios] = useState<ApiScenario[]>([])
  const [tools, setTools] = useState<ApiTool[]>([])
  const [events, setEvents] = useState<ApiTaskEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>()
  const [projectFilter, setProjectFilter] = useState<string>()
  const [priorityFilter, setPriorityFilter] = useState<number>()
  const [page, setPage] = useState(1)

  const [eventKeyword, setEventKeyword] = useState('')
  const [eventCategory, setEventCategory] = useState<string>()
  const [eventStatus, setEventStatus] = useState<string>()

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<ApiTask | null>(null)
  const [saving, setSaving] = useState(false)
  const [envTargets, setEnvTargets] = useState<Array<{ label: string; value: string }>>([])
  const [envTargetsLoading, setEnvTargetsLoading] = useState(false)
  const [form] = Form.useForm<TaskFormValues>()

  const [detailId, setDetailId] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState('overview')
  const [detailEvents, setDetailEvents] = useState<ApiTaskEvent[]>([])
  const [detailExecutions, setDetailExecutions] = useState<ApiTaskExecution[]>([])
  const [detailEvidence, setDetailEvidence] = useState<ApiEvidence[]>([])
  const [detailPolicies, setDetailPolicies] = useState<ApiPolicyEvaluationRecord[]>([])
  const [detailApprovals, setDetailApprovals] = useState<ApiTaskApproval[]>([])
  const [detailLoading, setDetailLoading] = useState(false)
  const [actingId, setActingId] = useState<string | null>(null)
  const [rejecting, setRejecting] = useState<ApiTask | null>(null)
  const [rejectComment, setRejectComment] = useState('')
  const selectedCampaignId = Form.useWatch('campaignId', form)
  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [taskData, projectData, envData, scenarioData, toolData, eventData] = await Promise.all([
        listTasks(),
        listProjects(),
        listEnvironments(),
        listScenarios(),
        listTools(),
        listEvents({ limit: 200 }),
      ])
      setTasks(taskData)
      setProjects(projectData)
      setEnvironments(envData)
      setScenarios(scenarioData)
      setTools(toolData)
      setEvents(eventData)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  const loadDetail = useCallback(async (task: ApiTask) => {
    setDetailLoading(true)
    try {
      const [evts, execs, evid, policies, approvals] = await Promise.all([
        listTaskEvents(task.id),
        listTaskExecutions(task.id),
        listTaskEvidence(task.id),
        listTaskPolicyEvaluations(task.id),
        listTaskApprovals(task.id),
      ])
      setDetailEvents(evts)
      setDetailExecutions(execs)
      setDetailEvidence(evid)
      setDetailPolicies(policies)
      setDetailApprovals(approvals)
    } catch (err) {
      message.error(`任务详情加载失败：${errorMessage(err)}`)
    } finally {
      setDetailLoading(false)
    }
  }, [message])

  useEffect(() => {
    void load()
  }, [load])

  const detail = useMemo(() => tasks.find((t) => t.id === detailId) ?? null, [tasks, detailId])

  const replaceTask = (updated: ApiTask) => {
    setTasks((prev) => prev.map((t) => (t.id === updated.id ? { ...t, ...updated } : t)))
  }

  const openDetail = (task: ApiTask) => {
    setDetailId(task.id)
    setDetailTab('overview')
    setDetailEvents([])
    setDetailExecutions([])
    setDetailEvidence([])
    setDetailPolicies([])
    setDetailApprovals([])
    void loadDetail(task)
  }

  const refreshAfterAction = async (task: ApiTask | null) => {
    try {
      const [taskData, eventData] = await Promise.all([listTasks(), listEvents({ limit: 200 })])
      setTasks(taskData)
      setEvents(eventData)
      if (task) {
        const fresh = taskData.find((t) => t.id === task.id)
        if (fresh && detailId === fresh.id) await loadDetail(fresh)
      }
    } catch {
      // 刷新失败不覆盖已成功的操作结果
    }
  }

  const onSelectProject = (projectId: string) => {
    const currentEnv = form.getFieldValue('environmentId') as string | undefined
    const env = environments.find((e) => e.id === currentEnv)
    if (env && env.project_id !== projectId) {
      form.setFieldsValue({ environmentId: undefined, target: undefined })
      setEnvTargets([])
    }
  }

  const onSelectEnvironment = async (envId: string) => {
    form.setFieldsValue({ target: undefined })
    setEnvTargets([])
    if (!envId) return
    setEnvTargetsLoading(true)
    try {
      const env = await getEnvironment(envId)
      const options = (env.targets ?? []).map((t) => ({
        label: `${t.target_id} · ${t.name}（${t.target_type} / ${t.address}${t.port ? `:${t.port}` : ''}）${t.enabled ? '' : ' · 已停用'}`,
        value: t.target_id,
      }))
      setEnvTargets(options)
    } catch (err) {
      message.error(`目标列表加载失败：${errorMessage(err)}`)
    } finally {
      setEnvTargetsLoading(false)
    }
  }

  const openCreate = () => {
    setEditing(null)
    setEnvTargets([])
    form.resetFields()
    form.setFieldsValue({ priority: 5 })
    setModalOpen(true)
  }

  const openEdit = async (record: ApiTask) => {
    setEditing(record)
    form.setFieldsValue({
      name: record.name,
      description: record.description ?? '',
      campaignId: record.campaign_id,
      environmentId: record.environment_id,
      scenarioId: record.scenario_id,
      toolId: record.tool_id,
      target: record.target,
      priority: record.priority,
    })
    setModalOpen(true)
    setEnvTargetsLoading(true)
    setEnvTargets([])
    try {
      const env = await getEnvironment(record.environment_id)
      setEnvTargets(
        (env.targets ?? []).map((t) => ({
          label: `${t.target_id} · ${t.name}（${t.target_type} / ${t.address}${t.port ? `:${t.port}` : ''}）${t.enabled ? '' : ' · 已停用'}`,
          value: t.target_id,
        })),
      )
    } catch {
      setEnvTargets([])
    } finally {
      setEnvTargetsLoading(false)
    }
  }
  const onSubmit = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      if (editing) {
        const payload: TaskUpdatePayload = {
          name: values.name.trim(),
          description: values.description?.trim() || undefined,
          environment_id: values.environmentId,
          scenario_id: values.scenarioId,
          tool_id: values.toolId,
          target: values.target,
          priority: values.priority,
        }
        const updated = await updateTask(editing.id, payload)
        replaceTask(updated)
        message.success(`任务 ${updated.task_id} 已更新并重新通过策略检查`)
        if (detailId === updated.id) await loadDetail(updated)
      } else {
        const payload: TaskCreatePayload = {
          name: values.name.trim(),
          description: values.description?.trim() || undefined,
          campaign_id: values.campaignId,
          environment_id: values.environmentId,
          scenario_id: values.scenarioId,
          tool_id: values.toolId,
          target: values.target,
          priority: values.priority,
        }
        const created = await createTask(payload)
        setTasks((prev) => [created, ...prev])
        const decision = created.policy_decision ? POLICY_DECISION_LABELS[created.policy_decision] ?? created.policy_decision : '—'
        message.success(`任务 ${created.task_id} 已创建（策略决策：${decision}）`)
      }
      setModalOpen(false)
      await refreshAfterAction(null)
    } catch (err) {
      message.error(`保存失败：${errorMessage(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const onAction = async (task: ApiTask, kind: 'submit' | 'approve' | 'pause' | 'resume' | 'cancel') => {
    setActingId(task.id)
    try {
      const runners: Record<typeof kind, () => Promise<ApiTask>> = {
        submit: () => submitTask(task.id),
        approve: () => approveTask(task.id),
        pause: () => pauseTask(task.id),
        resume: () => resumeTask(task.id),
        cancel: () => cancelTask(task.id),
      }
      const updated = await runners[kind]()
      replaceTask(updated)
      const labels: Record<typeof kind, string> = {
        submit: '已提交人工审批',
        approve: '已批准（APPROVED）',
        pause: '已暂停（PAUSED）',
        resume: '已恢复为 APPROVED',
        cancel: '已取消（CANCELLED）',
      }
      message.success(`任务 ${updated.task_id} ${labels[kind]}`)
      await refreshAfterAction(updated)
    } catch (err) {
      message.error(`操作失败：${errorMessage(err)}`)
    } finally {
      setActingId(null)
    }
  }

  const onConfirmReject = async () => {
    if (!rejecting) return
    setActingId(rejecting.id)
    try {
      const updated = await rejectTask(rejecting.id, rejectComment.trim() || undefined)
      replaceTask(updated)
      message.success(`任务 ${updated.task_id} 已拒绝`)
      setRejecting(null)
      setRejectComment('')
      await refreshAfterAction(updated)
    } catch (err) {
      message.error(`拒绝失败：${errorMessage(err)}`)
    } finally {
      setActingId(null)
    }
  }

  const onExecute = async (task: ApiTask) => {
    setActingId(task.id)
    try {
      const res = await executeTask(task.id)
      replaceTask(res.task)
      const summary = res.execution.output_summary || res.execution.status
      message.success(`任务 ${res.task.task_id} 已执行：${statusLabel(res.task.status)}（${summary}）`)
      await refreshAfterAction(res.task)
    } catch (err) {
      message.error(`执行失败：${errorMessage(err)}`)
    } finally {
      setActingId(null)
    }
  }

  const filtered = useMemo(
    () =>
      tasks.filter((t) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          t.name.toLowerCase().includes(kw) ||
          t.task_id.toLowerCase().includes(kw) ||
          (t.scenario_name ?? '').toLowerCase().includes(kw) ||
          (t.scenario_code ?? '').toLowerCase().includes(kw) ||
          (t.tool_name ?? '').toLowerCase().includes(kw) ||
          t.target.toLowerCase().includes(kw)
        return (
          hitKw &&
          (!statusFilter || t.status === statusFilter) &&
          (!projectFilter || t.campaign_id === projectFilter) &&
          (!priorityFilter || t.priority === priorityFilter)
        )
      }),
    [tasks, keyword, statusFilter, projectFilter, priorityFilter],
  )

  const filteredEvents = useMemo(
    () =>
      events.filter((e) => {
        const kw = eventKeyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          e.event_id.toLowerCase().includes(kw) ||
          (e.task_id ?? '').toLowerCase().includes(kw) ||
          e.event_type.toLowerCase().includes(kw) ||
          (e.message ?? '').toLowerCase().includes(kw)
        return hitKw && (!eventCategory || e.event_category === eventCategory) && (!eventStatus || e.status === eventStatus)
      }),
    [events, eventKeyword, eventCategory, eventStatus],
  )
  const taskColumns: TableColumnsType<ApiTask> = [
    { title: '任务编号', dataIndex: 'task_id', width: 150, render: (v: string, r) => <a onClick={() => openDetail(r)} className="mono" style={{ fontSize: 12 }}>{v}</a> },
    { title: '任务名称', dataIndex: 'name', width: 210 },
    { title: '所属项目', dataIndex: 'campaign_code', width: 140, render: (v: string | null, r) => v ?? r.campaign_name ?? '—' },
    { title: '测试场景', dataIndex: 'scenario_name', width: 190, render: (v: string | null, r) => (v ? `${v}（${r.scenario_code ?? '—'}）` : '—') },
    { title: '测试工具', dataIndex: 'tool_name', width: 170, render: (v: string | null, r) => (v ? `${v}（${r.plugin_key ?? '—'}）` : '—') },
    { title: '授权目标', dataIndex: 'target', width: 130, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '优先级', dataIndex: 'priority', width: 80, align: 'center' as const, render: (v: number) => <Tag>{`P${v}`}</Tag> },
    { title: '策略决策', dataIndex: 'policy_decision', width: 110, render: (v: string | null) => (v ? <StatusTag status={v} text={POLICY_DECISION_LABELS[v] ?? v} /> : '—') },
    { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <StatusTag status={v} /> },
    { title: '创建时间', dataIndex: 'created_at', width: 160, render: (v: string) => formatDateTime(v) },
    {
      title: '操作',
      key: 'actions',
      width: 200,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => openDetail(r)}>详情</Button>
          {r.status === 'PLANNED' && (
            <Button type="link" size="small" loading={actingId === r.id} onClick={() => void onAction(r, 'submit')}>提交审批</Button>
          )}
          {r.status === 'SUBMITTED' && (
            <Tooltip title={isSuperuser ? undefined : '仅超级管理员可审批'}>
              <Button type="link" size="small" disabled={!isSuperuser} loading={actingId === r.id} onClick={() => void onAction(r, 'approve')}>批准</Button>
            </Tooltip>
          )}
          {r.status === 'APPROVED' && (
            <Popconfirm title="确认执行该已批准任务？" description="将调用后端受限执行器并产生真实事件与证据。" onConfirm={() => void onExecute(r)} okText="执行" cancelText="取消">
              <Button type="link" size="small" icon={<PlayCircleOutlined />} loading={actingId === r.id}>执行</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ]

  const eventColumns: TableColumnsType<ApiTaskEvent> = [
    { title: '事件编号', dataIndex: 'event_id', width: 150, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '关联任务', dataIndex: 'task_id', width: 150, render: (v: string | null) => v ?? '—' },
    { title: '事件类别', dataIndex: 'event_category', width: 130, render: (v: string) => <Tag color="blue">{EVENT_CATEGORY_LABELS[v] ?? v}</Tag> },
    { title: '事件类型', dataIndex: 'event_type', width: 170, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '来源', dataIndex: 'source', width: 120 },
    { title: '动作', dataIndex: 'action', width: 130 },
    { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <StatusTag status={v} /> },
    { title: '消息', dataIndex: 'message', ellipsis: true },
    { title: '关联证据', dataIndex: 'evidence_ids', width: 170, render: (ids: string[]) => (ids.length ? ids.map((id) => <Tag key={id} color="cyan">{id}</Tag>) : '—') },
    { title: '时间', dataIndex: 'created_at', width: 160, render: (v: string) => formatDateTime(v) },
  ]

  const statusCounts = useMemo(() => {
    const counter: Record<string, number> = {}
    tasks.forEach((t) => { counter[t.status] = (counter[t.status] ?? 0) + 1 })
    return counter
  }, [tasks])
  return (
    <div className="page-wrap">
      <PageHeader
        title="Task Management · 测试任务管理"
        subtitle="测试任务生命周期、Policy Engine 策略检查、人工审批、受限执行与统一事件（数据来自 /api/v1/tasks 与 /api/v1/events）"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新建测试任务</Button>
          </Space>
        }
      />
      <div className="demo-banner danger">
        <CheckCircleOutlined />
        <div>
          任务必须绑定授权项目、已通过检查的隔离环境、登记目标、可用场景与已登记工具；创建 / 提交 / 批准 / 执行均强制经过 Policy Engine。
          DETECTED（已检测）不等于 BLOCKED（已拦截），FAILED（执行失败）不等于防御成功。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="任务数据加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="测试任务" value={tasks.length} icon={<UnorderedListOutlined />} color="#2563eb" foot="后端真实任务记录" onClick={() => { setStatusFilter(undefined); setPage(1) }} />
        <StatCard title="待审批（SUBMITTED）" value={statusCounts.SUBMITTED ?? 0} icon={<UnorderedListOutlined />} color="#d97706" foot="等待超级管理员审批" onClick={() => { setStatusFilter('SUBMITTED'); setPage(1) }} />
        <StatCard title="已批准待执行（APPROVED）" value={statusCounts.APPROVED ?? 0} icon={<UnorderedListOutlined />} color="#16a34a" foot="可调用受限执行器" onClick={() => { setStatusFilter('APPROVED'); setPage(1) }} />
        <StatCard title="已执行（EXECUTED）" value={statusCounts.EXECUTED ?? 0} icon={<UnorderedListOutlined />} color="#7c3aed" foot="产生真实事件与证据" onClick={() => { setStatusFilter('EXECUTED'); setPage(1) }} />
      </div>

      <Tabs
        defaultActiveKey="tasks"
        items={[
          {
            key: 'tasks',
            label: `测试任务（${filtered.length}）`,
            children: (
              <>
                <div className="filter-bar">
                  <Input.Search placeholder="搜索任务编号 / 名称 / 场景 / 工具 / 目标" allowClear style={{ width: 300 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
                  <Select placeholder="任务状态" allowClear style={{ width: 150 }} value={statusFilter} onChange={(v) => { setStatusFilter(v); setPage(1) }} options={TASK_STATUSES.map((s) => ({ label: `${statusLabel(s)}（${s}）`, value: s }))} />
                  <Select placeholder="所属项目" allowClear style={{ width: 190 }} value={projectFilter} onChange={(v) => { setProjectFilter(v); setPage(1) }} options={projects.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.id }))} />
                  <Select placeholder="优先级" allowClear style={{ width: 110 }} value={priorityFilter} onChange={(v) => { setPriorityFilter(v); setPage(1) }} options={[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => ({ label: `P${n}`, value: n }))} />
                  <div className="filter-spacer" />
                  <span className="muted">共 {filtered.length} 个真实任务</span>
                </div>
                <PanelCard title="测试任务列表" hint={<DataSourceTag source="real" />}>
                  <Table
                    rowKey="id"
                    size="middle"
                    loading={loading}
                    columns={taskColumns}
                    dataSource={filtered}
                    scroll={{ x: 1750 }}
                    locale={{ emptyText: <div className="empty-hint">{loadError ? '任务数据加载失败' : '暂无测试任务，点击「新建测试任务」开始'}</div> }}
                    pagination={{ current: page, pageSize: 8, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
                  />
                </PanelCard>
              </>
            ),
          },
          {
            key: 'events',
            label: `统一事件记录（${filteredEvents.length}）`,
            children: (
              <>
                <div className="filter-bar">
                  <Input.Search placeholder="搜索事件编号 / 任务 / 类型 / 消息" allowClear style={{ width: 280 }} value={eventKeyword} onChange={(e) => setEventKeyword(e.target.value)} />
                  <Select placeholder="事件类别" allowClear style={{ width: 160 }} value={eventCategory} onChange={setEventCategory} options={Array.from(new Set(events.map((e) => e.event_category))).map((c) => ({ label: EVENT_CATEGORY_LABELS[c] ?? c, value: c }))} />
                  <Select placeholder="事件状态" allowClear style={{ width: 150 }} value={eventStatus} onChange={setEventStatus} options={TASK_STATUSES.map((s) => ({ label: `${statusLabel(s)}（${s}）`, value: s }))} />
                  <div className="filter-spacer" />
                  <span className="muted">共 {filteredEvents.length} 条真实事件（最近 200 条）</span>
                </div>
                <PanelCard title="统一事件记录（/api/v1/events）" hint={<DataSourceTag source="real" />}>
                  <Table
                    rowKey="event_id"
                    size="middle"
                    loading={loading}
                    columns={eventColumns}
                    dataSource={filteredEvents}
                    scroll={{ x: 1600 }}
                    locale={{ emptyText: <div className="empty-hint">暂无事件记录</div> }}
                    pagination={{ pageSize: 10, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
                  />
                </PanelCard>
              </>
            ),
          },
        ]}
      />
      <Modal
        title={editing ? `编辑测试任务 · ${editing.task_id}` : '新建测试任务'}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => void onSubmit()}
        okText={editing ? '保存修改（重新策略检查）' : '创建任务（策略检查）'}
        cancelText="取消"
        confirmLoading={saving}
        width={700}
        destroyOnClose
      >
        <div className="demo-banner info" style={{ marginBottom: 14 }}>
          <DataSourceTag source="real" text="Real · 写入后端数据库" /> 创建 / 编辑都会调用后端 Policy Engine 评估；不满足授权、环境、目标、场景、工具条件时将被拒绝并保留评估记录。
        </div>
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item label="任务名称" name="name" rules={[{ required: true, message: '请输入任务名称' }, { min: 4, message: '名称至少 4 个字符' }]}>
            <Input placeholder="例如：隔离环境内授权页面基础安全配置检查" />
          </Form.Item>
          <Form.Item label="任务描述（可选）" name="description">
            <Input.TextArea rows={2} placeholder="说明测试目的、授权依据与预期验证项" />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="所属项目" name="campaignId" rules={[{ required: true, message: '请选择项目' }]}>
              <Select
                style={{ width: 280 }}
                disabled={!!editing}
                placeholder="选择测试项目"
                onChange={onSelectProject}
                options={projects.map((p) => ({ label: `${p.campaign_id} · ${p.name}${p.status === 'archived' ? '（已归档）' : ''}`, value: p.id }))}
              />
            </Form.Item>
            <Form.Item label="优先级（1-10）" name="priority" rules={[{ required: true, message: '请输入优先级' }]}>
              <InputNumber min={1} max={10} style={{ width: 120 }} />
            </Form.Item>
          </Space>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="测试环境（须属于所选项目）" name="environmentId" rules={[{ required: true, message: '请选择测试环境' }]}>
              <Select
                style={{ width: 380 }}
                placeholder={selectedCampaignId ? '选择测试环境' : '请先选择项目'}
                disabled={!selectedCampaignId}
                onChange={(v) => void onSelectEnvironment(v)}
                options={environments
                  .filter((e) => e.project_id === selectedCampaignId)
                  .map((e) => ({
                    label: `${e.environment_id} · ${e.name}（${ENV_STATUS_LABELS[e.status] ?? e.status} / ${e.isolation_level}）`,
                    value: e.id,
                  }))}
              />
            </Form.Item>
          </Space>
          <Form.Item label="授权目标（必须为环境内已登记且启用的 target_id）" name="target" rules={[{ required: true, message: '请选择授权目标' }]}>
            <Select
              showSearch
              loading={envTargetsLoading}
              placeholder={envTargets.length ? '选择已登记目标' : '请先选择环境（若环境无登记目标需先在环境页登记）'}
              options={envTargets}
              notFoundContent={envTargetsLoading ? '加载中…' : '该环境尚未登记目标'}
            />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="测试场景（仅 active 场景可执行）" name="scenarioId" rules={[{ required: true, message: '请选择测试场景' }]}>
              <Select
                style={{ width: 330 }}
                placeholder="选择场景"
                options={scenarios.map((s) => ({ label: `${s.scenario_id} · ${s.name}（${s.status}）`, value: s.id }))}
              />
            </Form.Item>
            <Form.Item label="测试工具（需已登记且启用）" name="toolId" rules={[{ required: true, message: '请选择测试工具' }]}>
              <Select
                style={{ width: 330 }}
                placeholder="选择工具"
                options={tools.map((t) => ({ label: `${t.tool_id} · ${t.name}${t.runnable ? '' : '（不可执行）'}`, value: t.id }))}
              />
            </Form.Item>
          </Space>
        </Form>
      </Modal>

      <Modal
        title={rejecting ? `拒绝任务 · ${rejecting.task_id}` : '拒绝任务'}
        open={!!rejecting}
        onCancel={() => { setRejecting(null); setRejectComment('') }}
        onOk={() => void onConfirmReject()}
        okText="确认拒绝"
        okButtonProps={{ danger: true }}
        cancelText="取消"
        confirmLoading={!!rejecting && actingId === rejecting.id}
        destroyOnClose
      >
        <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
          拒绝后任务状态变为 REJECTED，并写入审批记录与事件；该操作仅超级管理员可执行。
        </Typography.Paragraph>
        <Input.TextArea rows={3} placeholder="拒绝原因（写入 reject_reason，可选）" value={rejectComment} onChange={(e) => setRejectComment(e.target.value)} />
      </Modal>
      <Drawer
        title={detail ? `测试任务 · ${detail.task_id}` : '测试任务'}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        width={720}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Space wrap>
              {detail.status === 'PLANNED' && (
                <>
                  <Button icon={<EditOutlined />} onClick={() => void openEdit(detail)}>编辑任务</Button>
                  <Popconfirm title="确认提交人工审批？" description="将再次经过 Policy Engine submit 阶段检查。" onConfirm={() => void onAction(detail, 'submit')} okText="提交" cancelText="取消">
                    <Button type="primary" loading={actingId === detail.id}>提交审批</Button>
                  </Popconfirm>
                </>
              )}
              {detail.status === 'SUBMITTED' && (
                <>
                  <Tooltip title={isSuperuser ? undefined : '仅超级管理员可审批'}>
                    <Popconfirm title="确认批准该任务？" description="批准后状态变为 APPROVED，可被执行。" onConfirm={() => void onAction(detail, 'approve')} okText="批准" cancelText="取消" disabled={!isSuperuser}>
                      <Button type="primary" disabled={!isSuperuser} loading={actingId === detail.id}>批准</Button>
                    </Popconfirm>
                  </Tooltip>
                  <Tooltip title={isSuperuser ? undefined : '仅超级管理员可审批'}>
                    <Button danger disabled={!isSuperuser} onClick={() => { setRejecting(detail); setRejectComment('') }}>拒绝</Button>
                  </Tooltip>
                </>
              )}
              {detail.status === 'APPROVED' && (
                <>
                  <Popconfirm title="确认执行该已批准任务？" description="将调用后端受限执行器并向隔离目标发起真实受限请求。" onConfirm={() => void onExecute(detail)} okText="执行" cancelText="取消">
                    <Button type="primary" icon={<PlayCircleOutlined />} loading={actingId === detail.id}>执行任务</Button>
                  </Popconfirm>
                  <Button loading={actingId === detail.id} onClick={() => void onAction(detail, 'pause')}>暂停</Button>
                </>
              )}
              {detail.status === 'PAUSED' && (
                <Button type="primary" loading={actingId === detail.id} onClick={() => void onAction(detail, 'resume')}>恢复任务</Button>
              )}
              {CANCELLABLE.has(detail.status) && (
                <Popconfirm title="确认取消该任务？" description="取消后任务不可再执行。" onConfirm={() => void onAction(detail, 'cancel')} okText="取消任务" cancelText="返回">
                  <Button danger loading={actingId === detail.id}>取消任务</Button>
                </Popconfirm>
              )}
              <Button icon={<ReloadOutlined />} loading={detailLoading} onClick={() => void loadDetail(detail)}>刷新详情</Button>
            </Space>

            <Tabs
              activeKey={detailTab}
              onChange={setDetailTab}
              items={[
                {
                  key: 'overview',
                  label: '概览',
                  children: (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                      <KvGrid
                        items={[
                          { label: '任务编号', value: <span className="mono">{detail.task_id}</span> },
                          { label: '任务名称', value: detail.name },
                          { label: '所属项目', value: `${detail.campaign_code ?? '—'} · ${detail.campaign_name ?? '—'}` },
                          { label: '测试环境', value: `${detail.environment_code ?? '—'} · ${detail.environment_name ?? '—'}` },
                          { label: '测试场景', value: `${detail.scenario_code ?? '—'} · ${detail.scenario_name ?? '—'}` },
                          { label: '测试工具', value: `${detail.tool_code ?? '—'} · ${detail.tool_name ?? '—'}（${detail.plugin_key ?? '—'}）` },
                          { label: '授权目标', value: <span className="mono">{detail.target}</span> },
                          { label: '优先级', value: <Tag>{`P${detail.priority}`}</Tag> },
                          { label: '当前状态', value: <StatusTag status={detail.status} /> },
                          { label: '策略决策', value: detail.policy_decision ? <StatusTag status={detail.policy_decision} text={POLICY_DECISION_LABELS[detail.policy_decision] ?? detail.policy_decision} /> : '—' },
                          { label: '创建时间', value: formatDateTime(detail.created_at) },
                          { label: '提交时间', value: formatDateTime(detail.submitted_at) },
                          { label: '批准时间', value: formatDateTime(detail.approved_at) },
                          { label: '开始 / 完成时间', value: `${formatDateTime(detail.started_at)} / ${formatDateTime(detail.completed_at)}` },
                        ]}
                      />
                      <div>
                        <Typography.Text strong>任务描述</Typography.Text>
                        <div style={{ marginTop: 4, fontSize: 13 }}>{detail.description || '—'}</div>
                      </div>
                      {detail.reject_reason && <Alert type="error" showIcon message="拒绝原因" description={detail.reject_reason} />}
                      {detail.policy && (
                        <Alert
                          type={detail.policy.decision === 'deny' ? 'error' : detail.policy.decision === 'requires_approval' ? 'warning' : 'success'}
                          showIcon
                          message={`策略评估（阶段 ${detail.policy.stage}）：${POLICY_DECISION_LABELS[detail.policy.decision] ?? detail.policy.decision}`}
                          description={
                            <div style={{ fontSize: 12 }}>
                              {detail.policy.reasons.length > 0 && <div>未通过原因：{detail.policy.reasons.join('；')}</div>}
                              {detail.policy.checks.map((c) => (
                                <div key={c.name}>{c.passed ? '✓' : '✗'} {c.name}：{c.detail}</div>
                              ))}
                            </div>
                          }
                        />
                      )}
                    </div>
                  ),
                },
                {
                  key: 'timeline',
                  label: `时间线（${detailEvents.length}）`,
                  children: detailEvents.length ? (
                    <Timeline
                      className="timeline-compact"
                      items={detailEvents.map((e) => ({
                        color: ['FAILED', 'REJECTED', 'BLOCKED', 'CANCELLED'].includes(e.status) ? 'red' : ['APPROVED', 'EXECUTED', 'RECEIVED'].includes(e.status) ? 'green' : 'blue',
                        children: (
                          <div>
                            <div style={{ fontSize: 12 }} className="muted">
                              {formatDateTime(e.created_at)} · <span className="mono">{e.event_type}</span> · {e.source}
                            </div>
                            <div style={{ fontSize: 13 }}>{e.message || e.action} <StatusTag status={e.status} /></div>
                          </div>
                        ),
                      }))}
                    />
                  ) : (
                    <div className="empty-hint">{detailLoading ? '加载中…' : '暂无任务事件'}</div>
                  ),
                },
                {
                  key: 'executions',
                  label: `执行历史（${detailExecutions.length}）`,
                  children: (
                    <Table<ApiTaskExecution>
                      rowKey="id"
                      size="small"
                      loading={detailLoading}
                      pagination={false}
                      dataSource={detailExecutions}
                      locale={{ emptyText: <div className="empty-hint">任务尚未实际执行（不虚构执行结果）</div> }}
                      expandable={{
                        expandedRowRender: (record) => (
                          <pre className="mono" style={{ fontSize: 12, margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                            {JSON.stringify(record.output, null, 2)}
                          </pre>
                        ),
                      }}
                      columns={[
                        { title: '执行编号', dataIndex: 'execution_id', width: 160, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                        { title: '执行器', dataIndex: 'runner_key', width: 180, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                        { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <StatusTag status={v} /> },
                        { title: '尝试', dataIndex: 'attempt_number', width: 60, align: 'center' as const },
                        { title: '开始时间', dataIndex: 'started_at', width: 150, render: (v: string | null) => formatDateTime(v) },
                        { title: '摘要', dataIndex: 'output_summary', render: (v: string | null, r) => v || r.error || '—' },
                      ]}
                    />
                  ),
                },
                {
                  key: 'evidence',
                  label: `证据（${detailEvidence.length}）`,
                  children: (
                    <Table<ApiEvidence>
                      rowKey="id"
                      size="small"
                      loading={detailLoading}
                      pagination={false}
                      dataSource={detailEvidence}
                      locale={{ emptyText: <div className="empty-hint">该任务尚未产生原始证据</div> }}
                      columns={[
                        { title: '证据编号', dataIndex: 'evidence_id', width: 170, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                        { title: '数据类型', dataIndex: 'data_type', width: 140, render: (v: string) => <Tag color="blue">{v}</Tag> },
                        { title: '大小', dataIndex: 'file_size', width: 80, render: (v: number) => `${v} B` },
                        { title: 'SHA-256', dataIndex: 'file_hash', width: 150, render: (v: string) => <Tooltip title={v}><span className="mono" style={{ fontSize: 12 }}>{v.slice(0, 16)}…</span></Tooltip> },
                        { title: '完整性', dataIndex: 'hash_verification_status', width: 100, render: (v: string) => <StatusTag status={v} /> },
                        { title: '捕获时间', dataIndex: 'captured_at', width: 150, render: (v: string) => formatDateTime(v) },
                      ]}
                    />
                  ),
                },
                {
                  key: 'policies',
                  label: `策略评估（${detailPolicies.length}）`,
                  children: detailPolicies.length ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      {detailPolicies.map((p) => (
                        <div key={p.id} style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 12 }}>
                          <Space wrap style={{ marginBottom: 6 }}>
                            <span className="mono" style={{ fontSize: 12 }}>{p.evaluation_id}</span>
                            <Tag>阶段：{p.stage}</Tag>
                            <StatusTag status={p.decision} text={POLICY_DECISION_LABELS[p.decision] ?? p.decision} />
                            <span className="muted" style={{ fontSize: 12 }}>{formatDateTime(p.created_at)}</span>
                          </Space>
                          <div style={{ fontSize: 12 }}>
                            {p.checks.map((c) => (
                              <div key={c.name}>{c.passed ? '✓' : '✗'} {c.name}：{c.detail}</div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-hint">{detailLoading ? '加载中…' : '暂无策略评估记录'}</div>
                  ),
                },
                {
                  key: 'approvals',
                  label: `审批记录（${detailApprovals.length}）`,
                  children: (
                    <Table<ApiTaskApproval>
                      rowKey="id"
                      size="small"
                      loading={detailLoading}
                      pagination={false}
                      dataSource={detailApprovals}
                      locale={{ emptyText: <div className="empty-hint">暂无审批记录</div> }}
                      columns={[
                        { title: '审批编号', dataIndex: 'approval_id', width: 160, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                        { title: '动作', dataIndex: 'action', width: 110, render: (v: string) => <Tag color={v === 'rejected' ? 'red' : v === 'approved' ? 'green' : 'blue'}>{APPROVAL_ACTION_LABELS[v] ?? v}</Tag> },
                        { title: '操作人', dataIndex: 'actor_id', width: 220, render: (v: string | null) => <span className="mono" style={{ fontSize: 12 }}>{v ?? '—'}</span> },
                        { title: '备注', dataIndex: 'comment', render: (v: string | null) => v || '—' },
                        { title: '时间', dataIndex: 'created_at', width: 150, render: (v: string) => formatDateTime(v) },
                      ]}
                    />
                  ),
                },
              ]}
            />
          </div>
        )}
      </Drawer>
    </div>
  )
}
