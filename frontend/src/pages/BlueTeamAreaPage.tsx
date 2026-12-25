import { useEffect, useState } from 'react'
import { Alert, Col, Row, Space, Tag, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import FieldMatrix from '../components/FieldMatrix'
import { BLUETEAM_AREA_BY_KEY, type BlueTeamAreaSpec } from '../config/blueTeamAreas'
import { getActivityLedger } from '../services/redteamLedger'
import { errorMessage } from '../services/http'

interface BlueTeamAreaPageProps {
  area: BlueTeamAreaSpec['key']
}

/**
 * 蓝方业务区域统一页面。
 * 八个区域共用同一套版式：统计位 → 字段矩阵 → 未来区块 → 数据来源与缺口。
 * 现在没有任何蓝方业务表，所以统计位一律显示「—」，不写 0 也不写数字。
 */
export default function BlueTeamAreaPage({ area }: BlueTeamAreaPageProps) {
  const spec = BLUETEAM_AREA_BY_KEY[area]
  const navigate = useNavigate()
  const [redActivities, setRedActivities] = useState<number | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    if (area !== 'verification') return
    void getActivityLedger({ limit: 1 })
      .then((data) => setRedActivities(data.total))
      .catch((err) => setLoadError(errorMessage(err)))
  }, [area])

  return (
    <div className="page-wrap">
      <PageHeader
        title={spec.title}
        subtitle={spec.subtitle}
        extra={
          <Space wrap>
            <Tag color="default">{spec.code} · 蓝方工作区</Tag>
            <Tag color="gold">未接入</Tag>
          </Space>
        }
      />

      <PreviewOnlyBanner
        title={`${spec.title}：页面窗口已规划，业务数据不存在`}
        gaps={spec.gaps}
      >
        {spec.question} —— 这一页回答的是蓝方自己的问题，红方扫描结果不能代替。
        下面所有统计位都显示「—」，因为对应的表、接口与采集通道都还没有建立。
      </PreviewOnlyBanner>

      {loadError && <Alert type="error" showIcon message="红方活动数据加载失败" description={loadError} style={{ marginBottom: 12 }} />}

      {area === 'verification' && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="当前唯一可对照的真实数据：红方活动台账"
          description={
            <span style={{ fontSize: 13 }}>
              红方活动 <b>{redActivities ?? '—'}</b> 条（/api/v1/redteam/activity-ledger 真实总数）；
              蓝方告警 0 条（defense_alerts 未建）。
              因此任何一次测试的结论都只能是 <Tag color="default">不可判定</Tag>，不能写「未检测」。
            </span>
          }
        />
      )}

      <div className="stat-grid">
        {spec.stats.map((stat) => (
          <StatCard key={stat.title} title={stat.title} value="—" color="#64748b" foot={stat.foot} />
        ))}
      </div>

      <PanelCard title="未来记录字段" hint="列头就是将来真实记录的展示结构">
        <FieldMatrix
          columns={spec.fields}
          emptyReason={`0 条：${spec.title}对应的业务表尚未建立，页面不展示任何样例记录`}
        />
      </PanelCard>

      <PanelCard title="页面区块" hint="每个区块都对应一段将来要接的真实数据">
        <Row gutter={[12, 12]}>
          {spec.sections.map((section) => (
            <Col xs={24} md={12} xl={8} key={section.title}>
              <div className="artifact-card">
                <div className="artifact-card-head">
                  <Typography.Text strong>{section.title}</Typography.Text>
                  <Tag>未接入</Tag>
                </div>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {section.desc}
                </Typography.Text>
              </div>
            </Col>
          ))}
        </Row>
      </PanelCard>

      <PanelCard title="数据必须从哪来" hint="蓝方数据不能从红方结果推断">
        <Typography.Paragraph style={{ fontSize: 13, marginBottom: 8 }}>{spec.dataSource}</Typography.Paragraph>
        <pre className="mono" style={{ fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 8, margin: 0, overflowX: 'auto' }}>
{`约定：
1. 每条记录必须带 project_id / asset_ref / test_ref，红蓝关联只靠这几列 + 时间；
2. 没有数据就走「未接入 / 未回传」，不允许写 0 当成"没有事件"；
3. 任何结论都要区分「已检测 / 未检测 / 不可判定」，缺一侧数据只能是不可判定。`}
        </pre>
      </PanelCard>

      <PanelCard title="相关页面" hint="同一个蓝方工作区内跳转">
        <Space wrap>
          <Tag onClick={() => navigate('/blueteam')} style={{ cursor: 'pointer' }}>蓝方总览</Tag>
          <Tag onClick={() => navigate('/blueteam/logs')} style={{ cursor: 'pointer' }}>数据源与日志</Tag>
          <Tag onClick={() => navigate('/blueteam/correlation')} style={{ cursor: 'pointer' }}>红蓝效果对照</Tag>
          <Tag onClick={() => navigate('/blueteam/verification')} style={{ cursor: 'pointer' }}>防御验证报告</Tag>
        </Space>
      </PanelCard>
    </div>
  )
}

