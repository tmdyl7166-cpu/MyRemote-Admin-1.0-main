import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'
import { getRangeOverview } from '../services/range'
import { listEvidence } from '../services/evidence'
import type { ApiEvidence } from '../types/api'
import { errorMessage } from '../services/http'

/** 证据与缓存留存：哪些数据留在库里、留在哪张表、能不能复核。 */
export default function RangeEvidencePage() {
  const navigate = useNavigate()
  const [checks, setChecks] = useState<{ check_ref: string; target_ref: string | null; status: string; duration_ms: number; created_at: string; http: { status_code?: number; body_bytes_sampled?: number } }[]>([])
  const [evidence, setEvidence] = useState<ApiEvidence[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const overview = await getRangeOverview()
      setChecks(overview.recent_checks as never)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    }
    try {
      setEvidence(await listEvidence())
    } catch {
      setEvidence([])
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="page-wrap">
      <PageHeader
        title="证据与缓存留存"
        subtitle="这一页只回答一件事：这次活动留下了什么、留在哪里、能不能复核。留不下就写没留。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/evidence')}>打开证据中心</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="加载失败" description={error} style={{ marginBottom: 12 }} />}

      <PanelCard title="留存分层" hint="不同层级的留存能力不一样，不能一句「已保存证据」带过">
        <Table
          size="small"
          rowKey="layer"
          pagination={false}
          dataSource={[
            {
              layer: '连通检查原始阶段结果',
              table: 'range_checks.dns / tcp / tls / http',
              state: '已落地',
              detail: '每次检查把四个阶段的 ok、耗时、失败原因、HTTP 状态码与采样字节数一起落库',
            },
            {
              layer: '响应体样本缓存',
              table: 'range_checks.http.body_bytes_sampled',
              state: '部分落地',
              detail: '只在检查时采样固定上限字节数用于判定，响应原文未单独归档为文件',
            },
            {
              layer: '采集类成果（页面 / 资源 / 指纹）',
              table: '—',
              state: '未落地',
              detail: 'RANGE-05 授权采集能力未实现，没有成果表也没有落盘文件',
            },
            {
              layer: '蓝方日志留存',
              table: '—',
              state: '未落地',
              detail: '日志回传组件未接入，蓝方视角没有任何留存',
            },
            {
              layer: '任务级证据记录',
              table: 'evidence_records',
              state: '已落地（任务维度）',
              detail: '现有任务执行产生的证据，与靶场检查不是同一套记录',
            },
          ]}
          columns={[
            { title: '留存层', dataIndex: 'layer', width: 220 },
            { title: '位置', dataIndex: 'table', render: (v) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            {
              title: '状态',
              dataIndex: 'state',
              width: 150,
              render: (v: string) => <Tag color={v.startsWith('已') ? 'green' : v === '部分落地' ? 'gold' : 'default'}>{v}</Tag>,
            },
            { title: '说明', dataIndex: 'detail' },
          ]}
        />
      </PanelCard>

      <NotConnected title="缓存策略还没有定义">
        现在没有「测试缓存」这一层：没有缓存表、没有过期清理任务、没有按任务隔离的缓存目录。因此页面不会显示任何「已保留缓存」的字样。
        真实存在的只有检查记录本身（可用于复核当时看到什么）。
      </NotConnected>

      <PanelCard title="靶场检查记录（可作为复核依据）" hint="最近 10 条，全量在目标详情页">
        <Table
          size="small"
          rowKey="check_ref"
          loading={loading}
          dataSource={checks}
          pagination={false}
          columns={[
            { title: '检查编号', dataIndex: 'check_ref', render: (v) => <span className="mono">{v}</span> },
            { title: '目标', dataIndex: 'target_ref', render: (v) => <span className="mono">{v}</span> },
            { title: '结果', dataIndex: 'status', render: (v) => <Tag>{v}</Tag> },
            { title: 'HTTP', render: (_, row) => (row.http?.status_code ? `HTTP ${row.http.status_code} · ${row.http.body_bytes_sampled ?? 0} 字节` : '—') },
            { title: '耗时', dataIndex: 'duration_ms', render: (v) => `${v} ms` },
            { title: '时间', dataIndex: 'created_at', render: (v) => <span className="muted">{String(v).slice(0, 19).replace('T', ' ')}</span> },
          ]}
        />
      </PanelCard>

      <PanelCard title="任务级证据记录（现有）" hint="来自 /api/v1/evidence，属于任务执行维度">
        <Table
          size="small"
          rowKey="evidence_id"
          loading={loading}
          dataSource={evidence}
          pagination={{ pageSize: 6, showSizeChanger: false }}
          columns={[
            { title: '证据编号', dataIndex: 'evidence_id', render: (v) => <span className="mono">{v}</span> },
            { title: '类型', dataIndex: 'data_type', render: (v) => <Tag>{v}</Tag> },
            { title: '任务', dataIndex: 'task_code', render: (v) => (v ? <span className="mono" style={{ fontSize: 12 }}>{v}</span> : '—') },
            { title: 'SHA-256', dataIndex: 'file_hash', render: (v) => <span className="mono" style={{ fontSize: 12 }}>{String(v).slice(0, 16)}…</span> },
            { title: '大小', dataIndex: 'file_size', render: (v) => `${v ?? 0} B` },
            {
              title: '完整性',
              dataIndex: 'hash_verification_status',
              render: (v: string) => <Tag color={v === 'VERIFIED' ? 'green' : 'default'}>{v}</Tag>,
            },
            {
              title: '存储位置',
              dataIndex: 'storage_location',
              render: (v) => <Typography.Text style={{ fontSize: 12 }}>{v}</Typography.Text>,
            },
          ]}
        />
      </PanelCard>
    </div>
  )
}
