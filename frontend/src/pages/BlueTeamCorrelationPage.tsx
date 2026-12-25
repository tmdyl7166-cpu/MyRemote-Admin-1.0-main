import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'
import { getRangeOverview, type RangeCheck, type RangeTarget } from '../services/range'
import { getActivityLedger, type LedgerRow } from '../services/redteamLedger'
import { errorMessage } from '../services/http'

type CorrelationRow = {
  key: string
  redSide: string
  targetRef: string | null
  time: string
  blueSide: string
  verdict: '已检测' | '未检测' | '不可判定'
  reason: string
}

/** 红蓝效果对照：两侧数据缺一侧就只能是「不可判定」。 */
export default function BlueTeamCorrelationPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [checks, setChecks] = useState<RangeCheck[]>([])
  const [ledger, setLedger] = useState<LedgerRow[]>([])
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
    }
    try {
      const data = await getActivityLedger({ limit: 50 })
      setLedger(data.items)
    } catch {
      setLedger([])
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const logConnectedTargets = targets.filter((t) => t.defense_log_status === 'CONNECTED')

  const rows: CorrelationRow[] = [
    ...checks.map((check) => ({
      key: `chk-${check.check_ref}`,
      redSide: `靶场连通检查 ${check.check_ref}（${check.status}）`,
      targetRef: check.target_ref ?? null,
      time: String(check.created_at),
      blueSide: logConnectedTargets.length ? '未收到对应日志' : '无日志通道',
      verdict: '不可判定' as const,
      reason: logConnectedTargets.length
        ? '目标声明已接入日志，但未检索到对应记录，需要核对采集时间窗'
        : '蓝方没有任何日志来源，不能因为红方有记录就认定被检测到',
    })),
    ...ledger.slice(0, 10).map((item) => {
      const lastEvent = item.timeline.length ? item.timeline[item.timeline.length - 1] : null
      return {
        key: `led-${item.activity_id}`,
        redSide: `红方活动 ${item.activity_id}（${item.technique_category}）`,
        targetRef: item.device?.target ?? item.device?.ref ?? null,
        time: lastEvent?.at ?? '',
        blueSide: '无日志通道',
        verdict: '不可判定' as const,
        reason: '活动台账是红方侧记录，蓝方检测结论需要防御日志才能判定',
      }
    }),
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="红蓝效果对照"
        subtitle="同一次测试：红方记录实际发了什么，蓝方记录实际收到了什么。两侧数据都不许互相推断。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/redteam/activity-ledger')}>红方活动台账</Button>
            <Button onClick={() => navigate('/blueteam/logs')}>防御日志接入</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="对照数据加载失败" description={error} style={{ marginBottom: 12 }} />}

      <NotConnected title="现在所有对照结论都只能是「不可判定」">
        蓝方没有任何日志来源（已接入目标数：{logConnectedTargets.length}/{targets.length}），
        所以「是否被检测到」「是否误报漏报」都无法判断。这一页不生成假的「已检测」标记。
      </NotConnected>

      <PanelCard title="关联口径" hint="红蓝两侧靠编号与时间对齐">
        <div className="kv-grid">
          <div>
            <div className="muted" style={{ fontSize: 12 }}>共同键</div>
            <Typography.Text style={{ fontSize: 13 }}>测试编号 + 任务编号 + 目标编号 + 时间</Typography.Text>
          </div>
          <div>
            <div className="muted" style={{ fontSize: 12 }}>红方侧可用记录</div>
            <Typography.Text style={{ fontSize: 13 }}>{checks.length} 条检查记录 + {ledger.length} 条活动台账</Typography.Text>
          </div>
          <div>
            <div className="muted" style={{ fontSize: 12 }}>蓝方侧可用记录</div>
            <Typography.Text type="danger" style={{ fontSize: 13 }}>0 条（日志未接入）</Typography.Text>
          </div>
          <div>
            <div className="muted" style={{ fontSize: 12 }}>结论规则</div>
            <Typography.Text style={{ fontSize: 13 }}>缺任一侧数据 → 不可判定；两侧都有 → 才允许写已检测/未检测</Typography.Text>
          </div>
        </div>
      </PanelCard>

      <PanelCard title="对照清单（真实记录）" hint="每行都来自真实记录；蓝方列为空是因为真的没有数据">
        <Table
          size="small"
          rowKey="key"
          loading={loading}
          dataSource={rows}
          pagination={{ pageSize: 10, showSizeChanger: false }}
          columns={[
            { title: '红方记录', dataIndex: 'redSide', width: 300 },
            { title: '目标', dataIndex: 'targetRef', width: 160, render: (v) => (v ? <span className="mono" style={{ fontSize: 12 }}>{v}</span> : '—') },
            { title: '时间', dataIndex: 'time', width: 170, render: (v) => <span className="muted">{String(v).slice(0, 19).replace('T', ' ')}</span> },
            { title: '蓝方记录', dataIndex: 'blueSide', width: 140, render: (v) => <Tag>{v}</Tag> },
            {
              title: '结论',
              dataIndex: 'verdict',
              width: 110,
              render: (v: string) => <Tag color={v === '已检测' ? 'green' : v === '未检测' ? 'blue' : 'gold'}>{v}</Tag>,
            },
            { title: '依据', dataIndex: 'reason' },
          ]}
        />
        <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
          蓝方没有告警不等于红方没有执行；红方有扫描结果也不等于蓝方已经检测到。
        </div>
      </PanelCard>
    </div>
  )
}
