import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Alert,
  Badge,
  Button,
  Descriptions,
  Drawer,
  Empty,
  Space,
  Spin,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import {
  ApiOutlined,
  AppstoreOutlined,
  CheckCircleOutlined,
  DatabaseOutlined,
  ExclamationCircleOutlined,
  EyeOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import {
  getPlatformCatalog,
  type EffectiveStatus,
  type EndpointCheck,
  type PlatformCatalog,
  type PlatformModule,
  type TableCheck,
  type WorkspaceKey,
} from '../services/platform'
import { errorMessage } from '../services/http'

const STATUS_TAG: Record<EffectiveStatus, { text: string; color: string }> = {
  VERIFIED: { text: '已实现 · 已核对', color: 'green' },
  PARTIAL_VERIFIED: { text: '部分实现 · 已核对', color: 'gold' },
  CLAIM_UNVERIFIED: { text: '声明未通过核对', color: 'red' },
  PLANNED: { text: '未实现 · 仅预留', color: 'default' },
  PLANNED_EMPTY: { text: '未实现 · 纯占位', color: 'default' },
}

const DECLARED_TEXT: Record<string, string> = {
  IMPLEMENTED: '已实现',
  PARTIAL: '部分实现',
  INTERFACE_ONLY: '仅接口',
  PLANNED: '未实现（预留）',
}

const WORKSPACE_COLOR: Record<WorkspaceKey, string> = {
  yeling: 'geekblue',
  redteam: 'volcano',
  blueteam: 'cyan',
  observer: 'purple',
}

function StatusTagFor({ status }: { status: EffectiveStatus }) {
  const meta = STATUS_TAG[status] ?? { text: status, color: 'default' }
  return <Tag color={meta.color}>{meta.text}</Tag>
}

const endpointColumns = [
  {
    title: '方法',
    dataIndex: 'method',
    width: 70,
    render: (value: string) => <span className="mono">{value}</span>,
  },
  {
    title: '路径',
    dataIndex: 'path',
    render: (value: string) => <span className="mono" style={{ fontSize: 12 }}>{value}</span>,
  },
  {
    title: '注册状态',
    dataIndex: 'registered',
    width: 100,
    render: (value: boolean) =>
      value ? <Tag color="green">已注册</Tag> : <Tag color="red">未注册</Tag>,
  },
  {
    title: '权限等级',
    dataIndex: 'permission_level',
    width: 130,
    render: (value: string | null) => (value ? <Tag>{value}</Tag> : <span className="muted">—</span>),
  },
  {
    title: '处理函数',
    dataIndex: 'func_name',
    width: 170,
    render: (value: string | null) => <span className="mono" style={{ fontSize: 12 }}>{value ?? '—'}</span>,
  },
]

const tableColumns = [
  { title: '表名', dataIndex: 'name', render: (value: string) => <span className="mono" style={{ fontSize: 12 }}>{value}</span> },
  {
    title: '是否存在',
    dataIndex: 'exists',
    width: 100,
    render: (value: boolean) => (value ? <Tag color="green">存在</Tag> : <Tag color="red">不存在</Tag>),
  },
  {
    title: '真实行数',
    dataIndex: 'rows',
    width: 100,
    render: (value: number | null | undefined) =>
      value === null || value === undefined ? <span className="muted">—</span> : <b>{value}</b>,
  },
]

function Bullets({ items, emptyText }: { items: string[]; emptyText: string }) {
  if (!items.length) return <div className="muted">{emptyText}</div>
  return (
    <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
      {items.map((item) => (
        <li key={item} style={{ marginBottom: 4, lineHeight: 1.6 }}>
          {item}
        </li>
      ))}
    </ul>
  )
}

export default function PlatformHubPage() {
  const navigate = useNavigate()
  const [catalog, setCatalog] = useState<PlatformCatalog | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceKey>('yeling')
  const [selected, setSelected] = useState<PlatformModule | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await getPlatformCatalog()
      setCatalog(data)
      setError(null)
      setActiveWorkspace((prev) => (data.viewer_workspaces.includes(prev) ? prev : data.viewer_workspaces[0] ?? 'yeling'))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const visibleModules = useMemo(
    () => (catalog ? catalog.modules.filter((m) => m.workspace === activeWorkspace) : []),
    [catalog, activeWorkspace],
  )

  // 每个工作台各自分组：Tabs 会同时持有多个面板，不能共用"当前激活工作台"的过滤结果
  const groupedByWorkspace = useMemo(() => {
    const result = new Map<WorkspaceKey, Array<[string, PlatformModule[]]>>()
    if (!catalog) return result
    catalog.workspaces.forEach((ws) => {
      const groups = new Map<string, PlatformModule[]>()
      catalog.modules
        .filter((module) => module.workspace === ws.key)
        .forEach((module) => {
          const list = groups.get(module.group) ?? []
          list.push(module)
          groups.set(module.group, list)
        })
      result.set(ws.key, Array.from(groups.entries()))
    })
    return result
  }, [catalog])

  const summary = catalog?.summary
  const statusCounts = summary?.status_counts ?? {}

  const header = (
    <PageHeader
      title="平台结构总览"
      subtitle="四身份 · 三业务工作台 · 一个全局管理中心：每个模块该有什么、现在真实有什么"
      extra={
        <Space wrap>
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            重新核对
          </Button>
          <Button type="primary" icon={<ApiOutlined />} onClick={() => navigate('/platform/api-matrix')}>
            统一 API 表
          </Button>
        </Space>
      }
    />
  )

  return (
    <div className="page-wrap">
      {header}

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="这一页显示的是“结构 + 现场核对结果”，不是完成度评级"
        description={
          <div style={{ lineHeight: 1.7 }}>
            模块清单来自后端平台目录的声明；<b>接口是否真的注册</b>取自 <span className="mono">api_endpoints</span> 快照，
            <b>表是否真的存在、有多少行</b>现场查 <span className="mono">sqlite_master</span>。声明与核对不一致时只降级、不升格：
            显示“声明未通过核对”，不会显示成已完成。点开任意模块可以看清它现在能不能用、缺什么、数据该怎么产生、页面该怎么用。
          </div>
        }
      />

      {catalog && catalog.viewer_note && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message={catalog.viewer_note}
        />
      )}

      {error && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="平台目录加载失败"
          description={
            <Space direction="vertical" size={4}>
              <span>{error}</span>
              <span className="muted">后端 /api/v1/platform/catalog 不可用时会显示这里，页面不会用示例数据填充。</span>
            </Space>
          }
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      {loading && !catalog ? (
        <div style={{ padding: 40, textAlign: 'center' }}>
          <Spin /> <span className="muted">正在从后端读取平台结构与真实核对结果…</span>
        </div>
      ) : null}

      {summary && (
        <div className="stat-grid" style={{ marginBottom: 12 }}>
          <StatCard
            title="模块总数"
            value={summary.module_total}
            icon={<AppstoreOutlined />}
            color="#2563eb"
            foot={`声明接口 ${summary.endpoints_declared} 条 · 声明表 ${summary.tables_declared} 张`}
          />
          <StatCard
            title="已实现 · 已核对"
            value={statusCounts.VERIFIED ?? 0}
            icon={<CheckCircleOutlined />}
            color="#16a34a"
            foot="接口与表全部核对通过"
          />
          <StatCard
            title="部分实现 · 已核对"
            value={statusCounts.PARTIAL_VERIFIED ?? 0}
            icon={<ThunderboltOutlined />}
            color="#d97706"
            foot="声明的接口与表都在，但业务未闭环"
          />
          <StatCard
            title="未实现 · 仅预留"
            value={(statusCounts.PLANNED ?? 0) + (statusCounts.PLANNED_EMPTY ?? 0)}
            icon={<ExclamationCircleOutlined />}
            color="#64748b"
            foot="蓝方 15 个模块目前全部在此列"
          />
          <StatCard
            title="声明接口已注册"
            value={`${summary.endpoints_registered}/${summary.endpoints_declared}`}
            icon={<ApiOutlined />}
            color="#7c3aed"
            foot={`真实注册端点 ${catalog?.registry.active_endpoints ?? 0} 条（含未在目录声明的）`}
          />
          <StatCard
            title="声明表已存在"
            value={`${summary.tables_present}/${summary.tables_declared}`}
            icon={<DatabaseOutlined />}
            color="#0891b2"
            foot="不存在的表代表相关数据现在无法产生"
          />
        </div>
      )}

      {catalog && (
        <PanelCard title="四个身份与工作台" hint="谁看哪个工作台、数据边界是什么">
          <div className="card-grid">
            {catalog.workspaces.map((ws) => (
              <div
                key={ws.key}
                style={{
                  border: '1px solid #e5e7eb',
                  borderRadius: 8,
                  padding: 12,
                  background: ws.visible ? '#fff' : '#f8fafc',
                }}
              >
                <Space size={6} wrap>
                  <Tag color={WORKSPACE_COLOR[ws.key]}>{ws.key}</Tag>
                  <b>{ws.title}</b>
                  {!ws.visible && <Tag>当前身份不可见</Tag>}
                </Space>
                <div className="muted" style={{ marginTop: 6, lineHeight: 1.6 }}>{ws.subtitle}</div>
                <div style={{ marginTop: 8, fontSize: 12 }}>
                  <Space size={10} wrap>
                    <span>账号 <span className="mono">{ws.account}</span></span>
                    <span>模块 <b>{ws.module_total}</b></span>
                    <span>已核对 <b>{ws.verified_total}</b></span>
                    <span>预留 <b>{ws.planned_total}</b></span>
                  </Space>
                </div>
              </div>
            ))}
          </div>
        </PanelCard>
      )}

      {catalog && (
        <div style={{ marginTop: 16 }}>
          <Tabs
            type="card"
            activeKey={activeWorkspace}
            onChange={(key) => setActiveWorkspace(key as WorkspaceKey)}
            items={catalog.workspaces
              .filter((ws) => ws.visible)
              .map((ws) => ({
                key: ws.key,
                label: (
                  <Space size={6}>
                    <span>{ws.title}</span>
                    <Badge count={ws.module_total} size="small" color="#2563eb" showZero />
                  </Space>
                ),
                children: (
                  <div>
                    <div className="muted" style={{ marginBottom: 12 }}>
                      {ws.subtitle} · 该工作台共 {ws.module_total} 个模块，其中 {ws.planned_total} 个目前只是预留页面。
                    </div>
                    {(() => {
                      const grouped = groupedByWorkspace.get(ws.key) ?? []
                      if (!grouped.length) {
                        return <Empty description="当前身份在该工作台没有可见模块" />
                      }
                      return grouped.map(([group, modules]) => (
                        <div key={group} style={{ marginBottom: 20 }}>
                          <Typography.Title level={5} style={{ margin: '0 0 10px' }}>
                            {group}
                            <span className="muted" style={{ fontWeight: 400, fontSize: 12, marginLeft: 8 }}>
                              {modules.length} 个模块
                            </span>
                          </Typography.Title>
                          <div className="card-grid">
                            {modules.map((module) => (
                              <div
                                key={module.key}
                                data-module={module.key}
                                style={{
                                  border: '1px solid #e5e7eb',
                                  borderRadius: 8,
                                  padding: 12,
                                  background: '#fff',
                                  display: 'flex',
                                  flexDirection: 'column',
                                  gap: 6,
                                }}
                              >
                                <Space size={6} wrap>
                                  <b>{module.title}</b>
                                  <StatusTagFor status={module.status} />
                                </Space>
                                <div className="muted" style={{ fontSize: 12, lineHeight: 1.6, minHeight: 36 }}>
                                  {module.purpose}
                                </div>
                                <div className="muted" style={{ fontSize: 12 }}>
                                  接口 {module.counts.endpoints_registered}/{module.counts.endpoints_declared} · 表{' '}
                                  {module.counts.tables_present}/{module.counts.tables_declared} · 页面{' '}
                                  {module.pages.length}
                                </div>
                                <div style={{ marginTop: 'auto', paddingTop: 4 }}>
                                  <Button size="small" type="link" data-module-open={module.key} icon={<EyeOutlined />} onClick={() => setSelected(module)} style={{ paddingLeft: 0 }}>
                                    查看它现在能做什么、怎么产生
                                  </Button>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))
                      })()}
                  </div>
                ),
              }))}
          />
        </div>
      )}

      <Drawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        width={860}
        title={
          selected ? (
            <Space size={8} wrap>
              <span>{selected.title}</span>
              <Tag color={WORKSPACE_COLOR[selected.workspace]}>{selected.workspace}</Tag>
              <StatusTagFor status={selected.status} />
            </Space>
          ) : (
            '模块详情'
          )
        }
      >
        {selected && (
          <Space direction="vertical" size={14} style={{ width: '100%' }}>
            <Alert
              type={selected.status === 'VERIFIED' ? 'success' : selected.status === 'CLAIM_UNVERIFIED' ? 'error' : 'warning'}
              showIcon
              message={selected.status_reason}
              description={
                <div style={{ lineHeight: 1.7 }}>
                  声明状态：<b>{DECLARED_TEXT[selected.declared_status] ?? selected.declared_status}</b>；核对结果：
                  <b>{STATUS_TAG[selected.status]?.text ?? selected.status}</b>。核对只看“接口是否注册、表是否存在、行数能否读到”，
                  不代表业务闭环。
                </div>
              }
            />

            <div>
              <Typography.Text strong>这个模块是做什么的</Typography.Text>
              <div className="muted" style={{ marginTop: 4, lineHeight: 1.7 }}>{selected.purpose}</div>
            </div>

            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="所属工作台">{selected.workspace}</Descriptions.Item>
              <Descriptions.Item label="分组">{selected.group}</Descriptions.Item>
              <Descriptions.Item label="声明接口">
                {selected.counts.endpoints_registered}/{selected.counts.endpoints_declared} 已注册
              </Descriptions.Item>
              <Descriptions.Item label="声明表">
                {selected.counts.tables_present}/{selected.counts.tables_declared} 存在
              </Descriptions.Item>
              <Descriptions.Item label="已有前端页面" span={2}>
                {selected.pages.length ? (
                  <Space size={4} wrap>
                    {selected.pages.map((page) => (
                      <Tag key={page} className="mono">{page}</Tag>
                    ))}
                  </Space>
                ) : (
                  <Tag color="red">没有对应页面</Tag>
                )}
              </Descriptions.Item>
            </Descriptions>

            <div className="two-col">
              <div>
                <Typography.Text strong type="success">现在能做什么</Typography.Text>
                <Bullets items={selected.can_do} emptyText="没有任何可核对的能力" />
              </div>
              <div>
                <Typography.Text strong type="danger">现在做不到 / 不可用</Typography.Text>
                <Bullets items={selected.cannot_do} emptyText="没有登记阻断项" />
              </div>
            </div>

            <div>
              <Typography.Text strong>数据该怎么产生（负责人按这个顺序做）</Typography.Text>
              <ol style={{ margin: '6px 0 0', paddingLeft: 20, lineHeight: 1.8 }}>
                {selected.how_to_produce.length ? (
                  selected.how_to_produce.map((step) => <li key={step}>{step}</li>)
                ) : (
                  <li className="muted">未登记产生方式</li>
                )}
              </ol>
            </div>

            <div>
              <Typography.Text strong>页面该怎么用（超管实际操作路径）</Typography.Text>
              <ol style={{ margin: '6px 0 0', paddingLeft: 20, lineHeight: 1.8 }}>
                {selected.how_to_use.length ? (
                  selected.how_to_use.map((step) => <li key={step}>{step}</li>)
                ) : (
                  <li className="muted">未登记使用方式</li>
                )}
              </ol>
            </div>

            <div>
              <Typography.Text strong>接口核对（声明 vs 真实注册表）</Typography.Text>
              <Table<EndpointCheck>
                style={{ marginTop: 6 }}
                size="small"
                rowKey="identity"
                pagination={false}
                dataSource={selected.endpoint_checks}
                columns={endpointColumns}
                locale={{ emptyText: '这个模块还没有声明任何接口' }}
              />
            </div>

            <div>
              <Typography.Text strong>表核对（声明 vs 数据库实际）</Typography.Text>
              <Table<TableCheck>
                style={{ marginTop: 6 }}
                size="small"
                rowKey="name"
                pagination={false}
                dataSource={selected.table_checks}
                columns={tableColumns}
                locale={{ emptyText: '这个模块还没有声明任何表' }}
              />
            </div>

            {selected.blockers.length > 0 && (
              <div>
                <Typography.Text strong type="warning">阻断项（为什么不完整）</Typography.Text>
                <Bullets items={selected.blockers} emptyText="—" />
              </div>
            )}
          </Space>
        )}
      </Drawer>
    </div>
  )
}

