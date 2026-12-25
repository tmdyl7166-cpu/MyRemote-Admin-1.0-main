import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Col, Empty, Row, Space, Spin, Table, Tag, Typography } from 'antd'
import {
  CloudServerOutlined,
  DisconnectOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SwapOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { ConnectionTag, DefenseLogTag } from '../components/RangeBits'
import { activateRangeTarget, getRangeOverview, type RangeOverview, type RangeTarget } from '../services/range'
import { errorMessage } from '../services/http'

export default function RangeOverviewPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<RangeOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setData(await getRangeOverview())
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

  const activate = async (targetRef: string) => {
    setBusy(targetRef)
    try {
      await activateRangeTarget(targetRef)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const targets = data?.targets ?? []
  const reachable = data?.by_connection_status?.REACHABLE ?? 0

  return (
    <div className="page-wrap">
      <PageHeader
        title="远程靶场总览"
        subtitle="登记了哪些靶场、当前切到哪个、最近一次连通检查与防御日志接入情况。连通不等于已授权，授权通过也不代表目标在线。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button type="primary" onClick={() => navigate('/range/targets/new')}>
              新增远程目标
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="靶场总览加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        <div className="stat-grid">
          <StatCard title="靶场目标总数" value={data?.total ?? 0} icon={<CloudServerOutlined />} color="#2563eb" foot="来自 range_targets" />
          <StatCard title="最近一次可达" value={reachable} icon={<ThunderboltOutlined />} color="#16a34a" foot="最近一次检查为 REACHABLE" />
          <StatCard
            title="防御日志已接入"
            value={data?.defense_log_connected ?? 0}
            icon={<SafetyCertificateOutlined />}
            color="#d97706"
            foot={`未接入 ${data?.defense_log_not_connected ?? 0} 个`}
          />
          <StatCard
            title="连通检查记录"
            value={data?.recent_checks?.length ?? 0}
            icon={<DisconnectOutlined />}
            color="#7c3aed"
            foot="最近 10 条（全部记录在检查历史里）"
          />
        </div>

        <PanelCard title="当前切换目标" hint="同一时间只有一个靶场处于切换状态，红蓝两侧都基于它关联">
          {data?.active_target ? (
            <Row gutter={[16, 8]}>
              <Col span={8}>
                <div className="muted" style={{ fontSize: 12 }}>目标</div>
                <Typography.Text strong>{data.active_target.name}</Typography.Text>
                <div className="mono muted" style={{ fontSize: 12 }}>{data.active_target.target_ref}</div>
              </Col>
              <Col span={8}>
                <div className="muted" style={{ fontSize: 12 }}>地址</div>
                <div className="mono">{data.active_target.address}</div>
                <div className="muted" style={{ fontSize: 12 }}>{data.active_target.target_type_label}</div>
              </Col>
              <Col span={4}>
                <div className="muted" style={{ fontSize: 12 }}>连通</div>
                <ConnectionTag status={data.active_target.connection_status} label={data.active_target.connection_status_label} />
              </Col>
              <Col span={4}>
                <div className="muted" style={{ fontSize: 12 }}>防御日志</div>
                <DefenseLogTag status={data.active_target.defense_log_status} label={data.active_target.defense_log_status_label} />
              </Col>
            </Row>
          ) : (
            <Empty description="当前没有切换中的靶场目标：先在目标列表里选中一个再执行测试" image={Empty.PRESENTED_IMAGE_SIMPLE} />
          )}
        </PanelCard>

        <PanelCard title="靶场卡片" hint="每张卡片是可切换的目标；状态与时间都来自真实检查记录">
          {targets.length === 0 ? (
            <Empty description="还没有登记任何靶场目标" image={Empty.PRESENTED_IMAGE_SIMPLE} />
          ) : (
            <Row gutter={[12, 12]}>
              {targets.map((target: RangeTarget) => (
                <Col key={target.target_ref} xs={24} md={12} xl={8}>
                  <div
                    style={{
                      border: target.is_active ? '1px solid #2563eb' : '1px solid #e5e7eb',
                      borderRadius: 10,
                      padding: 14,
                      background: target.is_active ? '#f5f8ff' : '#fff',
                      height: '100%',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                      <div>
                        <Typography.Text strong>{target.name}</Typography.Text>
                        <div className="mono muted" style={{ fontSize: 12 }}>{target.target_ref}</div>
                      </div>
                      <Space size={4}>
                        {target.is_active && <Tag color="blue">切换中</Tag>}
                        <Tag>{target.target_type_label}</Tag>
                      </Space>
                    </div>
                    <div className="mono" style={{ fontSize: 12, margin: '8px 0', wordBreak: 'break-all' }}>{target.address}</div>
                    <Space size={4} wrap>
                      <ConnectionTag status={target.connection_status} label={target.connection_status_label} />
                      <DefenseLogTag status={target.defense_log_status} label={target.defense_log_status_label} />
                      <Tag>{target.authorization_scope?.status ? `授权 ${target.authorization_scope.status}` : '未登记授权范围'}</Tag>
                    </Space>
                    <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                      最近检查：{target.last_checked_at ? target.last_checked_at.slice(0, 19).replace('T', ' ') : '未检查'}
                    </div>
                    <Space style={{ marginTop: 10 }}>
                      <Button size="small" onClick={() => navigate(`/range/targets/${target.target_ref}`)}>
                        详细档案
                      </Button>
                      <Button
                        size="small"
                        icon={<SwapOutlined />}
                        loading={busy === target.target_ref}
                        disabled={target.is_active}
                        onClick={() => void activate(target.target_ref)}
                      >
                        切换到此靶场
                      </Button>
                    </Space>
                  </div>
                </Col>
              ))}
            </Row>
          )}
        </PanelCard>

        <PanelCard title="最近的检查记录" hint="每条检查都是真实发起 DNS/TCP/TLS/HTTP 的结果，失败就写失败原因">
          <Table
            size="small"
            rowKey="check_ref"
            pagination={false}
            dataSource={data?.recent_checks ?? []}
            columns={[
              { title: '检查编号', dataIndex: 'check_ref', render: (v) => <span className="mono">{v}</span> },
              {
                title: '目标',
                dataIndex: 'target_ref',
                render: (v) => (
                  <Button type="link" size="small" onClick={() => navigate(`/range/targets/${v}`)}>
                    {v}
                  </Button>
                ),
              },
              { title: '结果', dataIndex: 'status', render: (v) => <ConnectionTag status={v} /> },
              { title: '耗时', dataIndex: 'duration_ms', render: (v) => `${v} ms` },
              { title: '失败原因', dataIndex: 'error', render: (v) => (v ? <Typography.Text type="danger" style={{ fontSize: 12 }}>{v}</Typography.Text> : '—') },
              {
                title: '时间',
                dataIndex: 'created_at',
                render: (v) => <span className="muted">{String(v).slice(0, 19).replace('T', ' ')}</span>,
              },
            ]}
          />
        </PanelCard>

        <PanelCard title="已知缺口（后端现场列出）" hint="这些不是页面缺，是能力还没接入">
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
            {(data?.gaps ?? []).map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
          <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>{data?.note}</div>
        </PanelCard>
      </Spin>
    </div>
  )
}
