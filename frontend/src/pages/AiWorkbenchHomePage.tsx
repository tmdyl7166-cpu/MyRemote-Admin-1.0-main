import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useAuth, isAdminUser } from '../contexts/AuthContext'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import { listTasks } from '../services/tasks'
import { errorMessage } from '../services/http'
import type { ApiTask } from '../types/api'

export default function AiWorkbenchHomePage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { session } = useAuth()
  const { projects, selectedProjectId, selectedCampaignId, project, loading: projectLoading } = useProjectContext()
  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [tasksLoading, setTasksLoading] = useState(false)
  const [tasksError, setTasksError] = useState<string | null>(null)
  const admin = isAdminUser(session?.user)

  const loadTasks = useCallback(async () => {
    if (!session) return
    setTasksLoading(true)
    setTasksError(null)
    try {
      const list = await listTasks({ campaign_id: selectedCampaignId ?? undefined })
      setTasks(Array.isArray(list) ? list : [])
    } catch (err) {
      setTasks([])
      setTasksError(errorMessage(err))
    } finally {
      setTasksLoading(false)
    }
  }, [session, selectedCampaignId])

  useEffect(() => {
    void loadTasks()
  }, [loadTasks])

  const taskColumns: TableColumnsType<ApiTask> = [
    {
      title: '任务',
      dataIndex: 'name',
      render: (value: string, row) => (
        <Link to="/execution/tasks">
          {value} <span className="mono muted">{row.task_id}</span>
        </Link>
      ),
    },
    { title: '状态', dataIndex: 'status', width: 150, render: (value: string) => <UnifiedStatusTag raw={value} /> },
    { title: '项目', dataIndex: 'campaign_name', width: 180, render: (value: string | null) => value || '—' },
    { title: '创建时间', dataIndex: 'created_at', width: 180, render: (value: string) => value?.replace('T', ' ').slice(0, 19) || '—' },
  ]

  const currentProjectId = selectedProjectId || project?.id
  const projectProfileTo = currentProjectId ? `/ai-workbench/repositories/${encodeURIComponent(currentProjectId)}` : null

  const realEntries: Array<{ to: string; title: string; desc: string; adminOnly?: boolean }> = [
    { to: '/workflows/designer', title: '工作流设计器', desc: '现有 DAG 工作流真实编排能力（start / tool / approval / end）' },
    { to: '/capabilities/registry', title: '工具注册表', desc: 'Tool Registry、执行器与工具启停配置' },
    { to: '/execution/tasks', title: '任务管理', desc: '创建、审批、执行与查看任务' },
    { to: '/execution/queue', title: '任务队列', desc: '持久化队列、领取租约与重试' },
    { to: '/execution/workers', title: 'Worker 管理', desc: 'Worker 注册、心跳与执行状态' },
    { to: '/execution/budgets', title: '执行控制', desc: '预算台账、执行进程与取消请求' },
    { to: '/execution/evidence', title: '证据中心', desc: '执行证据记录与校验' },
    { to: '/execution/reports', title: '报告中心', desc: '任务报告生成与查看' },
    { to: '/system/projects', title: '项目管理', desc: '项目、成员与项目作用域' },
    { to: '/system/developer-center', title: 'Developer Center', desc: '接口观测、调用记录与审计', adminOnly: true },
  ]

  return (
    <div className="page-wrap ai-workbench-home-page" data-page-id={page?.id ?? 'ai-workbench-home'}>
      <PageHeader
        title="AI 开发工作台"
        subtitle="平台日常开发工作的主要入口 · 优先整合现有真实功能，不推倒重写"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={tasksLoading} onClick={() => void loadTasks()}>
              刷新真实任务
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="当前工作台已整合现有真实记录；统一模型/Agent 驱动的生成式工作台能力由后续阶段实现"
        description="P2 将 Developer Center、任务、队列、Worker、Execution Control、工作流、工具注册表、证据与报告等真实入口整合到统一工作台。模型选择、Provider 选择、Agent 协作、代码生成、任务计划与结果对比目前为 PLANNED/INTERFACE_ONLY，不提供虚假执行按钮。"
      />

      <div className="overview-context-bar">
        <span>
          当前项目：
          <b>{project?.name ?? (projectLoading ? '加载中…' : '未选择项目')}</b>
          {selectedCampaignId ? <span className="mono muted"> · {selectedCampaignId}</span> : null}
        </span>
        <span>可见项目数：<b>{projects.length}</b></span>
        <span>当前项目任务：<b>{tasksError ? '—' : tasks.length}</b></span>
        <Link to="/system/projects">管理项目</Link>
      </div>

      <div className="two-col">
        <PanelCard title="已整合的真实能力" hint={<Tag color="green">继续可用</Tag>}>
          <div className="entry-link-grid">
            {realEntries
              .filter((item) => !item.adminOnly || admin)
              .map((item) => (
                <Link key={item.to} to={item.to} className="entry-link-card">
                  <b>{item.title}</b>
                  <span>{item.desc}</span>
                </Link>
              ))}
            {projectProfileTo ? (
              <Link to={projectProfileTo} className="entry-link-card">
                <b>当前项目源码画像</b>
                <span>现有 ProjectProfilePage · 静态源码画像与结构分析</span>
              </Link>
            ) : null}
          </div>
        </PanelCard>

        <PanelCard title="统一工作台规划入口" hint={<Tag>P3+ 规划 · 不伪造能力</Tag>}>
          <ul className="p2-list">
            <li><Link to="/ai-workbench/conversations">对话与任务</Link>：沿用现有任务/工作流真实能力，统一对话式调度待 P8。</li>
            <li><Link to="/ai-workbench/code-analysis">代码分析 / 仓库分析 / 文件管理</Link>：当前复用现有项目源码画像；统一仓库分析工作区待后续阶段。</li>
            <li><Link to="/ai-workbench/code-generation">代码生成 / 代码修改</Link>：依赖模型中心（P3）与 Agent 中心（P5）。</li>
            <li><Link to="/ai-workbench/task-plan">任务计划 / Agent 协作 / 结果对比</Link>：规划能力，当前不可操作。</li>
            <li><Link to="/models">选择模型</Link> · <Link to="/providers">选择 Provider</Link> · <Link to="/agents">选择 Agent</Link>：尚未接入后端 API。</li>
          </ul>
          <Alert
            style={{ marginTop: 12 }}
            type="warning"
            showIcon
            message="统一生成式开发能力尚未实现"
            description="当前页面不会发送任何模型推理、Agent 执行或虚构生成请求。"
          />
        </PanelCard>
      </div>

      <PanelCard
        title="当前项目近期任务（真实数据）"
        hint={<Tag>GET /api/v1/tasks{selectedCampaignId ? `?campaign_id=${selectedCampaignId}` : ''}</Tag>}
        extra={<Link to="/execution/tasks">打开任务管理</Link>}
      >
        {tasksError ? (
          <PageError title="任务列表加载失败" message={tasksError} onRetry={() => void loadTasks()} />
        ) : tasksLoading && tasks.length === 0 ? (
          <PageLoading label="正在加载真实任务…" />
        ) : tasks.length > 0 ? (
          <Table rowKey="id" size="small" pagination={false} columns={taskColumns} dataSource={tasks.slice(0, 8)} />
        ) : (
          <div className="page-state-empty">
            <p>当前项目作用域下暂无任务记录（真实接口返回空列表）。</p>
            <Link to="/execution/tasks">前往任务管理创建或查看任务</Link>
          </div>
        )}
      </PanelCard>
    </div>
  )
}