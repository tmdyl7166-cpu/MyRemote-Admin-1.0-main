import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Checkbox,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  ApiOutlined,
  ExperimentOutlined,
  PlusOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import KvGrid from '../components/KvGrid'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import {
  createLaboratory,
  listModeHistory,
  listOperationModes,
  restoreTest,
  switchOperationMode,
} from '../services/operationModes'
import { listEnvironments } from '../services/environments'
import { formatDateTime } from '../utils/project'
import type {
  ApiEnvironment,
  ApiLaboratory,
  ApiModeHistoryItem,
  ApiOperationModeOverview,
  OperationMode,
} from '../types/api'

const MODE_META: Record<OperationMode, { color: string; icon: React.ReactNode; note: string }> = {
  L1: { color: '#2563eb', icon: <SafetyCertificateOutlined />, note: '日常检查，低影响' },
  L2: { color: '#d97706', icon: <ExperimentOutlined />, note: '授权实验室内提高覆盖与仿真复杂度' },
  L3: { color: '#dc2626', icon: <ThunderboltOutlined />, note: '可销毁靶场内的高强度压力与恢复验证' },
}

const MODE_LABEL: Record<OperationMode, string> = {
  L1: '普通模式',
  L2: '破限模式',
  L3: '超限模式',
}

const EVIDENCE_LABEL: Record<string, string> = {
  summary: '汇总级证据',
  per_step: '逐步骤证据',
  per_step_full: '逐步骤 + 高频证据',
}

const DEFENSE_LABEL: Record<string, string> = {
  optional: '可选关联',
  best_effort: '尽力关联',
  required: '必须关联防御事件',
}

