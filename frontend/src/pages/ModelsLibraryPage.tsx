import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Input,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  type TableColumnsType,
} from 'antd'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  ModelRegisterModal,
  ModelStatusTag,
  capabilityLabel,
  formatBytes,
  formatTime,
  shortHash,
  summarizeValue,
  useModelViewer,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import {
  deleteModel,
  getModel,
  listModels,
  type ModelArtifact,
  type ModelInstance,
  type ModelVersion,
} from '../services/models'

const STATUS_OPTIONS = [
  { value: 'REGISTERED', label: 'REGISTERED' },
  { value: 'AVAILABLE', label: 'AVAILABLE' },
  { value: 'UNAVAILABLE', label: 'UNAVAILABLE' },
  { value: 'ERROR', label: 'ERROR' },
  { value: 'RETIRED', label: 'RETIRED' },
]

function projectLabel(projectRef: string | null | undefined, projectName?: string | null): string {
  if (!projectRef) return 'GLOBAL（全局）'
  return projectName ? `${projectName}（${projectRef}）` : projectRef
}

export default function ModelsLibraryPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { message } = App.useApp()
  const { canManage } = useModelViewer()

  const [items, setItems] = useState<ModelArtifact[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string | undefined>(undefined)
  const [registerOpen, setRegisterOpen] = useState(false)

  const [detailRef, setDetailRef] = useState<string | null>(null)
  const [detail, setDetail] = useState<ModelArtifact | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [deletingRef, setDeletingRef] = useState<string | null>(null)

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true)
      setError(null)
      try {
        const response = await listModels({ q: query.trim() || undefined, status: statusFilter, limit: 200 }, signal)
        if (signal?.aborted) return
        setItems(Array.isArray(response.items) ? response.items : [])
        setTotal(response.total ?? 0)
      } catch (err) {
        if (signal?.aborted) return
        setError(errorMessage(err))
        setItems([])
        setTotal(0)
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [query, statusFilter],
  )

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  const openDetail = useCallback(async (modelRef: string) => {
    setDetailRef(modelRef)
    setDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    try {
      const model = await getModel(modelRef)
      setDetail(model)
    } catch (err) {
      setDetailError(errorMessage(err))
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const handleDelete = async (modelRef: string) => {
    setDeletingRef(modelRef)
    try {
      await deleteModel(modelRef)
      message.success(`已注销模型登记 ${modelRef}（磁盘权重文件保留，未删除）`)
      if (detailRef === modelRef) {
        setDetailRef(null)
        setDetail(null)
      }
      await load()
    } catch (err) {
      message.error(`注销失败：${errorMessage(err)}`)
    } finally {
      setDeletingRef(null)
    }
  }

  const columns: TableColumnsType<ModelArtifact> = [
    {
      title: '模型',
      key: 'model',
      render: (_: unknown, row) => (
        <div>
          <div><b>{row.name}</b></div>
          <div className="mono muted">{row.model_ref}</div>
        </div>
      ),
    },
    {
      title: '最新版本',
      key: 'version',
      width: 180,
      render: (_: unknown, row) => (
        <div>
          <div>{row.latest_version ? `v${row.latest_version.version}` : '—'}</div>
          <div className="muted">
            {row.latest_version?.quantization || row.quantization || '未填写量化'}
            {row.latest_version?.architecture ? ` / ${row.latest_version.architecture}` : ''}
          </div>
        </div>
      ),
    },
    {
      title: '文件',
      key: 'file',
      width: 170,
      render: (_: unknown, row) => (
        <div>
          <div>{formatBytes(row.file_size)}</div>
          <div className="mono muted" title={row.sha256 ?? undefined}>{shortHash(row.sha256)}</div>
        </div>
      ),
    },
    {
      title: '状态',
      key: 'status',
      width: 150,
      render: (_: unknown, row) => (
        <Space direction="vertical" size={2}>
          <ModelStatusTag status={row.status} />
          <span className="muted">文件：{row.file_status || '—'}</span>
        </Space>
      ),
    },
    {
      title: '能力（声明 / 已核验）',
      key: 'capabilities',
      width: 150,
      render: (_: unknown, row) => `${row.capabilities_declared} / ${row.capabilities_verified}`,
    },
    {
      title: '归属',
      key: 'project',
      width: 180,
      render: (_: unknown, row) => projectLabel(row.project_ref, row.project_name),
    },
    {
      title: '操作',
      key: 'actions',
      width: 170,
      render: (_: unknown, row) => (
        <Space onClick={(event) => event.stopPropagation()}>
          <Button size="small" onClick={() => void openDetail(row.model_ref)}>
            查看详情
          </Button>
          {canManage ? (
            <Popconfirm
              title="注销模型登记？"
              description="仅删除登记记录，不删除磁盘权重文件；若存在实例或测试记录将被拒绝。"
              okText="确认注销"
              cancelText="取消"
              onConfirm={() => void handleDelete(row.model_ref)}
            >
              <Button size="small" danger loading={deletingRef === row.model_ref}>
                注销
              </Button>
            </Popconfirm>
          ) : null}
        </Space>
      ),
    },
  ]

  const versionColumns: TableColumnsType<ModelVersion> = [
    { title: '版本', dataIndex: 'version', width: 80 },
    { title: '版本引用', dataIndex: 'version_ref', width: 160, render: (value: string) => <span className="mono">{value}</span> },
    { title: '状态', dataIndex: 'status', width: 120, render: (value: string) => <ModelStatusTag status={value} /> },
    { title: '文件状态', dataIndex: 'file_status', width: 110, render: (value: string) => <ModelStatusTag status={value} /> },
    { title: '大小', dataIndex: 'file_size', width: 100, render: (value: number) => formatBytes(value) },
    { title: 'SHA-256', dataIndex: 'sha256', width: 150, render: (value: string) => <span className="mono" title={value}>{shortHash(value)}</span> },
    { title: '量化 / 架构', key: 'arch', width: 150, render: (_: unknown, row) => `${row.quantization || '—'} / ${row.architecture || '—'}` },
    { title: '上下文', dataIndex: 'context_length', width: 100, render: (value: number | null) => value ?? '—' },
    { title: '能力', key: 'caps', width: 120, render: (_: unknown, row) => `${row.capabilities?.length ?? 0} 项` },
  ]

  const instanceColumns: TableColumnsType<ModelInstance> = [
    { title: '实例', dataIndex: 'instance_ref', width: 170, render: (value: string) => <span className="mono">{value}</span> },
    { title: '状态', dataIndex: 'status', width: 120, render: (value: string) => <ModelStatusTag status={value} /> },
    { title: '运行时', dataIndex: 'runtime', width: 110 },
    { title: '端点', key: 'endpoint', width: 160, render: (_: unknown, row) => (row.host && row.port ? `${row.host}:${row.port}` : '—') },
    { title: 'PID', dataIndex: 'pid', width: 100, render: (value: number | null) => value ?? '—' },
    { title: '项目', key: 'project', width: 170, render: (_: unknown, row) => projectLabel(row.project_ref, row.project_name) },
    { title: '错误', key: 'error', render: (_: unknown, row) => (row.error_code ? `${row.error_code}: ${row.error_message ?? ''}` : '—') },
  ]

  return (
    <div className="page-wrap models-library-page" data-page-id={page?.id ?? 'models-library'}>
      <PageHeader
        title="模型库"
        subtitle="已登记本地模型、版本文件与声明的能力（真实 GET /api/v1/models）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新
            </Button>
            {canManage ? (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setRegisterOpen(true)}>
                登记模型
              </Button>
            ) : null}
          </Space>
        }
      />

      <PanelCard
        title="模型登记列表"
        hint={`共 ${total} 个模型`}
        extra={
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="按名称 / 模型编号 / 家族搜索"
              style={{ width: 260 }}
              onSearch={(value) => setQuery(value)}
            />
            <Select
              allowClear
              placeholder="状态筛选"
              style={{ width: 150 }}
              options={STATUS_OPTIONS}
              value={statusFilter}
              onChange={(value) => setStatusFilter(value)}
            />
          </Space>
        }
      >
        {!canManage ? (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message="当前账号为只读/受限角色"
            description="登记与注销仅向具备 model.manage 权限的管理员开放；所有写操作由后端 RBAC 强制校验。"
          />
        ) : null}
        {error ? <PageError title="模型库加载失败" message={error} onRetry={() => void load()} /> : null}
        {loading && items.length === 0 && !error ? <PageLoading label="正在加载模型库…" /> : null}
        {!loading && !error && items.length === 0 ? (
          <PageEmpty description="尚未登记模型。模型文件只从受控存储目录登记，不自动下载，也不显示虚构示例。">
            <Space>
              {canManage ? <Button type="primary" onClick={() => setRegisterOpen(true)}>登记模型</Button> : null}
              <Link to="/models/files">前往模型文件管理</Link>
            </Space>
          </PageEmpty>
        ) : null}
        {items.length > 0 ? (
          <Table<ModelArtifact>
            rowKey="model_ref"
            size="small"
            loading={loading}
            columns={columns}
            dataSource={items}
            pagination={{ pageSize: 20, showSizeChanger: false, showTotal: (value) => `共 ${value} 个模型` }}
            scroll={{ x: 1180 }}
            onRow={(row) => ({ onClick: () => void openDetail(row.model_ref), style: { cursor: 'pointer' } })}
          />
        ) : null}
      </PanelCard>

      <ModelRegisterModal
        open={registerOpen}
        onCancel={() => setRegisterOpen(false)}
        onSuccess={(created) => {
          setRegisterOpen(false)
          message.success(`模型 ${created.name} 已登记（${created.model_ref}）`)
          void load()
        }}
      />

      <Drawer
        open={Boolean(detailRef)}
        width={860}
        title={detail ? `模型详情 · ${detail.name}` : '模型详情'}
        onClose={() => setDetailRef(null)}
        extra={
          <Space>
            <Link to="/models/instances"><Button>前往模型实例</Button></Link>
          </Space>
        }
      >
        {detailLoading ? <PageLoading label="正在加载模型详情…" /> : null}
        {detailError ? <PageError title="模型详情加载失败" message={detailError} onRetry={() => detailRef && void openDetail(detailRef)} /> : null}
        {detail ? (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions
              size="small"
              bordered
              column={2}
              items={[
                { key: 'ref', label: '模型引用', children: <span className="mono">{detail.model_ref}</span> },
                { key: 'status', label: '状态', children: <ModelStatusTag status={detail.status} /> },
                { key: 'name', label: '名称', children: detail.name },
                { key: 'project', label: '归属', children: projectLabel(detail.project_ref, detail.project_name) },
                { key: 'family', label: '家族 / 来源', children: `${detail.family || '—'} / ${detail.source || '—'}` },
                { key: 'format', label: '格式', children: detail.format },
                { key: 'file_status', label: '文件状态', children: <ModelStatusTag status={detail.file_status} /> },
                { key: 'can_load', label: '可加载', children: detail.can_load ? '是' : '否' },
                { key: 'caps', label: '能力（声明 / 已核验）', children: `${detail.capabilities_declared} / ${detail.capabilities_verified}` },
                { key: 'latest', label: '最新版本', children: detail.latest_version ? `v${detail.latest_version.version}（${detail.latest_version.version_ref}）` : '—' },
                { key: 'desc', label: '描述', span: 2, children: detail.description || '—' },
              ]}
            />

            <PanelCard
              title="版本与文件"
              hint={`${detail.versions?.length ?? 0} 个版本`}
              extra={canManage ? (
                <Popconfirm
                  title="注销模型登记？"
                  description="仅删除登记记录，不删除磁盘权重文件；若存在实例或测试记录将被拒绝。"
                  okText="确认注销"
                  cancelText="取消"
                  onConfirm={() => void handleDelete(detail.model_ref)}
                >
                  <Button danger size="small" loading={deletingRef === detail.model_ref}>注销登记</Button>
                </Popconfirm>
              ) : undefined}
            >
              <Table<ModelVersion>
                rowKey="version_ref"
                size="small"
                pagination={false}
                columns={versionColumns}
                dataSource={detail.versions ?? []}
                scroll={{ x: 1000 }}
                expandable={{
                  expandedRowRender: (version) =>
                    version.capabilities?.length ? (
                      <Space wrap>
                        {version.capabilities.map((cap) => (
                          <Tag key={cap.capability_key} color={cap.verified ? 'green' : 'default'} data-verified={cap.verified}>
                            {capabilityLabel(cap.capability_key)}：{cap.verified ? '已核验' : '仅声明'}
                            {cap.verified && cap.verification_ref ? `（${cap.verification_ref}）` : ''}
                          </Tag>
                        ))}
                      </Space>
                    ) : (
                      <span className="muted">该版本未声明能力</span>
                    ),
                }}
              />
              {detail.latest_version ? (
                <div className="muted" style={{ marginTop: 8 }}>
                  最新文件：<span className="mono">{detail.latest_version.storage_ref}</span>
                  {' · '}校验时间 {formatTime(detail.latest_version.validated_at)}
                  {' · '}SHA-256 <span className="mono" title={detail.latest_version.sha256}>{detail.latest_version.sha256}</span>
                </div>
              ) : null}
            </PanelCard>

            <PanelCard title="模型实例" hint={`${detail.instances?.length ?? 0} 个可见实例`}>
              {detail.instances?.length ? (
                <Table<ModelInstance>
                  rowKey="instance_ref"
                  size="small"
                  pagination={false}
                  columns={instanceColumns}
                  dataSource={detail.instances}
                  scroll={{ x: 860 }}
                />
              ) : (
                <PageEmpty description="该模型尚无可实例；可在模型实例页创建并加载。" />
              )}
            </PanelCard>
          </Space>
        ) : null}
      </Drawer>
    </div>
  )
}