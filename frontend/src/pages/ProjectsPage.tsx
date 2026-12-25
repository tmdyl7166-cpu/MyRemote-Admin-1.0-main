import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  AutoComplete,
  Button,
  Checkbox,
  Drawer,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { FolderAddOutlined, ProjectOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { createProject, deleteProject, getProject, listProjects, updateProject } from '../services/projects'
import { formatDateTime, scopeEnvironment, scopeItems, scopeOwner, suggestCampaignId } from '../utils/project'
import type { ApiProject, ProjectScope } from '../types/api'

interface ProjectFormValues {
  campaignId: string
  name: string
  description: string
  environment: string
  owner: string
  scope: string
  status?: string
  confirm: boolean
}

// 后端 PROJECT_STATUSES 中用于项目管理的常用状态
const STATUS_OPTIONS = [
  { label: '计划中', value: 'planned' },
  { label: '已批准', value: 'approved' },
  { label: '已执行', value: 'executed' },
  { label: '已检测', value: 'detected' },
  { label: '已拦截', value: 'blocked' },
  { label: '已接收', value: 'received' },
  { label: '执行失败', value: 'failed' },
  { label: '结果未知', value: 'unknown' },
  { label: '已暂停', value: 'paused' },
  { label: '已完成', value: 'completed' },
  { label: '已归档', value: 'archived' },
]

function buildScope(items: string[], environment: string, owner: string, base?: ProjectScope | null): ProjectScope {
  const next: ProjectScope = { ...(base ?? {}) }
  next.items = items
  if (environment) next.environment = environment
  if (owner) next.owner = owner
  return next
}

export default function ProjectsPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isSuperuser = session?.user.is_superuser === true

  const [projects, setProjects] = useState<ApiProject[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<ApiProject | null>(null)
  const [saving, setSaving] = useState(false)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [detail, setDetail] = useState<ApiProject | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [form] = Form.useForm<ProjectFormValues>()

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const data = await listProjects()
      setProjects(data)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  // 打开详情时调用 GET /projects/{id} 获取真实详情
  useEffect(() => {
    if (!detailId) {
      setDetail(null)
      setDetailError(null)
      return
    }
    let cancelled = false
    setDetailLoading(true)
    setDetailError(null)
    void getProject(detailId)
      .then((data) => {
        if (!cancelled) setDetail(data)
      })
      .catch((err) => {
        if (!cancelled) setDetailError(errorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [detailId])

  const environments = useMemo(
    () => Array.from(new Set(projects.map((p) => scopeEnvironment(p.scope)).filter(Boolean))),
    [projects],
  )
  const owners = useMemo(() => Array.from(new Set(projects.map((p) => scopeOwner(p.scope)).filter(Boolean))), [projects])

  const filtered = useMemo(
    () =>
      projects.filter((p) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          p.name.toLowerCase().includes(kw) ||
          p.campaign_id.toLowerCase().includes(kw) ||
          scopeOwner(p.scope).toLowerCase().includes(kw)
        return hitKw && (!statusFilter || p.status === statusFilter)
      }),
    [projects, keyword, statusFilter],
  )

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({
      campaignId: suggestCampaignId(projects),
      environment: environments[0] ?? '',
      owner: owners[0] ?? session?.user.username ?? '',
    })
    setModalOpen(true)
  }

  const openEdit = (project: ApiProject) => {
    setEditing(project)
    form.setFieldsValue({
      campaignId: project.campaign_id,
      name: project.name,
      description: project.description ?? '',
      environment: scopeEnvironment(project.scope),
      owner: scopeOwner(project.scope),
      scope: scopeItems(project.scope).join('\n'),
      status: project.status,
      confirm: true,
    })
    setModalOpen(true)
  }

  const onSubmit = async () => {
    const values = await form.validateFields()
    const items = values.scope
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean)
    setSaving(true)
    try {
      if (editing) {
        const updated = await updateProject(editing.id, {
          name: values.name.trim(),
          description: values.description.trim(),
          scope: buildScope(items, values.environment.trim(), values.owner.trim(), editing.scope),
          status: values.status,
        })
        setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
        if (detailId === updated.id) setDetail(updated)
        message.success(`项目 ${updated.campaign_id} 已保存到后端`)
      } else {
        const created = await createProject({
          campaign_id: values.campaignId.trim(),
          name: values.name.trim(),
          description: values.description.trim(),
          scope: buildScope(items, values.environment.trim(), values.owner.trim()),
        })
        setProjects((prev) => [created, ...prev])
        message.success(`项目 ${created.campaign_id} 已创建并写入后端`)
      }
      setModalOpen(false)
    } catch (err) {
      message.error(`保存失败：${errorMessage(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const onDelete = async (project: ApiProject) => {
    setDeletingId(project.id)
    try {
      await deleteProject(project.id)
      // 后端在存在关联任务时转为归档，重新查询以反映真实状态
      const fresh = await getProject(project.id).catch(() => null)
      if (fresh) {
        setProjects((prev) => prev.map((p) => (p.id === fresh.id ? fresh : p)))
        if (detailId === fresh.id) setDetail(fresh)
        message.info(`项目 ${project.campaign_id} 存在关联任务，已由后端转为归档`)
      } else {
        setProjects((prev) => prev.filter((p) => p.id !== project.id))
        if (detailId === project.id) setDetailId(null)
        message.success(`项目 ${project.campaign_id} 已删除`)
      }
    } catch (err) {
      message.error(`删除失败：${errorMessage(err)}`)
    } finally {
      setDeletingId(null)
    }
  }

  const columns: TableColumnsType<ApiProject> = [
    { title: '项目编号', dataIndex: 'campaign_id', width: 150 },
    { title: '项目名称', dataIndex: 'name', render: (v: string, r) => <a onClick={() => setDetailId(r.id)}>{v}</a> },
    { title: '测试环境', key: 'environment', width: 170, render: (_, r) => scopeEnvironment(r.scope) || '—' },
    { title: '负责人', key: 'owner', width: 120, render: (_, r) => scopeOwner(r.scope) || '—' },
    { title: '项目状态', dataIndex: 'status', width: 110, render: (v: string) => <StatusTag status={v} /> },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: (v: string) => formatDateTime(v) },
    {
      title: '操作',
      key: 'actions',
      width: 200,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Link to={`/projects/${r.id}`}>
            <Button type="link" size="small">档案</Button>
          </Link>
          <Button type="link" size="small" onClick={() => setDetailId(r.id)}>详情</Button>
          <Button type="link" size="small" onClick={() => openEdit(r)}>编辑</Button>
          <Popconfirm
            title={`删除项目 ${r.campaign_id}？（存在关联任务时后端转为归档）`}
            onConfirm={() => void onDelete(r)}
            okText="确认"
            cancelText="取消"
            disabled={!isSuperuser}
          >
            <Tooltip title={isSuperuser ? undefined : '仅超级管理员可删除项目'}>
              <Button type="link" size="small" danger disabled={!isSuperuser} loading={deletingId === r.id}>删除</Button>
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  const createButton = (
    <Button type="primary" icon={<FolderAddOutlined />} onClick={openCreate} disabled={!isSuperuser}>
      新建测试项目
    </Button>
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="Project Management · 测试项目管理"
        subtitle="创建和管理安全测试项目、授权范围与关联资源（数据来自后端 /api/v1/projects）"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            {isSuperuser ? createButton : <Tooltip title="仅超级管理员可创建项目">{createButton}</Tooltip>}
          </Space>
        }
      />
      <div className="demo-banner info">
        <SafetyCertificateOutlined />
        <div>
          测试项目必须明确授权范围与测试环境；未授权或授权过期的项目不得启动测试任务。
          当前账号：{session?.user.username}（
          {isSuperuser ? '超级管理员，可查看全部项目并创建/删除' : '普通用户，仅可查看和编辑自己创建的项目'}）。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="项目列表加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="测试项目" value={projects.length} icon={<ProjectOutlined />} color="#2563eb" foot="后端真实项目记录" />
        <StatCard title="计划中" value={projects.filter((p) => p.status === 'planned').length} icon={<ProjectOutlined />} color="#16a34a" foot="状态为 planned" onClick={() => { setStatusFilter('planned'); setPage(1) }} />
        <StatCard title="已暂停" value={projects.filter((p) => p.status === 'paused').length} icon={<ProjectOutlined />} color="#d97706" foot="状态为 paused" onClick={() => { setStatusFilter('paused'); setPage(1) }} />
        <StatCard title="已归档" value={projects.filter((p) => p.status === 'archived').length} icon={<ProjectOutlined />} color="#7c3aed" foot="状态为 archived" onClick={() => { setStatusFilter('archived'); setPage(1) }} />
      </div>

      <div className="filter-bar">
        <Input.Search placeholder="搜索项目编号 / 名称 / 负责人" allowClear style={{ width: 280 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
        <Select placeholder="项目状态" allowClear style={{ width: 140 }} value={statusFilter} onChange={(v) => { setStatusFilter(v); setPage(1) }} options={STATUS_OPTIONS} />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 个真实项目</span>
      </div>

      <PanelCard title="测试项目列表" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1000 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '项目列表加载失败' : '暂无测试项目'}</div> }}
          pagination={{ current: page, pageSize: 6, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>

      <Modal
        title={editing ? `编辑测试项目 · ${editing.campaign_id}` : '新建测试项目'}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => void onSubmit()}
        okText={editing ? '保存修改' : '创建项目'}
        cancelText="取消"
        confirmLoading={saving}
        width={620}
        destroyOnClose
      >
        <div className="demo-banner info" style={{ marginBottom: 14 }}>
          <DataSourceTag source="real" text="Real · 提交到后端数据库" /> 保存后将通过真实后端 API 写入数据库。
        </div>
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item
            label="项目编号（campaign_id）"
            name="campaignId"
            rules={[{ required: true, message: '请输入项目编号' }, { max: 50, message: '编号不超过 50 个字符' }]}
            extra={editing ? '项目编号创建后不可修改' : '全局唯一，例如 ART-2026-001'}
          >
            <Input placeholder="例如：ART-2026-001" disabled={!!editing} />
          </Form.Item>
          <Form.Item label="项目名称" name="name" rules={[{ required: true, message: '请输入项目名称' }, { min: 4, message: '名称至少 4 个字符' }, { max: 100, message: '名称不超过 100 个字符' }]}>
            <Input placeholder="例如：测试环境登录流程防护验证" />
          </Form.Item>
          <Form.Item label="项目说明" name="description" rules={[{ required: true, message: '请输入项目说明' }, { max: 1000, message: '说明不超过 1000 个字符' }]}>
            <Input.TextArea rows={2} placeholder="描述测试目标与验证范围（仅限自建测试环境）" />
          </Form.Item>
          <Space style={{ width: '100%' }} size={12} wrap>
            <Form.Item label="测试环境" name="environment" rules={[{ required: true, message: '请填写测试环境' }]}>
              <AutoComplete
                style={{ width: 220 }}
                placeholder="例如：隔离测试网络 A"
                options={environments.map((e) => ({ label: e, value: e }))}
              />
            </Form.Item>
            <Form.Item label="项目负责人" name="owner" rules={[{ required: true, message: '请填写负责人' }]}>
              <AutoComplete
                style={{ width: 170 }}
                placeholder="负责人"
                options={owners.map((o) => ({ label: o, value: o }))}
              />
            </Form.Item>
          </Space>
          {editing && (
            <Form.Item label="项目状态" name="status" rules={[{ required: true, message: '请选择项目状态' }]}>
              <Select style={{ width: 200 }} options={STATUS_OPTIONS} />
            </Form.Item>
          )}
          <Form.Item label="授权测试范围（每行一项）" name="scope" rules={[{ required: true, message: '请填写授权测试范围' }]}>
            <Input.TextArea rows={3} placeholder={'自建 Web 测试靶场\n隔离测试网络 A\n已授权场景 SC-001'} />
          </Form.Item>
          <Form.Item name="confirm" valuePropName="checked" rules={[{ validator: (_, v) => (v ? Promise.resolve() : Promise.reject(new Error('请确认测试范围已获授权'))) }]}>
            <Checkbox>我确认测试范围已获授权，且仅限自建测试环境与专用测试资产</Checkbox>
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={detail ? `项目详情 · ${detail.campaign_id}` : '项目详情'}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        width={600}
        extra={<DataSourceTag source="real" />}
      >
        {detailError && <Alert type="error" showIcon message="项目详情加载失败" description={detailError} />}
        {!detailError && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {detailLoading && !detail && <div className="muted">正在加载项目详情…</div>}
            {detail && (
              <>
                <KvGrid
                  items={[
                    { label: '项目编号', value: detail.campaign_id },
                    { label: '项目名称', value: detail.name },
                    { label: '测试环境', value: scopeEnvironment(detail.scope) || '—' },
                    { label: '负责人', value: scopeOwner(detail.scope) || '—' },
                    { label: '项目状态', value: <StatusTag status={detail.status} /> },
                    { label: '创建时间', value: formatDateTime(detail.created_at) },
                    { label: '开始日期', value: detail.start_date ?? '—' },
                    { label: '结束日期', value: detail.end_date ?? '—' },
                    { label: '后端项目 ID', value: detail.id },
                  ]}
                />
                <div>
                  <Typography.Text strong>项目说明</Typography.Text>
                  <div style={{ marginTop: 4, fontSize: 13 }}>{detail.description || '—'}</div>
                </div>
                <div>
                  <Typography.Text strong>授权测试范围</Typography.Text>
                  <div style={{ marginTop: 6 }}>
                    {scopeItems(detail.scope).length ? (
                      scopeItems(detail.scope).map((s) => <Tag key={s} color="blue" style={{ marginBottom: 6 }}>{s}</Tag>)
                    ) : (
                      <span className="muted">未填写授权测试范围</span>
                    )}
                  </div>
                </div>
                <div className="demo-banner info">
                  <SafetyCertificateOutlined />
                  <div>测试任务、证据与报告模块尚未接入后端 API，仍为演示数据。</div>
                </div>
                <Space wrap>
                  <Button onClick={() => openEdit(detail)}>编辑项目</Button>
                </Space>
              </>
            )}
          </div>
        )}
      </Drawer>
    </div>
  )
}




