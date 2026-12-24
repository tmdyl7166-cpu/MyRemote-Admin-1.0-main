import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Empty,
  Input,
  Modal,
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
  CheckCircleOutlined,
  DownloadOutlined,
  FileDoneOutlined,
  FileTextOutlined,
  PlusOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { downloadReport, generateTaskReport, getReport, listReports } from '../services/reports'
import { listTasks } from '../services/tasks'
import { listProjects } from '../services/projects'
import { formatDateTime } from '../utils/project'
import type { ApiProject, ApiReport, ApiTask, ReportEvidenceItem, ReportStepItem } from '../types/api'

function shortHash(hash: string | null | undefined): string {
  if (!hash) return '—'
  return hash.length > 16 ? `${hash.slice(0, 16)}…` : hash
}

function formatDuration(ms: number | null): string {
  if (ms === null || ms === undefined) return '—'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(2)} s`
}

const INTEGRITY_LABELS: Array<{ key: 'task_executed' | 'execution_recorded' | 'execution_linked_to_task' | 'steps_all_finished' | 'evidence_hashes_present' | 'evidence_linked_to_execution'; label: string }> = [
  { key: 'task_executed', label: '任务为 EXECUTED' },
  { key: 'execution_recorded', label: '存在成功执行记录' },
  { key: 'execution_linked_to_task', label: '执行记录归属该任务' },
  { key: 'steps_all_finished', label: '全部步骤已完成' },
  { key: 'evidence_hashes_present', label: '证据均带 SHA-256' },
  { key: 'evidence_linked_to_execution', label: '证据均归属本次执行' },
]

export default function ReportsPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isAdmin = isAdminUser(session?.user)

  const [reports, setReports] = useState<ApiReport[]>([])
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [projectFilter, setProjectFilter] = useState<string>()
  const [detailRef, setDetailRef] = useState<string | null>(null)
  const [detail, setDetail] = useState<ApiReport | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null)
  const [genOpen, setGenOpen] = useState(false)
  const [genTask, setGenTask] = useState<string>()
  const [generating, setGenerating] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [reportList, projectList, taskList] = await Promise.all([
        listReports({ limit: 200 }),
        listProjects().catch(() => [] as ApiProject[]),
        isAdmin ? listTasks().catch(() => [] as ApiTask[]) : Promise.resolve([] as ApiTask[]),
      ])
      setReports(reportList)
      setProjects(projectList)
      setTasks(taskList.filter((t) => t.status === 'EXECUTED'))
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [isAdmin])

  useEffect(() => {
    void load()
  }, [load])

  const openDetail = async (reportRef: string) => {
    setDetailRef(reportRef)
    setDetail(null)
    setDetailLoading(true)
    try {
      setDetail(await getReport(reportRef))
    } catch (err) {
      message.error(`报告详情加载失败：${errorMessage(err)}`)
    } finally {
      setDetailLoading(false)
    }
  }

  const onGenerate = async () => {
    if (!genTask) {
      message.warning('请选择一个已执行（EXECUTED）的任务')
      return
    }
    setGenerating(true)
    try {
      const report = await generateTaskReport(genTask)
      message.success(`报告已生成：${report.report_id}（${report.step_count} 个步骤 / ${report.evidence_count} 条证据）`)
      setGenOpen(false)
      setGenTask(undefined)
      await load()
      await openDetail(report.report_id)
    } catch (err) {
      message.error(`生成失败：${errorMessage(err)}`)
    } finally {
      setGenerating(false)
    }
  }

  const onDownload = async (reportRef: string, format: 'markdown' | 'html') => {
    const key = `${reportRef}-${format}`
    setDownloadingKey(key)
    try {
      const { blob, filename } = await downloadReport(reportRef, format)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      message.success(
        format === 'html' ? `已导出 ${filename}（浏览器打开后可打印为 PDF）` : `已导出 ${filename}`,
      )
    } catch (err) {
      message.error(`导出失败：${errorMessage(err)}`)
    } finally {
      setDownloadingKey(null)
    }
  }

  const projectOptions = useMemo(
    () => projects.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.campaign_id })),
    [projects],
  )

  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return reports.filter((r) => {
      const hitKw =
        !kw ||
        r.report_id.toLowerCase().includes(kw) ||
        r.title.toLowerCase().includes(kw) ||
        (r.generated_by ?? '').toLowerCase().includes(kw)
      const project = projects.find((p) => p.id === r.project_id)
      const hitProject = !projectFilter || project?.campaign_id === projectFilter
      return hitKw && hitProject
    })
  }, [reports, keyword, projectFilter, projects])

  const columns: TableColumnsType<ApiReport> = [
    {
      title: '报告编号',
      dataIndex: 'report_id',
      width: 160,
      render: (v: string, r) => (
        <a className="mono" style={{ fontSize: 12 }} onClick={() => void openDetail(r.report_id)}>
          {v}
        </a>
      ),
    },
    { title: '标题', dataIndex: 'title', ellipsis: true },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (v: string) => <StatusTag status={v} text={v === 'generated' ? '已生成' : '生成失败'} />,
    },
    { title: '步骤', dataIndex: 'step_count', width: 80, render: (v: number) => `${v} 条` },
    { title: '证据', dataIndex: 'evidence_count', width: 80, render: (v: number) => `${v} 条` },
    { title: '生成人', dataIndex: 'generated_by', width: 120, render: (v: string | null) => v ?? '—' },
    { title: '生成时间', dataIndex: 'generated_at', width: 170, render: (v: string) => formatDateTime(v) },
    {
      title: '内容哈希',
      dataIndex: 'content_hash',
      width: 160,
      render: (v: string) => (
        <Tooltip title={v}>
          <span className="mono" style={{ fontSize: 12 }}>{shortHash(v)}</span>
        </Tooltip>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 220,
      fixed: 'right',
      render: (_, r) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => void openDetail(r.report_id)}>详情</Button>
          <Button
            type="link"
            size="small"
            icon={<DownloadOutlined />}
            loading={downloadingKey === `${r.report_id}-markdown`}
            onClick={() => void onDownload(r.report_id, 'markdown')}
          >
            Markdown
          </Button>
          <Button
            type="link"
            size="small"
            icon={<FileDoneOutlined />}
            loading={downloadingKey === `${r.report_id}-html`}
            onClick={() => void onDownload(r.report_id, 'html')}
          >
            HTML
          </Button>
        </Space>
      ),
    },
  ]

  const stepColumns: TableColumnsType<ReportStepItem> = [
    { title: '#', dataIndex: 'step_no', width: 50 },
    { title: '步骤名称', dataIndex: 'name', ellipsis: true },
    { title: '状态', dataIndex: 'status', width: 110, render: (v: string) => <StatusTag status={v} /> },
    { title: '耗时', dataIndex: 'duration_ms', width: 100, render: (v: number | null) => formatDuration(v) },
    { title: '开始时间', dataIndex: 'started_at', width: 170, render: (v: string | null) => formatDateTime(v) },
    {
      title: '策略/日志引用',
      dataIndex: 'log_ref',
      width: 240,
      render: (v: string | null) => <span className="mono" style={{ fontSize: 12 }}>{v ?? '—'}</span>,
    },
  ]

  const evidenceColumns: TableColumnsType<ReportEvidenceItem> = [
    {
      title: '证据编号',
      dataIndex: 'evidence_id',
      width: 160,
      render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span>,
    },
    { title: '数据类型', dataIndex: 'data_type', width: 180 },
    {
      title: 'SHA-256',
      dataIndex: 'file_hash',
      width: 170,
      render: (v: string) => (
        <Tooltip title={v}>
          <span className="mono" style={{ fontSize: 12 }}>{shortHash(v)}</span>
        </Tooltip>
      ),
    },
    {
      title: '校验状态',
      dataIndex: 'hash_verification_status',
      width: 110,
      render: (v: string | null) => <StatusTag status={v ?? 'pending'} text={v ?? '—'} />,
    },
    { title: '捕获时间', dataIndex: 'captured_at', width: 170, render: (v: string | null) => formatDateTime(v) },
    {
      title: '所属执行',
      dataIndex: 'execution_id',
      width: 170,
      render: (v: string | null) => <span className="mono" style={{ fontSize: 12 }}>{v ?? '—'}</span>,
    },
  ]

  const content = detail?.content ?? null
  const findingItems = content?.findings.items ?? []
  const totalSteps = filtered.reduce((sum, r) => sum + r.step_count, 0)
  const totalEvidence = filtered.reduce((sum, r) => sum + r.evidence_count, 0)

  return (
    <div className="page-wrap">
      <PageHeader
        title="Reports · 测试报告中心"
        subtitle="由任务最近一次真实执行记录与证据生成，支持详情、历史与 Markdown / HTML 导出（数据来自 /api/v1/reports）"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            {isAdmin && (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setGenOpen(true)}>
                生成报告
              </Button>
            )}
          </Space>
        }
      />

      <div className="demo-banner info">
        <SafetyCertificateOutlined />
        <div>
          报告内容只引用平台内真实任务、执行步骤与证据哈希，不含手填结论；未执行完成的任务不允许生成报告。
          导出提供 Markdown 与自包含 HTML（浏览器打开后可打印为 PDF），不复制证据原文。
          {!isAdmin && ' 当前账号为观察者，仅可查看与导出有权访问的报告。'}
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="报告列表加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="报告总数" value={filtered.length} icon={<FileTextOutlined />} color="#2563eb" foot="真实 reports 记录" />
        <StatCard title="覆盖步骤" value={totalSteps} icon={<FileDoneOutlined />} color="#7c3aed" foot="报告内步骤合计" />
        <StatCard title="覆盖证据" value={totalEvidence} icon={<SafetyCertificateOutlined />} color="#16a34a" foot="报告内证据合计" />
        <StatCard
          title="可生成任务"
          value={isAdmin ? tasks.length : '—'}
          icon={<CheckCircleOutlined />}
          color="#f59e0b"
          foot={isAdmin ? '状态为 EXECUTED 的任务' : '观察者不可生成'}
        />
      </div>

      <div className="filter-bar">
        <Input.Search
          placeholder="搜索报告编号 / 标题 / 生成人"
          allowClear
          style={{ width: 300 }}
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <Select
          placeholder="所属项目"
          allowClear
          style={{ width: 260 }}
          value={projectFilter}
          onChange={setProjectFilter}
          options={projectOptions}
        />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 份真实报告</span>
      </div>

      <PanelCard title="报告列表" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="report_id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1250 }}
          locale={{
            emptyText: (
              <div className="empty-hint">
                {loadError ? '报告列表加载失败' : '暂无报告：请先让任务执行到 EXECUTED，再由管理员生成报告'}
              </div>
            ),
          }}
          pagination={{ pageSize: 8, showSizeChanger: false, showTotal: (t) => `共 ${t} 份` }}
        />
      </PanelCard>

      <Drawer
        title={detail ? `报告详情 · ${detail.report_id}` : '报告详情'}
        open={!!detailRef}
        onClose={() => setDetailRef(null)}
        width={880}
        extra={<DataSourceTag source="real" />}
      >
        {detailLoading && <Empty description="加载报告中…" />}
        {!detailLoading && content && detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <KvGrid
              items={[
                { label: '报告编号', value: <span className="mono">{detail.report_id}</span> },
                {
                  label: '状态',
                  value: <StatusTag status={detail.status} text={detail.status === 'generated' ? '已生成' : '生成失败'} />,
                },
                { label: '项目', value: `${content.project.project_id ?? '—'} · ${content.project.name ?? '—'}` },
                {
                  label: '环境',
                  value: `${content.environment.environment_id ?? '—'} / ${content.environment.env_type ?? '—'} / ${content.environment.isolation_level ?? '—'}`,
                },
                {
                  label: '目标',
                  value: `${content.target.target_id ?? '—'} · ${content.target.address ?? '—'}:${content.target.port ?? '—'}`,
                },
                { label: '目标固定 IP', value: content.target.verified_ips.join(', ') || '—' },
                { label: '任务', value: `${content.task.task_id}（${content.task.status}）` },
                {
                  label: '执行',
                  value: `${content.execution.execution_id} · ${content.execution.runner_key}（${content.execution.status}）`,
                },
                {
                  label: '场景 / 工具',
                  value: `${content.scenario.scenario_id ?? '—'} / ${content.tool.plugin_key ?? content.tool.tool_id ?? '—'}`,
                },
                { label: '执行摘要', value: content.execution.summary ?? '—' },
                { label: '生成人 / 时间', value: `${detail.generated_by} · ${formatDateTime(detail.generated_at)}` },
                {
                  label: '内容哈希（SHA-256）',
                  value: <span className="mono" style={{ fontSize: 12, wordBreak: 'break-all' }}>{detail.content_hash}</span>,
                },
              ]}
            />

            <PanelCard
              title="数据完整性自检"
              hint={<Tag color={content.integrity.passed ? 'green' : 'red'}>{content.integrity.passed ? '全部通过' : '存在缺口'}</Tag>}
            >
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {INTEGRITY_LABELS.map((item) => (
                  <Tag key={item.key} color={content.integrity[item.key] ? 'green' : 'red'}>
                    {content.integrity[item.key] ? '✓' : '✗'} {item.label}
                  </Tag>
                ))}
              </div>
              <div className="muted" style={{ marginTop: 8 }}>
                步骤 {content.integrity.step_count} 条 · 证据 {content.integrity.evidence_count} 条 · 数据来源：{content.data_sources.join(', ')}
              </div>
            </PanelCard>

            <Tabs
              items={[
                {
                  key: 'steps',
                  label: `执行步骤（${content.steps.length}）`,
                  children: (
                    <Table
                      rowKey={(r) => r.step_id ?? `step-${r.step_no}`}
                      size="small"
                      pagination={false}
                      columns={stepColumns}
                      dataSource={content.steps}
                    />
                  ),
                },
                {
                  key: 'findings',
                  label: `发现项（${content.findings.total}）`,
                  children: (
                    <>
                      <div className="muted" style={{ marginBottom: 8 }}>
                        未通过 {content.findings.failed} 项 / 通过 {content.findings.passed} 项。未通过项不代表已被利用，也不等于目标系统一定存在漏洞。
                      </div>
                      {findingItems.length === 0 ? (
                        <Empty description="本次执行未产生发现项" />
                      ) : (
                        <Table
                          rowKey={(_, idx) => `finding-${idx}`}
                          size="small"
                          pagination={false}
                          dataSource={findingItems}
                          columns={Object.keys(findingItems[0])
                            .slice(0, 6)
                            .map((key) => ({
                              title: key,
                              dataIndex: key,
                              ellipsis: true,
                              render: (v: unknown) => (v === null || v === undefined ? '—' : String(v)),
                            }))}
                        />
                      )}
                    </>
                  ),
                },
                {
                  key: 'evidence',
                  label: `证据（${content.evidence.length}）`,
                  children: (
                    <Table
                      rowKey="evidence_id"
                      size="small"
                      pagination={false}
                      columns={evidenceColumns}
                      dataSource={content.evidence}
                    />
                  ),
                },
                {
                  key: 'limits',
                  label: '说明与限制',
                  children: (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                      {content.limitations.map((line) => (
                        <Typography.Text key={line}>· {line}</Typography.Text>
                      ))}
                    </div>
                  ),
                },
              ]}
            />

            <Space>
              <Button
                icon={<DownloadOutlined />}
                loading={downloadingKey === `${detail.report_id}-markdown`}
                onClick={() => void onDownload(detail.report_id, 'markdown')}
              >
                导出 Markdown
              </Button>
              <Button
                icon={<FileDoneOutlined />}
                loading={downloadingKey === `${detail.report_id}-html`}
                onClick={() => void onDownload(detail.report_id, 'html')}
              >
                导出 HTML（可打印 PDF）
              </Button>
            </Space>
          </div>
        )}
      </Drawer>

      <Modal
        title="从已执行任务生成报告"
        open={genOpen}
        okText="生成"
        cancelText="取消"
        confirmLoading={generating}
        onOk={() => void onGenerate()}
        onCancel={() => setGenOpen(false)}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="仅 EXECUTED 任务可生成报告"
          description="报告会引用该任务最近一次成功执行、全部步骤与证据哈希；重复生成将产生新的报告编号并保留历史。"
        />
        <Select
          style={{ width: '100%' }}
          placeholder={tasks.length ? '选择已执行任务' : '当前没有可生成报告的任务'}
          value={genTask}
          onChange={setGenTask}
          showSearch
          optionFilterProp="label"
          options={tasks.map((t) => ({
            label: `${t.task_id} · ${t.name}（${t.campaign_code ?? '—'}）`,
            value: t.task_id,
          }))}
        />
      </Modal>
    </div>
  )
}
