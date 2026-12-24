import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  Alert,
  Badge,
  Button,
  Card,
  Col,
  Empty,
  Progress,
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Timeline,
  Tooltip,
  Typography,
} from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  FileTextOutlined,
  BranchesOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import { api, elapsed, hhmmss, relTime, wsUrl } from './api'
import type { GapRow, Gaps, Issue, MonitorEvent, Overview, TestRun } from './types'

const { Text } = Typography

const SEV_COLOR: Record<string, string> = {
  debug: 'default',
  info: 'blue',
  success: 'green',
  warning: 'orange',
  error: 'red',
  critical: 'magenta',
}

const CAT_COLOR: Record<string, string> = {
  file: 'cyan',
  api: 'geekblue',
  db: 'purple',
  test: 'green',
  build: 'lime',
  git: 'gold',
  task: 'magenta',
  issue: 'volcano',
  system: 'default',
}

const MILESTONE_CATEGORIES = ['file', 'test', 'git', 'task', 'db', 'build', 'api']

function SevTag({ severity }: { severity: string }) {
  const color = SEV_COLOR[severity] || 'default'
  const label = severity.toUpperCase()
  return (
    <Tag color={color} style={{ marginInlineEnd: 0, fontSize: 10.5, lineHeight: '17px' }}>
      {label}
    </Tag>
  )
}

function CatTag({ category }: { category: string }) {
  return (
    <Tag color={CAT_COLOR[category] || 'default'} style={{ marginInlineEnd: 0, fontSize: 10.5, lineHeight: '17px' }}>
      {category.toUpperCase()}
    </Tag>
  )
}

function StatCard({
  title,
  value,
  suffix,
  hint,
  color,
}: {
  title: string
  value: ReactNode
  suffix?: string
  hint?: string
  color?: string
}) {
  return (
    <Card size="small" className="stat-card" styles={{ body: { padding: '12px 16px' } }}>
      <Statistic
        title={<span style={{ fontSize: 11.5, letterSpacing: 0.6, color: '#7d8ea3' }}>{title}</span>}
        value={value as any}
        suffix={suffix ? <span style={{ fontSize: 12, color: '#7d8ea3' }}>{suffix}</span> : undefined}
        valueStyle={{ fontSize: 22, fontWeight: 650, color: color || '#e8f1fb' }}
      />
      {hint ? <div style={{ fontSize: 11, color: '#7d8ea3', marginTop: 2 }}>{hint}</div> : null}
    </Card>
  )
}

