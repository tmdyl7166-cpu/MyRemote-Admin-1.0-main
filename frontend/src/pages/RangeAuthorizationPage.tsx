import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tag, Typography, message } from 'antd'
import { ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { authorizeRangeTarget, getRangeOverview, type RangeAuthorizeResult, type RangeTarget } from '../services/range'
import { errorMessage } from '../services/http'

const RULES: { scene: string; action: string; color: string }[] = [
  { scene: '完全处于已批准范围', action: '按策略自动批准（R1–R3 / R5）', color: 'green' },
  { scene: '部分处于批准范围', action: '只执行范围内部分，范围外拒绝', color: 'blue' },
  { scene: '目标不在授权范围', action: '拒绝执行', color: 'red' },
  { scene: '授权已过期', action: '暂停并要求重新确认', color: 'gold' },
  { scene: '目标范围不明确（范围为空）', action: '转人工审核（R4）', color: 'gold' },
  { scene: '目标发生变化（地址/重定向）', action: '重新校验授权，不复用旧结论', color: 'gold' },
]

/** 授权范围管理：范围档案 + 现场判定（只读，不写审批单）。 */
export default function RangeAuthorizationPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [results, setResults] = useState<Record<string, RangeAuthorizeResult>>({})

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

  const evaluate = async (targetRef: string) => {
    setBusy(targetRef)
    try {
      const result = await authorizeRangeTarget(targetRef)
      setResults((prev) => ({ ...prev, [targetRef]: result }))
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="授权范围管理"
        subtitle="每个远程靶场都有独立授权范围档案。判定复用统一策略（yl_approval_policy），不新建第二套审批系统。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/redteam/activity-ledger')}>策略预演对照</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="范围列表加载失败" description={error} style={{ marginBottom: 12 }} />}

      <PanelCard title="判定逻辑" hint="这几条是后端 approval_policy 的真实规则，不是页面文案假设">
        <Table
          size="small"
          rowKey="scene"
          pagination={false}
          dataSource={RULES}
          columns={[
            { title: '情况', dataIndex: 'scene' },
            { title: '处理方式', dataIndex: 'action', render: (v, row) => <Tag color={row.color}>{v}</Tag> },
          ]}
        />
      </PanelCard>

      <PanelCard title="目标范围与现场判定" hint="点「现场判定」才会调用后端；判定结果标注是否写库">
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
            {
              title: '范围状态',
              render: (_, row) =>
                row.authorization_scope?.status ? <Tag color="blue">{row.authorization_scope.status}</Tag> : <Tag>未登记</Tag>,
            },
            {
              title: '范围内主机',
              render: (_, row) =>
                row.authorization_scope?.targets?.length ? (
                  <Space size={4} wrap>
                    {row.authorization_scope.targets.map((t) => (
                      <Tag key={t} className="mono">{t}</Tag>
                    ))}
                  </Space>
                ) : (
                  <Typography.Text type="warning" style={{ fontSize: 12 }}>范围为空 → 会转人工审核</Typography.Text>
                ),
            },
            { title: '授权依据', render: (_, row) => row.authorization_scope?.reference ?? '—' },
            { title: '有效期', render: (_, row) => row.authorization_scope?.expires_at ?? (row.expires_at ? String(row.expires_at).slice(0, 10) : '—') },
            {
              title: '判定结果',
              width: 200,
              render: (_, row) => {
                const result = results[row.target_ref]
                if (!result) return <span className="muted" style={{ fontSize: 12 }}>未判定</span>
                return (
                  <Space direction="vertical" size={2}>
                    <Space size={4} wrap>
                      <Tag color={result.target_level === 'IN_SCOPE' ? 'green' : result.target_level === 'NO_SCOPE' ? 'default' : 'red'}>
                        {result.target_level}
                      </Tag>
                      <Tag color={result.policy_decision === 'AUTO_APPROVE' ? 'green' : result.policy_decision === 'DENY' ? 'red' : 'gold'}>
                        {result.policy_decision}
                      </Tag>
                    </Space>
                    <span className="muted" style={{ fontSize: 12 }}>{result.conclusion}</span>
                  </Space>
                )
              },
            },
            {
              title: '操作',
              width: 120,
              render: (_, row) => (
                <Button
                  size="small"
                  icon={<SafetyCertificateOutlined />}
                  loading={busy === row.target_ref}
                  onClick={() => void evaluate(row.target_ref)}
                >
                  现场判定
                </Button>
              ),
            },
          ]}
        />
        <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
          判定只读：不写 task_approvals、不写 audit_log。真正的自动批准写路径尚未接入，这里给的是判定结论。
        </div>
      </PanelCard>
    </div>
  )
}
