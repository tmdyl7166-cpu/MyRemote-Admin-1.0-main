import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Col, Row, Space, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { RESULT_CLASSES, NotConnected } from '../components/RangeBits'
import { getRangeOverview, type RangeCheck, type RangeTarget } from '../services/range'
import { listCrawlRuns } from '../services/crawler'
import { listAnalysisRuns } from '../services/analysis'
import { listEvidence } from '../services/evidence'
import { errorMessage } from '../services/http'

/** 红方测试成果：按五分类口径展示，数据只能来自真实记录。 */
export default function RangeResultsPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [checks, setChecks] = useState<RangeCheck[]>([])
  const [crawlCount, setCrawlCount] = useState<number | null>(null)
  const [analysisCount, setAnalysisCount] = useState<number | null>(null)
  const [evidenceCount, setEvidenceCount] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const overview = await getRangeOverview()
      setTargets(overview.targets)
      setChecks(overview.recent_checks)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
    const safe = async (fn: () => Promise<unknown[]>, setter: (n: number) => void) => {
      try {
        const rows = await fn()
        setter(rows.length)
      } catch {
        setter(0)
      }
    }
    await Promise.all([
      safe(() => listCrawlRuns(100), setCrawlCount),
      safe(() => listAnalysisRuns(100), setAnalysisCount),
      safe(() => listEvidence(), setEvidenceCount),
    ])
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const reachable = targets.filter((t) => t.connection_status === 'REACHABLE').length

  return (
    <div className="page-wrap">
      <PageHeader
        title="红方测试成果"
        subtitle="成果按五分类呈现：实际获取 / 识别结果 / 推测结果 / 未发现 / 执行失败。没有真实证据的东西不许写成结论。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/range/evidence')}>证据与缓存留存</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="成果数据加载失败" description={error} style={{ marginBottom: 12 }} />}

      <div className="stat-grid">
        <StatCard title="靶场目标" value={targets.length} color="#2563eb" foot="range_targets 真实行数" />
        <StatCard title="最近可达" value={reachable} color="#16a34a" foot="最近一次检查 REACHABLE" />
        <StatCard title="检查记录（最近10条）" value={checks.length} color="#7c3aed" foot="其余在目标详情的历史里" />
        <StatCard title="现有证据记录" value={evidenceCount ?? 0} color="#d97706" foot="evidence_records（任务维度）" />
      </div>

      <PanelCard title="结果分类口径" hint="这五类是本系统唯一的成果分层，任何页面都按这套口径写">
        <Row gutter={[12, 12]}>
          {RESULT_CLASSES.map((item) => (
            <Col xs={24} md={12} xl={8} key={item.key}>
              <div style={{ border: '1px solid #e5e7eb', borderRadius: 10, padding: 12, height: '100%' }}>
                <Tag color={item.color}>{item.title}</Tag>
                <div style={{ fontSize: 13, marginTop: 6 }}>{item.rule}</div>
              </div>
            </Col>
          ))}
        </Row>
      </PanelCard>

      <NotConnected title="靶场维度的成果采集还没接">
        现在能从靶场维度拿到的是<b>连通与响应元数据</b>（DNS 解析结果、TCP 是否连通、TLS 证书、HTTP 状态码/类型/采样字节数）。
        页面结构识别、公开资源清单、技术指纹、接口发现这些「采集类成果」需要 RANGE-05 的授权采集能力，目前没有实现，
        因此这里不展示任何采集结果，也不拿现有爬虫/分析记录冒充靶场成果。
      </NotConnected>

      <Row gutter={[12, 12]}>
        <Col xs={24} xl={14}>
          <PanelCard title="实际获取（可复核）" hint="每条都有检查编号，可回溯到 range_checks 的原始阶段结果">
            <Table
              size="small"
              rowKey="check_ref"
              loading={loading}
              dataSource={checks}
              pagination={{ pageSize: 8, showSizeChanger: false }}
              columns={[
                { title: '检查', dataIndex: 'check_ref', render: (v) => <span className="mono">{v}</span> },
                { title: '目标', dataIndex: 'target_ref', render: (v) => <span className="mono">{v}</span> },
                {
                  title: '响应元数据',
                  render: (_, row) =>
                    row.http?.ok ? (
                      <span style={{ fontSize: 12 }}>
                        HTTP {row.http.status_code} · {row.http.content_type ?? '—'} · {row.http.body_bytes_sampled ?? 0} 字节
                      </span>
                    ) : (
                      <Typography.Text type="danger" style={{ fontSize: 12 }}>{row.error ?? 'HTTP 无响应'}</Typography.Text>
                    ),
                },
                { title: '结果', dataIndex: 'status', width: 110, render: (v) => <Tag>{v}</Tag> },
              ]}
            />
          </PanelCard>
        </Col>
        <Col xs={24} xl={10}>
          <PanelCard title="识别结果 / 其他来源" hint="现有真实来源的条目数，标注清楚属于哪个模块，不混入靶场成果">
            <Table
              size="small"
              rowKey="source"
              pagination={false}
              dataSource={[
                {
                  source: '爬虫采集（crawl_runs）',
                  count: crawlCount ?? 0,
                  owner: '现有红方采集模块',
                  usable: '可引用，但不是靶场任务产出',
                },
                {
                  source: '目标分析执行（analysis_runs）',
                  count: analysisCount ?? 0,
                  owner: '现有分析模块',
                  usable: '可引用，但不是靶场任务产出',
                },
                {
                  source: '证据记录（evidence_records）',
                  count: evidenceCount ?? 0,
                  owner: '证据中心',
                  usable: '任务维度证据，靶场证据未建立',
                },
              ]}
              columns={[
                { title: '来源', dataIndex: 'source' },
                { title: '条目', dataIndex: 'count', width: 70 },
                { title: '归属', dataIndex: 'owner' },
                { title: '能否算靶场成果', dataIndex: 'usable', render: (v) => <Tag color="gold">{v}</Tag> },
              ]}
            />
            <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
              发现一个 API 地址只能说明识别到这个地址，不能直接说已经获得它的数据。
            </div>
          </PanelCard>
        </Col>
      </Row>
    </div>
  )
}
