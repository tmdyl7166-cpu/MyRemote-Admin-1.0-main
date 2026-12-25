import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  ApiOutlined,
  PlusOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import DataSourceTag from '../components/DataSourceTag'
import { errorMessage } from '../services/http'
import { useAuth } from '../contexts/AuthContext'
import { isAdminUser } from '../contexts/AuthContext'
import {
  createExecutionNode,
  getExecutionNode,
  listExecutionNodes,
  rotateExecutionNodeToken,
  updateExecutionNodeStatus,
} from '../services/executionNodes'
import type {
  CreateNodePayload,
  ExecutionNode,
  ExecutionNodeDetail,
  ExecutionNodeListResponse,
} from '../services/executionNodes'
import { formatDateTime } from '../utils/project'

/** 读取时计算出的节点状态 → 中文标签（与后端 EFFECTIVE_STATUSES 一致）。 */
const STATUS_META: Record<string, { color: string; label: string }> = {
  online: { color: 'green', label: '在线' },
  offline: { color: 'default', label: '离线' },
  heartbeat_timeout: { color: 'orange', label: '心跳超时' },
  draining: { color: 'blue', label: '排空中' },
  disabled: { color: 'red', label: '已停用' },
}

const TYPE_LABEL: Record<string, string> = {
  local: '本机受限执行器',
  isolated_lab: '隔离靶场节点',
  remote_agent: '授权远程节点',
}

const EVENT_LABEL: Record<string, string> = {
  registered: '注册',
  heartbeat: '恢复在线（心跳）',
  status_changed: '状态变更',
  token_rotated: '令牌轮换',
}

function StatusTag({ status, reason }: { status: string; reason?: string }) {
  const meta = STATUS_META[status] ?? { color: 'default', label: status }
  return (
    <Tooltip title={reason ?? ''}>
      <Tag color={meta.color}>{meta.label}</Tag>
    </Tooltip>
  )
}

/**
 * 执行节点管理（真实页面）
 *
 * 数据全部来自 `/api/v1/execution-nodes`：
 * - 在线/离线是**读取时按最后一次心跳计算**的结果，不是数据库里写死的 flag；
 * - 注册与轮换令牌只在响应里出现一次明文，界面提示用户立即配置到节点本机；
 * - 停用/排空/解除停用是真写操作，失败原因原样显示（不假装成功）。
 */
