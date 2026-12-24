import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Drawer,
  Input,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import { ReloadOutlined, SafetyCertificateOutlined, ToolOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import StatCard from '../components/StatCard'
import PanelCard from '../components/PanelCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import KvGrid from '../components/KvGrid'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { listRunners, listTools, updateTool } from '../services/tools'
import { formatDateTime } from '../utils/project'
import type { ApiRunner, ApiTool } from '../types/api'

const CATEGORY_LABELS: Record<string, string> = {
  web_security: 'Web 安全',
  authentication: '身份认证',
  data_integrity: '数据完整性',
}

export default function ToolRegistryPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const isSuperuser = session?.user.is_superuser === true

  const [tools, setTools] = useState<ApiTool[]>([])
  const [runners, setRunners] = useState<ApiRunner[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string>()
  const [runnableFilter, setRunnableFilter] = useState<string>()
  const [page, setPage] = useState(1)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [togglingId, setTogglingId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [toolData, runnerData] = await Promise.all([listTools(), listRunners()])
      setTools(toolData)
      setRunners(runnerData)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const detail = useMemo(() => tools.find((t) => t.id === detailId) ?? null, [tools, detailId])

  const onToggle = async (tool: ApiTool, enabled: boolean) => {
    setTogglingId(tool.id)
    try {
      const updated = await updateTool(tool.id, { enabled })
      setTools((prev) => prev.map((t) => (t.id === updated.id ? updated : t)))
      message.success(`工具 ${updated.tool_id} 已${enabled ? '启用' : '停用'}（写入后端）`)
    } catch (err) {
      message.error(`更新失败：${errorMessage(err)}`)
    } finally {
      setTogglingId(null)
    }
  }

  const filtered = useMemo(
    () =>
      tools.filter((t) => {
        const kw = keyword.trim().toLowerCase()
        const hitKw =
          !kw ||
          t.name.toLowerCase().includes(kw) ||
          t.tool_id.toLowerCase().includes(kw) ||
          t.plugin_key.toLowerCase().includes(kw) ||
          (t.purpose ?? '').toLowerCase().includes(kw)
        const runnableHit =
          !runnableFilter ||
          (runnableFilter === 'runnable' && t.runnable) ||
          (runnableFilter === 'not_runnable' && !t.runnable)
        return hitKw && (!categoryFilter || t.category === categoryFilter) && runnableHit
      }),
    [tools, keyword, categoryFilter, runnableFilter],
  )

  const columns: TableColumnsType<ApiTool> = [
    { title: '工具编号', dataIndex: 'tool_id', width: 150 },
    { title: '工具名称', dataIndex: 'name', render: (v: string, r) => <a onClick={() => setDetailId(r.id)}>{v}</a> },
    { title: '类别', dataIndex: 'category', width: 120, render: (v: string) => <Tag color="blue">{CATEGORY_LABELS[v] ?? v}</Tag> },
    { title: '插件标识（plugin_key）', dataIndex: 'plugin_key', width: 190, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '版本', dataIndex: 'version', width: 70 },
    { title: '运行时', dataIndex: 'runtime', width: 170, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
    { title: '风险等级', dataIndex: 'risk_level', width: 90, render: (v: string) => <StatusTag status={v} /> },
    { title: '授权要求', dataIndex: 'authorization_requirement', width: 140, render: (v: string) => <StatusTag status={v} /> },
    { title: '执行状态', dataIndex: 'execution_status', width: 100, render: (v: string) => <StatusTag status={v} /> },
    { title: '后端执行器', dataIndex: 'executor_available', width: 110, render: (v: boolean) => (v ? <Tag color="green">已注册</Tag> : <Tag color="red">未注册</Tag>) },
    { title: '可执行', dataIndex: 'runnable', width: 90, render: (v: boolean) => (v ? <Tag color="green">可执行</Tag> : <Tag>不可执行</Tag>) },
    {
      title: '启用',
      dataIndex: 'enabled',
      width: 90,
      render: (v: boolean, r) => (
        <Tooltip title={isSuperuser ? undefined : '仅超级管理员可启停工具'}>
          <Switch
            size="small"
            checked={v}
            loading={togglingId === r.id}
            disabled={!isSuperuser}
            onChange={(checked) => void onToggle(r, checked)}
            checkedChildren="启用"
            unCheckedChildren="停用"
          />
        </Tooltip>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 80,
      fixed: 'right',
      render: (_, r) => <Button type="link" size="small" onClick={() => setDetailId(r.id)}>详情</Button>,
    },
  ]
  return (
    <div className="page-wrap">
      <PageHeader
        title="Tool Registry · 安全测试工具中心"
        subtitle="后端真实登记的工具插件与受限执行器（数据来自 /api/v1/tools 与 /api/v1/tools/runners）"
        extra={<Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>}
      />
      <div className="demo-banner danger">
        <SafetyCertificateOutlined />
        <div>
          工具必须由后端代码注册受限执行器并登记到数据库后才能被任务调用；本页面不提供新增执行器入口，
          禁止模型直接获得不受限制的系统终端、文件系统和网络访问权限。
        </div>
      </div>

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="工具注册表加载失败"
          description={loadError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      <div className="stat-grid">
        <StatCard title="已登记工具" value={tools.length} icon={<ToolOutlined />} color="#2563eb" foot="数据库真实登记记录" />
        <StatCard title="可执行工具" value={tools.filter((t) => t.runnable).length} icon={<ToolOutlined />} color="#16a34a" foot="启用 + 可用 + 执行器已注册" onClick={() => { setRunnableFilter('runnable'); setPage(1) }} />
        <StatCard title="不可执行工具" value={tools.filter((t) => !t.runnable).length} icon={<SafetyCertificateOutlined />} color="#d97706" foot="停用 / 无执行器" onClick={() => { setRunnableFilter('not_runnable'); setPage(1) }} />
        <StatCard title="后端已注册执行器" value={runners.length} icon={<ToolOutlined />} color="#7c3aed" foot="代码中真实注册的受限执行器" />
      </div>

      <div className="filter-bar">
        <Input.Search placeholder="搜索工具编号 / 名称 / plugin_key" allowClear style={{ width: 280 }} value={keyword} onChange={(e) => { setKeyword(e.target.value); setPage(1) }} />
        <Select placeholder="工具类别" allowClear style={{ width: 150 }} value={categoryFilter} onChange={(v) => { setCategoryFilter(v); setPage(1) }} options={Array.from(new Set(tools.map((t) => t.category))).map((c) => ({ label: CATEGORY_LABELS[c] ?? c, value: c }))} />
        <Select placeholder="可执行状态" allowClear style={{ width: 140 }} value={runnableFilter} onChange={(v) => { setRunnableFilter(v); setPage(1) }} options={[{ label: '可执行', value: 'runnable' }, { label: '不可执行', value: 'not_runnable' }]} />
        <div className="filter-spacer" />
        <span className="muted">共 {filtered.length} 个真实工具</span>
      </div>

      <PanelCard title="测试工具清单" hint={<DataSourceTag source="real" />}>
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={filtered}
          scroll={{ x: 1700 }}
          locale={{ emptyText: <div className="empty-hint">{loadError ? '工具注册表加载失败' : '暂无已登记工具，请先执行数据库迁移 0003'}</div> }}
          pagination={{ current: page, pageSize: 6, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }}
        />
      </PanelCard>

      <PanelCard title="后端已注册的受限执行器（代码级注册表）" hint={<DataSourceTag source="real" />}>
        <Table<ApiRunner>
          rowKey="runner_key"
          size="middle"
          pagination={false}
          dataSource={runners}
          locale={{ emptyText: <div className="empty-hint">后端未注册任何执行器</div> }}
          columns={[
            { title: 'runner_key', dataIndex: 'runner_key', width: 190, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            { title: '名称', dataIndex: 'name', width: 240 },
            { title: '版本', dataIndex: 'version', width: 80 },
            { title: '类别', dataIndex: 'category', width: 130 },
            { title: '运行时', dataIndex: 'runtime', width: 180, render: (v: string) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            { title: '最大请求数', dataIndex: 'default_max_requests', width: 100, align: 'center' as const },
            { title: '最大文件字节', dataIndex: 'default_max_file_bytes', width: 120, align: 'center' as const },
            { title: '用途', dataIndex: 'purpose' },
          ]}
        />
      </PanelCard>
      <Drawer
        title={detail ? `工具详情 · ${detail.tool_id}` : '工具详情'}
        open={!!detailId}
        onClose={() => setDetailId(null)}
        width={620}
        extra={<DataSourceTag source="real" />}
      >
        {detail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <KvGrid
              items={[
                { label: '工具编号', value: detail.tool_id },
                { label: '工具名称', value: detail.name },
                { label: '类别 / 版本', value: `${CATEGORY_LABELS[detail.category] ?? detail.category} / ${detail.version}` },
                { label: '插件标识', value: <span className="mono">{detail.plugin_key}</span> },
                { label: '运行时', value: <span className="mono">{detail.runtime}</span> },
                { label: '风险等级', value: <StatusTag status={detail.risk_level} /> },
                { label: '授权要求', value: <StatusTag status={detail.authorization_requirement} /> },
                { label: '执行状态', value: <StatusTag status={detail.execution_status} /> },
                { label: '后端执行器', value: detail.executor_available ? <Tag color="green">已注册</Tag> : <Tag color="red">未注册</Tag> },
                { label: '启用状态', value: detail.enabled ? <Tag color="green">已启用</Tag> : <Tag>未启用</Tag> },
                { label: '可执行（runnable）', value: detail.runnable ? <Tag color="green">可执行</Tag> : <Tag>不可执行</Tag> },
                { label: '超时（秒）', value: detail.timeout_seconds },
                { label: '更新时间', value: formatDateTime(detail.updated_at) },
              ]}
            />
            <div>
              <Typography.Text strong>用途说明</Typography.Text>
              <div style={{ marginTop: 4, fontSize: 13 }}>{detail.purpose || '—'}</div>
            </div>
            <div>
              <Typography.Text strong>环境要求（environment_requirements）</Typography.Text>
              <pre className="mono" style={{ marginTop: 6, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 6, overflowX: 'auto' }}>
                {JSON.stringify(detail.environment_requirements, null, 2)}
              </pre>
            </div>
            <div>
              <Typography.Text strong>资源限制（resource_limits）</Typography.Text>
              <pre className="mono" style={{ marginTop: 6, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 6, overflowX: 'auto' }}>
                {JSON.stringify(detail.resource_limits, null, 2)}
              </pre>
            </div>
            <div className="demo-banner info">
              <SafetyCertificateOutlined />
              <div>启停工具会真实写入后端数据库（仅超级管理员）；策略检查与审批在执行任务时由后端 Policy Engine 强制执行。</div>
            </div>
            <Space wrap>
              <Tooltip title={isSuperuser ? undefined : '仅超级管理员可启停工具'}>
                <Button type="primary" disabled={!isSuperuser} loading={togglingId === detail.id} onClick={() => void onToggle(detail, !detail.enabled)}>
                  {detail.enabled ? '停用工具' : '启用工具'}
                </Button>
              </Tooltip>
            </Space>
          </div>
        )}
      </Drawer>
    </div>
  )
}
