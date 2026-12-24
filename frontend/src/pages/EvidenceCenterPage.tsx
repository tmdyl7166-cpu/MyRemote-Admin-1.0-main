import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Input,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  DownloadOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { errorMessage } from '../services/http'
import { downloadEvidence, listEvidence, verifyEvidence } from '../services/evidence'
import { formatDateTime } from '../utils/project'
import type { ApiEvidence, ApiEvidenceVerifyResponse } from '../types/api'

const DATA_TYPE_LABELS: Record<string, string> = {
  raw_http_response: 'HTTP 原始响应',
  http_capture: 'HTTP 抓包',
  auth_capture: '认证交互记录',
  marker_file: '标记文件',
  data_receiver: '数据接收端记录',
  log_excerpt: '日志片段',
}

const HASH_STATUS_LABELS: Record<string, string> = {
  verified: '校验通过',
  mismatch: '哈希不一致',
  pending: '待校验',
}

interface VerificationRecord {
  evidence_id: string
  verified_at: string
  matched: boolean
  exists: boolean
  recorded_hash: string
  current_hash: string | null
  detail: string
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function shortHash(hash: string | null | undefined): string {
  if (!hash) return '—'
  return hash.length > 16 ? `${hash.slice(0, 16)}…` : hash
}

export default function EvidenceCenterPage() {
  const { message } = App.useApp()
  const [items, setItems] = useState<ApiEvidence[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [dataTypeFilter, setDataTypeFilter] = useState<string>()
  const [hashStatusFilter, setHashStatusFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [downloadingId, setDownloadingId] = useState<string | null>(null)
  const [verifications, setVerifications] = useState<Record<string, VerificationRecord>>({})
  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const data = await listEvidence({ limit: 200 })
      setItems(data)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const detail = useMemo(() => items.find((e) => e.id === detailId) ?? null, [items, detailId])

  const onVerify = async (record: ApiEvidence) => {
    setVerifyingId(record.id)
    try {
      const res: ApiEvidenceVerifyResponse = await verifyEvidence(record.evidence_id)
      const rec: VerificationRecord = {
        evidence_id: res.evidence_id,
        verified_at: new Date().toISOString(),
        matched: res.verification.match,
        exists: res.verification.exists,
        recorded_hash: res.recorded_hash_at_capture,
        current_hash: res.verification.current_hash,
        detail: res.verification.detail,
      }
      setVerifications((prev) => ({ [res.evidence_id]: rec, ...prev }))
      if (res.verification.match) {
        message.success(`证据 ${res.evidence_id} 完整性校验通过（只读校验，未修改数据库）`)
      } else {
        message.warning(`证据 ${res.evidence_id} 校验异常：${res.verification.detail}`)
      }
    } catch (err) {
      message.error(`校验失败：${errorMessage(err)}`)
    } finally {
      setVerifyingId(null)
    }
  }

  const onDownload = async (record: ApiEvidence) => {
    setDownloadingId(record.id)
    try {
      const { blob, filename, sha256 } = await downloadEvidence(record.evidence_id)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      message.success(`已下载证据 ${record.evidence_id}（${formatBytes(blob.size)}${sha256 ? `，响应头 SHA-256=${shortHash(sha256)}` : ''}）`)
    } catch (err) {
      message.error(`下载失败：${errorMessage(err)}`)
    } finally {
      setDownloadingId(null)
    }
  }

  const filtered = useMemo(
    () =>
      items.filter((e) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          e.evidence_id.toLowerCase().includes(kw) ||
          (e.task_code ?? '').toLowerCase().includes(kw) ||
          (e.campaign_code ?? '').toLowerCase().includes(kw) ||
          e.storage_path.toLowerCase().includes(kw) ||
          e.file_hash.toLowerCase().includes(kw)
        return (
          hitKw &&
          (!dataTypeFilter || e.data_type === dataTypeFilter) &&
          (!hashStatusFilter || e.hash_verification_status === hashStatusFilter)
        )
      }),
    [items, keyword, dataTypeFilter, hashStatusFilter],
  )

  const verificationList = useMemo(
    () => Object.values(verifications).sort((a, b) => (a.verified_at < b.verified_at ? 1 : -1)),
    [verifications],
  )
  const columns: TableColumnsType<ApiEvidence> = [
    { title: '证据编号', dataIndex: 'evidence_id', width: 150, render: (v: string, r) => <a onClick={() => setDetailId(r.id)} className="mono" style={{ fontSize: 12 }}>{v}</a> },
    { title: '数据类型', dataIndex: 'data_type', width: 130, render: (v: string) => <Tag color="blue">{DATA_TYPE_LABELS[v] ?? v}</Tag> },
    { title: '所属任务', dataIndex: 'task_code', width: 140, render: (v: string | null) => v ?? '—' },
    { title: '所属项目', dataIndex: 'campaign_code', width: 140, render: (v: string | null) => v ?? '—' },
    { title: '来源设备', dataIndex: 'source_device_id', width: 120, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '捕获时间', dataIndex: 'captured_at', width: 160, render: (v: string) => formatDateTime(v) },
    { title: '大小', dataIndex: 'file_size', width: 90, render: (v: number) => formatBytes(v) },
    { title: 'SHA-256', dataIndex: 'file_hash', width: 160, render: (v: string) => <Tooltip title={v}><span className="mono" style={{ fontSize: 12 }}>{shortHash(v)}</span></Tooltip> },
    { title: '完整性', dataIndex: 'hash_verification_status', width: 100, render: (v: string) => <StatusTag status={v} text={HASH_STATUS_LABELS[v] ?? v} /> },
    {
      title: '操作',
      key: 'actions',
      width: 220,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => setDetailId(r.id)}>详情</Button>
          <Button type="link" size="small" icon={<SafetyCertificateOutlined />} loading={verifyingId === r.id} onClick={() => void onVerify(r)}>校验</Button>
          <Button type="link" size="small" icon={<DownloadOutlined />} loading={downloadingId === r.id} onClick={() => void onDownload(r)}>下载</Button>
        </Space>
      ),
    },
  ]