export default function App() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [gaps, setGaps] = useState<Gaps | null>(null)
  const [events, setEvents] = useState<MonitorEvent[]>([])
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [logCategory, setLogCategory] = useState('all')
  const [gapView, setGapView] = useState<string>('partial')

  const lastIdRef = useRef(0)
  const refreshTimer = useRef<number | null>(null)
  const [, setTick] = useState(0)

  const mergeEvents = useCallback((incoming: MonitorEvent[]) => {
    if (!incoming.length) return
    setEvents((prev) => {
      const map = new Map<string, MonitorEvent>()
      for (const e of prev) map.set(e.event_id, e)
      for (const e of incoming) map.set(e.event_id, e)
      const merged = Array.from(map.values()).sort((a, b) => b.id - a.id)
      const maxId = merged.reduce((acc, e) => Math.max(acc, e.id), 0)
      lastIdRef.current = Math.max(lastIdRef.current, maxId)
      return merged.slice(0, 400)
    })
  }, [])

  const loadOverview = useCallback(async () => {
    try {
      const data = await api.overview()
      setOverview(data)
      setError(null)
    } catch (err: any) {
      setError(err?.message || '无法读取 /api/overview')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadGaps = useCallback(async () => {
    try {
      setGaps(await api.gaps())
    } catch {
      /* 矩阵损坏时由 overview.progress.warnings 呈现 */
    }
  }, [])

  const backfill = useCallback(async () => {
    try {
      const data = await api.events(0, 400)
      if (data.events.length) {
        setEvents((prev) => {
          const map = new Map<string, MonitorEvent>()
          for (const e of data.events) map.set(e.event_id, e)
          for (const e of prev) if (!map.has(e.event_id)) map.set(e.event_id, e)
          const merged = Array.from(map.values()).sort((a, b) => b.id - a.id)
          lastIdRef.current = Math.max(lastIdRef.current, data.last_id)
          return merged.slice(0, 400)
        })
      } else {
        lastIdRef.current = Math.max(lastIdRef.current, data.last_id)
      }
    } catch {
      /* 断线时忽略 */
    }
  }, [])

  const scheduleRefresh = useCallback(() => {
    if (refreshTimer.current) return
    refreshTimer.current = window.setTimeout(() => {
      refreshTimer.current = null
      void loadOverview()
    }, 400)
  }, [loadOverview])

  // 首次加载
  useEffect(() => {
    void loadOverview()
    void loadGaps()
    void backfill()
  }, [loadOverview, loadGaps, backfill])

  // WebSocket：hello 对齐游标，断线指数退避重连，重连后补拉
  useEffect(() => {
    let ws: WebSocket | null = null
    let closed = false
    let attempt = 0
    let retryTimer: number | null = null

    const connect = () => {
      try {
        ws = new WebSocket(wsUrl())
      } catch {
        setConnected(false)
        return
      }
      ws.onopen = () => {
        attempt = 0
        setConnected(true)
        void backfill()
        void loadOverview()
      }
      ws.onmessage = (raw) => {
        let msg: any
        try {
          msg = JSON.parse(raw.data)
        } catch {
          return
        }
        if (msg.type === 'hello') {
          const serverLast = Number(msg.data?.last_event_id ?? 0)
          if (serverLast > lastIdRef.current) void backfill()
          return
        }
        if (msg.type === 'event' && msg.data) {
          mergeEvents([msg.data as MonitorEvent])
          scheduleRefresh()
          return
        }
        if (msg.type === 'ai_task' || msg.type === 'test_run' || msg.type === 'git') {
          scheduleRefresh()
        }
      }
      ws.onclose = () => {
        setConnected(false)
        if (closed) return
        const delay = Math.min(8000, 500 * Math.pow(2, attempt))
        attempt += 1
        retryTimer = window.setTimeout(connect, delay)
      }
      ws.onerror = () => {
        try {
          ws?.close()
        } catch {
          /* noop */
        }
      }
    }

    connect()
    return () => {
      closed = true
      if (retryTimer) window.clearTimeout(retryTimer)
      try {
        ws?.close()
      } catch {
        /* noop */
      }
    }
  }, [backfill, loadOverview, mergeEvents, scheduleRefresh])

  // 兜底轮询：即使 WS 特殊情况下静默，页面也不会长期停在旧数据
  useEffect(() => {
    const timer = window.setInterval(() => {
      void loadOverview()
      void loadGaps()
    }, 15000)
    return () => window.clearInterval(timer)
  }, [loadOverview, loadGaps])

  // 让“已运行 xx:xx”每秒走字
  useEffect(() => {
    const timer = window.setInterval(() => setTick((v) => v + 1), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const currentTask = overview?.development.current_task ?? null
  const devStatus = overview?.development.status ?? 'IDLE'
  const pytestRun = useMemo(() => overview?.tests.latest.find((t) => t.suite.toLowerCase().includes('pytest')), [overview])

  const filteredEvents = useMemo(() => {
    const list = logCategory === 'all' ? events : events.filter((e) => e.category === logCategory)
    return list.slice(0, 150)
  }, [events, logCategory])

  const timelineItems = useMemo(() => {
    return events
      .filter((e) => MILESTONE_CATEGORIES.includes(e.category))
      .slice(0, 30)
      .map((e) => ({
        color: e.severity === 'error' ? 'red' : e.severity === 'warning' ? 'orange' : e.severity === 'success' ? 'green' : 'gray',
        children: (
          <div>
            <div style={{ fontSize: 12.5, color: '#e6eef8' }}>
              <CatTag category={e.category} /> <span style={{ marginLeft: 6 }}>{e.title}</span>
            </div>
            <div className="mono" style={{ fontSize: 11, color: '#7d8ea3', marginTop: 2 }}>
              {hhmmss(e.ts)} · {e.source}
            </div>
          </div>
        ),
      }))
  }, [events])

  const testColumns = [
    { title: '套件', dataIndex: 'suite', key: 'suite', render: (v: string) => <span className="mono">{v}</span> },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (v: string) => (
        <Tag color={v === 'passed' ? 'green' : v === 'failed' ? 'red' : 'default'}>{v.toUpperCase()}</Tag>
      ),
    },
    { title: '通过', dataIndex: 'passed', key: 'passed', render: (v: number) => <span style={{ color: '#35d0ba' }}>{v}</span> },
    { title: '失败', dataIndex: 'failed', key: 'failed', render: (v: number) => <span style={{ color: v ? '#ef5f6b' : '#7d8ea3' }}>{v}</span> },
    { title: '跳过', dataIndex: 'skipped', key: 'skipped' },
    {
      title: '耗时',
      dataIndex: 'duration_s',
      key: 'duration_s',
      render: (v: number | null) => (v == null ? '—' : `${Number(v).toFixed(1)}s`),
    },
    { title: '完成时间', dataIndex: 'finished_at', key: 'finished_at', render: (v: string) => <span className="mono">{hhmmss(v)}</span> },
  ]

  const issueColumns = [
    { title: '问题', dataIndex: 'title', key: 'title' },
    { title: '分类', dataIndex: 'category', key: 'category', render: (v: string) => <Tag>{v}</Tag> },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (v: string) => <Tag color={v === 'open' ? 'red' : 'green'}>{v === 'open' ? '未解决' : '已修复'}</Tag>,
    },
    { title: '最近', dataIndex: 'last_seen', key: 'last_seen', render: (v: string) => <Tooltip title={v}>{relTime(v)}</Tooltip> },
  ]

  const gapColumns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 92, render: (v: string) => <span className="mono">{v}</span> },
    { title: '子系统', dataIndex: 'subsystem_name', key: 'subsystem_name', width: 190 },
    { title: '功能', dataIndex: 'name', key: 'name' },
    {
      title: '前端 / 后端 / 测试 / 验收',
      key: 'states',
      width: 330,
      render: (_: any, row: GapRow) => (
        <Space size={4} wrap>
          <Tag>{row.frontend}</Tag>
          <Tag>{row.backend}</Tag>
          <Tag>{row.test}</Tag>
          <Tag color={row.acceptance === 'VERIFIED' ? 'green' : row.acceptance === 'BLOCKED' ? 'red' : 'default'}>
            {row.acceptance}
          </Tag>
        </Space>
      ),
    },
  ]

  if (loading && !overview) {
    return <div className="content"><Empty description="正在连接监控服务…" /></div>
  }

  return (
    <div>
      <header className="app-header">
        <div style={{ flex: '1 1 320px' }}>
          <h1 className="brand-title">MyRemote Development Monitor</h1>
          <div className="brand-sub">
            {overview?.project || 'MyRemote-Admin-1.0'} · Local Development · 数据源 FEATURE_ACCEPTANCE_MATRIX.md
          </div>
        </div>
        <span className={`live-pill ${connected ? '' : 'down'}`}>
          <span className="dot" />
          {connected ? 'LIVE' : 'DISCONNECTED'}
        </span>
        <Space size={14} wrap>
          <span style={{ fontSize: 12, color: '#7d8ea3' }}>
            <BranchesOutlined />{' '}
            {overview?.git?.is_repo ? (
              <>
                <span className="mono">{overview.git.branch || 'HEAD'}</span>
                {overview.git.commit_short ? (
                  <Tooltip title={overview.git.commit_subject}>
                    <span className="mono" style={{ marginLeft: 6, color: '#dbe6f3' }}>
                      {overview.git.commit_short}
                    </span>
                  </Tooltip>
                ) : (
                  <span style={{ marginLeft: 6 }}>无提交</span>
                )}
                {overview.git.dirty_count > 0 ? (
                  <Tag color="gold" style={{ marginLeft: 6 }}>
                    {overview.git.dirty_count} 个未提交改动
                  </Tag>
                ) : null}
              </>
            ) : (
              <span style={{ marginLeft: 4 }}>未检测到 Git 仓库</span>
            )}
          </span>
          <span style={{ fontSize: 12, color: '#7d8ea3' }}>
            <DatabaseOutlined /> 事件 {overview?.events.counts.total ?? 0}
          </span>
          <span style={{ fontSize: 12, color: '#7d8ea3' }}>
            <ClockCircleOutlined /> {hhmmss(overview?.server_time)}
          </span>
          <Button
            size="small"
            icon={<ReloadOutlined />}
            onClick={() => {
              void loadOverview()
              void loadGaps()
              void backfill()
            }}
          >
            刷新
          </Button>
        </Space>
      </header>

      <div className="content">
        {!connected ? (
          <Alert
            type="error"
            showIcon
            style={{ marginBottom: 14 }}
            message="实时连接已断开，正在自动重连"
            description="页面保留了已加载的历史事件；重连成功后会用 after_id 补拉断线期间的全部事件，不会丢数据。"
          />
        ) : null}
        {error ? <Alert type="warning" showIcon style={{ marginBottom: 14 }} message={`监控接口异常：${error}`} /> : null}
        {overview?.progress.warnings?.length ? (
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 14 }}
            message="验收矩阵存在无法解析的行，已跳过（不会静默计入完成度）"
            description={
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {overview.progress.warnings.slice(0, 6).map((w) => (
                  <li key={w} className="mono" style={{ fontSize: 11.5 }}>
                    {w}
                  </li>
                ))}
              </ul>
            }
          />
        ) : null}

        {/* 1. 总览 */}
        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          <Col xs={12} md={8} xl={5}>
            <Card size="small" styles={{ body: { padding: '10px 16px', display: 'flex', alignItems: 'center', gap: 14 } }}>
              <Progress
                type="dashboard"
                size={72}
                percent={overview?.progress.overall ?? 0}
                strokeColor="#35d0ba"
                trailColor="#1f2b3a"
                format={(p) => <span style={{ fontSize: 15, fontWeight: 700 }}>{p}%</span>}
              />
              <div>
                <div style={{ fontSize: 11.5, color: '#7d8ea3', letterSpacing: 0.6 }}>总体完成度</div>
                <div style={{ fontSize: 11, color: '#7d8ea3', marginTop: 4 }}>
                  {overview?.progress.totals.features ?? 0} 项功能 · 已验收 {overview?.progress.totals.done ?? 0}
                </div>
              </div>
            </Card>
          </Col>
          <Col xs={12} md={8} xl={4}>
            <StatCard
              title="核心子系统"
              value={overview?.subsystems.length ?? 0}
              hint={`${overview?.subsystems.filter((s) => s.percent >= 50).length ?? 0} 个超过 50%`}
            />
          </Col>
          <Col xs={12} md={8} xl={5}>
            <StatCard
              title="后端基线测试"
              value={pytestRun ? pytestRun.passed : '—'}
              suffix={pytestRun ? 'passed' : undefined}
              hint={
                pytestRun
                  ? `${pytestRun.failed} failed · ${Number(pytestRun.duration_s || 0).toFixed(1)}s · ${relTime(pytestRun.finished_at)}`
                  : '尚未采集到 pytest 结果'
              }
              color={pytestRun?.failed ? '#ef5f6b' : '#35d0ba'}
            />
          </Col>
          <Col xs={12} md={8} xl={5}>
            <StatCard
              title="开发状态"
              value={devStatus}
              hint={devStatus === 'RUNNING' ? 'AI 正在执行任务' : devStatus === 'BLOCKED' ? '存在阻塞' : 'AI 当前空闲'}
              color={devStatus === 'RUNNING' ? '#35d0ba' : devStatus === 'BLOCKED' ? '#ef5f6b' : '#7d8ea3'}
            />
          </Col>
          <Col xs={24} md={16} xl={5}>
            <StatCard
              title="最近更新"
              value={relTime(overview?.development.last_activity)}
              hint={`监控服务已运行 ${Math.round((overview?.uptime_s ?? 0) / 60)} 分钟 · ${overview?.ws_clients ?? 0} 个在线页面`}
            />
          </Col>
        </Row>

        {/* 2. AI 工作监控 + 任务管理 */}
        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          <Col xs={24} xl={14}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>
                  <ThunderboltOutlined style={{ color: '#35d0ba', marginRight: 6 }} />
                  AI 实时工作状态
                </h3>
                <span className="hint">来源：AI Task Event API（不是从文件改动猜测）</span>
              </div>
              {currentTask ? (
                <div className={`task-current ${currentTask.status === 'blocked' ? 'blocked' : ''}`}>
                  <Space size={8} style={{ marginBottom: 8 }} wrap>
                    <Badge status={currentTask.status === 'blocked' ? 'error' : 'processing'} />
                    <Text strong style={{ fontSize: 14 }}>
                      {currentTask.name}
                    </Text>
                    <Tag color={currentTask.status === 'blocked' ? 'red' : 'cyan'}>{currentTask.status.toUpperCase()}</Tag>
                    {currentTask.phase ? <Tag>{currentTask.phase}</Tag> : null}
                  </Space>
                  <div className="kv">
                    <span className="k">当前操作</span>
                    <span className="v">{currentTask.description || '—'}</span>
                    <span className="k">开始时间</span>
                    <span className="v mono">
                      {hhmmss(currentTask.started_at)} · 已运行 {elapsed(currentTask.started_at)}
                    </span>
                    <span className="k">最后心跳</span>
                    <span className="v">{relTime(currentTask.updated_at)}</span>
                    {currentTask.status === 'blocked' ? (
                      <>
                        <span className="k" style={{ color: '#ef5f6b' }}>
                          阻塞原因
                        </span>
                        <span className="v" style={{ color: '#ffb3b9' }}>
                          {currentTask.blocked_reason || '未填写'}
                        </span>
                      </>
                    ) : null}
                  </div>
                </div>
              ) : (
                <div className="empty-note">
                  当前没有正在执行的 AI 任务。开发 AI 需主动调用
                  <span className="mono"> ai_task_collector.py start </span>
                  上报，页面才会显示任务（只靠文件改动不会判定为“正在工作”）。
                </div>
              )}

              <div style={{ marginTop: 14, fontSize: 11.5, color: '#7d8ea3' }}>
                任务历史与失败记录在「任务管理」和「问题中心」中；本卡片只表示 AI 主动上报的当前任务。
              </div>
            </div>
          </Col>

          <Col xs={24} xl={10}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>任务管理</h3>
                <span className="hint">running / blocked / completed / failed 全部来自 AI 上报</span>
              </div>
              <Row gutter={[8, 8]}>
                {[
                  { key: 'running', label: '进行中', color: '#35d0ba' },
                  { key: 'blocked', label: '阻塞', color: '#f0a63c' },
                  { key: 'completed', label: '已完成', color: '#4caf50' },
                  { key: 'failed', label: '失败', color: '#ef5f6b' },
                ].map((item) => (
                  <Col span={12} key={item.key}>
                    <div className="subsys-card">
                      <div className="subsys-head">
                        <span>{item.label}</span>
                        <span style={{ color: item.color, fontWeight: 700, fontSize: 18 }}>
                          {overview?.development.task_stats?.[item.key] ?? 0}
                        </span>
                      </div>
                    </div>
                  </Col>
                ))}
              </Row>
              <div style={{ marginTop: 14 }}>
                <div style={{ fontSize: 12, color: '#7d8ea3', marginBottom: 6 }}>问题与阻塞</div>
                {overview?.issues.summary && (overview.issues.summary.open ?? 0) > 0 ? (
                  <Table
                    size="small"
                    rowKey="fingerprint"
                    pagination={false}
                    dataSource={overview.issues.open}
                    columns={issueColumns as any}
                    scroll={{ y: 168 }}
                  />
                ) : (
                  <div className="empty-note">当前没有未解决的问题</div>
                )}
              </div>
            </div>
          </Col>
        </Row>

        {/* 3. 九大子系统 */}
        <div className="panel" style={{ marginBottom: 12 }}>
          <div className="panel-title">
            <h3>九大子系统进度</h3>
            <span className="hint">
              由 FEATURE_ACCEPTANCE_MATRIX.md 计算 · 规则：VERIFIED=1.0，测试+后端=0.8，仅后端=0.6，进行中=0.35
            </span>
          </div>
          <div className="subsys-grid">
            {(overview?.subsystems ?? []).map((s) => (
              <div className="subsys-card" key={s.key}>
                <div className="subsys-head">
                  <span>{s.name}</span>
                  <span style={{ fontWeight: 700, color: s.percent >= 60 ? '#35d0ba' : s.percent > 0 ? '#f0a63c' : '#7d8ea3' }}>
                    {s.percent.toFixed(1)}%
                  </span>
                </div>
                <Progress
                  percent={s.percent}
                  showInfo={false}
                  size="small"
                  strokeColor={s.percent >= 60 ? '#35d0ba' : s.percent > 0 ? '#f0a63c' : '#2a3644'}
                  trailColor="#1a2431"
                />
                <div className="subsys-meta">
                  <span>{s.total} 项</span>
                  <span>
                    达标 {s.done} · 进行中 {s.partial} · 未开始 {s.not_started}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 4. 测试中心 + 5. 问题中心 */}
        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          <Col xs={24} xl={15}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>
                  <CheckCircleOutlined style={{ marginRight: 6, color: '#35d0ba' }} />
                  测试中心
                </h3>
                <span className="hint">
                  通过 {overview?.tests.summary.passed ?? 0} · 失败 {overview?.tests.summary.failed ?? 0} · 跳过{' '}
                  {overview?.tests.summary.skipped ?? 0}
                </span>
              </div>
              <Table
                size="small"
                rowKey="run_id"
                pagination={false}
                dataSource={overview?.tests.latest ?? []}
                columns={testColumns as any}
                locale={{ emptyText: '尚未采集到测试结果：运行 ai/test_collector.py 或 POST /api/tests/run' }}
              />
            </div>
          </Col>
          <Col xs={24} xl={9}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>
                  <WarningOutlined style={{ marginRight: 6, color: '#f0a63c' }} />
                  问题中心
                </h3>
                <span className="hint">
                  未解决 {overview?.issues.summary.open ?? 0} · 已修复 {overview?.issues.summary.fixed ?? 0}
                </span>
              </div>
              <Table
                size="small"
                rowKey="fingerprint"
                pagination={false}
                dataSource={(overview?.issues.open ?? []).slice(0, 8)}
                columns={issueColumns as any}
                locale={{ emptyText: '没有未解决的问题' }}
              />
            </div>
          </Col>
        </Row>

        {/* 6. 实时日志 + 7. 时间线 */}
        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          <Col xs={24} xl={15}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>
                  <FileTextOutlined style={{ marginRight: 6 }} />
                  实时开发日志
                </h3>
                <Space>
                  <Select
                    size="small"
                    value={logCategory}
                    style={{ width: 128 }}
                    onChange={setLogCategory}
                    options={[
                      { value: 'all', label: '全部类别' },
                      ...Object.entries(overview?.events.counts ?? {})
                        .filter(([k]) => k !== 'total')
                        .map(([k, v]) => ({ value: k, label: `${k} (${v})` })),
                    ]}
                  />
                  <span className="hint">共 {events.length} 条已加载</span>
                </Space>
              </div>
              <div className="log-list">
                {filteredEvents.length === 0 ? (
                  <div className="empty-note">暂无事件。启动 Agent 或调用接口后，这里会实时滚动。</div>
                ) : (
                  filteredEvents.map((e) => (
                    <div className={`log-row sev-${e.severity}`} key={e.event_id}>
                      <span className="log-time mono">{hhmmss(e.ts)}</span>
                      <SevTag severity={e.severity} />
                      <CatTag category={e.category} />
                      <div>
                        <div className="log-title">{e.title}</div>
                        {e.message ? <div className="log-msg">{e.message}</div> : null}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </Col>
          <Col xs={24} xl={9}>
            <div className="panel" style={{ height: '100%' }}>
              <div className="panel-title">
                <h3>实时开发时间线</h3>
                <span className="hint">文件 / 测试 / Git / 任务 / 数据库 / 构建</span>
              </div>
              <div className="scroll-y">
                {timelineItems.length ? (
                  <Timeline items={timelineItems as any} />
                ) : (
                  <div className="empty-note">还没有可展示的开发里程碑事件</div>
                )}
              </div>
            </div>
          </Col>
        </Row>

        {/* 8. 项目差距分析 */}
        <div className="panel">
          <div className="panel-title">
            <h3>项目差距分析</h3>
            <span className="hint">与《攻方最终落地能力说明》逐项对照，数据来自验收矩阵</span>
          </div>
          <Row gutter={[10, 10]} style={{ marginBottom: 12 }}>
            {[
              { key: 'verified', label: '已验收', value: gaps?.summary.verified ?? 0, color: '#35d0ba' },
              { key: 'partial', label: '部分实现', value: gaps?.summary.partial ?? 0, color: '#f0a63c' },
              { key: 'not_started', label: '尚未实现', value: gaps?.summary.not_started ?? 0, color: '#7d8ea3' },
              { key: 'blocked', label: '受阻', value: gaps?.summary.blocked ?? 0, color: '#ef5f6b' },
            ].map((item) => (
              <Col xs={12} md={6} key={item.key}>
                <div className="subsys-card">
                  <div className="subsys-head">
                    <span>{item.label}</span>
                    <span style={{ color: item.color, fontWeight: 700, fontSize: 18 }}>{item.value}</span>
                  </div>
                </div>
              </Col>
            ))}
          </Row>
          <Segmented
            value={gapView}
            onChange={(v) => setGapView(String(v))}
            options={[
              { label: `部分实现 (${gaps?.summary.partial ?? 0})`, value: 'partial' },
              { label: `已验收 (${gaps?.summary.verified ?? 0})`, value: 'verified' },
              { label: `尚未实现 (${gaps?.summary.not_started ?? 0})`, value: 'not_started' },
              { label: `受阻 (${gaps?.summary.blocked ?? 0})`, value: 'blocked' },
            ]}
            style={{ marginBottom: 10 }}
          />
          <Table
            size="small"
            rowKey="id"
            pagination={{ pageSize: 12, size: 'small', hideOnSinglePage: true }}
            dataSource={((gaps as any)?.[gapView] ?? []) as GapRow[]}
            columns={gapColumns as any}
            expandable={{
              expandedRowRender: (row: GapRow) => (
                <div className="mono" style={{ fontSize: 11.5, color: '#9db0c5' }}>
                  数据库 {row.database} · 得分 {row.score.toFixed(2)} · 备注：{row.note || '—'}
                </div>
              ),
            }}
            locale={{ emptyText: '该分类下暂无功能项' }}
          />
        </div>
      </div>
    </div>
  )
}
