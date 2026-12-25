import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tag, Typography, message } from 'antd'
import { ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { ConnectionTag } from '../components/RangeBits'
import { checkRangeTarget, getRangeOverview, type RangeTarget } from '../services/range'
import { errorMessage } from '../services/http'

/** 目标连接检查：专门确认目标可达性，与授权判定严格分开。 */
export default function RangeChecksPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const overview = await getRangeOverview()
      setTargets(overview.targets)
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

  const runCheck = async (targetRef: string) => {
    setBusy(targetRef)
    try {
      const result = await checkRangeTarget(targetRef)
      message.success(`${targetRef}：${result.check.status}`)
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="目标连接检查"
        subtitle="只回答「目标现在能不能连上」。连通不代表已授权；授权通过也不代表目标在线，两件事分别判定。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/range/authorization')}>去看授权范围</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="连接检查列表加载失败" description={error} style={{ marginBottom: 12 }} />}

      <PanelCard title="判定规则" hint="真实执行 DNS → TCP → TLS（https）→ HTTP，不做端口扫描、不做协议代理">
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
          <li><b>REACHABLE</b>：HTTP 拿到了响应（状态码记录在检查明细里）。</li>
          <li><b>DEGRADED</b>：TCP 通了但 HTTP 没拿到响应（例如要求登录、返回异常、超时）。</li>
          <li><b>UNREACHABLE</b>：DNS 或 TCP 失败，写明失败原因（例如 connection refused / 域名解析失败）。</li>
          <li><b>UNCHECKED</b>：还没检查，或地址刚改过（改地址会复位状态）。</li>
        </ul>
      </PanelCard>

      <PanelCard title="每个目标最近一次检查" hint="最近一次结果来自 range_checks，历史记录在目标详情页">
        <Table
          size="small"
          rowKey="target_ref"
          loading={loading}
          dataSource={targets}
          pagination={{ pageSize: 10, showSizeChanger: false }}
          columns={[
            {
              title: '目标',
              dataIndex: 'name',
              render: (_, row) => (
                <div>
                  <Button type="link" size="small" style={{ padding: 0 }} onClick={() => navigate(`/range/targets/${row.target_ref}`)}>
                    {row.name}
                  </Button>
                  <div className="mono muted" style={{ fontSize: 12 }}>{row.address}</div>
                </div>
              ),
            },
            { title: '连通', dataIndex: 'connection_status', width: 120, render: (v, row) => <ConnectionTag status={v} label={row.connection_status_label} /> },
            {
              title: '阶段结果',
              render: (_, row) => {
                const check = row.latest_check
                if (!check) return <span className="muted">未检查</span>
                return (
                  <Space size={4} wrap>
                    <Tag color={check.dns?.ok ? 'green' : 'red'}>DNS {check.dns?.duration_ms ?? '—'}ms</Tag>
                    <Tag color={check.tcp?.ok ? 'green' : 'red'}>TCP {check.tcp?.duration_ms ?? '—'}ms</Tag>
                    <Tag color={check.tls?.ok ? 'green' : check.tls?.ok === false ? 'red' : 'default'}>TLS {check.tls?.ok ? '通' : '—'}</Tag>
                    <Tag color={check.http?.ok ? 'green' : 'red'}>HTTP {check.http?.status_code ?? '—'}</Tag>
                  </Space>
                )
              },
            },
            {
              title: '响应摘要',
              render: (_, row) =>
                row.latest_check?.http?.ok ? (
                  <span style={{ fontSize: 12 }}>
                    {row.latest_check.http.content_type ?? '—'} · {row.latest_check.http.body_bytes_sampled ?? 0} 字节
                    {row.latest_check.http.server ? ` · ${row.latest_check.http.server}` : ''}
                  </span>
                ) : (
                  <Typography.Text type="danger" style={{ fontSize: 12 }}>
                    {row.latest_check?.error ?? '—'}
                  </Typography.Text>
                ),
            },
            {
              title: '最近检查时间',
              dataIndex: 'last_checked_at',
              width: 160,
              render: (v) => <span className="muted">{v ? String(v).slice(0, 19).replace('T', ' ') : '未检查'}</span>,
            },
            {
              title: '操作',
              width: 130,
              render: (_, row) => (
                <Button size="small" icon={<ThunderboltOutlined />} loading={busy === row.target_ref} onClick={() => void runCheck(row.target_ref)}>
                  立即检查
                </Button>
              ),
            },
          ]}
        />
      </PanelCard>
    </div>
  )
}
