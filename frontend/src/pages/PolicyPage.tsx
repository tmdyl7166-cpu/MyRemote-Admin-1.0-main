import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { approveTask, listTaskPolicyEvaluations, listTasks, rejectTask } from '../services/tasks'
import { formatDateTime } from '../utils/project'
import type { ApiPolicyEvaluationRecord, ApiTask } from '../types/api'

interface EvaluationRow extends ApiPolicyEvaluationRecord {
  taskCode: string
  taskName: string
  taskStatus: string
}

const POLICY_DECISION_LABELS: Record<string, string> = {
  allow: '允许',
  deny: '拒绝',
  requires_approval: '需人工审批',
}

const STAGE_LABELS: Record<string, string> = {
  create: '创建',
  submit: '提交',
  approve: '批准',
  execute: '执行',
}

export default function PolicyPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isSuperuser = session?.user.is_superuser === true

  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [evaluations, setEvaluations] = useState<EvaluationRow[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [decisionFilter, setDecisionFilter] = useState<string>()
  const [stageFilter, setStageFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [detail, setDetail] = useState<EvaluationRow | null>(null)
  const [actingId, setActingId] = useState<string | null>(null)
  const [rejecting, setRejecting] = useState<ApiTask | null>(null)
  const [rejectComment, setRejectComment] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const taskData = await listTasks()
      setTasks(taskData)
      const lists = await Promise.all(
        taskData.map(async (task) => {
          try {
            const rows = await listTaskPolicyEvaluations(task.id)
            return rows.map((row) => ({
              ...row,
              taskCode: task.task_id,
              taskName: task.name,
              taskStatus: task.status,
            }))
          } catch {
            // 单任务评估记录读取失败不伪造数据，跳过该任务
            return []
          }
        }),
      )
      const flat = lists.flat().sort((a, b) => (String(a.created_at) < String(b.created_at) ? 1 : -1))
      setEvaluations(flat)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const pendingTasks = useMemo(() => tasks.filter((t) => t.status === 'SUBMITTED'), [tasks])

  const filteredEvaluations = useMemo(
    () =>
      evaluations.filter(
        (e) => (!decisionFilter || e.decision === decisionFilter) && (!stageFilter || e.stage === stageFilter),
      ),
    [evaluations, decisionFilter, stageFilter],
  )

  const decide = async (task: ApiTask, kind: 'approve' | 'reject', comment?: string) => {
    setActingId(task.id)
    try {
      const updated = kind === 'approve' ? await approveTask(task.id, comment) : await rejectTask(task.id, comment)
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)))
      message.success(
        kind === 'approve'
          ? `任务 ${updated.task_id} 已批准（${updated.status}），审批记录已写入后端`
          : `任务 ${updated.task_id} 已拒绝（${updated.status}），拒绝原因已写入后端`,
      )
      setRejecting(null)
      setRejectComment('')
      await load()
    } catch (err) {
      message.error(`审批操作失败：${errorMessage(err)}`)
    } finally {
      setActingId(null)
    }
  }

  const evaluationColumns: TableColumnsType<EvaluationRow> = [
    { title: '评估编号', dataIndex: 'evaluation_id', width: 160, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '任务', key: 'task', width: 220, render: (_, r) => <div><div>{r.taskCode}</div><div className="muted" style={{ fontSize: 12 }}>{r.taskName}</div></div> },
    { title: '任务状态', dataIndex: 'taskStatus', width: 110, render: (v: string) => <StatusTag status={v} /> },
    { title: '评估阶段', dataIndex: 'stage', width: 100, render: (v: string) => <Tag>{STAGE_LABELS[v] ?? v}</Tag> },
    { title: '决策', dataIndex: 'decision', width: 120, render: (v: string) => <StatusTag status={v} text={POLICY_DECISION_LABELS[v] ?? v} /> },
    { title: '通过 / 总检查项', key: 'checks', width: 130, render: (_, r) => `${r.checks.filter((c) => c.passed).length} / ${r.checks.length}` },
    { title: '未通过原因', dataIndex: 'reasons', render: (v: string[]) => (v.length ? v.join('；') : '—') },
    { title: '评估时间', dataIndex: 'created_at', width: 160, render: (v: string) => formatDateTime(v) },
    { title: '操作', key: 'actions', width: 80, fixed: 'right' as const, render: (_, r) => <Button type="link" size="small" onClick={() => setDetail(r)}>详情</Button> },
  ]

  const approvalColumns: TableColumnsType<ApiTask> = [
    { title: '任务编号', dataIndex: 'task_id', width: 160, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '任务名称', dataIndex: 'name', width: 220 },
    { title: '所属项目', dataIndex: 'campaign_code', width: 140, render: (v: string | null, r) => v ?? r.campaign_name ?? '—' },
    { title: '测试场景', dataIndex: 'scenario_name', width: 170, render: (v: string | null, r) => (v ? `${v}（${r.scenario_code ?? '—'}）` : '—') },
    { title: '测试工具', dataIndex: 'tool_name', width: 160, render: (v: string | null) => v ?? '—' },
    { title: '授权目标', dataIndex: 'target', width: 130, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '策略决策', dataIndex: 'policy_decision', width: 110, render: (v: string | null) => (v ? <StatusTag status={v} text={POLICY_DECISION_LABELS[v] ?? v} /> : '—') },
    { title: '提交时间', dataIndex: 'submitted_at', width: 160, render: (v: string | null) => formatDateTime(v) },
    {
      title: '操作',
      key: 'actions',
      width: 150,
      fixed: 'right' as const,
      render: (_, r) => (
        <Space size={4}>
          <Tooltip title={isSuperuser ? undefined : '仅超级管理员可审批'}>
            <Popconfirm title={`确认批准任务 ${r.task_id}？`} onConfirm={() => void decide(r, 'approve')} okText="批准" cancelText="取消" disabled={!isSuperuser}>
              <Button type="link" size="small" disabled={!isSuperuser} loading={actingId === r.id}>批准</Button>
            </Popconfirm>
          </Tooltip>
          <Tooltip title={isSuperuser ? undefined : '仅超级管理员可审批'}>
            <Button type="link" size="small" danger disabled={!isSuperuser} onClick={() => { setRejecting(r); setRejectComment('') }}>拒绝</Button>
          </Tooltip>
        </Space>
      ),
    },
  ]

  const observedChecks = useMemo(() => {
    const counter = new Map<string, { name: string; passed: number; failed: number; detail: string }>()
    evaluations.forEach((ev) => {
      ev.checks.forEach((c) => {
        const prev = counter.get(c.name) ?? { name: c.name, passed: 0, failed: 0, detail: c.detail }
        if (c.passed) prev.passed += 1
        else prev.failed += 1
        if (!c.passed) prev.detail = c.detail
        counter.set(c.name, prev)
      })
    })
    return Array.from(counter.values()).sort((a, b) => b.failed - a.failed || a.name.localeCompare(b.name))
  }, [evaluations])

  const evaluationsTab = (
    <>
      <div className="filter-bar">
        <Select placeholder="决策结果" allowClear style={{ width: 150 }} value={decisionFilter} onChange={setDecisionFilter} options={[{ label: '允许', value: 'allow' }, { label: '拒绝', value: 'deny' }, { label: '需人工审批', value: 'requires_approval' }]} />
        <Select placeholder="评估阶段" allowClear style={{ width: 140 }} value={stageFilter} onChange={setStageFilter} options={Object.keys(STAGE_LABELS).map((k) => ({ label: `${STAGE_LABELS[k]}（${k}）`, value: k }))} />
        <div className="filter-spacer" />
        <span className="muted">共 {filteredEvaluations.length} 条真实策略评估记录（来自各任务 /policy-evaluations）</span>
      </div>
      <PanelCard title="任务策略评估记录" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={evaluationColumns}
          dataSource={filteredEvaluations}
          pagination={{ current: page, pageSize: 8, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
          scroll={{ x: 1400 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '策略评估记录加载失败' : '暂无策略评估记录，创建或提交任务后由后端 Policy Engine 生成'}</div> }}
        />
      </PanelCard>
    </>
  )

  const approvalsTab = (
    <PanelCard title="待人工审批任务（SUBMITTED）" hint={<DataSourceTag source="real" />}>
      {!isSuperuser && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }} message="当前账号无审批权限" description="只有超级管理员可以调用批准 / 拒绝接口（后端会返回 403）。" />
      )}
      <Table
        rowKey="id"
        size="middle"
        loading={loading}
        columns={approvalColumns}
        dataSource={pendingTasks}
        pagination={false}
        scroll={{ x: 1500 }}
        locale={{ emptyText: <div className="empty-hint">当前没有处于 SUBMITTED 状态、等待人工审批的任务</div> }}
      />
    </PanelCard>
  )

  const configTab = (
    <>
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message="策略规则管理接口尚未提供（后续开发）"
        description="后端当前没有策略规则 CRUD API。Policy Engine 的授权规则由后端代码强制执行，前端不提供规则开关或新建规则入口，避免让用户误以为前端修改会改变后端策略。"
      />
      <PanelCard title="后端 Policy Engine 实际执行过的检查项（来自真实评估记录）" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="name"
          size="small"
          pagination={false}
          dataSource={observedChecks}
          locale={{ emptyText: <div className="empty-hint">暂无真实策略评估记录，无法回溯检查项</div> }}
          columns={[
            { title: '检查项', dataIndex: 'name', width: 280, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            { title: '通过次数', dataIndex: 'passed', width: 110, align: 'center' as const },
            { title: '失败次数', dataIndex: 'failed', width: 110, align: 'center' as const, render: (v: number) => (v > 0 ? <Tag color="red">{v}</Tag> : <Tag color="green">0</Tag>) },
            { title: '最近失败原因', dataIndex: 'detail' },
          ]}
        />
      </PanelCard>
      <PanelCard title="尚未实现的策略配置能力" hint={<Tag>后续开发</Tag>}>
        <div className="muted" style={{ lineHeight: 2 }}>
          1. 策略规则列表 / 新建 / 启停 API：尚未实现（后续阶段提供，并保持后端为唯一授权权威）。<br />
          2. 角色权限矩阵（RBAC）配置 API：尚未实现；当前后端仅区分超级管理员与普通用户。<br />
          3. 防御响应策略（UDA-Manager 只读对接）：尚未接入。<br />
          说明：AI 引擎不具备任何角色权限，不得绕过 Policy Engine 或人工审批。
        </div>
      </PanelCard>
    </>
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="Policy & Permissions · 策略与权限"
        subtitle="真实任务策略评估记录与人工审批队列（数据来自 /api/v1/tasks 与 /api/v1/tasks/{ref}/policy-evaluations）"
        extra={<Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>}
      />
      <div className="demo-banner info">
        <SafetyCertificateOutlined />
        <div>后端 Policy Engine 是执行授权的唯一权威机制；前端只展示真实评估结果并发起合法审批请求，不提供会冒充后端策略配置的规则开关。</div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="策略数据加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="策略评估记录" value={evaluations.length} icon={<SafetyCertificateOutlined />} color="#2563eb" foot="后端真实保存的评估记录" />
        <StatCard title="拒绝（deny）" value={evaluations.filter((e) => e.decision === 'deny').length} icon={<SafetyCertificateOutlined />} color="#dc2626" foot="被 Policy Engine 拒绝的评估" onClick={() => setDecisionFilter('deny')} />
        <StatCard title="需人工审批" value={evaluations.filter((e) => e.decision === 'requires_approval').length} icon={<SafetyCertificateOutlined />} color="#d97706" foot="requires_approval 评估记录" onClick={() => setDecisionFilter('requires_approval')} />
        <StatCard title="待审批任务" value={pendingTasks.length} icon={<SafetyCertificateOutlined />} color="#7c3aed" foot="SUBMITTED 状态，需超级管理员处理" />
      </div>

      <Tabs
        defaultActiveKey="evaluations"
        items={[
          { key: 'evaluations', label: `策略评估记录（${evaluations.length}）`, children: evaluationsTab },
          { key: 'approvals', label: `待审批任务（${pendingTasks.length}）`, children: approvalsTab },
          { key: 'config', label: '策略配置（后续开发）', children: configTab },
        ]}
      />

      <Drawer
        title={detail ? `策略评估 · ${detail.evaluation_id}` : '策略评估'}
        open={!!detail}
        onClose={() => setDetail(null)}
        width={620}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <KvGrid
              items={[
                { label: '评估编号', value: <span className="mono">{detail.evaluation_id}</span> },
                { label: '评估阶段', value: <Tag>{STAGE_LABELS[detail.stage] ?? detail.stage}</Tag> },
                { label: '决策', value: <StatusTag status={detail.decision} text={POLICY_DECISION_LABELS[detail.decision] ?? detail.decision} /> },
                { label: '关联任务', value: `${detail.taskCode} · ${detail.taskName}` },
                { label: '任务状态', value: <StatusTag status={detail.taskStatus} /> },
                { label: '评估时间', value: formatDateTime(detail.created_at) },
              ]}
            />
            <div>
              <Typography.Text strong>未通过原因</Typography.Text>
              {detail.reasons.length ? (
                <ul style={{ marginTop: 6, paddingLeft: 20, fontSize: 13 }}>
                  {detail.reasons.map((r) => <li key={r}>{r}</li>)}
                </ul>
              ) : (
                <div className="muted" style={{ marginTop: 4 }}>无（本次评估未产生拒绝原因）</div>
              )}
            </div>
            <div>
              <Typography.Text strong>检查项明细（{detail.checks.length}）</Typography.Text>
              <Table
                rowKey="name"
                size="small"
                style={{ marginTop: 8 }}
                pagination={false}
                dataSource={detail.checks}
                columns={[
                  { title: '检查项', dataIndex: 'name', width: 210, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                  { title: '结果', dataIndex: 'passed', width: 80, render: (v: boolean) => (v ? <Tag color="green">通过</Tag> : <Tag color="red">未通过</Tag>) },
                  { title: '说明', dataIndex: 'detail' },
                ]}
              />
            </div>
          </div>
        )}
      </Drawer>

      <Modal
        title={rejecting ? `拒绝任务 · ${rejecting.task_id}` : '拒绝任务'}
        open={!!rejecting}
        onCancel={() => { setRejecting(null); setRejectComment('') }}
        onOk={() => rejecting && void decide(rejecting, 'reject', rejectComment.trim() || undefined)}
        okText="确认拒绝"
        okButtonProps={{ danger: true }}
        cancelText="取消"
        confirmLoading={!!rejecting && actingId === rejecting.id}
        destroyOnClose
      >
        <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
          拒绝后任务状态变为 REJECTED，并写入审批记录与事件；该操作调用真实后端 API，仅超级管理员可执行。
        </Typography.Paragraph>
        <Input.TextArea rows={3} placeholder="拒绝原因（写入 reject_reason，可选）" value={rejectComment} onChange={(e) => setRejectComment(e.target.value)} />
      </Modal>
    </div>
  )
}
