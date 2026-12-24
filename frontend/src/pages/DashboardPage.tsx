import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Button, Space, Tag, Timeline } from 'antd'
import {
  AlertOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  FolderOpenOutlined,
  PlusOutlined,
  ProjectOutlined,
  SafetyOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DemoBanner from '../components/DemoBanner'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import { useBackend } from '../contexts/BackendContext'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { getAdminDashboard, parseAdminDashboard } from '../services/admin'
import { listProjects } from '../services/projects'
import { listTasks } from '../services/tasks'
import { listEvidence } from '../services/evidence'
import { listEvents } from '../services/events'
import { formatDateTime, scopeEnvironment, scopeItems, scopeOwner } from '../utils/project'
import type { AdminDashboard, ApiEvidence, ApiProject, ApiTask, ApiTaskEvent } from '../types/api'

export default function DashboardPage() {
  const navigate = useNavigate()
  const { state: backend, refresh } = useBackend()
  const { session } = useAuth()
  const isAdmin = isAdminUser(session?.user)

  const [consoleData, setConsoleData] = useState<AdminDashboard | null>(null)
  const [consoleLoading, setConsoleLoading] = useState(true)
  const [consoleError, setConsoleError] = useState<string | null>(null)

  const [realProjects, setRealProjects] = useState<ApiProject[]>([])
  const [projectsLoading, setProjectsLoading] = useState(true)
  const [projectsError, setProjectsError] = useState<string | null>(null)
  const [realTasks, setRealTasks] = useState<ApiTask[]>([])
  const [realEvidence, setRealEvidence] = useState<ApiEvidence[]>([])
  const [realEvents, setRealEvents] = useState<ApiTaskEvent[]>([])
  const [overviewLoading, setOverviewLoading] = useState(true)
  const [overviewError, setOverviewError] = useState<string | null>(null)

  const loadProjects = useCallback(async () => {
    setProjectsLoading(true)
    setProjectsError(null)
    try {
      setRealProjects(await listProjects())
    } catch (err) {
      setProjectsError(errorMessage(err))
    } finally {
      setProjectsLoading(false)
    }
  }, [])

  const loadOverview = useCallback(async () => {
    setOverviewLoading(true)
    setOverviewError(null)
    try {
      const [tasks, evidence, events] = await Promise.all([listTasks(), listEvidence({ limit: 200 }), listEvents({ limit: 8 })])
      setRealTasks(tasks)
      setRealEvidence(evidence)
      setRealEvents(events)
    } catch (err) {
      setOverviewError(errorMessage(err))
    } finally {
      setOverviewLoading(false)
    }
  }, [])

  // 控制台聚合：单一请求拿到全部真实计数（后端 /admin/dashboard）
  const loadConsole = useCallback(async () => {
    setConsoleLoading(true)
    setConsoleError(null)
    try {
      setConsoleData(parseAdminDashboard(await getAdminDashboard()))
    } catch (err) {
      setConsoleData(null)
      setConsoleError(errorMessage(err))
    } finally {
      setConsoleLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadProjects()
    void loadOverview()
    void loadConsole()
  }, [loadProjects, loadOverview, loadConsole])

  const currentProject = realProjects[0] ?? null
  const openProjects = realProjects.filter((p) => p.status !== 'archived' && p.status !== 'completed').length
  const runningTasks = realTasks.filter((t) => t.status === 'PAUSED').length
  const pendingApprovals = realTasks.filter((t) => t.status === 'SUBMITTED').length
  const pendingHashCount = realEvidence.filter((e) => e.hash_verification_status === 'pending').length
  const mismatchHashCount = realEvidence.filter((e) => e.hash_verification_status === 'mismatch').length

  const taskSummary = [
    { label: '待提交审批', count: realTasks.filter((t) => t.status === 'PLANNED').length, color: '#64748b' },
    { label: '待审批（SUBMITTED）', count: pendingApprovals, color: '#d97706' },
    { label: '已批准待执行', count: realTasks.filter((t) => t.status === 'APPROVED').length, color: '#2563eb' },
    { label: '已暂停', count: runningTasks, color: '#0891b2' },
    { label: '已执行', count: realTasks.filter((t) => t.status === 'EXECUTED').length, color: '#16a34a' },
    { label: '执行失败', count: realTasks.filter((t) => t.status === 'FAILED').length, color: '#dc2626' },
  ]

  const systemRows = [
    { name: '前端管理界面', status: '运行中', ok: true, detail: '认证、项目、环境、场景、工具、证据与任务均已接入真实后端 API' },
    { name: '后端 API 服务', status: backend.connected ? '已连接' : '未连接', ok: backend.connected, detail: backend.message },
    {
      name: '数据库（SQLite）',
      status: backend.database === 'ok' ? '正常' : backend.connected ? '未知' : '未连接',
      ok: backend.database === 'ok',
      detail:
        backend.database === 'ok'
          ? '后端健康检查 /api/v1/health 报告数据库可用'
          : backend.connected
            ? '后端健康检查未报告数据库可用状态'
            : '后端不可用，无法获取数据库状态',
    },
    { name: '测试执行节点', status: '尚未接入执行节点', ok: false, detail: '后端尚无执行节点注册与调度接口，当前仅在本地受限执行环境运行内置 Runner' },
    { name: 'UDA-Manager 只读接口', status: '尚未连接', ok: false, detail: '防御方为独立项目，仅允许通过认证只读 API 对接（Phase 1.4 后）' },
    { name: 'AI 引擎（可选，非启动依赖）', status: '可选 AI 能力未启用', ok: false, detail: 'llama.cpp / OpenHands / Gemini CLI 均未配置，不影响核心功能' },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="Dashboard · 项目总览"
        subtitle="当前测试项目、任务执行、防御情况与系统运行状态一览"
        extra={
          <Space>
            {isAdmin ? (
              <Button icon={<PlusOutlined />} type="primary" onClick={() => navigate('/projects')}>
                新建测试项目
              </Button>
            ) : (
              <Tag color="gold">观察者只读：无创建/执行权限</Tag>
            )}
            <Button
              icon={<FileSearchOutlined />}
              loading={projectsLoading || consoleLoading}
              onClick={() => {
                void refresh()
                void loadProjects()
                void loadOverview()
                void loadConsole()
              }}
            >
              刷新数据
            </Button>
          </Space>
        }
      />
      <DemoBanner type="info" text="测试项目、测试任务、测试证据、最近事件与待审批数量均为后端真实数据（可追溯到 /api/v1/projects、/api/v1/tasks、/api/v1/evidence、/api/v1/events）；防御情况、执行节点与 AI 引擎尚未接入，相关区域只显示“尚未连接/未启用”，不展示伪造统计。" />

      <PanelCard
        title="管理员控制台 · 真实聚合"
        hint={
          <Space size={6}>
            <DataSourceTag source="real" text="Real · /api/v1/admin/dashboard" />
            {consoleData && <Tag color="default">数据生成于 {formatDateTime(consoleData.generated_at)}</Tag>}
          </Space>
        }
        extra={
          <Button type="link" size="small" loading={consoleLoading} onClick={() => void loadConsole()}>
            重新聚合
          </Button>
        }
      >
        {consoleError && (
          <Alert
            type="error"
            showIcon
            message="控制台聚合数据加载失败"
            description={consoleError}
            action={<Button size="small" onClick={() => void loadConsole()}>重试</Button>}
            style={{ marginBottom: 12 }}
          />
        )}
        {consoleLoading && !consoleData && !consoleError && <div className="muted">正在向后端聚合一屏数据…</div>}
        {consoleData && (
          <>
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div className="kv-item"><div className="kv-label">项目</div><div className="kv-value">{consoleData.projects.total}</div></div>
              <div className="kv-item"><div className="kv-label">环境 / 目标</div><div className="kv-value">{consoleData.environments.total} / {consoleData.environments.targets}</div></div>
              <div className="kv-item"><div className="kv-label">隔离已验证环境</div><div className="kv-value">{consoleData.environments.isolation_verified}</div></div>
              <div className="kv-item"><div className="kv-label">连接检查记录</div><div className="kv-value">{consoleData.environments.last_checks}</div></div>
              <div className="kv-item"><div className="kv-label">工具 / 凭据引用</div><div className="kv-value">{consoleData.capabilities.tools_total} / {consoleData.capabilities.credentials_total}</div></div>
              <div className="kv-item"><div className="kv-label">任务（待审批）</div><div className="kv-value">{consoleData.tasks.total}（{consoleData.tasks.pending_approval}）</div></div>
              <div className="kv-item"><div className="kv-label">证据</div><div className="kv-value">{consoleData.evidence.total}</div></div>
              <div className="kv-item"><div className="kv-label">当前查看身份</div><div className="kv-value">{consoleData.viewer.role === 'admin' ? '管理员' : '观察者（只读）'}</div></div>
            </div>

            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 10 }}>
              {Object.entries(consoleData.environments.by_status).length === 0 && <span className="muted">暂无环境状态</span>}
              {Object.entries(consoleData.environments.by_status).map(([status, count]) => (
                <Tag key={status} color="blue">环境 {status} × {count}</Tag>
              ))}
              {Object.entries(consoleData.tasks.by_status).map(([status, count]) => (
                <Tag key={status} color="geekblue">任务 {status} × {count}</Tag>
              ))}
              {Object.entries(consoleData.capabilities.credentials_by_status).map(([status, count]) => (
                <Tag key={status} color="purple">凭据 {status} × {count}</Tag>
              ))}
            </div>

            <Alert
              type="warning"
              showIcon
              message="尚未实现的模块按真实状态显示，不记为 0"
              description={
                <div>
                  <div>发现项：{consoleData.findings.implemented ? `已实现（${consoleData.findings.total}）` : consoleData.findings.note ?? '尚未实现'}</div>
                  <div>报告：{consoleData.reports.implemented ? `已实现（${consoleData.reports.total}）` : consoleData.reports.note ?? '尚未实现'}</div>
                  <div>防御情报：{consoleData.defense.implemented ? '已接入' : consoleData.defense.note ?? '尚未接入'}</div>
                </div>
              }
            />
            <div className="muted" style={{ marginTop: 8 }}>
              数据来源表：{consoleData.data_sources.join('、')}
            </div>
          </>
        )}
      </PanelCard>

      <div className="stat-grid">
        <StatCard
          title="测试项目"
          value={realProjects.length}
          icon={<ProjectOutlined />}
          color="#2563eb"
          foot={projectsError ? `项目加载失败：${projectsError}` : `后端真实项目，未归档/未完成 ${openProjects} 个`}
          onClick={() => navigate('/projects')}
        />
        <StatCard title="测试任务" value={realTasks.length} icon={<ThunderboltOutlined />} color="#0891b2" foot={overviewError ? `任务加载失败：${overviewError}` : `已批准待执行 ${realTasks.filter((t) => t.status === 'APPROVED').length} 个，已暂停 ${runningTasks} 个`} onClick={() => navigate('/tasks')} />
        <StatCard title="测试证据" value={realEvidence.length} icon={<FolderOpenOutlined />} color="#7c3aed" foot={overviewError ? `证据加载失败：${overviewError}` : `待校验 ${pendingHashCount} 条，哈希不一致 ${mismatchHashCount} 条`} onClick={() => navigate('/evidence')} />
        <StatCard title="待审批事项" value={pendingApprovals} icon={<ClockCircleOutlined />} color="#d97706" foot="SUBMITTED 状态任务，需超级管理员审批" onClick={() => navigate('/tasks')} />
      </div>

      <div className="two-col">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <PanelCard
            title="当前测试项目"
            hint={<DataSourceTag source="real" />}
            extra={<Button type="link" size="small" onClick={() => navigate('/projects')}>查看全部项目</Button>}
          >
            {projectsError && (
              <Alert
                type="error"
                showIcon
                style={{ marginBottom: 12 }}
                message="真实项目数据加载失败"
                description={projectsError}
                action={<Button size="small" onClick={() => void loadProjects()}>重试</Button>}
              />
            )}
            {projectsLoading && !currentProject && !projectsError && <div className="muted">正在加载真实项目数据…</div>}
            {!projectsLoading && !projectsError && !currentProject && (
              <div className="empty-hint">后端暂无测试项目，可在「测试项目管理」中创建。</div>
            )}
            {currentProject && (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ fontSize: 16, fontWeight: 600 }}>{currentProject.name}</div>
                    <div className="muted" style={{ marginTop: 4 }}>
                      项目编号：{currentProject.campaign_id} · 负责人：{scopeOwner(currentProject.scope) || '—'}
                    </div>
                  </div>
                  <Space>
                    <StatusTag status={currentProject.status} />
                  </Space>
                </div>
                <div className="kv-grid" style={{ marginTop: 14 }}>
                  <div className="kv-item"><div className="kv-label">测试环境</div><div className="kv-value">{scopeEnvironment(currentProject.scope) || '—'}</div></div>
                  <div className="kv-item"><div className="kv-label">创建时间</div><div className="kv-value">{formatDateTime(currentProject.created_at)}</div></div>
                  <div className="kv-item"><div className="kv-label">项目状态</div><div className="kv-value"><StatusTag status={currentProject.status} /></div></div>
                  <div className="kv-item"><div className="kv-label">授权范围条目</div><div className="kv-value">{scopeItems(currentProject.scope).length} 项</div></div>
                </div>
                <div className="muted" style={{ marginTop: 12 }}>
                  项目说明：{currentProject.description || '—'}
                </div>
                <div className="muted" style={{ marginTop: 8 }}>
                  授权范围：{scopeItems(currentProject.scope).join('；') || '未填写'}
                </div>
              </>
            )}
          </PanelCard>

          <PanelCard
            title="最近测试活动"
            hint={<DataSourceTag source="real" />}
            extra={<Button type="link" size="small" onClick={() => navigate('/tasks')}>查看任务与事件</Button>}
          >
            {overviewError && (
              <Alert
                type="error"
                showIcon
                style={{ marginBottom: 12 }}
                message="真实事件加载失败"
                description={overviewError}
                action={<Button size="small" onClick={() => void loadOverview()}>重试</Button>}
              />
            )}
            {overviewLoading && realEvents.length === 0 && !overviewError && <div className="muted">正在加载真实事件…</div>}
            {!overviewLoading && !overviewError && realEvents.length === 0 && (
              <div className="empty-hint">后端暂无任务事件记录，可在「测试任务管理」中创建并提交任务。</div>
            )}
            {realEvents.length > 0 && (
              <Timeline
                className="timeline-compact"
                items={realEvents.map((ev) => ({
                  color: ['FAILED', 'REJECTED', 'BLOCKED', 'CANCELLED'].includes(ev.status) ? 'red' : ['APPROVED', 'EXECUTED', 'RECEIVED'].includes(ev.status) ? 'green' : 'blue',
                  children: (
                    <div>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                        <span style={{ fontWeight: 500 }}>{ev.event_type}</span>
                        <StatusTag status={ev.status} />
                        <span className="muted">{formatDateTime(ev.created_at)}</span>
                      </div>
                      <div className="muted" style={{ marginTop: 2 }}>
                        {ev.message || ev.action} · 任务 {ev.task_id ?? '—'} · 来源 {ev.source}
                        {ev.evidence_ids.length > 0 ? ` · 证据 ${ev.evidence_ids.join(', ')}` : ''}
                      </div>
                    </div>
                  ),
                }))}
              />
            )}
          </PanelCard>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <PanelCard title="测试任务概览" hint={<DataSourceTag source="real" />}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
              {taskSummary.map((item) => (
                <div key={item.label} style={{ border: '1px solid #eef2f7', borderRadius: 6, padding: '10px 12px' }}>
                  <div className="muted">{item.label}</div>
                  <div style={{ fontSize: 20, fontWeight: 700, color: item.color }}>{item.count}</div>
                </div>
              ))}
            </div>
            {overviewError && <div className="muted" style={{ marginTop: 10 }}>任务数据加载失败：{overviewError}</div>}
          </PanelCard>

          <PanelCard title="防御情况概览" hint={<Tag color="default">尚未连接</Tag>}>
            <Alert
              type="info"
              showIcon
              message="尚未连接 UDA-Manager 防御情报接口"
              description="后端尚无防御事件模型与只读对接 API，因此不展示任何检测 / 拦截数量。接入后仅显示 UDA-Manager 只读接口返回的真实数据。"
            />
            <div className="demo-banner info" style={{ marginTop: 12 }}>
              <AlertOutlined />
              <div>
                必须区分检测与拦截：<b>DETECTED ≠ BLOCKED</b>；执行失败不等于防御成功；未发现告警也不能证明未被检测。
              </div>
            </div>
            <Button block style={{ marginTop: 12 }} icon={<SafetyOutlined />} onClick={() => navigate('/defense-intelligence')}>
              进入防御情报中心
            </Button>
          </PanelCard>

          <PanelCard title="系统运行状态" hint="后端状态为真实探测结果">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {systemRows.map((row) => (
                <div key={row.name} style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                  <div>
                    <div style={{ fontSize: 13 }}>{row.name}</div>
                    <div className="muted">{row.detail}</div>
                  </div>
                  <Tag icon={row.ok ? <CheckCircleOutlined /> : <DisconnectOutlined />} color={row.ok ? 'success' : 'default'} style={{ height: 'fit-content', marginInlineEnd: 0 }}>
                    {row.status}
                  </Tag>
                </div>
              ))}
            </div>
            <div className="muted" style={{ marginTop: 10 }}>
              <ExperimentOutlined /> AI 引擎不可用时不影响核心管理功能；当前 AI 引擎未启用。
            </div>
          </PanelCard>
        </div>
      </div>
    </div>
  )
}
