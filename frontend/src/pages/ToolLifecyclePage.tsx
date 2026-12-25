import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Input,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { ReloadOutlined, SafetyCertificateOutlined, HeartOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import { errorMessage } from '../services/http'
import {
  getToolLifecycle,
  listToolHealthChecks,
  listToolLifecycle,
  runToolHealthCheck,
} from '../services/toolLifecycle'
import type {
  LifecycleStage,
  LifecycleStageName,
  ToolHealthCheck,
  ToolHealthHistory,
  ToolLifecycle,
  ToolLifecycleListResponse,
} from '../services/toolLifecycle'
import { formatDateTime } from '../utils/project'

/** 六阶段状态 → 中文标签与颜色（与后端 tool_lifecycle.STAGE_LABELS / 状态枚举对齐）。 */
const STATUS_TAG: Record<string, { color: string; label: string }> = {
  REGISTERED: { color: 'green', label: '已登记' },
  UNREGISTERED: { color: 'default', label: '未登记' },
  INSTALLED: { color: 'green', label: '已安装' },
  NOT_INSTALLED: { color: 'default', label: '未安装' },
  ADAPTER_READY: { color: 'green', label: '适配就绪' },
  MISSING: { color: 'red', label: '缺适配器' },
  COMPATIBLE: { color: 'green', label: '兼容' },
  INCOMPATIBLE: { color: 'red', label: '不兼容' },
  NOT_EVALUATED: { color: 'default', label: '未评估' },
  AUTHORIZED: { color: 'green', label: '已授权' },
  BLOCKED: { color: 'red', label: '被阻断' },
  EXECUTED: { color: 'geekblue', label: '已执行' },
  FAILED: { color: 'red', label: '失败' },
  NOT_EXECUTED: { color: 'default', label: '未执行' },
}

const STAGE_ORDER: LifecycleStageName[] = [
  'registration',
  'installation',
  'adaptation',
  'compatibility',
  'authorization',
  'execution',
]

const STAGE_SHORT: Record<LifecycleStageName, string> = {
  registration: '① 登记',
  installation: '② 安装',
  adaptation: '③ 适配',
  compatibility: '④ 兼容',
  authorization: '⑤ 授权',
  execution: '⑥ 执行',
}

function StageTag({ stage, showShort = false }: { stage?: LifecycleStage; showShort?: boolean }) {
  if (!stage) return <Tag>—</Tag>
  const meta = STATUS_TAG[stage.status] ?? { color: 'default', label: stage.status }
  return (
    <Tooltip title={`${stage.label}：${stage.detail || stage.status}`}>
      <Tag color={meta.color}>{showShort ? `${STAGE_SHORT[stage.stage]} ${meta.label}` : meta.label}</Tag>
    </Tooltip>
  )
}

function stageOf(item: ToolLifecycle, name: LifecycleStageName): LifecycleStage | undefined {
  return item.stages.find((s) => s.stage === name)
}

export default function ToolLifecyclePage() {
  const { message } = App.useApp()

  const [data, setData] = useState<ToolLifecycleListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [sourceFilter, setSourceFilter] = useState<string>()
  const [readyFilter, setReadyFilter] = useState<string>()
  const [page, setPage] = useState(1)

  const [selected, setSelected] = useState<ToolLifecycle | null>(null)
  const [envId, setEnvId] = useState('')
  const [targetId, setTargetId] = useState('')
  const [contextResult, setContextResult] = useState<ToolLifecycle | null>(null)
  const [contextError, setContextError] = useState<string | null>(null)
  const [contextLoading, setContextLoading] = useState(false)

  const [health, setHealth] = useState<ToolHealthHistory | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [healthLoading, setHealthLoading] = useState(true)
  const [checking, setChecking] = useState(false)

  const loadHealth = useCallback(async () => {
    setHealthLoading(true)
    setHealthError(null)
    try {
      setHealth(await listToolHealthChecks({ limit: 50 }))
    } catch (err) {
      setHealthError(errorMessage(err))
    } finally {
      setHealthLoading(false)
    }
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      setData(await listToolLifecycle())
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    void loadHealth()
  }, [loadHealth])

  const triggerHealthCheck = async (toolKey?: string) => {
    setChecking(true)
    try {
      const res = await runToolHealthCheck(toolKey, 'manual')
      const target = toolKey ?? '全部工具'
      message.success(`已检查 ${target}：${res.total} 条记录（就绪 ${res.checks.filter((c) => c.ready).length} 个）`)
      await loadHealth()
    } catch (err) {
      // 403 = 缺 tool.manage；如实提示，不假装检查成功
      message.error(`健康检查失败：${errorMessage(err)}`)
    } finally {
      setChecking(false)
    }
  }

  const items = useMemo(() => data?.items ?? [], [data])
  const counts = data?.counts

  const filtered = useMemo(
    () =>
      items.filter((it) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          it.tool_key.toLowerCase().includes(kw) ||
          it.name.toLowerCase().includes(kw) ||
          (it.group_label ?? '').toLowerCase().includes(kw)
        const hitSource = !sourceFilter || it.source === sourceFilter
        const hitReady =
          !readyFilter ||
          (readyFilter === 'ready' && it.ready_for_execution) ||
          (readyFilter === 'blocked' && !it.ready_for_execution)
        return hitKw && hitSource && hitReady
      }),
    [items, keyword, sourceFilter, readyFilter],
  )

  const openDetail = (item: ToolLifecycle) => {
    setSelected(item)
    setContextResult(null)
    setContextError(null)
    setEnvId('')
    setTargetId('')
  }

  const evaluateWithContext = async () => {
    if (!selected) return
    const env = envId.trim()
    const tgt = targetId.trim()
    if (!env && !tgt) {
      message.warning('至少填写环境编号或目标编号，才能评估阶段 4/5')
      return
    }
    setContextLoading(true)
    setContextError(null)
    try {
      const res = await getToolLifecycle(selected.tool_key, {
        environment_id: env || undefined,
        target_id: tgt || undefined,
      })
      setContextResult(res)
    } catch (err) {
      setContextResult(null)
      setContextError(errorMessage(err))
    } finally {
      setContextLoading(false)
    }
  }

  const stageColumns: TableColumnsType<ToolLifecycle> = STAGE_ORDER.map((name) => ({
    title: STAGE_SHORT[name],
    key: name,
    width: 132,
    render: (_: unknown, r: ToolLifecycle) => <StageTag stage={stageOf(r, name)} showShort={false} />,
  }))

  const columns: TableColumnsType<ToolLifecycle> = [
    {
      title: '工具',
      key: 'tool',
      width: 230,
      fixed: 'left',
      render: (_: unknown, r: ToolLifecycle) => (
        <div>
          <a onClick={() => openDetail(r)}>{r.name}</a>
          <div className="mono" style={{ fontSize: 12, color: '#64748b' }}>{r.tool_key}</div>
        </div>
      ),
    },
    {
      title: '来源',
      dataIndex: 'source',
      width: 80,
      render: (v: string) => (
        <Tag color={v === 'builtin' ? 'blue' : 'green'}>{v === 'builtin' ? '内置 Runner' : '外部工具'}</Tag>
      ),
    },
    ...stageColumns,
    {
      title: '可进入执行链',
      dataIndex: 'ready_for_execution',
      width: 120,
      render: (v: boolean, r) =>
        v ? (
          <Tag color="green">就绪</Tag>
        ) : (
          <Tooltip title={r.blocker ?? ''}>
            <Tag color="red">受阻</Tag>
          </Tooltip>
        ),
    },
    {
      title: '受阻阶段',
      dataIndex: 'blocked_at',
      width: 110,
      render: (v: string | null) => (v ? <Tag color="orange">{STAGE_SHORT[v as LifecycleStageName] ?? v}</Tag> : <span className="muted">—</span>),
    },
    {
      title: '操作',
      key: 'actions',
      width: 80,
      fixed: 'right',
      render: (_: unknown, r: ToolLifecycle) => (
        <Button type="link" size="small" onClick={() => openDetail(r)}>
          详情
        </Button>
      ),
    },
  ]

  const detail = contextResult ?? selected

  const healthColumns: TableColumnsType<ToolHealthCheck> = [
    {
      title: '工具',
      dataIndex: 'tool_key',
      width: 190,
      render: (v: string, r) => (
        <div>
          <span className="mono">{v}</span>
          <div style={{ fontSize: 12, color: '#64748b' }}>
            {r.tool_source === 'builtin' ? '内置 Runner' : '外部工具'} ·{' '}
            {r.check_type === 'scheduled' ? '定时' : r.check_type === 'manual' ? '手动' : '接口'}
          </div>
        </div>
      ),
    },
    {
      title: '安装',
      dataIndex: 'installation_status',
      width: 100,
      render: (v: string | null) => {
        const meta = v ? STATUS_TAG[v] ?? { color: 'default', label: v } : { color: 'default', label: '—' }
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '版本 / 路径',
      key: 'version',
      width: 260,
      render: (_: unknown, r) => (
        <div style={{ fontSize: 12 }}>
          <div>{r.version || <span className="muted">未探测到版本</span>}</div>
          <div className="mono" style={{ color: '#64748b' }}>{r.path || '—'}</div>
        </div>
      ),
    },
    {
      title: '适配',
      dataIndex: 'adapter_status',
      width: 100,
      render: (v: string | null) => {
        const meta = v ? STATUS_TAG[v] ?? { color: 'default', label: v } : { color: 'default', label: '—' }
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '可执行',
      dataIndex: 'ready',
      width: 100,
      render: (v: boolean, r) =>
        v ? (
          <Tag color="green">就绪</Tag>
        ) : (
          <Tooltip title={r.detail ?? ''}>
            <Tag color="orange">否（{STAGE_SHORT[r.blocked_at as LifecycleStageName] ?? r.blocked_at ?? '—'}）</Tag>
          </Tooltip>
        ),
    },
    {
      title: '变化',
      dataIndex: 'changes',
      width: 200,
      render: (v: Record<string, { from: string | null; to: string | null }>) => {
        const entries = Object.entries(v ?? {})
        if (!entries.length) return <span className="muted">无变化</span>
        return (
          <Space direction="vertical" size={2}>
            {entries.map(([key, delta]) => (
              <span key={key} style={{ fontSize: 12 }}>
                <Tag color="orange">{key}</Tag>
                {delta.from || '—'} → {delta.to || '—'}
              </span>
            ))}
          </Space>
        )
      },
    },
    {
      title: '检查时间',
      dataIndex: 'created_at',
      width: 170,
      render: (v: string, r) => (
        <div style={{ fontSize: 12 }}>
          <div>{formatDateTime(v)}</div>
          <div className="muted">{r.actor_name || 'system'} · {r.duration_ms ?? '—'} ms</div>
        </div>
      ),
    },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="Tool Lifecycle · 工具能力生命周期"
        subtitle="六阶段真实状态：登记 → 安装检测 → 适配检测 → 环境兼容 → 授权检查 → 真实执行（数据来自 /api/v1/tools/lifecycle）"
        extra={<Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>}
      />
      <div className="demo-banner danger">
        <SafetyCertificateOutlined />
        <div>
          “已登记 / 已安装”不直接等于“可调用”。只有阶段 ①–⑤ 全部通过，工具才能进入任务执行链；
          外部工具统一走任务执行器 + Runner 注册体系，本页不提供单独的“每工具执行 API”入口。
          未带环境/目标上下文时，阶段 ④ 兼容与 ⑤ 授权显示为“未评估”。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="工具能力生命周期加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="已登记工具" value={counts?.total ?? 0} icon={<SafetyCertificateOutlined />} color="#2563eb" foot={`外部 ${counts?.external ?? 0} · 内置 ${counts?.builtin ?? 0}`} />
        <StatCard title="执行节点已安装" value={counts?.installed ?? 0} icon={<SafetyCertificateOutlined />} color="#16a34a" foot="真实 PATH / 服务配置探测结果" />
        <StatCard title="适配器就绪" value={counts?.adapter_ready ?? 0} icon={<SafetyCertificateOutlined />} color="#7c3aed" foot="平台存在对应调用适配器" />
        <StatCard title="可进入执行链" value={counts?.ready_for_execution ?? 0} icon={<SafetyCertificateOutlined />} color="#d97706" foot={`等待环境/目标上下文 ${counts?.waiting_for_context ?? 0} 个`} onClick={() => { setReadyFilter('ready'); setPage(1) }} />
      </div>

      <div className="filter-bar">
        <Input.Search placeholder="搜索 tool_key / 名称 / 分组" allowClear style={{ width: 280 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
        <Select placeholder="来源" allowClear style={{ width: 150 }} value={sourceFilter} onChange={(v) => { setSourceFilter(v); setPage(1) }} options={[{ label: '外部工具', value: 'external' }, { label: '内置 Runner', value: 'builtin' }]} />
        <Select placeholder="执行链准入" allowClear style={{ width: 140 }} value={readyFilter} onChange={(v) => { setReadyFilter(v); setPage(1) }} options={[{ label: '就绪', value: 'ready' }, { label: '受阻', value: 'blocked' }]} />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 个已登记工具 · 评估时间 {data ? formatDateTime(data.evaluated_at) : '—'}</span>
      </div>

      <PanelCard title="工具六阶段生命周期" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="tool_key"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1500 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '生命周期加载失败' : '暂无已登记工具'}</div> }}
          pagination={{ current: page, pageSize: 10, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>

      <PanelCard
        title="健康检查历史"
        hint={<DataSourceTag source="real" />}
        extra={
          <Space>
            <span className="muted" style={{ fontSize: 12 }}>
              最近一次：{health?.summary.last_checked_at ? formatDateTime(health.summary.last_checked_at) : '尚未检查'}
            </span>
            <Button
              size="small"
              icon={<HeartOutlined />}
              loading={checking}
              onClick={() => void triggerHealthCheck()}
            >
              检查全部工具
            </Button>
            <Button size="small" icon={<ReloadOutlined />} loading={healthLoading} onClick={() => void loadHealth()}>
              刷新历史
            </Button>
          </Space>
        }
      >
        {healthError && (
          <Alert
            type={healthError.includes('权限') || healthError.includes('403') ? 'warning' : 'error'}
            showIcon
            style={{ marginBottom: 12 }}
            message="健康检查历史加载失败"
            description={healthError}
          />
        )}
        {health && (
          <Space wrap style={{ marginBottom: 12 }} size={16}>
            <span>已检查工具 <strong>{health.summary.tools_checked}</strong> 个</span>
            <span>已安装 <strong>{health.summary.installed}</strong> 个</span>
            <span>
              未安装{' '}
              <strong>{health.summary.missing.length}</strong> 个
              {health.summary.missing.length > 0 && (
                <span className="muted" style={{ fontSize: 12 }}>（{health.summary.missing.slice(0, 6).join('、')}{health.summary.missing.length > 6 ? '…' : ''}）</span>
              )}
            </span>
            <span>缺适配器 <strong>{health.summary.adapter_missing.length}</strong> 个</span>
            <span>版本变化记录 <strong>{health.summary.version_changes.length}</strong> 条</span>
          </Space>
        )}
        <Table
          rowKey="check_ref"
          size="small"
          loading={healthLoading}
          columns={healthColumns}
          dataSource={health?.items ?? []}
          scroll={{ x: 1200 }}
          locale={{
            emptyText: (
              <div className="empty-hint">
                {healthError ? '历史加载失败' : '还没有检查记录：点“检查全部工具”触发一次真实探测（需 tool.manage 权限）'}
              </div>
            ),
          }}
          pagination={{ pageSize: 8, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>

      <Drawer
        title={selected ? `能力生命周期 · ${selected.name}（${selected.tool_key}）` : '能力生命周期'}
        open={!!selected}
        onClose={() => setSelected(null)}
        width={700}
        extra={<DataSourceTag source="real" />}
      >
        {selected && detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div>
              <Typography.Text strong>带环境 / 目标上下文评估阶段 ④⑤</Typography.Text>
              <Space wrap style={{ marginTop: 8 }}>
                <Input placeholder="环境编号（environment_id）" value={envId} onChange={(e) => setEnvId(e.target.value)} style={{ width: 220 }} allowClear />
                <Input placeholder="目标编号（target_id，可选）" value={targetId} onChange={(e) => setTargetId(e.target.value)} style={{ width: 200 }} allowClear />
                <Button type="primary" loading={contextLoading} onClick={() => void evaluateWithContext()}>评估</Button>
              </Space>
              <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                只评估当前登录用户有权访问的环境/目标：跨项目访问后端直接返回 404。
              </div>
            </div>

            {contextError && <Alert type="error" showIcon message="上下文评估失败" description={contextError} />}
            {contextResult && (
              <Alert
                type={contextResult.ready_for_execution ? 'success' : 'warning'}
                showIcon
                message={contextResult.ready_for_execution ? '阶段 ①–⑤ 全部通过，可进入任务执行链' : `受阻于：${contextResult.blocked_at ?? '—'}`}
                description={contextResult.blocker ?? '上下文：' + [contextResult.context?.environment_id, contextResult.context?.target_id].filter(Boolean).join(' / ')}
              />
            )}

            {detail.stages.map((st) => (
              <div key={st.stage} style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: 12 }}>
                <Space wrap>
                  <Typography.Text strong>{STAGE_SHORT[st.stage]} · {st.label}</Typography.Text>
                  <Tag color={STATUS_TAG[st.status]?.color ?? 'default'}>{STATUS_TAG[st.status]?.label ?? st.status}</Tag>
                  <span className="mono" style={{ fontSize: 12, color: '#64748b' }}>{st.status}</span>
                </Space>
                <div style={{ marginTop: 6, fontSize: 13 }}>{st.detail || '—'}</div>
                {st.evidence && Object.keys(st.evidence).length > 0 && (
                  <pre className="mono" style={{ marginTop: 8, fontSize: 12, background: '#f8fafc', padding: 8, borderRadius: 6, overflowX: 'auto' }}>
                    {JSON.stringify(st.evidence, null, 2)}
                  </pre>
                )}
              </div>
            ))}

            <div className="muted" style={{ fontSize: 12 }}>
              评估时间：{formatDateTime(detail.evaluated_at)}
              {detail.source === 'builtin' ? ` · 工具目录状态：${detail.registry_status ?? detail.execution_status ?? '—'}` : ` · 执行方式：${detail.exec_mode ?? '—'}`}
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}