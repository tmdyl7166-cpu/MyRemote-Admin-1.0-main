import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import { getCredentialAvailability, listCredentials, type CredentialReference } from '../services/credentials'
import { errorMessage } from '../services/http'

interface AvailabilityView {
  availability: boolean
  status: string
  secret_never_returned: boolean
}

export default function CredentialsPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { selectedProjectId, project } = useProjectContext()
  const [credentials, setCredentials] = useState<CredentialReference[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [checkingId, setCheckingId] = useState<string | null>(null)
  const [availability, setAvailability] = useState<Record<string, AvailabilityView>>({})
  const [checkErrors, setCheckErrors] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await listCredentials({ project_id: selectedProjectId ?? undefined })
      setCredentials(Array.isArray(list) ? list : [])
    } catch (err) {
      setCredentials([])
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [selectedProjectId])

  useEffect(() => {
    void load()
  }, [load])

  const checkAvailability = useCallback(async (row: CredentialReference) => {
    const ref = row.credential_id || row.id
    setCheckingId(ref)
    setCheckErrors((prev) => {
      const next = { ...prev }
      delete next[ref]
      return next
    })
    try {
      const result = await getCredentialAvailability(ref)
      setAvailability((prev) => ({
        ...prev,
        [ref]: {
          availability: result.availability,
          status: result.status,
          secret_never_returned: result.secret_never_returned,
        },
      }))
    } catch (err) {
      setCheckErrors((prev) => ({ ...prev, [ref]: errorMessage(err) }))
    } finally {
      setCheckingId(null)
    }
  }, [])

  const columns: TableColumnsType<CredentialReference> = [
    {
      title: '凭据引用',
      dataIndex: 'name',
      render: (value: string, row) => (
        <span>
          {value}
          <div className="mono muted">{row.credential_id}</div>
        </span>
      ),
    },
    { title: 'Provider', dataIndex: 'provider', width: 120, render: (value: string) => value || '—' },
    { title: '类型', dataIndex: 'kind', width: 120, render: (value: string) => value || '—' },
    { title: '状态', dataIndex: 'status', width: 150, render: (value: string) => <UnifiedStatusTag raw={value} /> },
    {
      title: '引用脱敏',
      width: 150,
      render: (_, row) => (
        <span>
          <Tag color={row.reference_masked ? 'green' : 'default'}>{row.reference_masked ? '已脱敏' : '仅显示状态'}</Tag>
          <div className="muted" style={{ fontSize: 12 }}>不展示引用值与密钥明文</div>
        </span>
      ),
    },
    {
      title: '可用性',
      width: 230,
      render: (_, row) => {
        const ref = row.credential_id || row.id
        const checked = availability[ref]
        const err = checkErrors[ref]
        return (
          <Space direction="vertical" size={4}>
            {checked ? (
              <span>
                <Tag color={checked.availability ? 'green' : 'red'}>{checked.availability ? '可用' : '不可用'}</Tag>
                <span className="mono muted">{checked.status}</span>
              </span>
            ) : (
              <span className="muted">尚未检查{row.availability !== undefined ? `（列表标记：${row.availability ? '可用' : '不可用'}）` : ''}</span>
            )}
            {err ? <span className="text-danger" style={{ fontSize: 12 }}>检查失败：{err}</span> : null}
          </Space>
        )
      },
    },
    {
      title: '操作（只读检查）',
      width: 150,
      render: (_, row) => {
        const ref = row.credential_id || row.id
        return (
          <Button size="small" loading={checkingId === ref} onClick={() => void checkAvailability(row)}>
            检查可用性
          </Button>
        )
      },
    },
  ]

  return (
    <div className="page-wrap credentials-page" data-page-id={page?.id ?? 'system-credentials'}>
      <PageHeader
        title="Provider 凭据管理"
        subtitle="系统管理中心 · 只读接入现有真实 /api/v1/credentials 凭据引用接口；密钥只显示脱敏状态"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新凭据列表
            </Button>
          </Space>
        }
      />

      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message="安全约束：页面不展示、不记录完整密钥或未脱敏引用值"
        description="本页仅展示凭据引用元数据与脱敏状态；可用性检查调用只读 GET /api/v1/credentials/{ref}/availability。密钥的创建、轮换与完整引用值管理不在 P2 范围（Provider 服务中心 P4 规划）；后端仍按 credential.manage 权限与管理员范围鉴权。"
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="P2 阶段说明：Provider 调用引擎尚未实现"
        description="此处只展示现有凭据台账。Provider 配置、模型绑定、连接测试与调用记录属于 Provider 服务中心（/providers，P4 规划），当前不提供虚假测试或调用按钮。"
      />

      <div className="overview-context-bar">
        <span>当前项目：<b>{project?.name ?? '全部可见项目'}</b></span>
        <span>凭据条数：<b>{error ? '—' : credentials.length}</b></span>
        <span className="muted">仅管理员可访问；密码/密钥永不在前端或日志中展开。</span>
      </div>

      <PanelCard
        title="凭据引用列表"
        hint={<Tag>GET /api/v1/credentials</Tag>}
        extra={<Link to="/providers/configuration">Provider 配置（PLANNED）</Link>}
      >
        {error ? (
          <PageError title="凭据列表加载失败" message={error} onRetry={() => void load()} />
        ) : loading && credentials.length === 0 ? (
          <PageLoading label="正在读取凭据引用列表…" />
        ) : credentials.length > 0 ? (
          <Table rowKey="id" size="small" pagination={{ pageSize: 8 }} columns={columns} dataSource={credentials} />
        ) : (
          <div className="page-state-empty">
            <p>当前范围暂无凭据引用记录（真实接口返回空列表）。</p>
            <span className="muted">未显示任何虚构凭据或示例密钥。</span>
          </div>
        )}
      </PanelCard>

      <PanelCard title="边界说明" hint={<Tag>P2 只读整合</Tag>}>
        <ul className="p2-list">
          <li>不在页面、日志、错误信息或调试输出中暴露完整密钥、访问令牌或未脱敏引用值。</li>
          <li>创建/轮换凭据、Provider 调用、模型绑定与连接测试：后续阶段（P4）规划，当前无可用写操作。</li>
          <li>非管理员即使直接请求后端接口也会由既有 RBAC 拒绝；前端路由守卫同时拦截管理员专属页面。</li>
        </ul>
      </PanelCard>
    </div>
  )
}