import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Card, Col, Descriptions, Empty, Row, Space, Spin, Table, Tag, Typography, message } from 'antd'
import { ArrowLeftOutlined, ReloadOutlined, SafetyCertificateOutlined, SwapOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { useNavigate, useParams } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { ConnectionTag, DefenseLogTag } from '../components/RangeBits'
import {
  activateRangeTarget,
  authorizeRangeTarget,
  checkRangeTarget,
  getRangeTarget,
  type RangeAuthorizeResult,
  type RangeCheck,
  type RangeTargetDetail,
} from '../services/range'
import { errorMessage } from '../services/http'

function stageCells(check: RangeCheck) {
  const dns = check.dns ?? {}
  const tcp = check.tcp ?? {}
  const tls = check.tls ?? {}
  const http = check.http ?? {}
  return [
    dns.ok ? `DNS 成功 ${(dns.addresses ?? []).join(', ') || dns.host || ''}` : `DNS 失败：${dns.error ?? dns.skipped ?? '未知'}`,
    tcp.ok ? `TCP ${tcp.host}:${tcp.port} 通（${tcp.duration_ms ?? '—'} ms）` : `TCP 失败：${tcp.error ?? tcp.skipped ?? '未知'}`,
    tls.ok ? `TLS ${tls.tls_version ?? ''} 证书至 ${tls.not_after ?? '—'}` : `TLS：${tls.skipped ?? tls.error ?? '未执行'}`,
    http.ok
      ? `HTTP ${http.status_code} ${http.reason ?? ''} · ${http.content_type ?? '—'} · 采样 ${http.body_bytes_sampled ?? 0} 字节`
      : `HTTP 失败：${http.error ?? http.skipped ?? '未知'}`,
  ]
}

export default function RangeTargetDetailPage() {
  const { ref } = useParams<{ ref: string }>()
  const navigate = useNavigate()
  const [data, setData] = useState<RangeTargetDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [auth, setAuth] = useState<RangeAuthorizeResult | null>(null)

  const load = useCallback(async () => {
    if (!ref) return
    setLoading(true)
    try {
      setData(await getRangeTarget(ref))
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [ref])

  useEffect(() => {
    void load()
  }, [load])

  const runCheck = async () => {
    if (!ref) return
    setBusy('check')
    try {
      const result = await checkRangeTarget(ref)
      message.success(`检查完成：${result.check.status}`)
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const runAuthorize = async () => {
    if (!ref) return
    setBusy('authorize')
    try {
      setAuth(await authorizeRangeTarget(ref))
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const activate = async () => {
    if (!ref) return
    setBusy('activate')
    try {
      await activateRangeTarget(ref)
      message.success('已切换当前靶场目标')
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const scope = data?.authorization_scope

  return (
    <div className="page-wrap">
      <PageHeader
        title={data ? `目标档案 · ${data.name}` : '目标档案'}
        subtitle="目标档案 + 授权范围 + 连通检查历史。连通与授权是两个独立判定，页面不会把两者合成一个绿灯。"
        extra={
          <Space wrap>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/range/targets')}>
              目标列表
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button icon={<ThunderboltOutlined />} loading={busy === 'check'} onClick={() => void runCheck()}>
              连接检查
            </Button>
            <Button icon={<SafetyCertificateOutlined />} loading={busy === 'authorize'} onClick={() => void runAuthorize()}>
              授权判定
            </Button>
            <Button icon={<SwapOutlined />} loading={busy === 'activate'} disabled={data?.is_active} onClick={() => void activate()}>
              {data?.is_active ? '已切换到此靶场' : '切换到此靶场'}
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="目标档案加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        {data && (
          <>
            <PanelCard title="身份与状态" hint="字段全部来自 range_targets">
              <Descriptions size="small" column={3} bordered>
                <Descriptions.Item label="目标编号">
                  <span className="mono">{data.target_ref}</span>
                </Descriptions.Item>
                <Descriptions.Item label="目标类型">{data.target_type_label}</Descriptions.Item>
                <Descriptions.Item label="所属项目">{data.project_id ?? '未挂项目'}</Descriptions.Item>
                <Descriptions.Item label="地址">
                  <span className="mono" style={{ wordBreak: 'break-all' }}>{data.address}</span>
                </Descriptions.Item>
                <Descriptions.Item label="端口">{data.port}</Descriptions.Item>
                <Descriptions.Item label="连接方式">{data.connection_mode ?? '—'}</Descriptions.Item>
                <Descriptions.Item label="连通状态">
                  <ConnectionTag status={data.connection_status} label={data.connection_status_label} />
                </Descriptions.Item>
                <Descriptions.Item label="防御日志">
                  <DefenseLogTag status={data.defense_log_status} label={data.defense_log_status_label} />
                </Descriptions.Item>
                <Descriptions.Item label="是否切换中">{data.is_active ? <Tag color="blue">是</Tag> : <Tag>否</Tag>}</Descriptions.Item>
                <Descriptions.Item label="最近检查时间">
                  <span className="muted">{data.last_checked_at ? String(data.last_checked_at).slice(0, 19).replace('T', ' ') : '未检查'}</span>
                </Descriptions.Item>
                <Descriptions.Item label="目标有效期">{data.expires_at ? String(data.expires_at).slice(0, 10) : '未设置'}</Descriptions.Item>
                <Descriptions.Item label="责任人">{data.owner ?? '—'}</Descriptions.Item>
                <Descriptions.Item label="环境说明" span={3}>{data.environment_note ?? '—'}</Descriptions.Item>
              </Descriptions>
            </PanelCard>

            <Row gutter={[12, 12]}>
              <Col xs={24} xl={12}>
                <PanelCard title="授权范围" hint="目标范围（Target Scope）：允许访问什么、谁批准、何时过期">
                  <Descriptions size="small" column={1} bordered>
                    <Descriptions.Item label="范围状态">{scope?.status ? <Tag color="blue">{scope.status}</Tag> : <Tag>未登记</Tag>}</Descriptions.Item>
                    <Descriptions.Item label="授权依据">{scope?.reference ?? '—'}</Descriptions.Item>
                    <Descriptions.Item label="授权人">{scope?.authorized_by ?? '—'}</Descriptions.Item>
                    <Descriptions.Item label="有效期至">{scope?.expires_at ?? '—'}</Descriptions.Item>
                    <Descriptions.Item label="范围内主机">
                      {scope?.targets?.length ? scope.targets.map((t) => <Tag key={t} className="mono">{t}</Tag>) : '未登记'}
                    </Descriptions.Item>
                    <Descriptions.Item label="允许的测试类型">
                      {scope?.allowed_tests?.length
                        ? scope.allowed_tests.map((t) => <Tag key={t}>{t}</Tag>)
                        : '未指定（只做连通与公开信息识别）'}
                    </Descriptions.Item>
                    <Descriptions.Item label="说明">{scope?.notes ?? '—'}</Descriptions.Item>
                  </Descriptions>
                </PanelCard>
              </Col>
              <Col xs={24} xl={12}>
                <PanelCard title="授权判定结果" hint="点上面的「授权判定」才会跑；判定只读，不写审批单（writes_performed=false）">
                  {!auth ? (
                    <Empty description="还没有执行判定" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                  ) : (
                    <Space direction="vertical" size={8} style={{ width: '100%' }}>
                      <Space size={6} wrap>
                        <Tag color={auth.target_level === 'IN_SCOPE' ? 'green' : auth.target_level === 'NO_SCOPE' ? 'default' : 'red'}>
                          目标范围：{auth.target_level}
                        </Tag>
                        <Tag color={auth.policy_decision === 'AUTO_APPROVE' ? 'green' : auth.policy_decision === 'DENY' ? 'red' : 'gold'}>
                          项目策略：{auth.policy_decision}
                        </Tag>
                        <Tag color={auth.conclusion.startsWith('可执行') ? 'green' : 'gold'}>{auth.conclusion}</Tag>
                      </Space>
                      <Typography.Text style={{ fontSize: 13 }}>{auth.policy_reason}</Typography.Text>
                      <div className="muted" style={{ fontSize: 12 }}>
                        命中规则：{auth.matched_rules.length ? auth.matched_rules.join('、') : '无'} · 判定主机 {auth.host}
                      </div>
                      <div className="muted" style={{ fontSize: 12 }}>{auth.note}</div>
                      <div className="muted" style={{ fontSize: 12 }}>
                        生成时间 {String(auth.generated_at).slice(0, 19).replace('T', ' ')} · 是否写库：{auth.writes_performed ? '是' : '否'}
                      </div>
                    </Space>
                  )}
                </PanelCard>
              </Col>
            </Row>

            <PanelCard title="最近一次检查明细" hint="四个阶段各自记结果，失败的阶段写明失败原因">
              {data.latest_check ? (
                <Row gutter={[8, 8]}>
                  {['DNS 解析', 'TCP 连接', 'TLS 证书', 'HTTP 响应'].map((title, index) => (
                    <Col xs={24} md={12} xl={6} key={title}>
                      <Card size="small" title={title} style={{ height: '100%' }}>
                        <Typography.Text style={{ fontSize: 12 }}>{stageCells(data.latest_check as RangeCheck)[index]}</Typography.Text>
                      </Card>
                    </Col>
                  ))}
                </Row>
              ) : (
                <Empty description="还没有检查记录，点「连接检查」跑一次真实检查" image={Empty.PRESENTED_IMAGE_SIMPLE} />
              )}
            </PanelCard>

            <PanelCard title="检查历史" hint="每条记录都保存 DNS/TCP/TLS/HTTP 原始结果与耗时">
              <Table
                size="small"
                rowKey="check_ref"
                pagination={{ pageSize: 8, showSizeChanger: false }}
                dataSource={data.checks ?? []}
                columns={[
                  { title: '检查编号', dataIndex: 'check_ref', render: (v) => <span className="mono">{v}</span> },
                  { title: '结果', dataIndex: 'status', width: 110, render: (v) => <ConnectionTag status={v} /> },
                  {
                    title: '关键阶段',
                    render: (_, row) => (
                      <Space size={4} wrap>
                        <Tag color={row.dns?.ok ? 'green' : 'red'}>DNS</Tag>
                        <Tag color={row.tcp?.ok ? 'green' : 'red'}>TCP</Tag>
                        <Tag color={row.tls?.ok ? 'green' : row.tls?.ok === false ? 'red' : 'default'}>TLS</Tag>
                        <Tag color={row.http?.ok ? 'green' : 'red'}>HTTP</Tag>
                      </Space>
                    ),
                  },
                  { title: '耗时', dataIndex: 'duration_ms', width: 90, render: (v) => `${v} ms` },
                  { title: '失败原因', dataIndex: 'error', render: (v) => (v ? <Typography.Text type="danger" style={{ fontSize: 12 }}>{v}</Typography.Text> : '—') },
                  {
                    title: '时间',
                    dataIndex: 'created_at',
                    width: 160,
                    render: (v) => <span className="muted">{String(v).slice(0, 19).replace('T', ' ')}</span>,
                  },
                ]}
              />
            </PanelCard>
          </>
        )}
      </Spin>
    </div>
  )
}
