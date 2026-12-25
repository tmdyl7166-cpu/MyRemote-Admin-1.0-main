import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Spin, Tag, Typography } from 'antd'
import { ReloadOutlined, SoundOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { getObserverSummary, type ObserverSummary } from '../services/range'
import { errorMessage } from '../services/http'

/** 观察方：句子由后端按真实记录生成，前端不写死任何数字。 */
export default function ObserverPage() {
  const [data, setData] = useState<ObserverSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setData(await getObserverSummary())
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="page-wrap">
      <PageHeader
        title="观察方工作台"
        subtitle="只读视角：项目、靶场目标、设备、红蓝活动、实际获取结果、缓存留存与报告，用自然语言说清楚。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            重新生成
          </Button>
        }
      />

      {error && <Alert type="error" showIcon message="摘要生成失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        <div className="stat-grid">
          <StatCard title="登记目标" value={data?.counts.targets ?? 0} color="#2563eb" foot="range_targets" />
          <StatCard title="最近可达" value={data?.counts.reachable ?? 0} color="#16a34a" foot="REACHABLE" />
          <StatCard title="检查记录" value={data?.counts.checks ?? 0} color="#7c3aed" foot="range_checks" />
          <StatCard title="项目" value={data?.counts.projects ?? 0} color="#d97706" foot="test_campaigns" />
        </div>

        <PanelCard title="自然语言摘要" hint={`生成时间 ${data?.generated_at ? String(data.generated_at).slice(0, 19).replace('T', ' ') : '—'}`}>
          <Space direction="vertical" size={10} style={{ width: '100%' }}>
            {(data?.sentences ?? []).map((sentence) => (
              <div key={sentence} style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                <SoundOutlined style={{ color: '#2563eb', marginTop: 3 }} />
                <Typography.Text style={{ fontSize: 14, lineHeight: 1.7 }}>{sentence}</Typography.Text>
              </div>
            ))}
            {!data?.sentences?.length && <span className="muted">暂无摘要内容</span>}
          </Space>
          <div style={{ marginTop: 12 }}>
            <Tag color="blue">数据来源：/api/v1/range/observer-summary</Tag>
            <Tag>句子与数字均由后端按库内真实记录生成</Tag>
          </div>
        </PanelCard>

        <PanelCard title="这个视角现在还不能说什么" hint="缺数据就不说，不用推测补全">
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
            <li>不能说「蓝方检测到了」：蓝方日志未接入，没有任何防御侧记录。</li>
            <li>不能说「采集到多少页面/资源」：采集能力（RANGE-05）未实现。</li>
            <li>不能说「已生成完整测试报告」：当前只能导出靶场检查记录报告（JSON）。</li>
            <li>不能说「数据已永久留存」：缓存留存策略未定义，只有检查记录本身。</li>
          </ul>
        </PanelCard>
      </Spin>
    </div>
  )
}
