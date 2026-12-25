import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Empty,
  Input,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { ApiOutlined, AuditOutlined, CloudServerOutlined, ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { ApiError, errorMessage } from '../services/http'
import {
  getDeveloperCenterOverview,
  getDeveloperEndpoint,
  listDeveloperAudit,
  listDeveloperCalls,
  listDeveloperEndpoints,
  type AuditRow,
  type CallRow,
  type CenterOverview,
  type EndpointDetail,
  type EndpointRow,
} from '../services/developerCenter'

const AUTH_TEXT: Record<string, string> = {
  superuser: '超级管理员',
  admin: '管理员',
  user: '登录用户',
  device_token: '设备令牌',
  public: '公开',
  unknown: '未确定',
}

const AUTH_COLOR: Record<string, string> = {
  superuser: 'red',
  admin: 'volcano',
  user: 'blue',
  device_token: 'purple',
  public: 'green',
  unknown: 'default',
}

const MODULE_TEXT: Record<string, string> = {
  providers: 'AI Provider 接入',
  tools: '工具管理',
  workflows: '工作流',
  monitoring: '实时监控',
  security_center: '安全防护中心',
  network_services: '网络与服务中心',
  system_config: '系统配置（只读视图，不含 .env 编辑）',
  automation_tests: '自动化测试',
  runtime_diagnostics: '运行诊断',
  deploy_management: '部署管理（migration verify/upgrade + 白名单重启）',
  external_projects: '外部项目（UDA-Manager 等）',
}

const RISK_COLOR: Record<string, string> = { high: 'red', medium: 'orange', low: 'default' }

function fmt(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (input: number) => String(input).padStart(2, '0')
  return (
    `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ` +
    `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())} UTC`
  )
}

export default function DeveloperCenterPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)
  const [overview, setOverview] = useState<CenterOverview | null>(null)
  const [loading, setLoading] = useState(false)
  const [forbidden, setForbidden] = useState(false)

  const [endpoints, setEndpoints] = useState<EndpointRow[]>([])
  const [endpointTotal, setEndpointTotal] = useState(0)
  const [endpointLoading, setEndpointLoading] = useState(false)
  const [methodFilter, setMethodFilter] = useState<string | undefined>()
  const [statusFilter, setStatusFilter] = useState<string | undefined>('active')
  const [authFilter, setAuthFilter] = useState<string | undefined>()
  const [keyword, setKeyword] = useState('')
  const [detail, setDetail] = useState<EndpointDetail | null>(null)
  const [detailOpen, setDetailOpen] = useState(false)

  const [calls, setCalls] = useState<CallRow[]>([])
  const [callTotal, setCallTotal] = useState(0)
  const [callLoading, setCallLoading] = useState(false)
  const [onlyErrors, setOnlyErrors] = useState(false)

  const [audits, setAudits] = useState<AuditRow[]>([])
  const [auditTotal, setAuditTotal] = useState(0)
  const [auditLoading, setAuditLoading] = useState(false)

  const loadOverview = useCallback(async () => {
    if (!admin) return
    setLoading(true)
    try {
      const data = await getDeveloperCenterOverview()
      setOverview(data)
      setForbidden(false)
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setForbidden(true)
      } else {
        message.error(errorMessage(err))
      }
    } finally {
      setLoading(false)
    }
  }, [admin, message])

  const loadEndpoints = useCallback(async () => {
    if (!admin) return
    setEndpointLoading(true)
    try {
      const data = await listDeveloperEndpoints({
        method: methodFilter,
        status: statusFilter,
        authKind: authFilter,
        q: keyword || undefined,
        limit: 100,
      })
      setEndpoints(data.items)
      setEndpointTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setEndpointLoading(false)
    }
  }, [admin, authFilter, keyword, message, methodFilter, statusFilter])

  const loadCalls = useCallback(async () => {
    if (!admin) return
    setCallLoading(true)
    try {
      const data = await listDeveloperCalls({ onlyErrors, limit: 50 })
      setCalls(data.items)
      setCallTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setCallLoading(false)
    }
  }, [admin, message, onlyErrors])

  const loadAudits = useCallback(async () => {
    if (!admin) return
    setAuditLoading(true)
    try {
      const data = await listDeveloperAudit({ limit: 50 })
      setAudits(data.items)
      setAuditTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setAuditLoading(false)
    }
  }, [admin, message])

  useEffect(() => {
    void loadOverview()
  }, [loadOverview])

  useEffect(() => {
    void loadEndpoints()
  }, [loadEndpoints])

  useEffect(() => {
    void loadCalls()
  }, [loadCalls])

  useEffect(() => {
    void loadAudits()
  }, [loadAudits])

  const openDetail = async (row: EndpointRow) => {
    try {
      const data = await getDeveloperEndpoint(row.endpoint_identity)
      setDetail(data)
      setDetailOpen(true)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  if (!admin) {
    return (
      <div>
        <PageHeader title="开发管理中心" subtitle="Developer & Operations Control Center" />
        <Alert
          type="warning"
          showIcon
          message="当前账号没有控制中心权限"
          description="控制中心只对中国管理员/超级管理员开放；观察者与普通测试用户只能使用各自业务页面。"
        />
      </div>
    )
  }

  if (forbidden) {
    return (
      <div>
        <PageHeader title="开发管理中心" subtitle="Developer & Operations Control Center" />
        <Alert type="error" showIcon message="后端返回 403：当前账号不是管理员" />
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title="开发管理中心"
        subtitle="Developer & Operations Control Center · P1 只读阶段"
        extra={
          <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void loadOverview()}>
            刷新
          </Button>
        }
      />

      <Alert
       
        type="info"
        showIcon
        message="P1 只读阶段：所有数字都来自数据库真实记录"
        description={
          <Space direction="vertical" size={2}>
            <span>已实现：端点快照 / 调用观测 / 管理审计（只读展示）。</span>
            <span>
              未实现（不提供按钮，避免假操作）：
              {(overview?.capabilities.not_implemented ?? []).map((key) => MODULE_TEXT[key] ?? key).join('、')}
            </span>
            <span>数据更新时间：{fmt(overview?.registry.last_snapshot_at ?? null)}</span>
          </Space>
        }
      />

      <Row gutter={16}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="方法级 API 端点"
              value={overview?.registry.endpoint_total ?? 0}
              prefix={<ApiOutlined />}
              suffix="条"
            />
            <Typography.Text type="secondary">唯一路径 {overview?.registry.unique_paths ?? 0} 条</Typography.Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="24 小时请求"
              value={overview?.calls.recent_24h ?? 0}
              prefix={<CloudServerOutlined />}
              suffix="次"
            />
            <Typography.Text type="secondary">
              错误 {overview?.calls.errors_24h ?? 0} 次 · 平均 {(overview?.calls.avg_duration_ms_24h ?? 0).toFixed(1)} ms
            </Typography.Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="24 小时审计"
              value={overview?.audit.recent_24h ?? 0}
              prefix={<AuditOutlined />}
              suffix="条"
            />
            <Typography.Text type="secondary">累计 {overview?.audit.total ?? 0} 条</Typography.Text>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic title="失效端点" value={overview?.registry.removed_total ?? 0} suffix="条" />
            <Typography.Text type="secondary">
              写入失败：调用 {overview?.observability.call_write_failures ?? 0} / 审计{' '}
              {overview?.observability.audit_write_failures ?? 0}
            </Typography.Text>
          </Card>
        </Col>
      </Row>

      <Tabs
        defaultActiveKey="overview"
        items={[
          {
            key: 'overview',
            label: '总览',
            children: (
              <Row gutter={16}>
                <Col xs={24} lg={12}>
                  <PanelCard title="按权限分类">
                    {(overview?.registry.by_auth ? Object.entries(overview.registry.by_auth) : []).map(([key, count]) => (
                      <Tag key={key} color={AUTH_COLOR[key] ?? 'default'} style={{ marginBottom: 8 }}>
                        {AUTH_TEXT[key] ?? key} · {count}
                      </Tag>
                    ))}
                    <div style={{ marginTop: 8 }}>
                      {(overview?.registry.by_method ? Object.entries(overview.registry.by_method) : []).map(([key, count]) => (
                        <Tag key={key} style={{ marginBottom: 8 }}>
                          {key} · {count}
                        </Tag>
                      ))}
                    </div>
                    <Typography.Text type="secondary">
                      未确定权限 {overview?.registry.unknown_auth ?? 0} 条（静态无法判定时不猜测）
                    </Typography.Text>
                  </PanelCard>
                </Col>
                <Col xs={24} lg={12}>
                  <PanelCard title="按模块（Top 10）">
                    <Table
                      size="small"
                      rowKey="module"
                      pagination={false}
                      dataSource={(overview?.registry.by_module ?? []).slice(0, 10)}
                      columns={[
                        { title: '模块', dataIndex: 'module', ellipsis: true },
                        { title: '端点数', dataIndex: 'count', width: 90 },
                      ]}
                    />
                  </PanelCard>
                </Col>
                <Col xs={24} lg={12}>
                  <PanelCard title="最近新增（24 小时）">
                    {(overview?.registry.recently_added ?? []).length === 0 ? (
                      <Empty description="本次启动没有新增端点" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                    ) : (
                      <Table
                        size="small"
                        rowKey="endpoint_identity"
                        pagination={false}
                        dataSource={overview?.registry.recently_added ?? []}
                        columns={[
                          { title: '端点', dataIndex: 'endpoint_identity', ellipsis: true },
                          { title: '首次发现', dataIndex: 'first_seen_at', width: 190, render: fmt },
                        ]}
                      />
                    )}
                  </PanelCard>
                </Col>
                <Col xs={24} lg={12}>
                  <PanelCard title="最近失效">
                    {(overview?.registry.recently_removed ?? []).length === 0 ? (
                      <Empty description="没有失效端点" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                    ) : (
                      <Table
                        size="small"
                        rowKey="endpoint_identity"
                        pagination={false}
                        dataSource={overview?.registry.recently_removed ?? []}
                        columns={[
                          { title: '端点', dataIndex: 'endpoint_identity', ellipsis: true },
                          { title: '标记时间', dataIndex: 'updated_at', width: 190, render: fmt },
                        ]}
                      />
                    )}
                  </PanelCard>
                </Col>
              </Row>
            ),
          },
          {
            key: 'endpoints',
            label: `接口清单（${endpointTotal}）`,
            children: (
              <PanelCard title="API Endpoint（身份 = 方法 + 规范化路径）">
                <Space wrap style={{ marginBottom: 12 }}>
                  <Select
                    allowClear
                    placeholder="方法"
                    style={{ width: 120 }}
                    value={methodFilter}
                    onChange={setMethodFilter}
                    options={['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((m) => ({ value: m, label: m }))}
                  />
                  <Select
                    allowClear
                    placeholder="状态"
                    style={{ width: 130 }}
                    value={statusFilter}
                    onChange={setStatusFilter}
                    options={[
                      { value: 'active', label: 'active' },
                      { value: 'removed', label: 'removed' },
                    ]}
                  />
                  <Select
                    allowClear
                    placeholder="权限分类"
                    style={{ width: 150 }}
                    value={authFilter}
                    onChange={setAuthFilter}
                    options={Object.entries(AUTH_TEXT).map(([value, label]) => ({ value, label }))}
                  />
                  <Input.Search
                    allowClear
                    placeholder="路径或函数名"
                    style={{ width: 220 }}
                    onSearch={setKeyword}
                  />
                </Space>
                <Table
                  size="small"
                  rowKey="endpoint_identity"
                  loading={endpointLoading}
                  dataSource={endpoints}
                  pagination={false}
                  onRow={(row) => ({ onClick: () => void openDetail(row), style: { cursor: 'pointer' } })}
                  columns={[
                    { title: '方法', dataIndex: 'method', width: 90, render: (m: string) => <Tag>{m}</Tag> },
                    { title: '路径', dataIndex: 'path', ellipsis: true },
                    { title: '函数', dataIndex: 'func_name', width: 200, ellipsis: true },
                    {
                      title: '权限',
                      dataIndex: 'auth_kind',
                      width: 110,
                      render: (kind: string) => <Tag color={AUTH_COLOR[kind] ?? 'default'}>{AUTH_TEXT[kind] ?? kind}</Tag>,
                    },
                    {
                      title: '状态',
                      dataIndex: 'status',
                      width: 90,
                      render: (status: string) => <Tag color={status === 'active' ? 'green' : 'default'}>{status}</Tag>,
                    },
                    {
                      title: '前端',
                      dataIndex: 'has_frontend_page',
                      width: 80,
                      render: (value: boolean | null) => (value === null ? '—' : value ? '有' : '无'),
                    },
                  ]}
                />
                <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
                  当前显示 {endpoints.length} / {endpointTotal} 条。注册只代表接口存在，不代表授予调用权限。
                </Typography.Paragraph>
              </PanelCard>
            ),
          },
          {
            key: 'calls',
            label: `调用记录（${callTotal}）`,
            children: (
              <PanelCard title="API 调用（只记录元数据）">
                <Space style={{ marginBottom: 12 }}>
                  <Button
                    type={onlyErrors ? 'primary' : 'default'}
                    onClick={() => setOnlyErrors((prev) => !prev)}
                  >
                    {onlyErrors ? '只看错误（已开）' : '只看错误'}
                  </Button>
                  <Button icon={<ReloadOutlined />} loading={callLoading} onClick={() => void loadCalls()}>
                    刷新
                  </Button>
                </Space>
                <Table
                  size="small"
                  rowKey="call_id"
                  loading={callLoading}
                  dataSource={calls}
                  pagination={false}
                  locale={{ emptyText: '还没有调用记录：先访问任意业务接口，再回来刷新' }}
                  columns={[
                    { title: '时间', dataIndex: 'created_at', width: 190, render: fmt },
                    { title: '方法', dataIndex: 'method', width: 80 },
                    { title: '路径', dataIndex: 'path', ellipsis: true },
                    {
                      title: '状态',
                      dataIndex: 'status_code',
                      width: 90,
                      render: (code: number) => <Tag color={code < 400 ? 'green' : 'red'}>{code}</Tag>,
                    },
                    {
                      title: '耗时',
                      dataIndex: 'duration_ms',
                      width: 100,
                      render: (ms: number) => `${ms.toFixed(1)} ms`,
                    },
                    { title: 'correlation_id', dataIndex: 'correlation_id', width: 240, ellipsis: true },
                  ]}
                />
              </PanelCard>
            ),
          },
          {
            key: 'audit',
            label: `审计记录（${auditTotal}）`,
            children: (
              <PanelCard title="管理操作审计（只追加）">
                <Table
                  size="small"
                  rowKey="audit_id"
                  loading={auditLoading}
                  dataSource={audits}
                  pagination={false}
                  locale={{ emptyText: '还没有审计记录：修改限制或账号后会自动写入' }}
                  columns={[
                    { title: '时间', dataIndex: 'created_at', width: 190, render: fmt },
                    { title: '操作人', dataIndex: 'actor_name', width: 130 },
                    { title: '动作', dataIndex: 'action', width: 150 },
                    { title: '对象', dataIndex: 'target_ref', ellipsis: true },
                    {
                      title: '风险',
                      dataIndex: 'risk',
                      width: 90,
                      render: (risk: string) => <Tag color={RISK_COLOR[risk] ?? 'default'}>{risk}</Tag>,
                    },
                    {
                      title: '结果',
                      dataIndex: 'result',
                      width: 90,
                      render: (result: string) => <Tag color={result === 'success' ? 'green' : 'red'}>{result}</Tag>,
                    },
                  ]}
                />
              </PanelCard>
            ),
          },
        ]}
      />

      <Drawer width={620} open={detailOpen} onClose={() => setDetailOpen(false)} title="Endpoint 详情">
        {detail ? (
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="身份">{detail.endpoint_identity}</Descriptions.Item>
            <Descriptions.Item label="方法">{detail.method}</Descriptions.Item>
            <Descriptions.Item label="路径">{detail.path}</Descriptions.Item>
            <Descriptions.Item label="规范化路径">{detail.normalized_path}</Descriptions.Item>
            <Descriptions.Item label="模块">{detail.module ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="文件">{detail.file_path ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="函数">{detail.func_name ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="权限">
              <Tag color={AUTH_COLOR[detail.auth_kind] ?? 'default'}>
                {AUTH_TEXT[detail.auth_kind] ?? detail.auth_kind}
              </Tag>
              来源 {detail.permission_source}
            </Descriptions.Item>
            <Descriptions.Item label="状态">{detail.status}</Descriptions.Item>
            <Descriptions.Item label="前端调用">
              {detail.has_frontend_page === null ? '未知' : detail.has_frontend_page ? '有' : '无'}
            </Descriptions.Item>
            <Descriptions.Item label="首次发现">{fmt(detail.first_seen_at)}</Descriptions.Item>
            <Descriptions.Item label="最近发现">{fmt(detail.last_seen_at)}</Descriptions.Item>
            <Descriptions.Item label="调用统计">
              累计 {detail.calls.total} 次 · 24 小时 {detail.calls.last_24h} 次
            </Descriptions.Item>
            <Descriptions.Item label="说明">{detail.note}</Descriptions.Item>
          </Descriptions>
        ) : (
          <Empty />
        )}
      </Drawer>
    </div>
  )
}
