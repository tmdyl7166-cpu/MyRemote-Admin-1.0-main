import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { findPageCapability } from '../config/pageCapabilities'
import { listTools, listRunners } from '../services/tools'
import { listCapabilities, getCapabilityInventory } from '../services/capabilities'
import { errorMessage } from '../services/http'
import type { ApiRunner, ApiTool, CapabilityCatalogItem, CapabilityInventory } from '../types/api'

interface CategoryRow {
  category: string
  toolCount: number
  runnableCount: number
  capabilityAvailable: number
  capabilityPlanned: number
}

export default function CapabilitiesOverviewPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [tools, setTools] = useState<ApiTool[]>([])
  const [runners, setRunners] = useState<ApiRunner[]>([])
  const [capabilities, setCapabilities] = useState<CapabilityCatalogItem[]>([])
  const [inventory, setInventory] = useState<CapabilityInventory | null>(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const load = useCallback(async () => {
    setLoading(true)
    const nextErrors: Record<string, string> = {}
    const results = await Promise.allSettled([
      listTools(),
      listRunners(),
      listCapabilities(),
      getCapabilityInventory(),
    ])
    const [toolsRes, runnersRes, capabilitiesRes, inventoryRes] = results
    if (toolsRes.status === 'fulfilled') setTools(Array.isArray(toolsRes.value) ? toolsRes.value : [])
    else nextErrors.tools = errorMessage(toolsRes.reason)
    if (runnersRes.status === 'fulfilled') setRunners(Array.isArray(runnersRes.value) ? runnersRes.value : [])
    else nextErrors.runners = errorMessage(runnersRes.reason)
    if (capabilitiesRes.status === 'fulfilled') setCapabilities(Array.isArray(capabilitiesRes.value) ? capabilitiesRes.value : [])
    else nextErrors.capabilities = errorMessage(capabilitiesRes.reason)
    if (inventoryRes.status === 'fulfilled') setInventory(inventoryRes.value)
    else nextErrors.inventory = errorMessage(inventoryRes.reason)
    setErrors(nextErrors)
    setLoading(false)
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const categories = useMemo<CategoryRow[]>(() => {
    const map = new Map<string, CategoryRow>()
    tools.forEach((tool) => {
      const key = tool.category || '未分类'
      const row = map.get(key) ?? { category: key, toolCount: 0, runnableCount: 0, capabilityAvailable: 0, capabilityPlanned: 0 }
      row.toolCount += 1
      if (tool.runnable) row.runnableCount += 1
      map.set(key, row)
    })
    Object.entries(inventory?.by_category ?? {}).forEach(([key, counts]) => {
      const row = map.get(key) ?? { category: key, toolCount: 0, runnableCount: 0, capabilityAvailable: 0, capabilityPlanned: 0 }
      row.capabilityAvailable = counts.available
      row.capabilityPlanned = counts.planned
      map.set(key, row)
    })
    return [...map.values()].sort((a, b) => b.toolCount + b.capabilityAvailable - (a.toolCount + a.capabilityAvailable))
  }, [tools, inventory])

  const categoryColumns: TableColumnsType<CategoryRow> = [
    { title: '分类', dataIndex: 'category' },
    { title: '工具数', dataIndex: 'toolCount', width: 100 },
    { title: '可运行工具', dataIndex: 'runnableCount', width: 120 },
    { title: '可用能力', dataIndex: 'capabilityAvailable', width: 110 },
    { title: '规划能力', dataIndex: 'capabilityPlanned', width: 110 },
  ]

  const toolColumns: TableColumnsType<ApiTool> = [
    { title: '工具', dataIndex: 'name', render: (value: string, row) => <Link to="/capabilities/registry">{value} <span className="mono muted">{row.tool_id}</span></Link> },
    { title: '分类', dataIndex: 'category', width: 160 },
    { title: '版本', dataIndex: 'version', width: 100 },
    { title: '执行状态', dataIndex: 'execution_status', width: 150 },
    { title: '可运行', dataIndex: 'runnable', width: 100, render: (value: boolean) => (value ? <Tag color="green">是</Tag> : <Tag>否</Tag>) },
  ]

  const errorEntries = Object.entries(errors)

  return (
    <div className="page-wrap capabilities-overview-page" data-page-id={page?.id ?? 'capabilities-overview'}>
      <PageHeader
        title="工具总览"
        subtitle="工具与能力中心 · 工具是可调用的执行单元；能力是由模型、工具、Agent、知识与工作流等组成的可复用功能组合"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新真实数据
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="复用现有 Tool Registry 与能力目录，不新建第二套工具系统"
        description="下方统计全部来自现有真实接口 GET /api/v1/tools、/tools/runners、/capabilities 与 /capabilities/inventory；统一 AI 能力组合、依赖与验证（P7）尚未实现，明确标记为 PLANNED。"
      />

      {errorEntries.length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="部分工具/能力接口加载失败"
          description={errorEntries.map(([k, v]) => `${k}：${v}`).join('；')}
        />
      ) : null}

      {loading && tools.length === 0 && !inventory ? <PageLoading label="正在读取工具注册表与能力目录…" /> : null}

      <div className="stat-grid p2-stat-grid">
        <StatCard
          title="已登记工具"
          value={errors.tools ? '—' : tools.length}
          color="#2563eb"
          foot={errors.tools ? `加载失败：${errors.tools}` : `其中可运行 ${tools.filter((t) => t.runnable).length} 个`}
        />
        <StatCard
          title="可用能力"
          value={errors.inventory ? '—' : inventory?.available ?? '—'}
          color="#10b981"
          foot={errors.inventory ? `加载失败：${errors.inventory}` : `能力总数 ${inventory?.total ?? '—'} · 规划 ${inventory?.planned ?? '—'}`}
        />
        <StatCard
          title="已注册执行器"
          value={errors.runners ? '—' : runners.length}
          color="#8b5cf6"
          foot={errors.runners ? `加载失败：${errors.runners}` : '来自真实 GET /api/v1/tools/runners'}
        />
        <StatCard
          title="能力目录条目"
          value={errors.capabilities ? '—' : capabilities.length}
          color="#f59e0b"
          foot={errors.capabilities ? `加载失败：${errors.capabilities}` : '来自真实 GET /api/v1/capabilities'}
        />
      </div>

      <div className="two-col">
        <PanelCard title="真实功能入口" hint={<Tag>复用既有页面</Tag>}>
          <div className="entry-link-grid">
            <Link className="entry-link-card" to="/capabilities/registry">
              <b>工具注册表</b>
              <span>现有 Tool Registry · 工具列表与启停配置</span>
            </Link>
            <Link className="entry-link-card" to="/capabilities/lifecycle">
              <b>工具生命周期</b>
              <span>状态机、执行记录、健康检查与导入审核</span>
            </Link>
            <Link className="entry-link-card" to="/capabilities/catalog">
              <b>能力目录</b>
              <span>现有攻方能力中心（能力目录/工具台账/工具接入）</span>
            </Link>
          </div>
          <Alert
            style={{ marginTop: 12 }}
            type="warning"
            showIcon
            message="统一 AI 能力组合 / 依赖 / 验证尚未实现"
            description="能力组合、能力依赖与能力验证页面当前为 PLANNED（P7），不会发起真实调用或验证任务。"
          />
          <Space wrap style={{ marginTop: 12 }}>
            <Link to="/capabilities/compositions">能力组合（PLANNED）</Link>
            <Link to="/capabilities/binding-dependencies">能力依赖（PLANNED）</Link>
            <Link to="/capabilities/validation">能力验证（PLANNED）</Link>
          </Space>
        </PanelCard>

        <PanelCard title="分类分布（真实聚合）" hint={<Tag>工具 + 能力</Tag>}>
          {categories.length ? (
            <Table rowKey="category" size="small" pagination={false} columns={categoryColumns} dataSource={categories} />
          ) : loading ? (
            <PageLoading label="加载分类…" />
          ) : (
            <PageError message={errors.tools ?? errors.inventory ?? '暂无真实分类数据'} onRetry={() => void load()} />
          )}
        </PanelCard>
      </div>

      <PanelCard title="工具注册表摘要" hint={<Tag>GET /api/v1/tools</Tag>} extra={<Link to="/capabilities/registry">打开完整工具注册表</Link>}>
        {tools.length ? (
          <Table rowKey="id" size="small" pagination={{ pageSize: 8 }} columns={toolColumns} dataSource={tools} />
        ) : errors.tools ? (
          <PageError message={errors.tools} onRetry={() => void load()} />
        ) : (
          <div className="muted">暂无工具记录（真实接口返回空列表）。</div>
        )}
      </PanelCard>
    </div>
  )
}