  const verifiedCount = items.filter((e) => e.hash_verification_status === 'verified').length
  const mismatchCount = items.filter((e) => e.hash_verification_status === 'mismatch').length
  const totalBytes = items.reduce((sum, e) => sum + (e.file_size || 0), 0)
  return (
    <div className="page-wrap">
      <PageHeader
        title="Evidence Center · 证据中心"
        subtitle="原始证据元数据、SHA-256 完整性只读校验与原始字节下载（数据来自 /api/v1/evidence）"
        extra={<Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>}
      />
      <div className="demo-banner info">
        <SafetyCertificateOutlined />
        <div>
          证据文件按原始字节存储并记录捕获时哈希；校验接口仅重新计算 SHA-256 并比对，不修改数据库记录，任何不一致都会显式标注为「哈希不一致」。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="证据列表加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="证据总数" value={items.length} icon={<SafetyCertificateOutlined />} color="#2563eb" foot="后端真实证据记录" />
        <StatCard title="校验通过" value={verifiedCount} icon={<SafetyCertificateOutlined />} color="#16a34a" foot="hash_verification_status=verified" onClick={() => { setHashStatusFilter('verified'); setPage(1) }} />
        <StatCard title="哈希不一致" value={mismatchCount} icon={<SafetyCertificateOutlined />} color="#dc2626" foot="需人工排查" onClick={() => { setHashStatusFilter('mismatch'); setPage(1) }} />
        <StatCard title="证据总大小" value={formatBytes(totalBytes)} icon={<SafetyCertificateOutlined />} color="#7c3aed" foot="当前列表累计字节数" />
      </div>

      <Tabs
        defaultActiveKey="raw"
        items={[
          {
            key: 'raw',
            label: `原始证据（${filtered.length}）`,
            children: (
              <>
                <div className="filter-bar">
                  <Input.Search placeholder="搜索证据编号 / 任务 / 项目 / 路径 / 哈希" allowClear style={{ width: 300 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
                  <Select placeholder="数据类型" allowClear style={{ width: 170 }} value={dataTypeFilter} onChange={(v) => { setDataTypeFilter(v); setPage(1) }} options={Array.from(new Set(items.map((e) => e.data_type))).map((t) => ({ label: DATA_TYPE_LABELS[t] ?? t, value: t }))} />
                  <Select placeholder="完整性状态" allowClear style={{ width: 140 }} value={hashStatusFilter} onChange={(v) => { setHashStatusFilter(v); setPage(1) }} options={Object.keys(HASH_STATUS_LABELS).map((k) => ({ label: HASH_STATUS_LABELS[k], value: k }))} />
                  <div className="filter-spacer" />
                  <span className="muted">共 {filtered.length} 条真实证据</span>
                </div>
                <PanelCard title="原始证据列表" hint={<DataSourceTag source="real" />}>
                  <Table
                    rowKey="id"
                    size="middle"
                    loading={loading}
                    columns={columns}
                    dataSource={filtered}
                    scroll={{ x: 1450 }}
                    locale={{ emptyText: <div className="empty-hint">{loadError ? '证据列表加载失败' : '暂未产生任何证据'}</div> }}
                    pagination={{ current: page, pageSize: 8, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
                  />
                </PanelCard>
              </>
            ),
          },
          {
            key: 'verify',
            label: `本次校验记录（${verificationList.length}）`,
            children: (
              <PanelCard title="完整性校验记录" hint={<DataSourceTag source="real" text="Real · 只读校验结果" />}>
                <div className="demo-banner info" style={{ marginBottom: 12 }}>
                  <SafetyCertificateOutlined />
                  <div>下方为本次会话内通过 GET /api/v1/evidence/&#123;ref&#125;/verify 实时计算的校验结果，仅用于核对，不写回数据库。</div>
                </div>
                <Table<VerificationRecord>
                  rowKey="evidence_id"
                  size="small"
                  pagination={false}
                  dataSource={verificationList}
                  locale={{ emptyText: <div className="empty-hint">尚未执行任何校验，请在「原始证据」中点击「校验」</div> }}
                  columns={[
                    { title: '证据编号', dataIndex: 'evidence_id', width: 170, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                    { title: '校验时间', dataIndex: 'verified_at', width: 170, render: (v: string) => formatDateTime(v) },
                    { title: '结果', dataIndex: 'matched', width: 110, render: (v: boolean, r) => (v ? <Tag color="green">校验通过</Tag> : <Tag color="red">{r.exists ? '哈希不一致' : '文件缺失'}</Tag>) },
                    { title: '记录哈希（捕获时）', dataIndex: 'recorded_hash', width: 210, render: (v: string) => <Tooltip title={v}><span className="mono" style={{ fontSize: 12 }}>{shortHash(v)}</span></Tooltip> },
                    { title: '当前哈希', dataIndex: 'current_hash', width: 210, render: (v: string | null) => <Tooltip title={v ?? ''}><span className="mono" style={{ fontSize: 12 }}>{shortHash(v)}</span></Tooltip> },
                    { title: '说明', dataIndex: 'detail' },
                  ]}
                />
              </PanelCard>
            ),
          },
        ]}
      />
      <Drawer
        title={detail ? `证据详情 · ${detail.evidence_id}` : '证据详情'}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        width={620}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <KvGrid
              items={[
                { label: '证据编号', value: <span className="mono">{detail.evidence_id}</span> },
                { label: '数据类型', value: <Tag color="blue">{DATA_TYPE_LABELS[detail.data_type] ?? detail.data_type}</Tag> },
                { label: '所属任务', value: detail.task_code ?? '—' },
                { label: '所属项目', value: detail.campaign_code ?? '—' },
                { label: '事件 / 标记', value: `${detail.event_id ?? '—'} / ${detail.marker_id ?? '—'}` },
                { label: '来源平台 / 设备', value: `${detail.source_platform} / ${detail.source_device_id}` },
                { label: '捕获时间', value: formatDateTime(detail.captured_at) },
                { label: '捕获人', value: detail.captured_by },
                { label: '文件大小', value: formatBytes(detail.file_size) },
                { label: '完整性状态', value: <StatusTag status={detail.hash_verification_status} text={HASH_STATUS_LABELS[detail.hash_verification_status] ?? detail.hash_verification_status} /> },
                { label: '存储位置', value: <span className="mono" style={{ fontSize: 12 }}>{detail.storage_location}</span> },
                { label: '访问 / 传输状态', value: `${detail.access_status} / ${detail.transfer_status}` },
                { label: '接收时间', value: formatDateTime(detail.received_at) },
                { label: '存储路径', value: <span className="mono" style={{ fontSize: 12, wordBreak: 'break-all' }}>{detail.storage_path}</span> },
              ]}
            />
            <div>
              <Typography.Text strong>捕获时哈希（original_hash_at_capture）</Typography.Text>
              <div className="mono" style={{ marginTop: 4, fontSize: 12, wordBreak: 'break-all' }}>{detail.original_hash_at_capture}</div>
            </div>
            <div>
              <Typography.Text strong>文件哈希（file_hash）</Typography.Text>
              <div className="mono" style={{ marginTop: 4, fontSize: 12, wordBreak: 'break-all' }}>{detail.file_hash}</div>
            </div>
            {verifications[detail.evidence_id] && (
              <div className="demo-banner info">
                <SafetyCertificateOutlined />
                <div>
                  本次校验结果：{verifications[detail.evidence_id].matched ? '校验通过' : verifications[detail.evidence_id].detail}（{formatDateTime(verifications[detail.evidence_id].verified_at)}）
                </div>
              </div>
            )}
            <Space wrap>
              <Button icon={<SafetyCertificateOutlined />} loading={verifyingId === detail.id} onClick={() => void onVerify(detail)}>只读校验完整性</Button>
              <Button icon={<DownloadOutlined />} loading={downloadingId === detail.id} onClick={() => void onDownload(detail)}>下载原始字节</Button>
            </Space>
          </div>
        )}
      </Drawer>
    </div>
  )
}
