import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Checkbox,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import { CloudServerOutlined, PlusOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import {
  checkEnvironment,
  createEnvironment,
  disableEnvironment,
  enableEnvironment,
  getEnvironment,
  listEnvironments,
  recognizeEnvironment,
  registerTarget,
  updateTarget,
} from '../services/environments'
import { listProjects } from '../services/projects'
import { formatDateTime } from '../utils/project'
import type { ApiEnvironment, ApiEnvironmentTarget, ApiProject, EnvironmentRecognition } from '../types/api'

interface EnvFormValues {
  project_id: string
  name: string
  environment_id?: string
  env_type: string
  isolation_level: string
  network_cidr: string
  description: string
  authorization_status: string
  authorization_reference?: string
  authorization_expires_at?: string
  confirm: boolean
}

interface TargetFormValues {
  name: string
  target_type: string
  address: string
  port?: number
  path?: string
  protocol: string
  notes?: string
}

const ENV_TYPE_LABELS: Record<string, string> = {
  isolated_network: '隔离测试网络',
  container: '容器沙箱',
  vm: '测试虚拟机',
  local: '本地受限节点',
}

const TARGET_TYPE_LABELS: Record<string, string> = {
  web_service: 'Web 测试服务',
  auth_service: '认证测试服务',
  receiver_endpoint: '数据接收端',
  wallet_test_chain: '隔离测试链',
}

const CIDR_PATTERN = /^(10\.|172\.(1[6-9]|2\d|3[01])\.|192\.168\.|127\.)\d{1,3}\.\d{1,3}\/\d{1,2}$/

export default function EnvironmentsPage() {
  const { message } = App.useApp()
  const { session } = useAuth()

  const [envs, setEnvs] = useState<ApiEnvironment[]>([])
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [typeFilter, setTypeFilter] = useState<string>()
  const [statusFilter, setStatusFilter] = useState<string>()
  const [isolationFilter, setIsolationFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [detail, setDetail] = useState<ApiEnvironment | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [checkingId, setCheckingId] = useState<string | null>(null)
  const [recognizingId, setRecognizingId] = useState<string | null>(null)
  const isAdmin = isAdminUser(session?.user)
  const [targetModalOpen, setTargetModalOpen] = useState(false)
  const [targetSaving, setTargetSaving] = useState(false)
  const [form] = Form.useForm<EnvFormValues>()
  const [targetForm] = Form.useForm<TargetFormValues>()
  const authStatus = Form.useWatch('authorization_status', form)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [envData, projectData] = await Promise.all([listEnvironments(), listProjects()])
      setEnvs(envData)
      setProjects(projectData)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const openDetail = async (env: ApiEnvironment) => {
    setDetail(env)
    setDetailLoading(true)
    try {
      const fresh = await getEnvironment(env.id)
      setDetail(fresh)
    } catch (err) {
      message.error(`环境详情加载失败：${errorMessage(err)}`)
    } finally {
      setDetailLoading(false)
    }
  }

  const replaceEnv = (updated: ApiEnvironment) => {
    setEnvs((prev) => prev.map((e) => (e.id === updated.id ? { ...e, ...updated } : e)))
    setDetail((d) => (d && d.id === updated.id ? updated : d))
  }
  const onCheck = async (env: ApiEnvironment) => {
    setCheckingId(env.id)
    try {
      const res = await checkEnvironment(env.id)
      replaceEnv(res.environment)
      const failed = res.check.checks.filter((c) => !c.passed)
      if (res.check.status === 'passed' && res.environment.isolation_verified && res.environment.isolation_evidence) {
        message.success(
          `环境 ${env.environment_id} 检查已发起并完成：检查通过，状态 ${res.environment.status}，隔离证据验证通过`,
        )
      } else if (res.check.status === 'passed') {
        message.warning(
          `环境 ${env.environment_id} 检查已发起并完成：检查项通过，但后端未写入隔离证据（isolation_verified=${String(res.environment.isolation_verified)}），不能视为隔离验证通过`,
        )
      } else {
        message.warning(
          `环境 ${env.environment_id} 检查已发起并完成，但未通过：${failed.map((c) => `${c.name}（${c.detail}）`).join('；') || '存在未通过项'}`,
        )
      }
    } catch (err) {
      message.error(`环境检查失败：${errorMessage(err)}`)
    } finally {
      setCheckingId(null)
    }
  }

  const onRecognize = async (env: ApiEnvironment) => {
    setRecognizingId(env.id)
    try {
      const res = await recognizeEnvironment(env.id)
      replaceEnv(res.environment)
      setDetail(res.environment)
      const rec: EnvironmentRecognition = res.recognition
      const reachable = rec.targets.filter((t) => t.reachable).length
      message.success(
        `环境 ${env.environment_id} 识别完成：目标可达 ${reachable}/${rec.target_count}，可执行能力 ${rec.executable_capabilities.length} 项（识别不改变环境状态与隔离结论）`,
      )
    } catch (err) {
      message.error(`环境识别失败：${errorMessage(err)}`)
    } finally {
      setRecognizingId(null)
    }
  }

  const onToggleEnabled = async (env: ApiEnvironment) => {
    try {
      const updated = env.status === 'disabled' ? await enableEnvironment(env.id) : await disableEnvironment(env.id)
      replaceEnv(updated)
      message.success(
        env.status === 'disabled'
          ? `环境 ${env.environment_id} 已重新启用，需重新执行检查才能激活`
          : `环境 ${env.environment_id} 已停用`,
      )
    } catch (err) {
      message.error(`操作失败：${errorMessage(err)}`)
    }
  }

  const onCreate = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      const created = await createEnvironment({
        project_id: values.project_id,
        name: values.name.trim(),
        environment_id: values.environment_id?.trim() || undefined,
        env_type: values.env_type,
        isolation_level: values.isolation_level,
        network_cidr: values.network_cidr.trim(),
        description: values.description.trim(),
        authorization_status: values.authorization_status,
        authorization_reference: values.authorization_reference?.trim() || undefined,
        authorization_expires_at: values.authorization_expires_at?.trim() || undefined,
      })
      setEnvs((prev) => [created, ...prev])
      message.success(`环境 ${created.environment_id} 已登记，当前状态 ${created.status}（需登记目标并执行检查）`)
      setModalOpen(false)
      form.resetFields()
    } catch (err) {
      message.error(`登记失败：${errorMessage(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const onRegisterTarget = async () => {
    if (!detail) return
    const values = await targetForm.validateFields()
    setTargetSaving(true)
    try {
      await registerTarget(detail.id, {
        name: values.name.trim(),
        target_type: values.target_type,
        address: values.address.trim(),
        port: values.port ?? undefined,
        path: values.path?.trim() || undefined,
        protocol: values.protocol,
        notes: values.notes?.trim() || undefined,
      })
      const fresh = await getEnvironment(detail.id)
      replaceEnv(fresh)
      setTargetModalOpen(false)
      targetForm.resetFields()
      message.success('目标已登记；环境验证状态已重置，请重新执行环境检查')
    } catch (err) {
      message.error(`目标登记失败：${errorMessage(err)}`)
    } finally {
      setTargetSaving(false)
    }
  }

  const onToggleTarget = async (target: ApiEnvironmentTarget) => {
    if (!detail) return
    try {
      await updateTarget(detail.id, target.target_id, { enabled: !target.enabled })
      const fresh = await getEnvironment(detail.id)
      replaceEnv(fresh)
      message.success(`目标 ${target.target_id} 已${target.enabled ? '停用' : '启用'}；环境验证状态已重置`)
    } catch (err) {
      message.error(`目标更新失败：${errorMessage(err)}`)
    }
  }

  const filtered = useMemo(
    () =>
      envs.filter((e) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          e.name.toLowerCase().includes(kw) ||
          e.environment_id.toLowerCase().includes(kw) ||
          e.network_cidr.toLowerCase().includes(kw)
        return (
          hitKw &&
          (!typeFilter || e.env_type === typeFilter) &&
          (!statusFilter || e.status === statusFilter) &&
          (!isolationFilter || e.isolation_level === isolationFilter)
        )
      }),
    [envs, keyword, typeFilter, statusFilter, isolationFilter],
  )

  const columns: TableColumnsType<ApiEnvironment> = [
    { title: '环境编号', dataIndex: 'environment_id', width: 150 },
    { title: '环境名称', dataIndex: 'name', render: (v: string, r) => <a onClick={() => void openDetail(r)}>{v}</a> },
    { title: '环境类型', dataIndex: 'env_type', width: 130, render: (v: string) => <Tag color="geekblue">{ENV_TYPE_LABELS[v] ?? v}</Tag> },
    { title: '所属项目', dataIndex: 'project_code', width: 150, render: (v: string | null) => v ?? '—' },
    { title: '测试网段', dataIndex: 'network_cidr', width: 140, render: (v: string) => <span className="mono">{v}</span> },
    { title: '隔离级别', dataIndex: 'isolation_level', width: 100, render: (v: string) => <StatusTag status={v} /> },
    { title: '环境授权', dataIndex: 'authorization_status', width: 110, render: (v: string) => (v === 'authorized' ? <Tag color="green">已授权</Tag> : <Tag color="gold">待授权</Tag>) },
    { title: '目标数', dataIndex: 'target_count', width: 80, align: 'center' as const },
    { title: '隔离校验', dataIndex: 'isolation_verified', width: 100, render: (v: boolean) => (v ? <Tag color="green">已通过</Tag> : <Tag color="gold">未验证</Tag>) },
    { title: '状态', dataIndex: 'status', width: 110, render: (v: string) => <StatusTag status={v} /> },
    { title: '最近检查', dataIndex: 'last_check_at', width: 170, render: (v: string | null) => formatDateTime(v) },
    {
      title: '操作',
      key: 'actions',
      width: 250,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => void openDetail(r)}>详情</Button>
          <Button type="link" size="small" loading={checkingId === r.id} disabled={r.status === 'disabled'} onClick={() => void onCheck(r)}>检查</Button>
          {isAdmin && (
            <Button type="link" size="small" loading={recognizingId === r.id} disabled={r.status === 'disabled'} onClick={() => void onRecognize(r)}>
              识别
            </Button>
          )}
          <Button type="link" size="small" danger={r.status !== 'disabled'} onClick={() => void onToggleEnabled(r)}>
            {r.status === 'disabled' ? '启用' : '停用'}
          </Button>
        </Space>
      ),
    },
  ]
  return (
    <div className="page-wrap">
      <PageHeader
        title="Test Environments · 测试环境管理"
        subtitle="登记隔离测试环境与测试目标，执行真实隔离 / 网段 / 连通性检查（数据来自后端 /api/v1/environments）"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                form.resetFields()
                form.setFieldsValue({
                  env_type: 'container',
                  isolation_level: 'strict',
                  authorization_status: 'pending',
                  project_id: projects[0]?.id,
                })
                setModalOpen(true)
              }}
            >
              登记测试环境
            </Button>
          </Space>
        }
      />
      <div className="demo-banner danger">
        <SafetyCertificateOutlined />
        <div>
          测试环境仅允许 RFC1918 私有网段 / 回环地址；登记 ≠ 已隔离：必须登记目标并执行环境检查（真实 HTTP/TCP 探测）通过后，
          环境才会变为 active 并可被任务使用。当前账号：{session?.user.username}。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="测试环境加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="测试环境" value={envs.length} icon={<CloudServerOutlined />} color="#2563eb" foot="后端真实环境记录" onClick={() => { setStatusFilter(undefined); setPage(1) }} />
        <StatCard title="已激活（active）" value={envs.filter((e) => e.status === 'active').length} icon={<CloudServerOutlined />} color="#16a34a" foot="检查通过，可用于任务" onClick={() => { setStatusFilter('active'); setPage(1) }} />
        <StatCard title="待检查" value={envs.filter((e) => e.status === 'pending_check').length} icon={<SafetyCertificateOutlined />} color="#d97706" foot="登记后尚未通过检查" onClick={() => { setStatusFilter('pending_check'); setPage(1) }} />
        <StatCard title="检查未通过" value={envs.filter((e) => e.status === 'check_failed').length} icon={<SafetyCertificateOutlined />} color="#dc2626" foot="需修复后重新检查" onClick={() => { setStatusFilter('check_failed'); setPage(1) }} />
      </div>

      <div className="filter-bar">
        <Input.Search placeholder="搜索环境编号 / 名称 / 网段" allowClear style={{ width: 260 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
        <Select placeholder="环境类型" allowClear style={{ width: 150 }} value={typeFilter} onChange={(v) => { setTypeFilter(v); setPage(1) }} options={Object.keys(ENV_TYPE_LABELS).map((k) => ({ label: ENV_TYPE_LABELS[k], value: k }))} />
        <Select placeholder="运行状态" allowClear style={{ width: 140 }} value={statusFilter} onChange={(v) => { setStatusFilter(v); setPage(1) }} options={[{ label: '已激活', value: 'active' }, { label: '待检查', value: 'pending_check' }, { label: '检查未通过', value: 'check_failed' }, { label: '已停用', value: 'disabled' }]} />
        <Select placeholder="隔离级别" allowClear style={{ width: 140 }} value={isolationFilter} onChange={(v) => { setIsolationFilter(v); setPage(1) }} options={[{ label: '严格隔离（strict）', value: 'strict' }, { label: '隔离沙箱（isolated）', value: 'isolated' }]} />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 个真实环境</span>
      </div>

      <PanelCard title="测试环境列表" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1600 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '测试环境加载失败' : '暂无测试环境，请先登记测试环境'}</div> }}
          pagination={{ current: page, pageSize: 6, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>
      <Modal
        title="登记测试环境"
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => void onCreate()}
        okText="登记环境"
        cancelText="取消"
        confirmLoading={saving}
        width={640}
        destroyOnClose
      >
        <div className="demo-banner info" style={{ marginBottom: 14 }}>
          <DataSourceTag source="real" text="Real · 写入后端数据库" /> 登记后环境为 pending_check 状态，需登记目标并通过环境检查才会激活。
        </div>
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item label="所属测试项目" name="project_id" rules={[{ required: true, message: '请选择测试项目' }]}>
            <Select
              placeholder="请选择测试项目"
              options={projects.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.id }))}
              notFoundContent="暂无可用项目，请先在项目管理中创建"
            />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="环境名称" name="name" rules={[{ required: true, message: '请输入环境名称' }, { min: 2, message: '名称至少 2 个字符' }]}>
              <Input style={{ width: 240 }} placeholder="例如：隔离测试网络 B" />
            </Form.Item>
            <Form.Item label="环境编号（可选）" name="environment_id">
              <Input style={{ width: 200 }} placeholder="留空自动生成 ENV-XXXX" />
            </Form.Item>
          </Space>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="环境类型" name="env_type" rules={[{ required: true }]}>
              <Select style={{ width: 170 }} options={Object.keys(ENV_TYPE_LABELS).map((k) => ({ label: ENV_TYPE_LABELS[k], value: k }))} />
            </Form.Item>
            <Form.Item label="隔离级别" name="isolation_level" rules={[{ required: true }]}>
              <Select style={{ width: 170 }} options={[{ label: '严格隔离（strict）', value: 'strict' }, { label: '隔离沙箱（isolated）', value: 'isolated' }]} />
            </Form.Item>
          </Space>
          <Form.Item
            label="测试网段（仅允许 RFC1918 私有网段 / 回环）"
            name="network_cidr"
            rules={[
              { required: true, message: '请输入测试网段' },
              { pattern: CIDR_PATTERN, message: '仅允许 10.x / 172.16-31.x / 192.168.x / 127.x 网段' },
            ]}
          >
            <Input placeholder="10.20.40.0/24" />
          </Form.Item>
          <Form.Item label="环境说明" name="description" rules={[{ required: true, message: '请输入环境说明' }]}>
            <Input.TextArea rows={2} placeholder="说明该测试环境的用途与隔离方式" />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="环境授权状态" name="authorization_status" rules={[{ required: true }]}>
              <Select style={{ width: 160 }} options={[{ label: '待授权（pending）', value: 'pending' }, { label: '已授权（authorized）', value: 'authorized' }]} />
            </Form.Item>
            {authStatus === 'authorized' && (
              <>
                <Form.Item label="授权依据" name="authorization_reference" rules={[{ required: true, message: '请填写授权依据' }]}>
                  <Input style={{ width: 220 }} placeholder="例如：测试授权单 AUTH-2026-001" />
                </Form.Item>
                <Form.Item label="授权有效期" name="authorization_expires_at" rules={[{ required: true, message: '请填写授权有效期' }]}>
                  <Input style={{ width: 160 }} placeholder="YYYY-MM-DD" />
                </Form.Item>
              </>
            )}
          </Space>
          <Form.Item name="confirm" valuePropName="checked" rules={[{ validator: (_, v) => (v ? Promise.resolve() : Promise.reject(new Error('请确认环境与生产网络隔离'))) }]}>
            <Checkbox>我确认该测试环境与生产网络完全隔离，且仅用于授权测试任务</Checkbox>
          </Form.Item>
        </Form>
      </Modal>
      <Drawer
        title={detail ? `测试环境 · ${detail.environment_id}` : '测试环境'}
        open={!!detail}
        onClose={() => setDetail(null)}
        width={640}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {detailLoading && <div className="muted">正在加载环境详情…</div>}
            <KvGrid
              items={[
                { label: '环境名称', value: detail.name },
                { label: '环境类型', value: <Tag color="geekblue">{ENV_TYPE_LABELS[detail.env_type] ?? detail.env_type}</Tag> },
                { label: '运行状态', value: <StatusTag status={detail.status} /> },
                { label: '隔离级别', value: <StatusTag status={detail.isolation_level} /> },
                { label: '隔离校验', value: detail.isolation_verified ? <Tag color="green">已通过</Tag> : <Tag color="gold">未验证</Tag> },
                { label: '测试网段', value: <span className="mono">{detail.network_cidr}</span> },
                { label: '所属项目', value: detail.project_code ? `${detail.project_code} · ${detail.project_name ?? ''}` : '—' },
                { label: '环境授权', value: detail.authorization_status === 'authorized' ? <Tag color="green">已授权（{detail.authorization_reference ?? '—'}）</Tag> : <Tag color="gold">待授权</Tag> },
                { label: '授权有效期', value: formatDateTime(detail.authorization_expires_at) },
                { label: '最近检查', value: `${formatDateTime(detail.last_check_at)}（${detail.last_check_status ?? '未检查'}）` },
                { label: '创建时间', value: formatDateTime(detail.created_at) },
              ]}
            />
            <div>
              <Typography.Text strong>环境说明</Typography.Text>
              <div style={{ marginTop: 4, fontSize: 13 }}>{detail.description || '—'}</div>
            </div>
            <div>
              <Typography.Text strong>隔离证据（isolation_evidence）</Typography.Text>
              <div className="muted" style={{ marginTop: 4, fontSize: 12 }}>
                环境已创建 ≠ 检查已发起 ≠ 检查通过 ≠ 隔离证据验证通过。
                最近隔离验证时间：{formatDateTime(detail.isolation_verified_at)}；
                当前隔离证据：{detail.isolation_evidence ? '后端已保存' : '暂无（未通过检查或配置已变更被重置）'}。
              </div>
              {detail.isolation_evidence ? (
                <pre className="mono" style={{ marginTop: 6, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 6, overflowX: 'auto' }}>
                  {JSON.stringify(detail.isolation_evidence, null, 2)}
                </pre>
              ) : (
                <Alert
                  style={{ marginTop: 8 }}
                  type="warning"
                  showIcon
                  message="尚未保存隔离证据"
                  description="仅当后端环境检查通过且写入 isolation_evidence 后，才代表隔离验证通过。"
                />
              )}
            </div>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <Typography.Text strong>登记目标（{detail.targets?.length ?? 0}）</Typography.Text>
                <Button size="small" icon={<PlusOutlined />} disabled={detail.status === 'disabled'} onClick={() => { targetForm.resetFields(); targetForm.setFieldsValue({ target_type: 'web_service', protocol: 'http', port: 80 }); setTargetModalOpen(true) }}>
                  登记目标
                </Button>
              </div>
              <Table<ApiEnvironmentTarget>
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={detail.targets ?? []}
                locale={{ emptyText: <div className="empty-hint">尚未登记测试目标</div> }}
                columns={[
                  { title: '目标编号', dataIndex: 'target_id', width: 130 },
                  { title: '名称', dataIndex: 'name' },
                  { title: '类型', dataIndex: 'target_type', width: 120, render: (v: string) => <Tag>{TARGET_TYPE_LABELS[v] ?? v}</Tag> },
                  { title: '地址', key: 'address', width: 200, render: (_, t) => <span className="mono">{t.protocol}://{t.address}{t.port ? `:${t.port}` : ''}{t.path ?? ''}</span> },
                  { title: '固定解析 IP', key: 'verified_ips', width: 150, render: (_, t) => (t.verified_ips && t.verified_ips.length ? <span className="mono" style={{ fontSize: 12 }}>{t.verified_ips.join(', ')}</span> : <span className="muted">未固定</span>) },
                  { title: '固定时间', dataIndex: 'verified_at', width: 160, render: (v: string | null) => formatDateTime(v) },
                  { title: '启用', dataIndex: 'enabled', width: 80, render: (v: boolean) => (v ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>) },
                  { title: '操作', key: 'act', width: 70, render: (_, t) => <Button type="link" size="small" onClick={() => void onToggleTarget(t)}>{t.enabled ? '停用' : '启用'}</Button> },
                ]}
              />
            </div>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                <Typography.Text strong>环境识别（A2 · 被动指纹）</Typography.Text>
                <span className="muted" style={{ fontSize: 12 }}>{detail.recognized_at ? `识别于 ${formatDateTime(detail.recognized_at)}` : '尚未识别'}</span>
              </div>
              {!detail.recognition ? (
                <Alert
                  type="info"
                  showIcon
                  message="尚未执行环境识别"
                  description="识别只读取 HTTP 响应头 / 页面标题 / TCP banner，不发送攻击载荷、不读取凭据；它回答“这是什么、依赖是否就绪、当前能用哪些能力”，不改变环境激活状态。"
                />
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div className="muted" style={{ fontSize: 12 }}>{detail.recognition.method}</div>
                  <KvGrid
                    items={[
                      { label: '识别目标数', value: detail.recognition.target_count },
                      { label: '识别服务', value: detail.recognition.services.join(', ') || '未识别' },
                      { label: '系统提示', value: detail.recognition.os_hints.join('；') || '未推断出系统类型' },
                      { label: '可执行能力', value: `${detail.recognition.executable_capabilities.length} 项` },
                    ]}
                  />
                  {detail.recognition.warnings.length > 0 && (
                    <Alert
                      type="warning"
                      showIcon
                      message="识别提示"
                      description={<ul style={{ margin: 0, paddingLeft: 18 }}>{detail.recognition.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
                    />
                  )}
                  <div>
                    <Typography.Text strong>依赖状态</Typography.Text>
                    <Table
                      rowKey="name"
                      size="small"
                      style={{ marginTop: 6 }}
                      pagination={false}
                      dataSource={detail.recognition.dependencies}
                      columns={[
                        { title: '依赖项', dataIndex: 'name', width: 180, render: (v: string) => <span className="mono">{v}</span> },
                        { title: '状态', dataIndex: 'ok', width: 80, render: (v: boolean) => (v ? <Tag color="green">就绪</Tag> : <Tag color="red">缺失</Tag>) },
                        { title: '说明', dataIndex: 'detail' },
                      ]}
                    />
                  </div>
                  <div>
                    <Typography.Text strong>识别到的目标</Typography.Text>
                    <Table
                      rowKey="target_id"
                      size="small"
                      style={{ marginTop: 6 }}
                      pagination={false}
                      dataSource={detail.recognition.targets}
                      locale={{ emptyText: <div className="empty-hint">环境未登记启用目标</div> }}
                      columns={[
                        { title: '目标', dataIndex: 'target_id', width: 130 },
                        { title: '可达', dataIndex: 'reachable', width: 70, render: (v: boolean) => (v ? <Tag color="green">可达</Tag> : <Tag color="red">不可达</Tag>) },
                        { title: '服务', dataIndex: 'service', width: 90, render: (v: string | null) => v ?? '—' },
                        { title: 'HTTP', key: 'http', width: 90, render: (_, t) => t.http ? <span className="mono">{t.http.status_code ?? '—'}</span> : '—' },
                        { title: 'Server / 标题', key: 'server', render: (_, t) => (
                          <span style={{ fontSize: 12 }}>
                            <span className="mono">{t.http?.server ?? t.banner ?? '—'}</span>
                            {t.http?.title ? <div className="muted">{t.http.title}</div> : null}
                          </span>
                        ) },
                      ]}
                    />
                  </div>
                  <div>
                    <Typography.Text strong>能力可执行性（当前环境）</Typography.Text>
                    <Table
                      rowKey="capability_key"
                      size="small"
                      style={{ marginTop: 6 }}
                      pagination={false}
                      dataSource={detail.recognition.capabilities}
                      columns={[
                        { title: '能力', dataIndex: 'capability_key', width: 190, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                        { title: '状态', dataIndex: 'status', width: 90, render: (v: string) => <StatusTag status={v} /> },
                        { title: '执行器', dataIndex: 'runner_available', width: 80, render: (v: boolean) => (v ? <Tag color="green">已注册</Tag> : <Tag>无</Tag>) },
                        { title: '可执行', dataIndex: 'executable', width: 80, render: (v: boolean) => (v ? <Tag color="green">是</Tag> : <Tag color="gold">否</Tag>) },
                        { title: '判定依据', dataIndex: 'reason', render: (v: string) => <span style={{ fontSize: 12 }}>{v}</span> },
                      ]}
                    />
                  </div>
                </div>
              )}
            </div>
            {detail.latest_check && (
              <div>
                <Typography.Text strong>最近一次检查（{detail.latest_check.check_id} · {detail.latest_check.status} · {formatDateTime(detail.latest_check.checked_at)}）</Typography.Text>
                <Table
                  rowKey="name"
                  size="small"
                  style={{ marginTop: 8 }}
                  pagination={false}
                  dataSource={detail.latest_check.checks}
                  columns={[
                    { title: '检查项', dataIndex: 'name', width: 220, render: (v: string) => <span className="mono">{v}</span> },
                    { title: '结果', dataIndex: 'passed', width: 80, render: (v: boolean) => (v ? <Tag color="green">通过</Tag> : <Tag color="red">未通过</Tag>) },
                    { title: '说明', dataIndex: 'detail' },
                  ]}
                />
              </div>
            )}
            <Space wrap>
              <Button type="primary" loading={checkingId === detail.id} disabled={detail.status === 'disabled'} onClick={() => void onCheck(detail)}>执行环境检查</Button>
              {isAdmin && (
                <Button loading={recognizingId === detail.id} disabled={detail.status === 'disabled'} onClick={() => void onRecognize(detail)}>
                  环境识别
                </Button>
              )}
              <Button danger={detail.status !== 'disabled'} onClick={() => void onToggleEnabled(detail)}>
                {detail.status === 'disabled' ? '重新启用' : '停用环境'}
              </Button>
            </Space>
          </div>
        )}
      </Drawer>
      <Modal
        title="登记测试目标"
        open={targetModalOpen}
        onCancel={() => setTargetModalOpen(false)}
        onOk={() => void onRegisterTarget()}
        okText="登记目标"
        cancelText="取消"
        confirmLoading={targetSaving}
        width={560}
        destroyOnClose
      >
        <div className="demo-banner info" style={{ marginBottom: 14 }}>
          目标地址必须位于环境允许网段（{detail?.network_cidr}）内；登记或变更后环境验证状态会被重置。
        </div>
        <Form form={targetForm} layout="vertical" requiredMark={false}>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="目标名称" name="name" rules={[{ required: true, message: '请输入目标名称' }]}>
              <Input style={{ width: 240 }} placeholder="例如：测试 Web 靶场" />
            </Form.Item>
            <Form.Item label="目标类型" name="target_type" rules={[{ required: true }]}>
              <Select style={{ width: 180 }} options={Object.keys(TARGET_TYPE_LABELS).map((k) => ({ label: TARGET_TYPE_LABELS[k], value: k }))} />
            </Form.Item>
          </Space>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="地址（仅私有/回环网段）" name="address" rules={[{ required: true, message: '请输入目标地址' }]}>
              <Input style={{ width: 240 }} placeholder="10.20.40.10" />
            </Form.Item>
            <Form.Item label="协议" name="protocol" rules={[{ required: true }]}>
              <Select style={{ width: 110 }} options={[{ label: 'http', value: 'http' }, { label: 'https', value: 'https' }]} />
            </Form.Item>
            <Form.Item label="端口" name="port">
              <InputNumber min={1} max={65535} style={{ width: 110 }} />
            </Form.Item>
          </Space>
          <Form.Item label="路径" name="path">
            <Input placeholder="/health" />
          </Form.Item>
          <Form.Item label="备注" name="notes">
            <Input.TextArea rows={2} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