export default function OperationModesPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isAdmin = isAdminUser(session?.user)

  const [overview, setOverview] = useState<ApiOperationModeOverview | null>(null)
  const [history, setHistory] = useState<ApiModeHistoryItem[]>([])
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [selectedLab, setSelectedLab] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const [switchTarget, setSwitchTarget] = useState<OperationMode | null>(null)
  const [switchReason, setSwitchReason] = useState('')
  const [switchConfirmed, setSwitchConfirmed] = useState(false)
  const [switching, setSwitching] = useState(false)
  const [switchError, setSwitchError] = useState<string | null>(null)

  const [labModalOpen, setLabModalOpen] = useState(false)
  const [labForm] = Form.useForm()
  const [creatingLab, setCreatingLab] = useState(false)

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const data = await listOperationModes()
      setOverview(data)
      const first = selectedLab && data.items.some((item) => item.laboratory_id === selectedLab)
        ? selectedLab
        : data.items[0]?.laboratory_id ?? null
      setSelectedLab(first)
      setHistory(await listModeHistory(first ?? undefined))
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [message, selectedLab])

  useEffect(() => {
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!isAdmin) return
    listEnvironments()
      .then(setEnvironments)
      .catch(() => setEnvironments([]))
  }, [isAdmin])

  const lab: ApiLaboratory | null = useMemo(
    () => overview?.items.find((item) => item.laboratory_id === selectedLab) ?? null,
    [overview, selectedLab],
  )

  const onSelectLab = async (value: string) => {
    setSelectedLab(value)
    try {
      setHistory(await listModeHistory(value))
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const openSwitch = (mode: OperationMode) => {
    setSwitchTarget(mode)
    setSwitchReason('')
    setSwitchConfirmed(false)
    setSwitchError(null)
  }

  const submitSwitch = async () => {
    if (!lab || !switchTarget) return
    if (!switchConfirmed) {
      setSwitchError('必须先勾选确认：这是一次真实策略切换，会写入审计与策略版本')
      return
    }
    setSwitching(true)
    setSwitchError(null)
    try {
      const result = await switchOperationMode(lab.laboratory_id, switchTarget, switchReason)
      message.success(`已切换到 ${result.current_mode}，策略版本 ${result.policy_version}`)
      setSwitchTarget(null)
      await refresh()
    } catch (err) {
      setSwitchError(errorMessage(err))
    } finally {
      setSwitching(false)
    }
  }

  const runRestoreTest = async () => {
    if (!lab) return
    try {
      const result = await restoreTest(lab.laboratory_id)
      message.success(`恢复验证已记录：${String(result.restore_evidence.backend)}`)
      await refresh()
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const submitLab = async () => {
    const values = await labForm.validateFields()
    setCreatingLab(true)
    try {
      const payload = {
        name: values.name,
        description: values.description || null,
        environment_id: values.environment_id,
        isolation_kind: values.isolation_kind,
        max_mode: values.max_mode,
        snapshot_backend: values.snapshot_backend,
        snapshot_reference: values.snapshot_reference || null,
        budget:
          values.max_requests_per_task || values.max_steps
            ? {
                max_requests_per_task: values.max_requests_per_task ?? 0,
                max_steps: values.max_steps ?? 0,
                max_parallel: values.max_parallel ?? 1,
              }
            : null,
      }
      const created = await createLaboratory(payload)
      message.success(`实验室已登记：${created.laboratory_id}`)
      setLabModalOpen(false)
      labForm.resetFields()
      setSelectedLab(created.laboratory_id)
      await refresh()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setCreatingLab(false)
    }
  }

  const historyColumns: TableColumnsType<ApiModeHistoryItem> = [
    { title: '时间', dataIndex: 'created_at', width: 170, render: (value: string) => formatDateTime(value) },
    { title: '实验室', dataIndex: 'laboratory_name', width: 160 },
    {
      title: '变更',
      dataIndex: 'to_mode',
      width: 140,
      render: (_: string, row) => (
        <Space size={4}>
          <Tag>{row.from_mode ?? '—'}</Tag>
          <span>→</span>
          <Tag color={MODE_META[row.to_mode].color}>{row.to_mode}</Tag>
        </Space>
      ),
    },
    { title: '策略版本', dataIndex: 'policy_version', width: 150, render: (value: string) => value ?? '—' },
    { title: '操作者', dataIndex: 'actor_name', width: 120, render: (value: string) => value ?? '—' },
    { title: '理由', dataIndex: 'reason', render: (value: string) => value || '—' },
  ]

  return (
    <div className="page-container">
      <PageHeader
        title="攻防模式控制"
        subtitle="超级管理员独占的三级执行策略：切换写入审计与不可变策略版本，任务执行前由策略引擎校验一致性"
        extra={
          <Space>
            {isAdmin && (
              <Button icon={<PlusOutlined />} onClick={() => setLabModalOpen(true)}>
                登记实验室
              </Button>
            )}
            <Button icon={<ReloadOutlined />} onClick={() => void refresh()} loading={loading}>
              刷新
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="三档是策略差异，不是按钮皮肤"
        description={
          <span>
            L1 常规检查；L2 在已授权并通过隔离验证的实验室内提高覆盖与对抗仿真复杂度；L3 仅在可销毁靶场内做高强度压力与恢复验证。
            三种模式都不绕过授权、不做隐蔽感染、不窃取真实凭据、不控制未授权设备；模式只改变强度、覆盖与仿真复杂度。
          </span>
        }
      />

      {!isAdmin && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="当前身份为观察者：可查看模式与历史，不能切换模式或登记实验室"
        />
      )}

      {overview && overview.items.length === 0 ? (
        <PanelCard title="实验室">
          <Empty description="尚未登记实验室。管理员可先登记实验室（绑定一个已通过检查的测试环境），再切换模式。" />
        </PanelCard>
      ) : (
        <PanelCard
          title="实验室"
          hint="一个实验室绑定一个测试环境，模式只在实验室内生效"
          extra={
            <Select
              style={{ minWidth: 280 }}
              value={selectedLab ?? undefined}
              onChange={(value) => void onSelectLab(value)}
              placeholder="选择实验室"
              options={(overview?.items ?? []).map((item) => ({
                value: item.laboratory_id,
                label: `${item.name}（${item.laboratory_id}）`,
              }))}
            />
          }
        >
          {lab && (
            <>
              <KvGrid
                items={[
                  { label: '实验室编号', value: lab.laboratory_id },
                  { label: '绑定环境', value: `${lab.environment_name ?? '—'}（${lab.environment_ref ?? '—'}）` },
                  { label: '隔离形态', value: lab.isolation_kind },
                  { label: '最高允许模式', value: `L${lab.max_mode}` },
                  { label: '可销毁后端', value: lab.snapshot_backend === 'none' ? '未登记（L3 不可用）' : `${lab.snapshot_backend} / ${lab.snapshot_reference ?? '—'}` },
                  {
                    label: '资源预算',
                    value: lab.budget
                      ? `请求 ≤ ${lab.budget.max_requests_per_task ?? '—'} / 步骤 ≤ ${lab.budget.max_steps ?? '—'} / 并发 ≤ ${lab.budget.max_parallel ?? '—'}`
                      : '未声明',
                  },
                  { label: '恢复验证', value: lab.restore_verified_at ? `${formatDateTime(lab.restore_verified_at)}（${lab.restore_verified_by ?? '—'}）` : '未验证' },
                  { label: '当前模式', value: lab.current_mode ? `${lab.current_mode} · ${lab.mode_policy_version ?? '—'}` : '未切换（按 L1 执行）' },
                ]}
              />
              <Space style={{ marginTop: 12 }}>
                <Button size="small" icon={<ApiOutlined />} onClick={() => void runRestoreTest()} disabled={!isAdmin}>
                  执行恢复验证
                </Button>
                <Typography.Text type="secondary">
                  恢复验证会真实检查可销毁后端是否可用；没有后端时后端直接拒绝，不会伪造通过。
                </Typography.Text>
              </Space>
            </>
          )}
        </PanelCard>
      )}

      <div
        className="stat-grid"
        style={{ marginTop: 16, gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))' }}
      >
        {(overview?.modes ?? []).map((policy) => {
          const availability = lab?.available_modes?.[policy.mode]
          const isCurrent = lab?.current_mode === policy.mode
          const meta = MODE_META[policy.mode]
          return (
            <PanelCard
              key={policy.mode}
              className="mode-card"
              // 卡片内容较长：允许换行，避免长 blocker 文本溢出卡片边界

              title={
                <Space>
                  <span style={{ color: meta.color }}>{meta.icon}</span>
                  <span>
                    {policy.label} {policy.mode}
                  </span>
                  {isCurrent && <Tag color={meta.color}>当前</Tag>}
                </Space>
              }
              extra={
                availability ? (
                  <Tag color={availability.available ? 'green' : 'default'}>
                    {availability.available ? '可切换' : '受阻'}
                  </Tag>
                ) : null
              }
            >
              <Typography.Paragraph type="secondary" style={{ minHeight: 44 }}>
                {policy.purpose}
              </Typography.Paragraph>
              <KvGrid
                items={[
                  { label: '并发上限', value: policy.max_parallel_executions },
                  { label: '步骤上限', value: policy.max_steps_per_task },
                  { label: '证据策略', value: EVIDENCE_LABEL[policy.evidence_policy] ?? policy.evidence_policy },
                  { label: '防御关联', value: DEFENSE_LABEL[policy.defense_correlation] ?? policy.defense_correlation },
                ]}
              />
              {availability && availability.blockers.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  {availability.blockers.map((blocker) => (
                    <div key={blocker.name}>
                      <Typography.Text
                        type="danger"
                        style={{ fontSize: 12, display: 'block', whiteSpace: 'normal', overflowWrap: 'anywhere' }}
                      >
                        · {blocker.detail}
                      </Typography.Text>
                    </div>
                  ))}
                </div>
              )}
              <Tooltip title={isCurrent ? '当前已处于该模式' : !isAdmin ? '仅超级管理员可切换' : undefined}>
                <Button
                  block
                  style={{ marginTop: 12 }}
                  type={isCurrent ? 'default' : 'primary'}
                  disabled={!isAdmin || isCurrent || !availability?.available}
                  onClick={() => openSwitch(policy.mode)}
                >
                  {isCurrent ? '当前模式' : `切换到${policy.label}`}
                </Button>
              </Tooltip>
            </PanelCard>
          )
        })}
      </div>

      <PanelCard title="切换历史与审计" hint="每条记录包含当时全部前置检查与冻结的策略版本" className="mt-16">
        <Table<ApiModeHistoryItem>
          rowKey="history_id"
          size="small"
          loading={loading}
          columns={historyColumns}
          dataSource={history}
          pagination={{ pageSize: 8, hideOnSinglePage: true }}
          expandable={{
            expandedRowRender: (row) => (
              <Space direction="vertical" size={2}>
                {(row.checks ?? []).map((check) => (
                  <Typography.Text key={check.name} type={check.passed ? 'success' : 'danger'} style={{ fontSize: 12 }}>
                    {check.passed ? '✓' : '✗'} {check.name}：{check.detail}
                  </Typography.Text>
                ))}
              </Space>
            ),
          }}
        />
      </PanelCard>

      <Modal
        title={switchTarget ? `切换到 ${MODE_LABEL[switchTarget]}（${switchTarget}）` : ''}
        open={switchTarget !== null}
        onCancel={() => setSwitchTarget(null)}
        onOk={() => void submitSwitch()}
        okText="确认切换"
        okButtonProps={{ loading: switching, danger: switchTarget === 'L3' }}
      >
        {switchTarget && (
          <Space direction="vertical" style={{ width: '100%' }}>
            <Typography.Text type="secondary">
              目标：{lab?.name}（{lab?.laboratory_id}） · {MODE_META[switchTarget].note}
            </Typography.Text>
            <Input.TextArea
              rows={3}
              value={switchReason}
              onChange={(event) => setSwitchReason(event.target.value)}
              placeholder="填写切换理由（L2/L3 至少 8 个字符，会写入审计）"
            />
            <Checkbox checked={switchConfirmed} onChange={(event) => setSwitchConfirmed(event.target.checked)}>
              我确认这是一次真实策略切换：会冻结新的策略版本，并在执行前影响任务校验
            </Checkbox>
            {switchError && <Alert type="error" showIcon message={switchError} />}
          </Space>
        )}
      </Modal>

      <Modal
        title="登记实验室"
        open={labModalOpen}
        onCancel={() => setLabModalOpen(false)}
        onOk={() => void submitLab()}
        okText="登记"
        confirmLoading={creatingLab}
      >
        <Form form={labForm} layout="vertical" initialValues={{ isolation_kind: 'container', max_mode: 2, snapshot_backend: 'none' }}>
          <Form.Item name="name" label="实验室名称" rules={[{ required: true, min: 2 }]}>
            <Input placeholder="例如：Web 应用防御实验室" />
          </Form.Item>
          <Form.Item name="environment_id" label="绑定测试环境" rules={[{ required: true }]} extra="环境必须已通过检查并处于 active 状态才能切换 L2/L3">
            <Select
              placeholder="选择环境"
              options={environments.map((env) => ({
                value: env.id,
                label: `${env.name}（${env.environment_id} · ${env.status}）`,
              }))}
            />
          </Form.Item>
          <Space size="large">
            <Form.Item name="isolation_kind" label="隔离形态" rules={[{ required: true }]}>
              <Select
                style={{ width: 180 }}
                options={[
                  { value: 'loopback', label: 'loopback（本机回环）' },
                  { value: 'container', label: 'container（容器靶场）' },
                  { value: 'isolated_network', label: 'isolated_network（隔离网络）' },
                  { value: 'vm', label: 'vm（虚拟机）' },
                ]}
              />
            </Form.Item>
            <Form.Item name="max_mode" label="最高允许模式" rules={[{ required: true }]}>
              <Select
                style={{ width: 160 }}
                options={[
                  { value: 1, label: 'L1 普通' },
                  { value: 2, label: 'L2 破限' },
                  { value: 3, label: 'L3 超限' },
                ]}
              />
            </Form.Item>
          </Space>
          <Space size="large">
            <Form.Item name="snapshot_backend" label="可销毁后端" rules={[{ required: true }]}>
              <Select
                style={{ width: 180 }}
                options={[
                  { value: 'none', label: 'none（无，L3 不可用）' },
                  { value: 'docker', label: 'docker' },
                  { value: 'vm', label: 'vm' },
                ]}
              />
            </Form.Item>
            <Form.Item name="snapshot_reference" label="快照标识">
              <Input style={{ width: 220 }} placeholder="镜像名或快照 ID" />
            </Form.Item>
          </Space>
          <Space size="large">
            <Form.Item name="max_requests_per_task" label="单任务请求上限">
              <InputNumber min={0} style={{ width: 150 }} />
            </Form.Item>
            <Form.Item name="max_steps" label="单任务步骤上限">
              <InputNumber min={0} style={{ width: 150 }} />
            </Form.Item>
            <Form.Item name="max_parallel" label="最大并发">
              <InputNumber min={1} max={8} style={{ width: 120 }} />
            </Form.Item>
          </Space>
        </Form>
      </Modal>
    </div>
  )
}
