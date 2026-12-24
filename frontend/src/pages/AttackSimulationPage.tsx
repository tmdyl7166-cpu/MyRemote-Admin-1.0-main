import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Checkbox,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { EditOutlined, PlusOutlined, ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { createScenario, listScenarios, updateScenario } from '../services/scenarios'
import { listTools } from '../services/tools'
import { formatDateTime } from '../utils/project'
import type { ApiScenario, ApiTool, ScenarioCreatePayload } from '../types/api'

interface ScenarioFormValues {
  scenario_id?: string
  name: string
  category: string
  version: string
  description: string
  risk_level: string
  authorization_requirement: string
  status: string
  allowed_tools: string[]
  expected_result: string
  isolation_levels: string[]
  environment_types: string[]
  target_types: string[]
  requires_isolation_verified: boolean
}

const CATEGORY_LABELS: Record<string, string> = {
  web_security: 'Web 安全',
  authentication: '身份认证',
  authorization: '访问控制',
  network_security: '网络安全',
  application_security: '应用安全',
  data_integrity: '数据完整性',
  defense_validation: '防御检测验证',
  wallet_security: '钱包安全',
}

const SCENARIO_STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  active: '可用（active）',
  archived: '已归档',
}

const ISOLATION_OPTIONS = [
  { label: '严格隔离（strict）', value: 'strict' },
  { label: '隔离沙箱（isolated）', value: 'isolated' },
]

const ENV_TYPE_OPTIONS = [
  { label: '容器沙箱（container）', value: 'container' },
  { label: '隔离测试网络（isolated_network）', value: 'isolated_network' },
  { label: '测试虚拟机（vm）', value: 'vm' },
  { label: '本地受限节点（local）', value: 'local' },
]

const TARGET_TYPE_OPTIONS = [
  { label: 'Web 测试服务', value: 'web_service' },
  { label: '认证测试服务', value: 'auth_service' },
  { label: '数据接收端', value: 'receiver_endpoint' },
  { label: '隔离测试链', value: 'wallet_test_chain' },
]

