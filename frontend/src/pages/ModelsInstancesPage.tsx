import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  Alert,
  App,
  Button,
  Form,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  type TableColumnsType,
} from 'antd'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  ModelStatusTag,
  formatBytes,
  formatTime,
  useModelViewer,
} from '../components/models/ModelsShared'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import {
  createInstance,
  getInstanceStatus,
  getModel,
  healthCheckInstance,
  listInstances,
  listModels,
  loadInstance,
  stopInstance,
  type ModelArtifact,
  type ModelInstance,
  type RuntimeConfig,
} from '../services/models'

const ACTIVE_STATUSES = ['LOADING', 'READY', 'UNHEALTHY']

function isFormValidationError(err: unknown): boolean {
  return typeof err === 'object' && err !== null && 'errorFields' in err
}

function instanceProjectText(row: ModelInstance): string {
  if (!row.project_ref) return 'GLOBAL 上下文（仅管理员可见）'
  return row.project_name ? `${row.project_name}（${row.project_ref}）` : row.project_ref
}

export default function ModelsInstancesPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { message } = App.useApp()
  const { canManage: _canManage, readOnlyRole } = useModelViewer()
  const { projects, selectedCampaignId } = useProjectContext()

  const [instances, setInstances] = useState<ModelInstance[]>([])
  const [models, setModels] = useState<ModelArtifact[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [busy, setBusy] = useState<Record<string, string>>({})

  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [createModelDetail, setCreateModelDetail] = useState<ModelArtifact | null>(null)
  const [form] = Form.useForm()
  const selectedModelRef = Form.useWatch('model_ref', form) as string | undefined

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    try {
      const [instanceResp, modelResp] = await Promise.all([
        listInstances({ limit: 200 }, signal),
        listModels({ limit: 200 }, signal),
      ])
      if (signal?.aborted) return
      setInstances(Array.isArray(instanceResp.items) ? instanceResp.items : [])
      setModels(Array.isArray(modelResp.items) ? modelResp.items : [])
    } catch (err) {
      if (signal?.aborted) return
      setError(errorMessage(err))
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  const summary = useMemo(() => ({
    total: instances.length,
    ready: instances.filter((item) => (item.effective_status ?? item.status) === 'READY').length,
    active: instances.filter((item) => ACTIVE_STATUSES.includes(item.effective_status ?? item.status)).length,
    abnormal: instances.filter((item) => ['FAILED', 'UNHEALTHY'].includes(item.effective_status ?? item.status)).length,
  }), [instances])

  const patchRow = (updated: ModelInstance) => {
    setInstances((prev) => prev.map((item) => (item.instance_ref === updated.instance_ref ? { ...item, ...updated } : item)))
  }

  const openCreate = () => {
    setCreateError(null)
    setCreateModelDetail(null)
    form.resetFields()
    form.setFieldsValue({ project_ref: selectedCampaignId ?? undefined })
    setCreateOpen(true)
  }

  const handleModelChange = async (modelRef: string) => {
    setCreateModelDetail(null)
    form.setFieldValue('version_ref', undefined)
    if (!modelRef) return
    try {
      const detail = await getModel(modelRef)
      if (form.getFieldValue('model_ref') !== modelRef) return
      setCreateModelDetail(detail)
      const latest = detail.latest_version ?? detail.versions?.[detail.versions.length - 1]
      if (latest) form.setFieldValue('version_ref', latest.version_ref)
    } catch (err) {
      setCreateError(errorMessage(err))
    }
  }

  const submitCreate = async () => {
    try {
      const values = await form.validateFields()
      setCreating(true)
      setCreateError(null)
      const runtimeConfig: RuntimeConfig = {}
      const rawConfig = values.runtime_config ?? {}
      if (rawConfig.context_length !== undefined && rawConfig.context_length !== null) runtimeConfig.context_length = Number(rawConfig.context_length)
      if (rawConfig.threads !== undefined && rawConfig.threads !== null) runtimeConfig.threads = Number(rawConfig.threads)
      if (rawConfig.gpu_layers !== undefined && rawConfig.gpu_layers !== null) runtimeConfig.gpu_layers = Number(rawConfig.gpu_layers)
      if (rawConfig.parallel !== undefined && rawConfig.parallel !== null) runtimeConfig.parallel = Number(rawConfig.parallel)
      const created = await createInstance(values.model_ref as string, {
        ...(values.version_ref ? { version_ref: values.version_ref as string } : {}),
        ...(values.project_ref ? { project_ref: values.project_ref as string } : {}),
        ...(Object.keys(runtimeConfig).length > 0 ? { runtime_config: runtimeConfig } : {}),
      })
      setCreating(false)
      setCreateOpen(false)
      message.success(`模型实例 ${created.instance_ref} 已创建（${created.status}）`)
      await load()
    } catch (err) {
      if (isFormValidationError(err)) return
      setCreating(false)
      setCreateError(errorMessage(err))
    }
  }

  const runAction = async (ref: string, action: 'status' | 'health' | 'load' | 'stop') => {
    setBusy((prev) => ({ ...prev, [ref]: action }))
    setActionError(null)
    try {
      if (action === 'status') {
        const updated = await getInstanceStatus(ref)
        patchRow(updated)
        message.success(updated.effective_status && updated.effective_status !== updated.status
          ? `实时状态为 ${updated.effective_status}（数据库记录仍为 ${updated.status}，可执行健康核实持久化）`
          : `实例状态已刷新：${updated.effective_status ?? updated.status}`)
      } else if (action === 'health') {
        const updated = await healthCheckInstance(ref)
        patchRow(updated)
        message.success(`健康核实完成：${updated.status}`)
      } else if (action === 'load') {
        const updated = await loadInstance(ref)
        patchRow(updated)
        message.success(`实例已加载：${updated.instance_ref}（${updated.status}）`)
        await load()
      } else {
        const updated = await stopInstance(ref)
        patchRow(updated)
        message.success(`实例已停止：${updated.instance_ref}${updated.stop_result?.detail ? `（${updated.stop_result.detail}）` : ''}`)
        await load()
      }
    } catch (err) {
      setActionError(`实例 ${ref} 操作失败：${errorMessage(err)}`)
      if (action === 'load' || action === 'stop' || action === 'health') {
        // 失败时后端已落库失败状态/错误码，重新拉取真实状态
        await load()
      }
    } finally {
      setBusy((prev) => {
        const next = { ...prev }
        delete next[ref]
        return next
      })
    }
  }

  const columns: TableColumnsType<ModelInstance> = [
    {
      title: '实例 / 模型',
      key: 'instance',
      width: 230,
      render: (_: unknown, row) => (
        <div>
          <div className="mono"><b>{row.instance_ref}</b></div>
          <div>{row.model_name ?? '—'} {row.version ? <span className="muted">· v{row.version}</span> : null}</div>
          <div className="mono muted">{row.model_ref ?? '—'}</div>
        </div>
      ),
    },
    {
      title: '状态（实时优先）',
      key: 'status',
      width: 190,
      render: (_: unknown, row) => {
        const effective = row.effective_status ?? row.status
        return (
          <Space direction="vertical" size={2}>
            <ModelStatusTag status={effective} />
            {row.effective_status && row.effective_status !== row.status ? (
              <span className="muted">数据库记录：{row.status}{row.needs_attention ? ' · 待核实' : ''}</span>
            ) : null}
            {row.effective_error_code ? <span className="muted">{row.effective_error_code}</span> : null}
          </Space>
        )
      },
    },
    {
      title: '项目上下文',
      key: 'project',
      width: 210,
      render: (_: unknown, row) => instanceProjectText(row),
    },
    {
      title: '端点 / 进程',
      key: 'runtime',
      width: 170,
      render: (_: unknown, row) => (
        <div>
          <div>{row.runtime}</div>
          <div>{row.host && row.port ? `${row.host}:${row.port}` : '未启动（无端点）'}</div>
          <div className="muted">PID：{row.pid ?? '—'}</div>
        </div>
      ),
    },
    {
      title: '运行时配置',
      key: 'config',
      width: 210,
      render: (_: unknown, row) => {
        const cfg = row.runtime_config ?? {}
        return (
          <div className="muted">
            ctx {cfg.context_length ?? '默认'} · threads {cfg.threads ?? '默认'} · ngl {cfg.gpu_layers ?? '默认'} · parallel {cfg.parallel ?? '默认'}
          </div>
        )
      },
    },
    {
      title: '内存 / 资源',
      key: 'resource',
      width: 160,
      render: (_: unknown, row) => {
        const res = row.resource_summary
        if (!res) return '—'
        if (!res.available) return res.detail || '资源指标不可用'
        return (
          <div>
            <div>RSS {formatBytes(res.memory_rss_bytes)}</div>
            <div className="muted">CPU {res.cpu_time_seconds === null || res.cpu_time_seconds === undefined ? '—' : `${res.cpu_time_seconds.toFixed(2)} s`}</div>
          </div>
        )
      },
    },
    {
      title: '最近检查 / 错误',
      key: 'health',
      width: 220,
      render: (_: unknown, row) => (
        <div>
          <div className="muted">检查：{formatTime(row.live?.checked_at ?? row.last_health_check)}</div>
          {row.error_code ? (
            <div><span className="mono">{row.error_code}</span>{row.error_message ? `：${row.error_message}` : ''}</div>
          ) : (
            <span className="muted">无错误记录</span>
          )}
        </div>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 300,
      fixed: 'right',
      render: (_: unknown, row) => {
        const currentBusy = busy[row.instance_ref]
        const status = row.effective_status ?? row.status
        const canLoad = ['STOPPED', 'FAILED'].includes(row.status) && !row.pid && !readOnlyRole
        const canStop = ACTIVE_STATUSES.includes(row.status) && !readOnlyRole
        return (
          <Space wrap size={[6, 6]}>
            <Button size="small" loading={currentBusy === 'status'} disabled={Boolean(currentBusy)} onClick={() => void runAction(row.instance_ref, 'status')}>
              刷新状态
            </Button>
            <Button size="small" loading={currentBusy === 'health'} disabled={Boolean(currentBusy) || readOnlyRole} onClick={() => void runAction(row.instance_ref, 'health')}>
              健康核实
            </Button>
            <Button size="small" type="primary" loading={currentBusy === 'load'} disabled={Boolean(currentBusy) || !canLoad} onClick={() => void runAction(row.instance_ref, 'load')}>
              加载
            </Button>
            <Button size="small" danger loading={currentBusy === 'stop'} disabled={Boolean(currentBusy) || !canStop} onClick={() => void runAction(row.instance_ref, 'stop')}>
              停止
            </Button>
            {status === 'READY' ? <Link to="/models/test-runs">发起测试</Link> : null}
          </Space>
        )
      },
    },
  ]

  const modelDetailForForm = useMemo(() => {
    if (createModelDetail && createModelDetail.model_ref === selectedModelRef) return createModelDetail
    return null
  }, [createModelDetail, selectedModelRef])

  return (
    <div className="page-wrap models-instances-page" data-page-id={page?.id ?? 'models-instances'}>
      <PageHeader
        title="模型实例"
        subtitle="本地模型实例生命周期：创建、加载、健康核实、实时状态查询与停止（真实进程管理，不伪造运行状态）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新
            </Button>
            {!readOnlyRole ? (
              <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
                创建模型实例
              </Button>
            ) : null}
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="实例状态由后端状态机与进程身份校验维护"
        description="加载前会校验模型文件哈希并调用 llama.cpp 适配器；找不到运行时或进程提前退出会如实落库为 FAILED，不会伪造 READY。「刷新状态」只读实时核实不改数据库，「健康核实」会持久化真实状态。该项目优先按模型项目隔离，GLOBAL 模型执行实例归属创建时指定的项目上下文。"
      />

      {actionError ? (
        <Alert
          type="error"
          showIcon
          closable
          style={{ marginBottom: 16 }}
          message="模型实例操作失败"
          description={actionError}
          onClose={() => setActionError(null)}
        />
      ) : null}

      <div className="stat-grid p2-stat-grid">
        <StatCard title="实例总数" value={summary.total} />
        <StatCard title="就绪 (READY)" value={summary.ready} color="#16a34a" />
        <StatCard title="活跃" value={summary.active} color="#2563eb" />
        <StatCard title="失败 / 不健康" value={summary.abnormal} color={summary.abnormal > 0 ? '#dc2626' : '#64748b'} />
      </div>

      <PanelCard
        title="实例列表"
        hint={`共 ${instances.length} 个实例`}
      >
        {error ? <PageError title="模型实例加载失败" message={error} onRetry={() => void load()} /> : null}
        {loading && instances.length === 0 && !error ? <PageLoading label="正在加载模型实例…" /> : null}
        {!loading && !error && instances.length === 0 ? (
          <PageEmpty description="尚未创建模型实例。请先登记模型，再创建实例并加载；没有运行时会如实显示依赖缺失。">
            <Space>
              {!readOnlyRole ? <Button type="primary" onClick={openCreate}>创建模型实例</Button> : null}
              <Link to="/models/library">前往模型库</Link>
              <Link to="/models/runtime">查看运行时状态</Link>
            </Space>
          </PageEmpty>
        ) : null}
        {instances.length > 0 ? (
          <Table<ModelInstance>
            rowKey="instance_ref"
            size="small"
            loading={loading}
            columns={columns}
            dataSource={instances}
            pagination={{ pageSize: 20, showSizeChanger: false }}
            scroll={{ x: 1560 }}
          />
        ) : null}
      </PanelCard>

      <Modal
        open={createOpen}
        title="创建本地模型实例"
        okText="创建实例"
        cancelText="取消"
        confirmLoading={creating}
        onOk={() => void submitCreate()}
        onCancel={() => setCreateOpen(false)}
        width={640}
        destroyOnHidden
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="创建实例只登记运行配置，不会启动进程"
          description="创建后状态为 STOPPED；需要在实例列表点击「加载」才会真正启动受监督的 llama-server 进程。"
        />
        {createError ? <Alert type="error" showIcon style={{ marginBottom: 12 }} message="创建失败" description={createError} /> : null}
        <Form form={form} layout="vertical" preserve={false}>
          <Form.Item name="model_ref" label="模型" rules={[{ required: true, message: '请选择模型' }]}>
            <Select
              showSearch
              optionFilterProp="label"
              placeholder="选择已登记模型"
              onChange={(value: string) => { void handleModelChange(value) }}
              options={models.map((model) => ({
                value: model.model_ref,
                label: `${model.name}（${model.model_ref}）· 最新 v${model.latest_version?.version ?? '—'} · ${model.project_ref ? `项目 ${model.project_name ?? model.project_ref}` : 'GLOBAL'}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="version_ref" label="模型版本" extra="选择模型后自动读取版本；只有一个版本时自动选中。">
            <Select
              allowClear
              placeholder={selectedModelRef ? '默认最新版本' : '请先选择模型'}
              options={(modelDetailForForm?.versions ?? []).map((version) => ({
                value: version.version_ref,
                label: `v${version.version}（${version.version_ref}）· ${version.status}/${version.file_status}`,
              }))}
            />
          </Form.Item>
          <Form.Item
            name="project_ref"
            label="项目上下文（project_ref）"
            extra="项目私有模型可留空（固定归属模型项目）；GLOBAL 模型非管理员必须选择自己所属且有执行权限的项目；全局管理员留空表示 GLOBAL 上下文，仅管理员可见。"
          >
            <Select
              allowClear
              placeholder="按模型归属自动处理 / 管理员 GLOBAL 上下文"
              options={projects.map((project) => ({ value: project.campaign_id, label: `${project.name}（${project.campaign_id}）` }))}
            />
          </Form.Item>
          <div className="form-row-2">
            <Form.Item name={['runtime_config', 'context_length']} label="上下文长度（可选）">
              <InputNumber min={128} max={131072} style={{ width: '100%' }} placeholder="后端默认" />
            </Form.Item>
            <Form.Item name={['runtime_config', 'threads']} label="线程数（可选）">
              <InputNumber min={1} max={64} style={{ width: '100%' }} placeholder="后端默认" />
            </Form.Item>
            <Form.Item name={['runtime_config', 'gpu_layers']} label="GPU 层数（可选）">
              <InputNumber min={0} max={200} style={{ width: '100%' }} placeholder="后端默认" />
            </Form.Item>
            <Form.Item name={['runtime_config', 'parallel']} label="并行槽位（可选）">
              <InputNumber min={1} max={4} style={{ width: '100%' }} placeholder="后端默认" />
            </Form.Item>
          </div>
        </Form>
      </Modal>
    </div>
  )
}