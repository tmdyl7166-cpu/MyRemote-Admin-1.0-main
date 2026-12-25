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
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import {
  ApiOutlined,
  AuditOutlined,
  CloudServerOutlined,
  ReloadOutlined,
  SyncOutlined,
} from '@ant-design/icons'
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
  listDeveloperModules,
  scanDeveloperEndpoints,
  type AuditRow,
  type CallRow,
  type CenterOverview,
  type EndpointDetail,
  type EndpointRow,
  type ModuleRow,
} from '../services/developerCenter'
import { getPlatformCatalog, type PlatformModule } from '../services/platform'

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

const LEVEL_COLOR: Record<string, string> = {
  SUPERUSER: 'red',
  ADMIN: 'volcano',
  AUTHENTICATED: 'blue',
  DEVICE_TOKEN: 'purple',
  PUBLIC: 'green',
  UNKNOWN: 'default',
}

const LEVEL_TEXT: Record<string, string> = {
  SUPERUSER: '超级管理员',
  ADMIN: '管理员',
  AUTHENTICATED: '已认证用户',
  DEVICE_TOKEN: '设备令牌',
  PUBLIC: '公开',
  UNKNOWN: '未确定',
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

const ACTOR_TEXT: Record<string, string> = { user: '登录用户', device: '设备', anonymous: '匿名', system: '系统' }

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

function methodTags(counts: Record<string, number> | undefined) {
  return Object.entries(counts ?? {}).map(([key, count]) => (
    <Tag key={key} style={{ marginBottom: 6 }}>
      {key} · {count}
    </Tag>
  ))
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
  const [levelFilter, setLevelFilter] = useState<string | undefined>()
  const [keyword, setKeyword] = useState('')
  const [detail, setDetail] = useState<EndpointDetail | null>(null)
  const [detailOpen, setDetailOpen] = useState(false)

  const [modules, setModules] = useState<ModuleRow[]>([])
  const [moduleLoading, setModuleLoading] = useState(false)

  const [calls, setCalls] = useState<CallRow[]>([])
  const [callTotal, setCallTotal] = useState(0)
  const [callLoading, setCallLoading] = useState(false)
  const [onlyErrors, setOnlyErrors] = useState(false)
  const [routeClass, setRouteClass] = useState<string>('api')

  const [audits, setAudits] = useState<AuditRow[]>([])
  const [auditTotal, setAuditTotal] = useState(0)
  const [auditLoading, setAuditLoading] = useState(false)

  const [architecture, setArchitecture] = useState<PlatformModule[]>([])
  const [architectureLoading, setArchitectureLoading] = useState(false)
  const [architectureError, setArchitectureError] = useState<string | null>(null)

  const [scanning, setScanning] = useState(false)
  const [lastScan, setLastScan] = useState<string | null>(null)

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
        permissionLevel: levelFilter,
        q: keyword || undefined,
        limit: 200,
      })
      setEndpoints(data.items)
      setEndpointTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setEndpointLoading(false)
    }
  }, [admin, keyword, levelFilter, message, methodFilter, statusFilter])

  const loadModules = useCallback(async () => {
    if (!admin) return
    setModuleLoading(true)
    try {
      const data = await listDeveloperModules(false)
      setModules(data.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setModuleLoading(false)
    }
  }, [admin, message])

  const loadCalls = useCallback(async () => {
    if (!admin) return
    setCallLoading(true)
    try {
      const data = await listDeveloperCalls({
        onlyErrors,
        routeClass: routeClass === 'all' ? undefined : routeClass,
        limit: 50,
      })
      setCalls(data.items)
      setCallTotal(data.total)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setCallLoading(false)
    }
  }, [admin, message, onlyErrors, routeClass])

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
    void loadModules()
  }, [loadModules])

  useEffect(() => {
    void loadCalls()
  }, [loadCalls])

  useEffect(() => {
    void loadAudits()
  }, [loadAudits])

  const loadArchitecture = useCallback(async () => {
    if (!admin) return
    setArchitectureLoading(true)
    try {
      const data = await getPlatformCatalog()
      setArchitecture(data.modules.filter((item) => item.workspace === 'yeling'))
      setArchitectureError(null)
    } catch (err) {
      setArchitectureError(errorMessage(err))
    } finally {
      setArchitectureLoading(false)
    }
  }, [admin])

  useEffect(() => {
    void loadArchitecture()
  }, [loadArchitecture])

  const openDetail = async (row: EndpointRow) => {
    try {
      const data = await getDeveloperEndpoint(row.endpoint_identity)
      setDetail(data)
      setDetailOpen(true)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const handleScan = async () => {
    setScanning(true)
    try {
      const result = await scanDeveloperEndpoints()
      setLastScan(
        `扫描完成：发现 ${result.discovered ?? 0} 条（唯一 identity ${result.unique_identities ?? 0} / 路径 ${
          result.unique_paths ?? 0
        }），新增 ${result.inserted ?? 0}，失效 ${result.removed ?? 0}，耗时 ${(
          result.duration_ms ?? 0
        ).toFixed(1)} ms`,
      )
      message.success('扫描已写入数据库')
      await Promise.all([loadOverview(), loadEndpoints(), loadModules()])
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setScanning(false)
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
          description="控制中心只对管理员/超级管理员开放；观察者与普通测试用户只能使用各自业务页面。"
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
        subtitle="Developer & Operations Control Center · 第一阶段（基础设施 + 真实数据）"
        extra={
          <Space>
            <Popconfirm
              title="重新扫描后端路由？"
              description="只重新发现路由并写快照，不执行任何业务动作；扫描期间其他扫描会被拒绝。"
              okText="开始扫描"
              cancelText="取消"
              onConfirm={() => void handleScan()}
            >
              <Button icon={<SyncOutlined spin={scanning} />} loading={scanning}>
                重新扫描
              </Button>
            </Popconfirm>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void loadOverview()}>
              刷新
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        message="所有数字都来自数据库真实记录；没有数据源的能力不显示"
        description={
          <Space direction="vertical" size={2}>
            <span>
              已实现：端点快照 / 请求观测 / 管理审计 / 手动重新扫描（只写快照）。
              未实现（不提供按钮，避免假操作）：
              {(overview?.capabilities.not_implemented ?? []).map((key) => MODULE_TEXT[key] ?? key).join('、')}
            </span>
            <span>
              快照时间：{fmt(overview?.registry.last_snapshot_at ?? null)} · 请求匹配索引：
              {overview?.registry.request_index_size ?? 0} 条
              {overview?.registry.scan_running ? ' · 正在扫描' : ''}
            </span>
            {lastScan ? <span>{lastScan}</span> : null}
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
            <Typography.Text type="secondary">
              唯一路径 {overview?.registry.unique_paths ?? 0} 条 · 模块 {overview?.registry.module_total ?? 0} 个
            </Typography.Text>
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
            <Statistic title="失效端点" value={overview?.registry.inactive_total ?? 0} suffix="条" />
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
                  <PanelCard title="按权限等级">
                    {Object.entries(overview?.registry.by_permission_level ?? {}).map(([key, count]) => (
                      <Tag key={key} color={LEVEL_COLOR[key] ?? 'default'} style={{ marginBottom: 8 }}>
                        {LEVEL_TEXT[key] ?? key} · {count}
                      </Tag>
                    ))}
                    <div style={{ marginTop: 8 }}>{methodTags(overview?.registry.by_method)}</div>
                    <Typography.Text type="secondary">
                      未确定权限 {overview?.registry.unknown_auth ?? 0} 条（静态无法判定时不猜测，标 UNKNOWN）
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
                  <PanelCard title="调用口径">
                    <Descriptions column={1} size="small">
                      <Descriptions.Item label="统计范围">{overview?.calls.note ?? '—'}</Descriptions.Item>
                      <Descriptions.Item label="慢请求（≥1000ms）">
                        {overview?.calls.slow_24h ?? 0} 次
                      </Descriptions.Item>
                      <Descriptions.Item label="被健康检查占用">{overview?.calls.health_24h ?? 0} 次</Descriptions.Item>
                      <Descriptions.Item label="已关联到端点">
                        {overview?.calls.linked_to_endpoint_24h ?? 0} 次
                      </Descriptions.Item>
                      <Descriptions.Item label="按调用方">
                        {Object.entries(overview?.calls.by_actor_type ?? {}).map(([key, count]) => (
                          <Tag key={key}>
                            {ACTOR_TEXT[key] ?? key} · {count}
                          </Tag>
                        ))}
                      </Descriptions.Item>
                    </Descriptions>
                  </PanelCard>
                </Col>
                <Col xs={24} lg={12}>
                  <PanelCard title="最近管理操作">
                    {(overview?.audit.last ?? []).length === 0 ? (
                      <Empty description="还没有审计记录" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                    ) : (
                      <Table
                        size="small"
                        rowKey="audit_id"
                        pagination={false}
                        dataSource={overview?.audit.last ?? []}
                        columns={[
                          { title: '时间', dataIndex: 'created_at', width: 190, render: fmt },
                          { title: '操作人', dataIndex: 'actor_name', width: 120 },
                          { title: '动作', dataIndex: 'action', ellipsis: true },
                          {
                            title: '结果',
                            dataIndex: 'result',
                            width: 90,
                            render: (value: string) => (
                              <Tag color={value === 'success' ? 'green' : 'red'}>{value}</Tag>
                            ),
                          },
                        ]}
                      />
                    )}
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
                    placeholder="权限等级"
                    style={{ width: 160 }}
                    value={levelFilter}
                    onChange={setLevelFilter}
                    options={Object.entries(LEVEL_TEXT).map(([value, label]) => ({ value, label }))}
                  />
                  <Input.Search allowClear placeholder="路径或函数名" style={{ width: 220 }} onSearch={setKeyword} />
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
                    { title: '函数', dataIndex: 'func_name', width: 190, ellipsis: true },
                    {
                      title: '权限等级',
                      dataIndex: 'permission_level',
                      width: 130,
                      render: (level: string) => (
                        <Tag color={LEVEL_COLOR[level] ?? 'default'}>{LEVEL_TEXT[level] ?? level}</Tag>
                      ),
                    },
                    {
                      title: '认证类型',
                      dataIndex: 'auth_type',
                      width: 120,
                      render: (value: string | null) => <Tag>{value ?? '—'}</Tag>,
                    },
                    {
                      title: '状态',
                      dataIndex: 'is_active',
                      width: 100,
                      render: (active: boolean) => (
                        <Tag color={active ? 'green' : 'default'}>{active ? 'active' : 'removed'}</Tag>
                      ),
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
                  当前显示 {endpoints.length} / {endpointTotal} 条。注册只代表接口存在与元数据，不代表授予调用权限。
                </Typography.Paragraph>
              </PanelCard>
            ),
          },
          {
            key: 'modules',
            label: `模块统计（${modules.length}）`,
            children: (
              <PanelCard title="按模块聚合（同一模块不同方法分别计数）">
                <Table
                  size="small"
                  rowKey="module"
                  loading={moduleLoading}
                  dataSource={modules}
                  pagination={false}
                  columns={[
                    { title: '模块', dataIndex: 'module', ellipsis: true },
                    { title: '端点', dataIndex: 'endpoint_total', width: 90 },
                    { title: '唯一路径', dataIndex: 'unique_paths', width: 100 },
                    {
                      title: '按方法',
                      dataIndex: 'by_method',
                      width: 260,
                      render: (counts: Record<string, number>) => methodTags(counts),
                    },
                    {
                      title: '按权限等级',
                      dataIndex: 'by_permission_level',
                      render: (counts: Record<string, number>) =>
                        Object.entries(counts).map(([key, count]) => (
                          <Tag key={key} color={LEVEL_COLOR[key] ?? 'default'}>
                            {LEVEL_TEXT[key] ?? key} · {count}
                          </Tag>
                        )),
                    },
                  ]}
                />
              </PanelCard>
            ),
          },
          {
            key: 'calls',
            label: `调用记录（${callTotal}）`,
            children: (
              <PanelCard title="API 调用（只记录元数据，不记录请求体与凭据）">
                <Space wrap style={{ marginBottom: 12 }}>
                  <Segmented
                    value={routeClass}
                    onChange={(value) => setRouteClass(String(value))}
                    options={[
                      { value: 'api', label: '业务接口' },
                      { value: 'health', label: '健康检查' },
                      { value: 'static', label: '静态资源' },
                      { value: 'all', label: '全部' },
                    ]}
                  />
                  <Button type={onlyErrors ? 'primary' : 'default'} onClick={() => setOnlyErrors((prev) => !prev)}>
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
                    { title: '时间', dataIndex: 'created_at', width: 185, render: fmt },
                    { title: '方法', dataIndex: 'method', width: 80 },
                    {
                      title: '路径',
                      dataIndex: 'path',
                      ellipsis: true,
                      render: (path: string, row: CallRow) => (
                        <Tooltip title={row.endpoint_identity ?? '未匹配到已注册端点'}>
                          <span>{path}</span>
                        </Tooltip>
                      ),
                    },
                    {
                      title: '状态',
                      dataIndex: 'status_code',
                      width: 80,
                      render: (code: number) => <Tag color={code < 400 ? 'green' : 'red'}>{code}</Tag>,
                    },
                    {
                      title: '耗时',
                      dataIndex: 'duration_ms',
                      width: 95,
                      render: (ms: number) => `${ms.toFixed(1)} ms`,
                    },
                    {
                      title: '调用方',
                      dataIndex: 'actor_type',
                      width: 95,
                      render: (value: string | null) => <Tag>{ACTOR_TEXT[value ?? 'anonymous'] ?? value}</Tag>,
                    },
                    {
                      title: '类型',
                      dataIndex: 'route_class',
                      width: 90,
                      render: (value: string | null) => <Tag>{value ?? 'other'}</Tag>,
                    },
                    { title: 'correlation_id', dataIndex: 'correlation_id', width: 220, ellipsis: true },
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
                  locale={{ emptyText: '还没有审计记录：修改限制、账号或启停工具后会自动写入' }}
                  columns={[
                    { title: '时间', dataIndex: 'created_at', width: 185, render: fmt },
                    { title: '操作人', dataIndex: 'actor_name', width: 120 },
                    {
                      title: '类型',
                      dataIndex: 'actor_type',
                      width: 90,
                      render: (value: string) => <Tag>{ACTOR_TEXT[value] ?? value}</Tag>,
                    },
                    { title: '动作', dataIndex: 'action', width: 170 },
                    { title: '对象', dataIndex: 'target_ref', ellipsis: true },
                    {
                      title: '风险',
                      dataIndex: 'risk',
                      width: 85,
                      render: (risk: string) => <Tag color={RISK_COLOR[risk] ?? 'default'}>{risk}</Tag>,
                    },
                    {
                      title: '结果',
                      dataIndex: 'result',
                      width: 85,
                      render: (result: string) => <Tag color={result === 'success' ? 'green' : 'red'}>{result}</Tag>,
                    },
                    { title: '来源 IP', dataIndex: 'source_ip', width: 130, render: (v: string | null) => v ?? '—' },
                  ]}
                />
              </PanelCard>
            ),
          },
          {
            key: 'architecture',
            label: '控制中心架构',
            children: (
              <div>
                <Alert
                  type="info"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="这里是同一个后台的内部功能架构，不是新后台"
                  description="API 管理、工具管理、工作流、监控、部署管理、通用项目情报与安全测试能力、预先授权自动批准策略都挂在本控制中心下，共用同一套权限、审计与请求观测。状态与接口/表核对数字由后端现场核对得出，页面不补数字。"
                  action={
                    <Button size="small" loading={architectureLoading} onClick={() => void loadArchitecture()}>
                      刷新
                    </Button>
                  }
                />
                {architectureError && (
                  <Alert type="error" showIcon message="控制中心架构读取失败" description={architectureError} style={{ marginBottom: 12 }} />
                )}
                <Table<PlatformModule>
                  size="small"
                  rowKey="key"
                  loading={architectureLoading}
                  dataSource={architecture}
                  pagination={false}
                  locale={{ emptyText: '没有读取到控制中心下的模块声明' }}
                  expandable={{
                    expandedRowRender: (row) => (
                      <div style={{ lineHeight: 1.85 }}>
                        <div>
                          <Typography.Text strong>能做</Typography.Text>：{row.can_do.join('；') || '—'}
                        </div>
                        <div>
                          <Typography.Text strong>做不到</Typography.Text>：{row.cannot_do.join('；') || '—'}
                        </div>
                        <div>
                          <Typography.Text strong>如何产生</Typography.Text>：{row.how_to_produce.join('；') || '—'}
                        </div>
                        <div>
                          <Typography.Text strong>如何使用</Typography.Text>：{row.how_to_use.join('；') || '—'}
                        </div>
                        <div>
                          <Typography.Text strong>页面</Typography.Text>：{row.pages.join('、') || '—'}
                        </div>
                      </div>
                    ),
                  }}
                  columns={[
                    { title: '分组', dataIndex: 'group', width: 110 },
                    { title: '模块', dataIndex: 'title', width: 220 },
                    { title: '职责', dataIndex: 'purpose', ellipsis: true },
                    {
                      title: '接口',
                      key: 'endpoints',
                      width: 90,
                      render: (_: unknown, row: PlatformModule) =>
                        `${row.counts.endpoints_registered}/${row.counts.endpoints_declared}`,
                    },
                    {
                      title: '表',
                      key: 'tables',
                      width: 90,
                      render: (_: unknown, row: PlatformModule) =>
                        `${row.counts.tables_present}/${row.counts.tables_declared}`,
                    },
                    {
                      title: '核对状态',
                      dataIndex: 'status_label',
                      width: 150,
                      render: (label: string, row: PlatformModule) => (
                        <Tag color={row.status === 'VERIFIED' ? 'green' : row.status === 'PARTIAL_VERIFIED' ? 'blue' : row.status === 'CLAIM_UNVERIFIED' ? 'red' : 'default'}>
                          {label}
                        </Tag>
                      ),
                    },
                  ]}
                />
              </div>
            ),
          },
        ]}
      />

      <Drawer width={640} open={detailOpen} onClose={() => setDetailOpen(false)} title="Endpoint 详情">
        {detail ? (
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="身份">{detail.endpoint_identity}</Descriptions.Item>
            <Descriptions.Item label="方法">{detail.method}</Descriptions.Item>
            <Descriptions.Item label="路径">{detail.path}</Descriptions.Item>
            <Descriptions.Item label="规范化路径">{detail.normalized_path}</Descriptions.Item>
            <Descriptions.Item label="模块">{detail.module ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="文件">{detail.file_path ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="函数">{detail.func_name ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="权限等级">
              <Tag color={LEVEL_COLOR[detail.permission_level] ?? 'default'}>
                {LEVEL_TEXT[detail.permission_level] ?? detail.permission_level}
              </Tag>
              认证类型 {detail.auth_type ?? '—'} · 来源 {detail.permission_source}
            </Descriptions.Item>
            <Descriptions.Item label="发现来源">{detail.discovery_source ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <Tag color={detail.is_active ? 'green' : 'default'}>{detail.is_active ? 'active' : 'removed'}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="前端调用">
              {detail.has_frontend_page === null ? '未知' : detail.has_frontend_page ? '有' : '无'}
            </Descriptions.Item>
            <Descriptions.Item label="首次发现">{fmt(detail.first_seen_at)}</Descriptions.Item>
            <Descriptions.Item label="最近发现">{fmt(detail.last_seen_at)}</Descriptions.Item>
            <Descriptions.Item label="调用统计">
              累计 {detail.calls.total} 次 · 24 小时 {detail.calls.last_24h} 次 · 失败 {detail.calls.errors} 次 · 平均{' '}
              {detail.calls.avg_duration_ms} ms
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
