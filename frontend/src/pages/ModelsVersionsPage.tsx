import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Input, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  ModelStatusTag,
  capabilityLabel,
  formatBytes,
  formatTime,
  shortHash,
  summarizeValue,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import { listVersions, type ModelVersion } from '../services/models'

export default function ModelsVersionsPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [items, setItems] = useState<ModelVersion[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    try {
      const response = await listVersions({ limit: 200 }, signal)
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
    if (!text) return items
    return items.filter((item) =>
      [item.model_name, item.model_ref, item.version, item.version_ref, item.storage_ref, item.quantization, item.architecture]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(text)),
    )
  }, [items, keyword])

  const summary = useMemo(() => ({
    total: items.length,
    available: items.filter((item) => item.status === 'AVAILABLE' && item.file_status === 'VALID').length,
    invalid: items.filter((item) => item.file_status !== 'VALID' || item.status !== 'AVAILABLE').length,
    verifiedCaps: items.reduce((acc, item) => acc + (item.capabilities ?? []).filter((cap) => cap.verified).length, 0),
  }), [items])

  const columns: TableColumnsType<ModelVersion> = [
    {
      title: '模型 / 版本',
      key: 'model',
      width: 210,
      render: (_: unknown, row) => (
        <div>
          <div><b>{row.model_name ?? '—'}</b></div>
          <div className="mono muted">{row.model_ref ?? '—'} · v{row.version}</div>
        </div>
      ),
    },
    {
      title: '版本引用',
      dataIndex: 'version_ref',
      width: 170,
      render: (value: string) => <span className="mono">{value}</span>,
    },
    {
      title: '文件',
      key: 'file',
      width: 220,
      render: (_: unknown, row) => (
        <div>
          <div>{row.format} · {formatBytes(row.file_size)}</div>
          <div className="mono muted" title={row.storage_ref}>{row.storage_ref}</div>
        </div>
      ),
    },
    {
      title: 'SHA-256',
      dataIndex: 'sha256',
      width: 160,
      render: (value: string) => <span className="mono" title={value}>{shortHash(value)}</span>,
    },
    {
      title: '量化 / 架构 / 上下文',
      key: 'spec',
      width: 190,
      render: (_: unknown, row) => (
        <div>
          <div>{row.quantization || '未填写量化'} / {row.architecture || '未填写架构'}</div>
          <div className="muted">上下文 {row.context_length ?? '—'}</div>
        </div>
      ),
    },
    {
      title: '版本 / 文件状态',
      key: 'status',
      width: 160,
      render: (_: unknown, row) => (
        <Space direction="vertical" size={2}>
          <ModelStatusTag status={row.status} />
          <span className="muted">文件：{row.file_status}</span>
        </Space>
      ),
    },
    {
      title: '能力（已核验 / 总数）',
      key: 'caps',
      width: 150,
      render: (_: unknown, row) => {
        const caps = row.capabilities ?? []
        return `${caps.filter((cap) => cap.verified).length} / ${caps.length}`
      },
    },
    {
      title: '校验时间',
      dataIndex: 'validated_at',
      width: 180,
      render: (value: string | null) => formatTime(value),
    },
  ]

  return (
    <div className="page-wrap models-versions-page" data-page-id={page?.id ?? 'models-versions'}>
      <PageHeader
        title="模型版本"
        subtitle="所有已登记模型版本、文件校验状态与声明/核验能力（真实 GET /api/v1/models/versions）"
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
        message="版本记录不等于已通过推理验证"
        description="版本文件状态由受控存储校验与加载前哈希校验维护；能力 verified 仅由真实推理测试写入。展开行可查看每个版本声明/核验的能力明细。"
      />

      <div className="stat-grid p2-stat-grid">
        <StatCard title="版本总数" value={summary.total} foot={`接口返回 total=${total}`} />
        <StatCard title="文件可用版本" value={summary.available} color="#16a34a" />
        <StatCard title="异常 / 不可用" value={summary.invalid} color={summary.invalid > 0 ? '#dc2626' : '#64748b'} />
        <StatCard title="已核验能力标记" value={summary.verifiedCaps} color="#7c3aed" />
      </div>

      <PanelCard
        title="版本列表"
        hint={`共 ${filtered.length} 条`}
        extra={
          <Input.Search
            allowClear
            placeholder="按模型、版本、路径、量化筛选"
            style={{ width: 280 }}
            onSearch={(value) => setKeyword(value)}
            onChange={(event) => { if (!event.target.value) setKeyword('') }}
          />
        }
      >
        {error ? <PageError title="模型版本加载失败" message={error} onRetry={() => void load()} /> : null}
        {loading && items.length === 0 && !error ? <PageLoading label="正在加载模型版本…" /> : null}
        {!loading && !error && items.length === 0 ? (
          <PageEmpty description="尚未登记任何模型版本。请先在模型文件管理页扫描并登记 GGUF 模型。">
            <Link to="/models/files">前往模型文件管理</Link>
          </PageEmpty>
        ) : null}
        {items.length > 0 ? (
          <Table<ModelVersion>
            rowKey="version_ref"
            size="small"
            loading={loading}
            columns={columns}
            dataSource={filtered}
            pagination={{ pageSize: 20, showSizeChanger: false }}
            scroll={{ x: 1360 }}
            expandable={{
              expandedRowRender: (version) => {
                const caps = version.capabilities ?? []
                if (!caps.length) return <span className="muted">该版本未声明任何能力；未声明不代表不支持，但平台不会据此自动推断。</span>
                return (
                  <Space wrap>
                    {caps.map((cap) => (
                      <Tag key={cap.capability_key} color={cap.verified ? 'green' : 'default'} data-verified={cap.verified}>
                        {capabilityLabel(cap.capability_key)} · {cap.verified ? '已核验' : '仅声明'}
                        {cap.verified && cap.verification_ref ? `（${cap.verification_ref}）` : ''}
                        {cap.capability_value ? ` · ${summarizeValue(cap.capability_value)}` : ''}
                      </Tag>
                    ))}
                  </Space>
                )
              },
            }}
          />
        ) : null}
      </PanelCard>
    </div>
  )
}