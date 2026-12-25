import { useEffect, useState } from 'react'
import { Alert, Button, Col, Row, Space, Spin, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { errorMessage } from '../services/http'
import { getActivityLedger, type LedgerResponse } from '../services/redteamLedger'
import { getInfoCapabilities, type InfoOverview } from '../services/infoCapability'
import { getRangeOverview, type RangeOverview } from '../services/range'
import { listLabDevices, listLabEvents, type LabEvent } from '../services/redteam'
import { listCapabilities } from '../services/capabilities'
import { listAttackTools } from '../services/attackTools'
import type { CapabilityCatalogItem, AttackToolItem } from '../types/api'

/**
 * 02 红方工作台总览：当前项目/目标、活动与结果、可用能力与工具。
 * 全部计数来自真实接口；预览型模块（载体中心）单独标注。
 */
export default function RedteamOverviewPage() {
  const navigate = useNavigate()
  const [ledger, setLedger] = useState<LedgerResponse | null>(null)
  const [info, setInfo] = useState<InfoOverview | null>(null)
  const [range, setRange] = useState<RangeOverview | null>(null)
  const [devices, setDevices] = useState<number | null>(null)
  const [events, setEvents] = useState<LabEvent[]>([])
  const [capabilities, setCapabilities] = useState<CapabilityCatalogItem[]>([])
  const [tools, setTools] = useState<AttackToolItem[]>([])
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<string[]>([])

  const load = () => {
    setLoading(true)
    const failed: string[] = []
    void Promise.all([
      getActivityLedger({ limit: 5 }).then(setLedger).catch((err) => failed.push(`活动台账：${errorMessage(err)}`)),
      getInfoCapabilities().then(setInfo).catch((err) => failed.push(`信息能力：${errorMessage(err)}`)),
      getRangeOverview().then(setRange).catch((err) => failed.push(`靶场目标：${errorMessage(err)}`)),
      listLabDevices(1)
        .then((res) => setDevices(res.total))
        .catch((err) => failed.push(`设备：${errorMessage(err)}`)),
      listLabEvents(8)
        .then((res) => setEvents(res.items))
        .catch((err) => failed.push(`设备事件：${errorMessage(err)}`)),
      listCapabilities().then(setCapabilities).catch((err) => failed.push(`能力目录：${errorMessage(err)}`)),
      listAttackTools().then(setTools).catch((err) => failed.push(`工具目录：${errorMessage(err)}`)),
    ]).finally(() => {
      setErrors(failed)
      setLoading(false)
    })
  }

  useEffect(load, [])

  const activeTarget = range?.active_target ?? null
  const installedTools = tools.filter((tool) => tool.status === 'installed').length
  const availableCapabilities = capabilities.filter((item) => item.status === 'available').length
  const acquired = info?.by_result_status?.ACQUIRED ?? 0
  const needsReview = info?.by_result_status?.NEEDS_REVIEW ?? 0

  return (
    <div className="page-wrap">
      <PageHeader
        title="红方工作台总览"
        subtitle="当前测试目标、活动与结果、可用能力与工具。红方选择并调用 04 工具中心的已登记能力，不重复维护工具目录。"
        extra={
          <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
            刷新
          </Button>
        }
      />

      {errors.length > 0 && (
        <Alert type="error" showIcon message="部分数据加载失败" description={errors.join('；')} style={{ marginBottom: 12 }} />
      )}

      <Spin spinning={loading}>
        <div className="stat-grid">
          <StatCard title="当前测试目标" value={activeTarget ? activeTarget.target_ref : '未切换'} foot={activeTarget?.address ?? '没有激活目标'} color="#0891b2" />
          <StatCard title="红方活动" value={ledger?.total ?? 0} foot={`有证据 ${ledger?.summary.with_evidence ?? 0} 条`} color="#2563eb" />
          <StatCard title="设备" value={devices ?? 0} foot="同意优先的设备测试中心" color="#7c3aed" />
          <StatCard title="信息结果" value={info?.records_total ?? 0} foot={`已获取 ${acquired} · 待审核 ${needsReview}`} color="#16a34a" />
          <StatCard title="可用能力" value={availableCapabilities} foot={`能力目录共 ${capabilities.length} 条`} color="#d97706" />
          <StatCard title="已装工具" value={installedTools} foot={`工具台账共 ${tools.length} 条`} color="#dc2626" />
        </div>

        <Row gutter={[12, 12]}>
          <Col xs={24} xl={14}>
            <PanelCard title="最近活动" hint="来自 /api/v1/redteam/activity-ledger">
              <Table
                rowKey="activity_id"
                size="small"
                pagination={false}
                dataSource={ledger?.items ?? []}
                locale={{ emptyText: '没有活动记录' }}
                columns={[
                  { title: '活动编号', dataIndex: 'activity_id', width: 160, render: (v: string) => <span className="mono">{v}</span> },
                  { title: '来源', dataIndex: 'source_label', width: 110 },
                  { title: '状态', dataIndex: 'status', width: 130, render: (status: { label: string }) => <Tag>{status.label}</Tag> },
                  {
                    title: '证据 / 授权',
                    width: 160,
                    render: (_, row) => (
                      <span className="mono" style={{ fontSize: 12 }}>
                        {row.data_produced.evidence_count} 证据 · {row.authorization.basis}
                      </span>
                    ),
                  },
                ]}
              />
              <Button size="small" style={{ marginTop: 10 }} onClick={() => navigate('/redteam/activity-ledger')}>
                查看完整台账
              </Button>
            </PanelCard>
          </Col>
          <Col xs={24} xl={10}>
            <PanelCard title="最近设备事件" hint="lab_events 真实事件流">
              {events.length ? (
                <Space direction="vertical" size={4} style={{ width: '100%', fontSize: 12 }}>
                  {events.map((event, index) => (
                    <div key={`${event.event_type}-${event.created_at ?? index}`} style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <span>{event.event_type} · {event.message}</span>
                      <span className="muted">{String(event.created_at ?? '').slice(0, 19).replace('T', ' ')}</span>
                    </div>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="secondary">没有设备事件</Typography.Text>
              )}
            </PanelCard>
          </Col>
        </Row>

        <PanelCard title="红方可用入口" hint="真实功能与预览页面分开列">
          <Row gutter={[12, 12]}>
            {[
              { title: '信息获取能力', desc: `12 类 · 已预留 ${info?.by_capability_status?.RESERVED ?? 0} · 未开发 ${info?.by_capability_status?.NOT_DEVELOPED ?? 0}`, path: '/redteam/info-capabilities', preview: false },
              { title: '跨平台软件档案', desc: 'APK/AAB、IPA、EXE/MSI 统一字段（预览）', path: '/redteam/software-library', preview: true },
              { title: '测试载体生成中心', desc: 'HTML/Android/iOS/Windows 创建向导（预览）', path: '/app-factory', preview: true },
              { title: '设备测试中心', desc: '登记设备、逐项授权、合成样本任务', path: '/redteam', preview: false },
              { title: '网页采集', desc: '真实抓取页面、robots 判定与跳过原因', path: '/crawler', preview: false },
              { title: '目标分析与执行', desc: '自然语言方案 + 可执行步骤 + 真实结果', path: '/target-analysis', preview: false },
            ].map((entry) => (
              <Col xs={24} md={12} xl={8} key={entry.path}>
                <div className="artifact-card" style={{ cursor: 'pointer' }} onClick={() => navigate(entry.path)}>
                  <div className="artifact-card-head">
                    <Typography.Text strong>{entry.title}</Typography.Text>
                    <Tag color={entry.preview ? 'gold' : 'green'}>{entry.preview ? '仅预览' : '真实可用'}</Tag>
                  </div>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>{entry.desc}</Typography.Text>
                </div>
              </Col>
            ))}
          </Row>
        </PanelCard>
      </Spin>
    </div>
  )
}