export default function AttackSimulationPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isSuperuser = session?.user.is_superuser === true

  const [scenarios, setScenarios] = useState<ApiScenario[]>([])
  const [tools, setTools] = useState<ApiTool[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>()
  const [statusFilter, setStatusFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<ApiScenario | null>(null)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [form] = Form.useForm<ScenarioFormValues>()

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [scenarioData, toolData] = await Promise.all([listScenarios(), listTools()])
      setScenarios(scenarioData)
      setTools(toolData)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const detail = useMemo(() => scenarios.find((s) => s.id === detailId) ?? null, [scenarios, detailId])

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({
      version: '1.0',
      risk_level: 'low',
      authorization_requirement: 'task-approval',
      status: 'draft',
      allowed_tools: [],
      isolation_levels: ['strict', 'isolated'],
      environment_types: ['container', 'isolated_network', 'vm'],
      requires_isolation_verified: true,
    })
    setModalOpen(true)
  }

  const openEdit = (record: ApiScenario) => {
    setEditing(record)
    const cond = record.execution_conditions ?? {}
    form.setFieldsValue({
      scenario_id: record.scenario_id,
      name: record.name,
      category: record.category,
      version: record.version,
      description: record.description ?? '',
      risk_level: record.risk_level,
      authorization_requirement: record.authorization_requirement,
      status: record.status,
      allowed_tools: record.allowed_tools ?? [],
      expected_result: record.expected_result ?? '',
      isolation_levels: Array.isArray(cond.isolation_levels) ? (cond.isolation_levels as string[]) : [],
      environment_types: Array.isArray(cond.environment_types) ? (cond.environment_types as string[]) : [],
      target_types: Array.isArray(cond.target_types) ? (cond.target_types as string[]) : [],
      requires_isolation_verified: cond.requires_isolation_verified === true,
    })
    setModalOpen(true)
  }
  const onSubmit = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      const execution_conditions = {
        ...(editing?.execution_conditions ?? {}),
        isolation_levels: values.isolation_levels ?? [],
        environment_types: values.environment_types ?? [],
        target_types: values.target_types ?? [],
        requires_isolation_verified: values.requires_isolation_verified === true,
      }
      const payload: ScenarioCreatePayload = {
        scenario_id: editing ? undefined : values.scenario_id?.trim() || undefined,
        name: values.name.trim(),
        category: values.category,
        version: values.version.trim(),
        description: values.description.trim(),
        risk_level: values.risk_level,
        authorization_requirement: values.authorization_requirement,
        status: values.status,
        allowed_tools: values.allowed_tools ?? [],
        expected_result: values.expected_result.trim(),
        execution_conditions,
      }
      if (editing) {
        const updated = await updateScenario(editing.id, payload)
        setScenarios((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
        message.success(`场景 ${updated.scenario_id} 已保存到后端`)
      } else {
        const created = await createScenario(payload)
        setScenarios((prev) => [created, ...prev])
        message.success(`场景 ${created.scenario_id} 已创建并写入后端`)
      }
      setModalOpen(false)
    } catch (err) {
      message.error(`保存失败：${errorMessage(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const onSetStatus = async (record: ApiScenario, status: string) => {
    try {
      const updated = await updateScenario(record.id, { status })
      setScenarios((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
      message.success(`场景 ${updated.scenario_id} 状态已更新为 ${SCENARIO_STATUS_LABELS[updated.status] ?? updated.status}`)
    } catch (err) {
      message.error(`状态更新失败：${errorMessage(err)}`)
    }
  }

  const filtered = useMemo(
    () =>
      scenarios.filter((s) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          s.name.toLowerCase().includes(kw) ||
          s.scenario_id.toLowerCase().includes(kw) ||
          (s.description ?? '').toLowerCase().includes(kw)
        return hitKw && (!categoryFilter || s.category === categoryFilter) && (!statusFilter || s.status === statusFilter)
      }),
    [scenarios, keyword, categoryFilter, statusFilter],
  )

  const columns: TableColumnsType<ApiScenario> = [
    { title: '场景编号', dataIndex: 'scenario_id', width: 140 },
    { title: '场景名称', dataIndex: 'name', render: (v: string, r) => <a onClick={() => setDetailId(r.id)}>{v}</a> },
    { title: '类别', dataIndex: 'category', width: 130, render: (v: string) => <Tag color="blue">{CATEGORY_LABELS[v] ?? v}</Tag> },
    { title: '版本', dataIndex: 'version', width: 70 },
    { title: '风险等级', dataIndex: 'risk_level', width: 90, render: (v: string) => <StatusTag status={v} /> },
    { title: '授权要求', dataIndex: 'authorization_requirement', width: 140, render: (v: string) => <StatusTag status={v} /> },
    { title: '允许工具', dataIndex: 'allowed_tools', width: 210, render: (list: string[]) => (list.length ? list.map((t) => <Tag key={t} className="mono" style={{ fontSize: 11 }}>{t}</Tag>) : <span className="muted">未配置</span>) },
    { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => <StatusTag status={v} text={SCENARIO_STATUS_LABELS[v] ?? v} /> },
    { title: '更新时间', dataIndex: 'updated_at', width: 160, render: (v: string | null) => formatDateTime(v) },
    {
      title: '操作',
      key: 'actions',
      width: 190,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button size="small" type="link" onClick={() => setDetailId(r.id)}>详情</Button>
          <Tooltip title={isSuperuser ? undefined : '仅超级管理员可维护场景库'}>
            <Button size="small" type="link" icon={<EditOutlined />} disabled={!isSuperuser} onClick={() => openEdit(r)}>编辑</Button>
          </Tooltip>
          <Tooltip title={isSuperuser ? undefined : '仅超级管理员可维护场景库'}>
            <Button size="small" type="link" disabled={!isSuperuser} onClick={() => void onSetStatus(r, r.status === 'archived' ? 'active' : 'archived')}>
              {r.status === 'archived' ? '启用' : '归档'}
            </Button>
          </Tooltip>
        </Space>
      ),
    },
  ]
  return (
    <div className="page-wrap">
      <PageHeader
        title="Attack Simulation · 攻击模拟场景库"
        subtitle="管理授权测试场景、执行条件、允许工具与证据要求（数据来自后端 /api/v1/scenarios）"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            <Tooltip title={isSuperuser ? undefined : '仅超级管理员可新增场景'}>
              <Button type="primary" icon={<PlusOutlined />} onClick={openCreate} disabled={!isSuperuser}>新建测试场景</Button>
            </Tooltip>
          </Space>
        }
      />
      <div className="demo-banner danger">
        <ThunderboltOutlined />
        <div>
          所有场景仅面向自建 / 专用 / 明确授权的隔离测试环境；场景为 active 且环境通过隔离检查、工具在允许列表内时，任务才可能通过 Policy Engine。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="场景库加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="场景总数" value={scenarios.length} icon={<ThunderboltOutlined />} color="#2563eb" foot="后端真实场景记录" onClick={() => { setStatusFilter(undefined); setPage(1) }} />
        <StatCard title="可用（active）" value={scenarios.filter((s) => s.status === 'active').length} icon={<ThunderboltOutlined />} color="#16a34a" foot="可被任务引用" onClick={() => { setStatusFilter('active'); setPage(1) }} />
        <StatCard title="草稿" value={scenarios.filter((s) => s.status === 'draft').length} icon={<ThunderboltOutlined />} color="#d97706" foot="不可执行" onClick={() => { setStatusFilter('draft'); setPage(1) }} />
        <StatCard title="已归档" value={scenarios.filter((s) => s.status === 'archived').length} icon={<ThunderboltOutlined />} color="#64748b" foot="不可执行" onClick={() => { setStatusFilter('archived'); setPage(1) }} />
      </div>

      <div className="filter-bar">
        <Input.Search placeholder="搜索场景编号 / 名称 / 描述" allowClear style={{ width: 260 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
        <Select placeholder="场景类别" allowClear style={{ width: 170 }} value={categoryFilter} onChange={(v) => { setCategoryFilter(v); setPage(1) }} options={Object.keys(CATEGORY_LABELS).map((k) => ({ label: CATEGORY_LABELS[k], value: k }))} />
        <Select placeholder="场景状态" allowClear style={{ width: 140 }} value={statusFilter} onChange={(v) => { setStatusFilter(v); setPage(1) }} options={Object.keys(SCENARIO_STATUS_LABELS).map((k) => ({ label: SCENARIO_STATUS_LABELS[k], value: k }))} />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 个真实场景</span>
      </div>

      <PanelCard title="测试场景列表" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1500 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '场景库加载失败' : '暂无测试场景'}</div> }}
          pagination={{ current: page, pageSize: 8, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>
      <Modal
        title={editing ? `编辑测试场景 · ${editing.scenario_id}` : '新建测试场景'}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => void onSubmit()}
        okText={editing ? '保存修改' : '创建场景'}
        cancelText="取消"
        confirmLoading={saving}
        width={680}
        destroyOnClose
      >
        <div className="demo-banner info" style={{ marginBottom: 14 }}>
          <DataSourceTag source="real" text="Real · 写入后端数据库" /> 场景保存后写入后端场景库；仅 active 场景可被任务引用。
        </div>
        <Form form={form} layout="vertical" requiredMark={false}>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="场景编号（可选）" name="scenario_id">
              <Input style={{ width: 180 }} placeholder="留空自动生成 SCN-XXXX" disabled={!!editing} />
            </Form.Item>
            <Form.Item label="版本" name="version" rules={[{ required: true, message: '请输入版本' }]}>
              <Input style={{ width: 90 }} placeholder="1.0" />
            </Form.Item>
            <Form.Item label="场景状态" name="status" rules={[{ required: true }]}>
              <Select style={{ width: 150 }} options={Object.keys(SCENARIO_STATUS_LABELS).map((k) => ({ label: SCENARIO_STATUS_LABELS[k], value: k }))} />
            </Form.Item>
          </Space>
          <Form.Item label="场景名称" name="name" rules={[{ required: true, message: '请输入场景名称' }, { min: 4, message: '名称至少 4 个字符' }]}>
            <Input placeholder="例如：Web 基础安全配置检查" />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="场景类别" name="category" rules={[{ required: true, message: '请选择类别' }]}>
              <Select style={{ width: 180 }} options={Object.keys(CATEGORY_LABELS).map((k) => ({ label: CATEGORY_LABELS[k], value: k }))} />
            </Form.Item>
            <Form.Item label="风险等级" name="risk_level" rules={[{ required: true }]}>
              <Select style={{ width: 130 }} options={[{ label: '低（low）', value: 'low' }, { label: '中（medium）', value: 'medium' }, { label: '高（high）', value: 'high' }, { label: '严重（critical）', value: 'critical' }]} />
            </Form.Item>
            <Form.Item label="授权要求" name="authorization_requirement" rules={[{ required: true }]}>
              <Select style={{ width: 190 }} options={[{ label: '任务级审批', value: 'task-approval' }, { label: '超级管理员审批', value: 'super-admin' }, { label: '无需额外审批', value: 'none' }]} />
            </Form.Item>
          </Space>
          <Form.Item label="允许工具（plugin_key，必须是已登记工具）" name="allowed_tools">
            <Select mode="multiple" placeholder="选择该场景允许使用的工具" options={tools.map((t) => ({ label: `${t.tool_id} · ${t.name}（${t.plugin_key}）`, value: t.plugin_key }))} />
          </Form.Item>
          <Form.Item label="场景描述" name="description" rules={[{ required: true, message: '请输入场景描述' }]}>
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item label="预期结果" name="expected_result" rules={[{ required: true, message: '请输入预期结果' }]}>
            <Input.TextArea rows={2} placeholder="描述预期验证的检查结论与证据输出（不推断防御检测/拦截结果）" />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="允许隔离级别" name="isolation_levels">
              <Select mode="multiple" style={{ width: 260 }} options={ISOLATION_OPTIONS} />
            </Form.Item>
            <Form.Item label="允许环境类型" name="environment_types">
              <Select mode="multiple" style={{ width: 280 }} options={ENV_TYPE_OPTIONS} />
            </Form.Item>
          </Space>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="要求目标类型" name="target_types">
              <Select mode="multiple" style={{ width: 320 }} options={TARGET_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item name="requires_isolation_verified" valuePropName="checked">
              <Checkbox>要求环境通过隔离校验</Checkbox>
            </Form.Item>
          </Space>
        </Form>
      </Modal>
      <Drawer
        title={detail ? `场景详情 · ${detail.scenario_id}` : '场景详情'}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        width={580}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <KvGrid
              items={[
                { label: '场景名称', value: detail.name },
                { label: '类别', value: <Tag color="blue">{CATEGORY_LABELS[detail.category] ?? detail.category}</Tag> },
                { label: '版本', value: detail.version },
                { label: '风险等级', value: <StatusTag status={detail.risk_level} /> },
                { label: '授权要求', value: <StatusTag status={detail.authorization_requirement} /> },
                { label: '场景状态', value: <StatusTag status={detail.status} text={SCENARIO_STATUS_LABELS[detail.status] ?? detail.status} /> },
                { label: '创建时间', value: formatDateTime(detail.created_at) },
                { label: '更新时间', value: formatDateTime(detail.updated_at) },
              ]}
            />
            <div>
              <Typography.Text strong>场景描述</Typography.Text>
              <div style={{ marginTop: 4, fontSize: 13 }}>{detail.description || '—'}</div>
            </div>
            <div>
              <Typography.Text strong>预期结果</Typography.Text>
              <div style={{ marginTop: 4, fontSize: 13 }}>{detail.expected_result || '—'}</div>
            </div>
            <div>
              <Typography.Text strong>允许工具</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {detail.allowed_tools.length ? (
                  detail.allowed_tools.map((t) => <Tag key={t} className="mono">{t}</Tag>)
                ) : (
                  <span className="muted">未配置允许工具（不可被任务执行）</span>
                )}
              </div>
            </div>
            <div>
              <Typography.Text strong>执行条件（execution_conditions）</Typography.Text>
              <pre className="mono" style={{ marginTop: 6, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 6, overflowX: 'auto' }}>
                {JSON.stringify(detail.execution_conditions, null, 2)}
              </pre>
            </div>
            <div>
              <Typography.Text strong>证据要求（evidence_requirements）</Typography.Text>
              <pre className="mono" style={{ marginTop: 6, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 6, overflowX: 'auto' }}>
                {JSON.stringify(detail.evidence_requirements, null, 2)}
              </pre>
            </div>
            <Space wrap>
              <Tooltip title={isSuperuser ? undefined : '仅超级管理员可维护场景库'}>
                <Button icon={<EditOutlined />} disabled={!isSuperuser} onClick={() => { setDetailId(null); openEdit(detail) }}>编辑场景</Button>
              </Tooltip>
            </Space>
          </div>
        )}
      </Drawer>
    </div>
  )
}
