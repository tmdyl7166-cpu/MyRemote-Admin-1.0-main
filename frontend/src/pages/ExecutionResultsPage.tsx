import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import { listEvidence } from '../services/evidence'
import { listReports } from '../services/reports'
import { errorMessage } from '../services/http'
import type { ApiEvidence, ApiReport } from '../types/api'

export default function ExecutionResultsPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { selectedCampaignId, selectedProjectId, project } = useProjectContext()
  const [evidence, setEvidence] = useState<ApiEvidence[]>([])
  const [reports, setReports] = useState<ApiReport[]>([])
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    setLoading(true)
    const nextErrors: Record<string, string> = {}
    const [evidenceRes, reportsRes] = await Promise.allSettled([
      listEvidence({ campaign_id: selectedCampaignId ?? undefined, limit: 50 }),
      listReports({ project_id: selectedProjectId ?? undefined, limit: 50 }),
    ])
    if (evidenceRes.status === 'fulfilled') setEvidence(Array.isArray(evidenceRes.value) ? evidenceRes.value : [])
    else nextErrors.evidence = errorMessage(evidenceRes.reason)
    if (reportsRes.status === 'fulfilled') setReports(Array.isArray(reportsRes.value) ? reportsRes.value : [])
    else nextErrors.reports = errorMessage(reportsRes.reason)
    setErrors(nextErrors)
    setLoading(false)
  }, [selectedCampaignId, selectedProjectId])

  useEffect(() => {
    void load()
  }, [load])

  const evidenceColumns: TableColumnsType<ApiEvidence> = [
    { title: '证据编号', dataIndex: 'evidence_id', render: (value: string, row) => <Link to="/execution/evidence">{value} <span className="muted">{row.data_type}</span></Link> },
    { title: '任务', dataIndex: 'task_code', width: 160, render: (value: string | null) => value || '—' },
    { title: '哈希校验', dataIndex: 'hash_verification_status', width: 150, render: (value: string) => <Tag>{value}</Tag> },
    { title: '采集时间', dataIndex: 'captured_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) || '—' },
  ]

  const reportColumns: TableColumnsType<ApiReport> = [
    { title: '报告', dataIndex: 'title', render: (value: string, row) => <Link to="/execution/reports">{value}<div className="mono muted">{row.report_id}</div></Link> },
    { title: '类型', dataIndex: 'report_type', width: 150 },
    { title: '状态', dataIndex: 'status', width: 110, render: (value: string) => <Tag color={value === 'generated' ? 'green' : 'red'}>{value}</Tag> },
    { title: '证据数', dataIndex: 'evidence_count', width: 90 },
    { title: '生成时间', dataIndex: 'generated_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) || '—' },
  ]

  return (
    <div className="page-wrap execution-results-page" data-page-id={page?.id ?? 'execution-results'}>
      <PageHeader
        title="结果管理"
        subtitle="执行与实验环境 · 聚合现有真实证据与报告结果；统一实验产物/对比管理规划于后续阶段"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新真实数据
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="结果数据全部来自现有 Evidence / Reports 接口"
        description="本页仅提供真实证据与报告的聚合视图与入口；完整管理、完整性校验、下载与报告生成继续在原有证据中心与报告中心页面完成。统一 AI 实验结果对比、任务产物管理尚未实现（后续阶段）。"
      />

      <div className="overview-context-bar">
        <span>当前项目：<b>{project?.name ?? '全部可见项目'}</b></span>
        <span className="muted">列表最多读取最近 50 条，计数为返回条数而非全库总数。</span>
      </div>

      <div className="stat-grid p2-stat-grid">
        <StatCard title="证据记录（返回条数）" value={errors.evidence ? '—' : evidence.length} color="#8b5cf6" foot={errors.evidence ? `加载失败：${errors.evidence}` : 'GET /api/v1/evidence?limit=50'} />
        <StatCard title="报告记录（返回条数）" value={errors.reports ? '—' : reports.length} color="#2563eb" foot={errors.reports ? `加载失败：${errors.reports}` : 'GET /api/v1/reports?limit=50'} />
      </div>

      <PanelCard title="证据结果" hint={<Tag>GET /api/v1/evidence</Tag>} extra={<Link to="/execution/evidence">打开证据中心</Link>}>
        {errors.evidence ? (
          <PageError message={errors.evidence} onRetry={() => void load()} />
        ) : loading && evidence.length === 0 ? (
          <PageLoading label="加载证据列表…" />
        ) : evidence.length > 0 ? (
          <Table rowKey="id" size="small" pagination={{ pageSize: 8 }} columns={evidenceColumns} dataSource={evidence} />
        ) : (
          <div className="muted">当前范围暂无证据记录（真实接口返回空列表）。</div>
        )}
      </PanelCard>

      <PanelCard title="报告结果" hint={<Tag>GET /api/v1/reports</Tag>} extra={<Link to="/execution/reports">打开报告中心</Link>}>
        {errors.reports ? (
          <PageError message={errors.reports} onRetry={() => void load()} />
        ) : loading && reports.length === 0 ? (
          <PageLoading label="加载报告列表…" />
        ) : reports.length > 0 ? (
          <Table rowKey="report_id" size="small" pagination={{ pageSize: 8 }} columns={reportColumns} dataSource={reports} />
        ) : (
          <div className="muted">当前范围暂无报告记录（真实接口返回空列表）。</div>
        )}
      </PanelCard>

      <PanelCard title="后续阶段结果管理规划" hint={<Tag>PLANNED</Tag>}>
        <ul className="p2-list">
          <li>统一执行产物索引与结果对比：后续阶段实现，不伪造结果数据。</li>
          <li>模型/Agent/工作流评估结果：见能力评估中心（P11 规划）。</li>
        </ul>
      </PanelCard>
    </div>
  )
}