export default function RangeNodesPage() {
  const { message, modal } = App.useApp()
  const { session } = useAuth()
  const canManage = isAdminUser(session?.user)

  const [data, setData] = useState<ExecutionNodeListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<string | undefined>()

  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [form] = Form.useForm<CreateNodePayload>()

  const [tokenInfo, setTokenInfo] = useState<{ nodeRef: string; token: string; notice?: string } | null>(null)

  const [detail, setDetail] = useState<ExecutionNodeDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [acting, setActing] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const res = await listExecutionNodes({ status: statusFilter })
      setData(res)
    } catch (err) {
      setData(null)
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [statusFilter])

  useEffect(() => {
    void load()
  }, [load])

  // 在线状态依赖最后一次心跳时间：每 30 秒重新拉一次，避免界面停留在过期状态
  useEffect(() => {
    const timer = window.setInterval(() => void load(), 30000)
    return () => window.clearInterval(timer)
  }, [load])

  const openDetail = useCallback(async (nodeRef: string) => {
    setDetailLoading(true)
    setDetailError(null)
    try {
      setDetail(await getExecutionNode(nodeRef))
    } catch (err) {
      setDetail(null)
      setDetailError(errorMessage(err))
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const submitCreate = useCallback(async () => {
    let values: CreateNodePayload
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    setCreating(true)
    setCreateError(null)
    try {
      const created = await createExecutionNode({
        ...values,
        project_id: values.project_id?.trim() || undefined,
      })
      setCreateOpen(false)
      form.resetFields()
      if (created.token) {
        setTokenInfo({ nodeRef: created.node_ref, token: created.token, notice: created.token_notice })
      }
      message.success(`节点 ${created.node_ref} 已注册`)
      await load()
    } catch (err) {
      setCreateError(errorMessage(err))
    } finally {
      setCreating(false)
    }
  }, [form, load, message])

  const changeStatus = useCallback(
    (node: ExecutionNode, status: 'offline' | 'draining' | 'disabled') => {
      const label = status === 'disabled' ? '停用' : status === 'draining' ? '排空' : '解除停用'
      modal.confirm({
        title: `${label}节点 ${node.node_ref}？`,
        content:
          status === 'disabled'
            ? '停用后该节点心跳会被拒绝（403），状态不会被心跳改回在线。'
            : status === 'draining'
              ? '排空后该节点不再接新任务，但仍会记录心跳。'
              : '解除停用只是允许再次心跳；是否在线仍由下一次真实心跳决定。',
        okText: label,
        onOk: async () => {
          setActing(true)
          try {
            const updated = await updateExecutionNodeStatus(node.node_ref, status)
            message.success(`节点状态已更新为 ${STATUS_META[updated.status]?.label ?? updated.status}`)
            await load()
            if (detail?.node_ref === node.node_ref) {
              setDetail(await getExecutionNode(node.node_ref))
            }
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setActing(false)
          }
        },
      })
    },
    [detail, load, message, modal],
  )

  const rotateToken = useCallback(
    (node: ExecutionNode) => {
      modal.confirm({
        title: `轮换节点 ${node.node_ref} 的令牌？`,
        content: '旧令牌会立即失效；新明文只显示一次，请立刻配置到节点本机。',
        okText: '轮换',
        okButtonProps: { danger: true },
        onOk: async () => {
          setActing(true)
          try {
            const updated = await rotateExecutionNodeToken(node.node_ref)
            if (updated.token) {
              setTokenInfo({ nodeRef: updated.node_ref, token: updated.token, notice: updated.token_notice })
            }
            await load()
          } catch (err) {
            message.error(errorMessage(err))
          } finally {
            setActing(false)
          }
        },
      })
    },
    [load, message, modal],
  )

  const summary = data?.summary
  const rows = data?.items ?? []

  const columns: TableColumnsType<ExecutionNode> = useMemo(
    () => [
      {
        title: '节点',
        dataIndex: 'node_ref',
        width: 230,
        render: (v: string, r) => (
          <div>
            <span className="mono">{v}</span>
            <div style={{ fontSize: 12, color: '#64748b' }}>{r.name}</div>
          </div>
        ),
      },
      {
        title: '类型 / 归属',
        key: 'type',
        width: 180,
        render: (_: unknown, r) => (
          <div style={{ fontSize: 12 }}>
            <Tag>{TYPE_LABEL[r.node_type] ?? r.node_type}</Tag>
            <div className="muted">{r.project_id ? '项目绑定节点' : '平台级节点'}</div>
          </div>
        ),
      },
      {
        title: '状态',
        dataIndex: 'status',
        width: 110,
        render: (v: string, r) => <StatusTag status={v} reason={r.status_reason} />,
      },
      {
        title: '最后心跳',
        dataIndex: 'last_heartbeat_at',
        width: 190,
        render: (v: string | null, r) => (
          <div style={{ fontSize: 12 }}>
            <div>{v ? formatDateTime(v) : <span className="muted">从未上报</span>}</div>
            <div className="muted">
              {r.heartbeat_age_seconds === null ? '—' : `${r.heartbeat_age_seconds} 秒前`}
            </div>
          </div>
        ),
      },
      {
        title: '占用 / 上限',
        key: 'slots',
        width: 140,
        render: (_: unknown, r) => (
          <div style={{ fontSize: 12 }}>
            <div>
              {r.running_tasks} / {r.max_concurrency}
            </div>
            <div className="muted">可接 {r.available_slots} 个</div>
          </div>
        ),
      },
      {
        title: '能力标签',
        dataIndex: 'capability_tags',
        render: (v: string[]) =>
          v?.length ? (
            <Space size={4} wrap>
              {v.map((tag) => (
                <Tag key={tag}>{tag}</Tag>
              ))}
            </Space>
          ) : (
            <span className="muted">未声明</span>
          ),
      },
      {
        title: '版本',
        dataIndex: 'agent_version',
        width: 110,
        render: (v: string | null) => v || <span className="muted">—</span>,
      },
      {
        title: '操作',
        key: 'actions',
        width: 220,
        fixed: 'right',
        render: (_: unknown, r) => (
          <Space size={4} wrap>
            <Button type="link" size="small" onClick={() => void openDetail(r.node_ref)}>
              详情
            </Button>
            {canManage && (
              <>
                {r.status === 'disabled' ? (
                  <Button type="link" size="small" disabled={acting} onClick={() => changeStatus(r, 'offline')}>
                    解除停用
                  </Button>
                ) : (
                  <>
                    <Button type="link" size="small" disabled={acting} onClick={() => changeStatus(r, 'draining')}>
                      排空
                    </Button>
                    <Button type="link" size="small" danger disabled={acting} onClick={() => changeStatus(r, 'disabled')}>
                      停用
                    </Button>
                  </>
                )}
                <Button type="link" size="small" disabled={acting} onClick={() => rotateToken(r)}>
                  轮换令牌
                </Button>
              </>
            )}
          </Space>
        ),
      },
    ],
    [acting, canManage, changeStatus, openDetail, rotateToken],
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="执行节点管理"
        subtitle="执行节点是真正跑工具的地方：注册后只能用心跳令牌证明自己在线；在线/离线按最后一次心跳计算，不写死 flag。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            {canManage && (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
                注册节点
              </Button>
            )}
          </Space>
        }
      />

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="执行节点加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard
          title="已注册节点"
          value={summary?.total ?? 0}
          icon={<ApiOutlined />}
          color="#2563eb"
          foot={`平台级 ${summary?.platform_nodes ?? 0} · 项目绑定 ${summary?.project_nodes ?? 0}`}
        />
        <StatCard
          title="在线"
          value={summary?.by_status.online ?? 0}
          icon={<ThunderboltOutlined />}
          color="#16a34a"
          foot={`心跳阈值 ${data?.heartbeat_timeout_seconds ?? 120} 秒`}
        />
        <StatCard
          title="心跳超时 / 离线"
          value={(summary?.by_status.heartbeat_timeout ?? 0) + (summary?.by_status.offline ?? 0)}
          icon={<SafetyCertificateOutlined />}
          color="#d97706"
          foot={`已停用 ${summary?.by_status.disabled ?? 0} · 排空 ${summary?.by_status.draining ?? 0}`}
        />
        <StatCard
          title="可接任务槽位"
          value={summary?.available_slots ?? 0}
          icon={<ApiOutlined />}
          color="#7c3aed"
          foot={`上限 ${summary?.max_concurrency ?? 0} · 占用 ${summary?.running_tasks ?? 0}`}
        />
      </div>

      <div className="filter-bar">
        <Select
          placeholder="按状态筛选"
          allowClear
          style={{ width: 180 }}
          value={statusFilter}
          onChange={(v) => setStatusFilter(v)}
          options={Object.entries(STATUS_META).map(([value, meta]) => ({ value, label: meta.label }))}
        />
        <div className="filter-spacer" />
        <span className="muted">
          共 {rows.length} 个节点 · 数据生成时间 {summary ? formatDateTime(summary.generated_at) : '—'}
        </span>
      </div>

      <PanelCard title="执行节点台账" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="node_ref"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={rows}
          scroll={{ x: 1400 }}
          locale={{
            emptyText: (
              <div className="empty-hint">
                {loadError
                  ? '节点加载失败'
                  : canManage
                    ? '还没有注册任何执行节点：点右上角“注册节点”，把返回的令牌配置到节点本机后再发心跳。'
                    : '当前范围内没有执行节点（注册需要 node.manage 权限）。'}
              </div>
            ),
          }}
          pagination={{ pageSize: 10, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>

      <Alert
        type="info"
        showIcon
        message="当前能力边界（如实说明）"
        description="本批已落地：节点注册、令牌认证、心跳、在线/离线计算、停用/排空、令牌轮换、历史与审计。尚未落地：把任务按节点调度派发（Phase 3 后续批次）、节点侧执行器进程、节点资源（CPU/内存）采集。因此这里不会显示“节点正在跑某个任务”，除非节点自己在上报 running_tasks。"
      />

      <Modal
        title="注册执行节点"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void submitCreate()}
        okText="注册"
        confirmLoading={creating}
        destroyOnClose
      >
        {createError && (
          <Alert type="error" showIcon style={{ marginBottom: 12 }} message="注册失败" description={createError} />
        )}
        <Form form={form} layout="vertical" initialValues={{ node_type: 'local', max_concurrency: 2 }}>
          <Form.Item name="name" label="节点名称" rules={[{ required: true, message: '请填写节点名称' }]}>
            <Input placeholder="例如：本机受限执行器 / 靶场节点-01" maxLength={128} />
          </Form.Item>
          <Form.Item name="node_type" label="节点类型" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'local', label: '本机受限执行器（local）' },
                { value: 'isolated_lab', label: '隔离靶场节点（isolated_lab）' },
                { value: 'remote_agent', label: '授权远程节点（remote_agent）' },
              ]}
            />
          </Form.Item>
          <Form.Item name="host" label="主机 / 地址（可选）">
            <Input placeholder="127.0.0.1 或 10.0.0.9" maxLength={255} />
          </Form.Item>
          <Form.Item
            name="project_id"
            label="绑定项目（可选）"
            extra="留空=平台级节点；填写后该节点只对项目成员可见（填项目编号或内部 id）"
          >
            <Input placeholder="PRJ-XXXXXXXX" allowClear />
          </Form.Item>
          <Form.Item name="max_concurrency" label="并发上限" rules={[{ required: true }]}>
            <InputNumber min={1} max={64} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="capability_tags" label="能力标签（可选，便于人读）">
            <Select mode="tags" placeholder="例如 local / nmap / zap" />
          </Form.Item>
          <Form.Item name="notes" label="备注（可选）">
            <Input.TextArea rows={2} maxLength={2000} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`节点令牌 · ${tokenInfo?.nodeRef ?? ''}`}
        open={!!tokenInfo}
        onCancel={() => setTokenInfo(null)}
        footer={
          <Space>
            <Button
              onClick={() => {
                if (tokenInfo) {
                  void navigator.clipboard?.writeText(tokenInfo.token)
                  message.success('已复制到剪贴板')
                }
              }}
            >
              复制令牌
            </Button>
            <Button type="primary" onClick={() => setTokenInfo(null)}>
              我已保存
            </Button>
          </Space>
        }
      >
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message="明文只显示这一次"
          description={tokenInfo?.notice ?? '服务端只保存 sha256 摘要；关闭后无法再次查看，只能轮换令牌。'}
        />
        <Typography.Paragraph className="mono" copyable={{ text: tokenInfo?.token ?? '' }}>
          {tokenInfo?.token}
        </Typography.Paragraph>
        <Typography.Text className="muted" style={{ fontSize: 12 }}>
          节点侧心跳：POST /api/v1/execution-nodes/{tokenInfo?.nodeRef}/heartbeat，请求头 X-Node-Token。
        </Typography.Text>
      </Modal>

      <Drawer
        title={detail ? `节点详情 · ${detail.node_ref}` : '节点详情'}
        open={!!detail || detailLoading}
        onClose={() => setDetail(null)}
        width={720}
        extra={<DataSourceTag source="real" />}
      >
        {detailError && <Alert type="error" showIcon message="详情加载失败" description={detailError} />}
        {detail && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="名称">{detail.name}</Descriptions.Item>
              <Descriptions.Item label="类型">{TYPE_LABEL[detail.node_type] ?? detail.node_type}</Descriptions.Item>
              <Descriptions.Item label="状态">
                <StatusTag status={detail.status} reason={detail.status_reason} />
              </Descriptions.Item>
              <Descriptions.Item label="配置状态">{detail.configured_status}</Descriptions.Item>
              <Descriptions.Item label="主机">{detail.host || '—'}</Descriptions.Item>
              <Descriptions.Item label="系统 / 架构">
                {[detail.os_name, detail.arch].filter(Boolean).join(' / ') || '—'}
              </Descriptions.Item>
              <Descriptions.Item label="版本">{detail.agent_version || '—'}</Descriptions.Item>
              <Descriptions.Item label="项目绑定">{detail.project_id || '平台级'}</Descriptions.Item>
              <Descriptions.Item label="占用 / 上限">
                {detail.running_tasks} / {detail.max_concurrency}（可接 {detail.available_slots}）
              </Descriptions.Item>
              <Descriptions.Item label="令牌">{detail.token_hint || '—'}</Descriptions.Item>
              <Descriptions.Item label="最后心跳">
                {detail.last_heartbeat_at ? formatDateTime(detail.last_heartbeat_at) : '从未上报'}
              </Descriptions.Item>
              <Descriptions.Item label="令牌轮换">
                {detail.token_rotated_at ? formatDateTime(detail.token_rotated_at) : '未轮换'}
              </Descriptions.Item>
            </Descriptions>
            <div className="muted" style={{ fontSize: 12 }}>
              状态原因：{detail.status_reason}
            </div>
            <PanelCard title="节点历史" hint="只追加，不含令牌明文">
              <Table
                rowKey="event_id"
                size="small"
                loading={detailLoading}
                dataSource={detail.events ?? []}
                pagination={{ pageSize: 8, showSizeChanger: false }}
                columns={[
                  { title: '时间', dataIndex: 'created_at', width: 170, render: (v: string) => formatDateTime(v) },
                  {
                    title: '事件',
                    dataIndex: 'event_type',
                    width: 150,
                    render: (v: string) => <Tag>{EVENT_LABEL[v] ?? v}</Tag>,
                  },
                  { title: '操作者', dataIndex: 'actor_name', width: 140, render: (v: string | null) => v || '—' },
                  {
                    title: '详情',
                    dataIndex: 'detail',
                    render: (v: Record<string, unknown>) => (
                      <span className="mono" style={{ fontSize: 12 }}>
                        {JSON.stringify(v ?? {})}
                      </span>
                    ),
                  },
                ]}
                locale={{ emptyText: <div className="empty-hint">暂无历史</div> }}
              />
            </PanelCard>
          </Space>
        )}
      </Drawer>
    </div>
  )
}
