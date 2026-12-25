import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Descriptions, Space, Spin, Table, Tabs, Tag, Typography } from 'antd'
import { ReloadOutlined, SoundOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { errorMessage } from '../services/http'
import { getObserverSummary, getRangeOverview, type ObserverSummary, type RangeOverview } from '../services/range'
import { getActivityLedger, type LedgerResponse } from '../services/redteamLedger'
import { getInfoCapabilities, type InfoOverview } from '../services/infoCapability'
import { listEvidence } from '../services/evidence'
import { listLabDevices } from '../services/redteam'
import type { ApiEvidence } from '../types/api'

/**
 * 观察方：跨工作区只读视角。
 * 只汇总已有真实记录；蓝方没有数据就明确写「不可判定」，不用推测补全。
 */
export default function ObserverPage() {
  const navigate = useNavigate()
  const [summary, setSummary] = useState<ObserverSummary | null>(null)
  const [range, setRange] = useState<RangeOverview | null>(null)
  const [ledger, setLedger] = useState<LedgerResponse | null>(null)
  const [info, setInfo] = useState<InfoOverview | null>(null)
  const [evidence, setEvidence] = useState<ApiEvidence[]>([])
  const [devices, setDevices] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<string[]>([])

  const load = useCallback(() => {
    setLoading(true)
    const failed: string[] = []
    void Promise.all([
      getObserverSummary().then(setSummary).catch((err) => failed.push(`摘要：${errorMessage(err)}`)),
      getRangeOverview().then(setRange).catch((err) => failed.push(`靶场：${errorMessage(err)}`)),
      getActivityLedger({ limit: 5 }).then(setLedger).catch((err) => failed.push(`活动台账：${errorMessage(err)}`)),
      getInfoCapabilities().then(setInfo).catch((err) => failed.push(`信息能力：${errorMessage(err)}`)),
      listEvidence({ limit: 20 })
        .then((rows) => setEvidence(Array.isArray(rows) ? rows : []))
        .catch((err) => failed.push(`证据：${errorMessage(err)}`)),
      listLabDevices(1)
        .then((res) => setDevices(res.total))
        .catch((err) => failed.push(`设备：${errorMessage(err)}`)),
    ]).finally(() => {
      setErrors(failed)
      setLoading(false)
    })
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const blueConnected = range?.defense_log_connected ?? 0

  const overviewTab = (
    <>
      <div className="stat-grid">
        <StatCard title="登记目标" value={range?.total ?? 0} color="#2563eb" foot="range_targets" />
        <StatCard title="最近可达" value={range?.targets.filter((t) => t.connection_status === 'REACHABLE').length ?? 0} color="#16a34a" foot="REACHABLE" />
        <StatCard title="检查记录" value={range?.recent_checks?.length ?? 0} color="#7c3aed" foot="range_checks" />
        <StatCard title="红方活动" value={ledger?.total ?? 0} color="#d97706" foot="activity-ledger" />
        <StatCard title="测试设备" value={devices ?? 0} color="#0891b2" foot="lab_devices（同意优先）" />
        <StatCard title="蓝方日志接入" value={blueConnected} color={blueConnected ? '#16a34a' : '#dc2626'} foot={`${range?.total ?? 0} 个目标中已接入数`} />
      </div>

      <PanelCard title="自然语言摘要" hint={`生成时间 ${summary?.generated_at ? String(summary.generated_at).slice(0, 19).replace('T', ' ') : '—'}`}>
        <Space direction="vertical" size={10} style={{ width: '100%' }}>
          {(summary?.sentences ?? []).map((sentence) => (
            <div key={sentence} style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
              <SoundOutlined style={{ color: '#2563eb', marginTop: 3 }} />
              <Typography.Text style={{ fontSize: 14, lineHeight: 1.7 }}>{sentence}</Typography.Text>
            </div>
          ))}
          {!summary?.sentences?.length && <span className="muted">暂无摘要内容</span>}
        </Space>
        <div style={{ marginTop: 12 }}>
          <Tag color="blue">数据来源：/api/v1/range/observer-summary</Tag>
          <Tag>句子与数字均由后端按库内真实记录生成</Tag>
        </div>
      </PanelCard>

      <PanelCard title="这个视角现在还不能说什么" hint="缺数据就不说，不用推测补全">
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
          <li>不能说「蓝方检测到了」：蓝方日志未接入，没有任何防御侧记录。</li>
          <li>不能说「采集到多少页面/资源」：采集能力（RANGE-05）未实现。</li>
          <li>不能说「已生成完整测试报告」：当前只能导出靶场检查记录报告（JSON）。</li>
          <li>不能说「数据已永久留存」：缓存留存策略未定义，只有检查记录本身。</li>
        </ul>
      </PanelCard>
    </>
  )

  const redTab = (
    <>
      <PanelCard title="红方活动（只读）" hint="来源 /api/v1/redteam/activity-ledger">
        <Table
          rowKey="activity_id"
          size="small"
          pagination={false}
          dataSource={ledger?.items ?? []}
          locale={{ emptyText: '没有活动记录' }}
          columns={[
            { title: '活动编号', dataIndex: 'activity_id', width: 170, render: (v: string) => <span className="mono">{v}</span> },
            { title: '来源', dataIndex: 'source_label', width: 110 },
            { title: '手段类别', dataIndex: 'technique_category', width: 130 },
            {
              title: '六态',
              dataIndex: 'status',
              width: 150,
              render: (status: { label: string; reached: string[] }) => (
                <Space size={2} wrap>
                  <Tag>{status.label}</Tag>
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>{status.reached.length} 阶段</Typography.Text>
                </Space>
              ),
            },
            {
              title: '产出 / 留存',
              render: (_, row) => (
                <span style={{ fontSize: 12 }}>
                  证据 {row.data_produced.evidence_count} · 留存 {row.retention.evidence_stored}
                </span>
              ),
            },
          ]}
        />
        <Button size="small" style={{ marginTop: 10 }} onClick={() => navigate('/redteam/activity-ledger')}>
          打开红方活动台账
        </Button>
      </PanelCard>

      <PanelCard title="信息获取观察" hint="12 类信息的能力与真实记录">
        <Space size={[6, 6]} wrap style={{ marginBottom: 8 }}>
          {(info?.categories ?? []).map((category) => (
            <Tag key={category.key} color={category.capability_status === 'CONNECTED' ? 'green' : category.capability_status === 'RESERVED' ? 'blue' : 'default'}>
              {category.code} {category.name} · {category.capability_status_label} · {category.records_total} 条
            </Tag>
          ))}
        </Space>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          信息获取结果位当前共 {info?.records_total ?? 0} 条：没有采集器，就没有结果，这里不会补样例。
        </Typography.Text>
      </PanelCard>
    </>
  )

  const blueTab = (
    <>
      <Alert
        type="warning"
        showIcon
        message="蓝方没有任何可观察的数据"
        description={
          <span style={{ fontSize: 13 }}>
            防御资产、数据源、日志、告警、事件、规则、响应、验证八类业务表一张都没有建立；
            靶场 {range?.total ?? 0} 个目标中已接入防御日志 {blueConnected} 个。
            因此观察方对「蓝方是否检测到」的结论只有一个：<Tag>不可判定</Tag>。
          </span>
        }
      />
      <PanelCard title="蓝方观察窗口（空态）" hint="页面结构在 /blueteam 下，观察方只读">
        <Descriptions column={2} size="small" bordered>
          <Descriptions.Item label="已接入日志的目标">{blueConnected}</Descriptions.Item>
          <Descriptions.Item label="最近一条防御日志">无</Descriptions.Item>
          <Descriptions.Item label="告警数">未接入（defense_alerts 未建）</Descriptions.Item>
          <Descriptions.Item label="事件数">未接入（defense_incidents 未建）</Descriptions.Item>
        </Descriptions>
        <Space style={{ marginTop: 10 }} wrap>
          <Button size="small" onClick={() => navigate('/blueteam')}>蓝方总览</Button>
          <Button size="small" onClick={() => navigate('/blueteam/logs')}>数据源与日志</Button>
          <Button size="small" onClick={() => navigate('/blueteam/verification')}>防御验证报告</Button>
        </Space>
      </PanelCard>
    </>
  )

  const correlationTab = (
    <PanelCard title="同一测试编号下的红蓝对照" hint="缺一侧数据 → 不可判定">
      <Table
        rowKey="activity_id"
        size="small"
        pagination={false}
        dataSource={ledger?.items ?? []}
        locale={{ emptyText: '没有可比对的红方活动' }}
        columns={[
          { title: '红方活动', dataIndex: 'activity_id', width: 180, render: (v: string) => <span className="mono">{v}</span> },
          { title: '红方结果', render: (_, row) => row.status.label, width: 120 },
          { title: '蓝方告警', render: () => <Tag>0 条 · 未接入</Tag>, width: 140 },
          {
            title: '结论',
            render: () => <Tag color="default">不可判定（缺蓝方数据）</Tag>,
          },
        ]}
      />
      <Typography.Paragraph style={{ marginTop: 10, marginBottom: 0, fontSize: 12, color: '#64748b' }}>
        规则：红方有结果不等于蓝方已检测；蓝方没有告警不等于红方未执行。只有两侧都有记录时才能给「已检测 / 未检测」。
      </Typography.Paragraph>
    </PanelCard>
  )

  const evidenceTab = (
    <>
      <PanelCard title="证据与留存" hint="evidence_records 真实记录">
        <Table
          rowKey="evidence_id"
          size="small"
          pagination={false}
          dataSource={evidence}
          locale={{ emptyText: '没有证据记录' }}
          columns={[
            { title: '证据编号', dataIndex: 'evidence_id', width: 170, render: (v: string) => <span className="mono">{v}</span> },
            { title: '类型', dataIndex: 'data_type', width: 120 },
            { title: '哈希状态', dataIndex: 'hash_verification_status', width: 130 },
            { title: '大小', dataIndex: 'file_size', width: 100, render: (v: number) => `${v} B` },
            { title: '存储位置', dataIndex: 'storage_location' },
          ]}
        />
        <Button size="small" style={{ marginTop: 10 }} onClick={() => navigate('/evidence')}>
          打开统一证据中心
        </Button>
      </PanelCard>
      <PanelCard title="报告" hint="一次性测试一份报告，不覆盖历史">
        <Space wrap>
          <Button size="small" onClick={() => navigate('/reports')}>全局测试报告</Button>
          <Button size="small" onClick={() => navigate('/range/reports')}>靶场独立报告</Button>
          <Button size="small" onClick={() => navigate('/blueteam/verification')}>防御验证报告</Button>
        </Space>
        <Typography.Paragraph style={{ marginTop: 10, marginBottom: 0, fontSize: 12, color: '#64748b' }}>
          报告内容必须来自真实记录；缺项列在「未覆盖项」，不能补写。
        </Typography.Paragraph>
      </PanelCard>
    </>
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="观察方工作台"
        subtitle="跨工作区只读视角：项目、红方、信息获取、蓝方、红蓝关联、设备、授权、证据与报告。不是第六个业务工作区，也不产出自己的数据。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={load} loading={loading}>
            重新生成
          </Button>
        }
      />

      {errors.length > 0 && (
        <Alert type="error" showIcon message="部分数据加载失败" description={errors.join('；')} style={{ marginBottom: 12 }} />
      )}

      <Spin spinning={loading}>
        <Tabs
          defaultActiveKey="overview"
          items={[
            { key: 'overview', label: '全局总览', children: overviewTab },
            { key: 'red', label: '红方与信息获取', children: redTab },
            { key: 'blue', label: '蓝方', children: blueTab },
            { key: 'correlation', label: '红蓝关联', children: correlationTab },
            { key: 'evidence', label: '证据与报告', children: evidenceTab },
          ]}
        />
      </Spin>
    </div>
  )
}

