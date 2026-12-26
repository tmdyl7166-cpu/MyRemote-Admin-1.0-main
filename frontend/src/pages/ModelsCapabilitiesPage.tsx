import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Input, Select, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  CAPABILITY_OPTIONS,
  capabilityLabel,
  formatTime,
  summarizeValue,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import { listCapabilities, type ModelCapability } from '../services/models'

export default function ModelsCapabilitiesPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [items, setItems] = useState<ModelCapability[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [capFilter, setCapFilter] = useState<string | undefined>(undefined)
  const [verifyFilter, setVerifyFilter] = useState<string | undefined>(undefined)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    try {
      const response = await listCapabilities({}, signal)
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
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  const filtered = useMemo(() => {
    const text = keyword.trim().toLowerCase()
    return items.filter((item) => {
      if (capFilter && item.capability_key !== capFilter) return false
      if (verifyFilter === 'verified' && !item.verified) return false
      if (verifyFilter === 'declared' && item.verified) return false
      if (!text) return true
      return [item.model_name, item.model_ref, item.version, item.version_ref, item.capability_key, item.verification_ref]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(text))
    })
  }, [items, keyword, capFilter, verifyFilter])

  const summary = useMemo(() => ({
    total: items.length,
    verified: items.filter((item) => item.verified).length,
    declared: items.filter((item) => !item.verified).length,
    modelCount: new Set(items.map((item) => item.model_ref).filter(Boolean)).size,
  }), [items])

  const columns: TableColumnsType<ModelCapability> = [
    {
      title: '模型 / 版本',
      key: 'model',
      width: 230,
      render: (_: unknown, row) => (
        <div>
          <div><b>{row.model_name ?? '—'}</b></div>
          <div className="mono muted">{row.model_ref ?? '—'}</div>
          <div className="muted">v{row.version ?? '—'}{row.version_ref ? ` · ${row.version_ref}` : ''}</div>
        </div>
      ),
    },
    {
      title: '能力',
      key: 'capability',
      width: 180,
      render: (_: unknown, row) => (
        <div>
          <Tag>{capabilityLabel(row.capability_key)}</Tag>
          <div className="mono muted">{row.capability_key}</div>
        </div>
      ),
    },
    {
      title: '能力值（声明 / 实测数据）',
      key: 'value',
      render: (_: unknown, row) => <span className="mono">{summarizeValue(row.capability_value)}</span>,
    },
    {
      title: '核验状态',
      key: 'verified',
      width: 130,
      render: (_: unknown, row) => (
        <Tag color={row.verified ? 'green' : 'default'} data-verified={row.verified}>
          {row.verified ? '已核验' : '仅声明'}
        </Tag>
      ),
    },
    {
      title: '核验记录',
      key: 'verification',
      width: 190,
      render: (_: unknown, row) => (
        row.verification_ref ? <span className="mono">{row.verification_ref}</span> : <span className="muted">—</span>
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      width: 180,
      render: (value: string | null | undefined) => formatTime(value ?? null),
    },
  ]

  return (
    <div className="page-wrap models-capabilities-page" data-page-id={page?.id ?? 'models-capabilities'}>
      <PageHeader
        title="模型能力"
        subtitle="模型版本声明的能力与真实推理核验结果（真实 GET /api/v1/models/capabilities）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="「仅声明」不等于已验证"
        description="登记模型时录入的能力仅作为声明（verified=false）；只有真实推理测试成功并在请求中指定 capability_key 时，后端才会把该能力写为已核验并记录 verification_ref。前端不会根据文件名或标签推断能力。"
      />

      <div className="stat-grid p2-stat-grid">
        <StatCard title="能力记录" value={summary.total} foot={`接口返回 total=${total}`} />
        <StatCard title="已核验" value={summary.verified} color="#16a34a" />
        <StatCard title="仅声明（未核验）" value={summary.declared} color="#d97706" />
        <StatCard title="涉及模型" value={summary.modelCount} color="#2563eb" />
      </div>

      <PanelCard
        title="能力列表"
        hint={`共 ${filtered.length} 条`}
        extra={
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="按模型 / 版本 / 核验记录搜索"
              style={{ width: 240 }}
              onSearch={(value) => setKeyword(value)}
              onChange={(event) => { if (!event.target.value) setKeyword('') }}
            />
            <Select
              allowClear
              placeholder="能力类型"
              style={{ width: 180 }}
              value={capFilter}
              onChange={(value) => setCapFilter(value)}
              options={CAPABILITY_OPTIONS.map((item) => ({ value: item.value, label: item.label }))}
            />
            <Select
              allowClear
              placeholder="核验状态"
              style={{ width: 140 }}
              value={verifyFilter}
              onChange={(value) => setVerifyFilter(value)}
              options={[
                { value: 'verified', label: '已核验' },
                { value: 'declared', label: '仅声明' },
              ]}
            />
          </Space>
        }
      >
        {error ? <PageError title="模型能力加载失败" message={error} onRetry={() => void load()} /> : null}
        {loading && items.length === 0 && !error ? <PageLoading label="正在加载模型能力…" /> : null}
        {!loading && !error && items.length === 0 ? (
          <PageEmpty description="尚未声明任何模型能力。登记模型时可在能力多选框选择声明能力；所有能力必须由真实推理测试复核。">
            <Space>
              <Link to="/models/library">前往模型库</Link>
              <Link to="/models/test-runs">前往推理测试</Link>
            </Space>
          </PageEmpty>
        ) : null}
        {items.length > 0 ? (
          <Table<ModelCapability>
            rowKey={(row) => `${row.model_ref ?? ''}:${row.version_ref ?? ''}:${row.capability_key}`}
            size="small"
            loading={loading}
            columns={columns}
            dataSource={filtered}
            pagination={{ pageSize: 20, showSizeChanger: false }}
            scroll={{ x: 1180 }}
          />
        ) : null}
      </PanelCard>
    </div>
  )
}