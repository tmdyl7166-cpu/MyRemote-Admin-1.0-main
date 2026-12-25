import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Input,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { BugOutlined, ReloadOutlined, WarningOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import { errorMessage } from '../services/http'
import { getFinding, listFindings, updateFinding } from '../services/findings'
import type { FindingDetail, FindingItem, FindingListResponse, FindingStatus } from '../services/findings'
import { formatDateTime } from '../utils/project'

/** 严重级别 → 颜色（与后端 tool_result.SEVERITY 五档一致）。 */
const SEVERITY_TAG: Record<string, { color: string; label: string }> = {
  critical: { color: 'magenta', label: '严重' },
  high: { color: 'red', label: '高' },
  medium: { color: 'orange', label: '中' },
  low: { color: 'gold', label: '低' },
  info: { color: 'blue', label: '提示' },
}

/** 状态 → 颜色（与后端 findings.STATUS_LABELS 七态一致）。 */
const STATUS_TAG: Record<string, { color: string; label: string }> = {
  open: { color: 'red', label: '待确认' },
  triaged: { color: 'orange', label: '已确认' },
  accepted: { color: 'purple', label: '已接受风险' },
  fixed: { color: 'cyan', label: '已修复待复测' },
  verified: { color: 'green', label: '复测通过' },
  ignored: { color: 'default', label: '已忽略' },
  false_positive: { color: 'default', label: '误报' },
}

const EVENT_LABEL: Record<string, string> = {
  created: '首次发现',
  reproduced: '再次复现',
  status_changed: '状态变更',
  assigned: '分配处理人',
  severity_changed: '严重级变更',
  evidence_linked: '证据关联',
}

export default function FindingsPage() {
  const { message } = App.useApp()

  const [data, setData] = useState<FindingListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [statusFilter, setStatusFilter] = useState<string>()
  const [severityFilter, setSeverityFilter] = useState<string>()
  const [toolFilter, setToolFilter] = useState('')
  const [page, setPage] = useState(1)

  const [selected, setSelected] = useState<FindingDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [nextStatus, setNextStatus] = useState<FindingStatus>()
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      setData(
        await listFindings({
          status: statusFilter,
          severity: severityFilter,
          tool_key: toolFilter.trim() || undefined,
        }),
      )
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [statusFilter, severityFilter, toolFilter])

  useEffect(() => {
    void load()
  }, [load])

  const counts = data?.counts
  const items = useMemo(() => data?.items ?? [], [data])

  const openDetail = async (row: FindingItem) => {
    setDetailLoading(true)
    setDetailError(null)
    setNextStatus(undefined)
    setNote('')
    setSaveError(null)
    try {
      setSelected(await getFinding(row.finding_id))
    } catch (err) {
      setSelected(null)
      setDetailError(errorMessage(err))
    } finally {
      setDetailLoading(false)
    }
  }

  const submitTransition = async () => {
    if (!selected || !nextStatus) {
      message.warning('请选择目标状态')
      return
    }
    setSaving(true)
    setSaveError(null)
    try {
      const updated = await updateFinding(selected.finding_id, {
        status: nextStatus,
        note: note.trim() || undefined,
      })
      message.success(`状态已更新为「${updated.status_label}」`)
      setSelected({ ...selected, ...updated })
      setNextStatus(undefined)
      setNote('')
      await load()
    } catch (err) {
      setSaveError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const columns: TableColumnsType<FindingItem> = [
    {
      title: '发现项',
      key: 'finding',
      width: 300,
      fixed: 'left',
      render: (_: unknown, r) => (
        <div>
          <a onClick={() => void openDetail(r)}>{r.title}</a>
          <div className="mono" style={{ fontSize: 12, color: '#64748b' }}>
            {r.finding_id} · {r.kind}
          </div>
        </div>
      ),
    },
    {
      title: '严重级',
      dataIndex: 'severity',
      width: 90,
      render: (v: string) => {
        const meta = SEVERITY_TAG[v] ?? { color: 'default', label: v }
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (v: string, r) => {
        const meta = STATUS_TAG[v] ?? { color: 'default', label: v }
        return (
          <Tooltip title={`可流转：${r.allowed_transitions.join(' / ') || '无（终态）'}`}>
            <Tag color={meta.color}>{r.status_label || meta.label}</Tag>
          </Tooltip>
        )
      },
    },
    {
      title: '工具 / 版本',
      key: 'tool',
      width: 170,
      render: (_: unknown, r) => (
        <div>
          <div className="mono">{r.tool_key}</div>
          <div className="muted" style={{ fontSize: 12 }}>{r.tool_version ?? '版本未知'}</div>
        </div>
      ),
    },
    {
      title: '对象',
      dataIndex: 'subject',
      width: 200,
      render: (v: string | null) => <span className="mono">{v || '—'}</span>,
    },
    {
      title: '复现次数',
      dataIndex: 'occurrences',
      width: 90,
      render: (v: number) => <span>{v}</span>,
    },
    {
      title: '首次 / 最近',
      key: 'seen',
      width: 190,
      render: (_: unknown, r) => (
        <div style={{ fontSize: 12 }}>
          <div>首次 {formatDateTime(r.first_seen_at)}</div>
          <div className="muted">最近 {formatDateTime(r.last_seen_at)}</div>
        </div>
      ),
    },
    {
      title: '项目',
      dataIndex: 'project_code',
      width: 150,
      render: (v: string | null) => <span className="mono">{v ?? '—'}</span>,
    },
    {
      title: '操作',
      key: 'actions',
      width: 90,
      fixed: 'right',
      render: (_: unknown, r) => (
        <Button type="link" size="small" onClick={() => void openDetail(r)}>
          详情
        </Button>
      ),
    },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="Findings · 统一发现项"
        subtitle="由真实工具执行结果落库产生（executor → record_findings），支持指纹去重、复现计数与状态闭环（数据来自 /api/v1/findings）"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            刷新
          </Button>
        }
      />
      <div className="demo-banner">
        <BugOutlined />
        <div>
          本页不提供“手工新建发现项”：没有真实执行结果就没有发现项。同一
          <span className="mono"> 项目 + 工具 + 类型 + 对象 </span>
          只会有一行，重复出现时累加复现次数并刷新最近发现时间；严重级只升不降，已修复项再次复现会自动重开。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="发现项加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard
          title="发现项总数"
          value={counts?.total ?? 0}
          icon={<BugOutlined />}
          color="#2563eb"
          foot={`未闭环 ${counts?.open_total ?? 0} 项`}
        />
        <StatCard
          title="累计复现"
          value={counts?.occurrences_total ?? 0}
          icon={<WarningOutlined />}
          color="#d97706"
          foot="按执行结果累加，不是页面估算"
        />
        <StatCard
          title="严重 / 高危"
          value={(counts?.by_severity.critical ?? 0) + (counts?.by_severity.high ?? 0)}
          icon={<WarningOutlined />}
          color="#dc2626"
          foot={`严重 ${counts?.by_severity.critical ?? 0} · 高 ${counts?.by_severity.high ?? 0}`}
        />
        <StatCard
          title="已修复待复测"
          value={counts?.by_status.fixed ?? 0}
          icon={<BugOutlined />}
          color="#16a34a"
          foot={`复测通过 ${counts?.by_status.verified ?? 0} 项`}
        />
      </div>

      <div className="filter-bar">
        <Select
          placeholder="状态"
          allowClear
          style={{ width: 150 }}
          value={statusFilter}
          onChange={(v) => {
            setStatusFilter(v)
            setPage(1)
          }}
          options={Object.entries(STATUS_TAG).map(([value, meta]) => ({ value, label: meta.label }))}
        />
        <Select
          placeholder="严重级"
          allowClear
          style={{ width: 130 }}
          value={severityFilter}
          onChange={(v) => {
            setSeverityFilter(v)
            setPage(1)
          }}
          options={Object.entries(SEVERITY_TAG).map(([value, meta]) => ({ value, label: meta.label }))}
        />
        <Input.Search
          placeholder="按 tool_key 过滤（如 nmap / grype）"
          allowClear
          style={{ width: 260 }}
          value={toolFilter}
          onChange={(e) => {
            setToolFilter(e.target.value)
            setPage(1)
          }}
        />
        <div className="filter-spacer" />
        <span className="muted">当前筛选命中 {items.length} 条</span>
      </div>

      <PanelCard title="发现项台账" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="finding_id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={items}
          scroll={{ x: 1500 }}
          locale={{
            emptyText: (
              <div className="empty-hint">
                {loadError ? '发现项加载失败' : '暂无发现项：只有在真实执行产生发现后才会出现'}
              </div>
            ),
          }}
          pagination={{
            current: page,
            pageSize: 10,
            onChange: setPage,
            showSizeChanger: false,
            showTotal: (t) => `共 ${t} 条`,
          }}
        />
      </PanelCard>

      <Drawer
        title={selected ? `发现项 · ${selected.title}` : '发现项详情'}
        open={!!selected || detailLoading}
        onClose={() => setSelected(null)}
        width={760}
        extra={<DataSourceTag source="real" />}
      >
        {detailLoading && <div className="muted">正在读取详情…</div>}
        {detailError && <Alert type="error" showIcon message="详情读取失败" description={detailError} />}
        {selected && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="编号">
                <span className="mono">{selected.finding_id}</span>
              </Descriptions.Item>
              <Descriptions.Item label="指纹">
                <span className="mono" style={{ fontSize: 11 }}>{selected.fingerprint}</span>
              </Descriptions.Item>
              <Descriptions.Item label="项目">{selected.project_code ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="环境">{selected.environment_code ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="目标">{selected.target_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="任务">{selected.task_code ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="执行记录">{selected.execution_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="工具">
                {selected.tool_key} {selected.tool_version ? `v${selected.tool_version}` : ''}
              </Descriptions.Item>
              <Descriptions.Item label="严重级">
                <Tag color={SEVERITY_TAG[selected.severity]?.color ?? 'default'}>
                  {SEVERITY_TAG[selected.severity]?.label ?? selected.severity}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag color={STATUS_TAG[selected.status]?.color ?? 'default'}>
                  {selected.status_label || selected.status}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="复现次数">{selected.occurrences}</Descriptions.Item>
              <Descriptions.Item label="证据">{selected.evidence_ids.length} 条</Descriptions.Item>
              <Descriptions.Item label="首次发现">{formatDateTime(selected.first_seen_at)}</Descriptions.Item>
              <Descriptions.Item label="最近发现">{formatDateTime(selected.last_seen_at)}</Descriptions.Item>
              <Descriptions.Item label="处理人">{selected.assignee_name ?? '未分配'}</Descriptions.Item>
              <Descriptions.Item label="来源">{selected.source ?? '—'}</Descriptions.Item>
            </Descriptions>

            {selected.detail && (
              <div>
                <Typography.Text strong>发现说明</Typography.Text>
                <div style={{ marginTop: 4, fontSize: 13 }}>{selected.detail}</div>
              </div>
            )}
            {selected.recommendation && (
              <div>
                <Typography.Text strong>修复建议</Typography.Text>
                <div style={{ marginTop: 4, fontSize: 13 }}>{selected.recommendation}</div>
              </div>
            )}
            {selected.evidence_ids.length > 0 && (
              <div>
                <Typography.Text strong>证据引用</Typography.Text>
                <div style={{ marginTop: 4 }}>
                  {selected.evidence_ids.map((id) => (
                    <Tag key={id} className="mono">{id}</Tag>
                  ))}
                </div>
              </div>
            )}

            <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: 12 }}>
              <Typography.Text strong>处置</Typography.Text>
              <div className="muted" style={{ fontSize: 12, margin: '4px 0 8px' }}>
                只允许后端白名单内的流转：{selected.allowed_transitions.join(' / ') || '当前为终态'}
                ；非法流转会被后端拒绝并显示原因。
              </div>
              <Space wrap>
                <Select
                  placeholder="目标状态"
                  style={{ width: 180 }}
                  value={nextStatus}
                  onChange={(v) => setNextStatus(v)}
                  disabled={selected.allowed_transitions.length === 0}
                  options={selected.allowed_transitions.map((value) => ({
                    value,
                    label: STATUS_TAG[value]?.label ?? value,
                  }))}
                />
                <Input
                  placeholder="处置说明（可选，脱敏后写审计）"
                  style={{ width: 320 }}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <Button
                  type="primary"
                  loading={saving}
                  disabled={selected.allowed_transitions.length === 0}
                  onClick={() => void submitTransition()}
                >
                  提交
                </Button>
              </Space>
              {saveError && (
                <Alert
                  type="error"
                  showIcon
                  style={{ marginTop: 10 }}
                  message="处置失败"
                  description={saveError}
                />
              )}
            </div>

            <div>
              <Typography.Text strong>历史（只追加）</Typography.Text>
              <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 8 }}>
                {selected.events.map((ev) => (
                  <div key={ev.event_id} style={{ borderLeft: '3px solid #cbd5e1', paddingLeft: 10 }}>
                    <Space wrap>
                      <Tag color="blue">{EVENT_LABEL[ev.event_type] ?? ev.event_type}</Tag>
                      <span className="muted" style={{ fontSize: 12 }}>{formatDateTime(ev.created_at)}</span>
                      <span className="muted" style={{ fontSize: 12 }}>{ev.actor_name ?? '系统'}</span>
                      {ev.from_status && (
                        <span className="mono" style={{ fontSize: 12 }}>
                          {ev.from_status} → {ev.to_status}
                        </span>
                      )}
                    </Space>
                    {ev.note && <div style={{ fontSize: 13, marginTop: 2 }}>{ev.note}</div>}
                  </div>
                ))}
                {selected.events.length === 0 && <div className="muted">暂无历史事件</div>}
              </div>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}
