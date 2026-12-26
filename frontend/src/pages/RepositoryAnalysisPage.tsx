import { useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Input, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useProjectContext } from '../contexts/ProjectContext'
import { findPageCapability } from '../config/pageCapabilities'
import type { ApiProject } from '../types/api'

export default function RepositoryAnalysisPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { projects, loading, error, refresh, selectedProjectId, setSelectedProjectId } = useProjectContext()
  const [keyword, setKeyword] = useState('')

  const filtered = useMemo(() => {
    const q = keyword.trim().toLowerCase()
    if (!q) return projects
    return projects.filter((item) =>
      [item.name, item.campaign_id, item.description ?? ''].some((value) => value.toLowerCase().includes(q)),
    )
  }, [projects, keyword])

  const columns: TableColumnsType<ApiProject> = [
    {
      title: '项目 / 仓库',
      dataIndex: 'name',
      render: (value: string, row) => (
        <Link to={`/ai-workbench/repositories/${encodeURIComponent(row.id)}`}>
          {value} <span className="mono muted">{row.campaign_id}</span>
        </Link>
      ),
    },
    { title: '状态', dataIndex: 'status', width: 120, render: (value: string) => <Tag>{value || '—'}</Tag> },
    { title: '描述', dataIndex: 'description', render: (value: string | null) => value || '—' },
    {
      title: '当前上下文',
      width: 130,
      render: (_, row) =>
        row.id === selectedProjectId ? (
          <Tag color="blue">当前项目</Tag>
        ) : (
          <Button size="small" onClick={() => setSelectedProjectId(row.id)}>
            设为当前项目
          </Button>
        ),
    },
    {
      title: '操作',
      width: 150,
      render: (_, row) => (
        <Link to={`/ai-workbench/repositories/${encodeURIComponent(row.id)}`}>查看源码画像</Link>
      ),
    },
  ]

  return (
    <div className="page-wrap repository-analysis-page" data-page-id={page?.id ?? 'ai-workbench-repository-analysis'}>
      <PageHeader
        title="仓库分析"
        subtitle="选择当前项目并进入现有 ProjectProfilePage 真实源码画像；统一 AI 仓库分析工作区待后续阶段"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void refresh()}>
              刷新项目列表
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="复用现有项目管理与源码画像真实能力"
        description="项目列表来自真实 GET /api/v1/projects（按当前用户的成员/创建关系过滤）。点击项目进入已有的静态源码画像页面（原 /projects/:id，已迁移到 /ai-workbench/repositories/:id 并保留旧链接重定向）。跨项目作用域仍由后端鉴权。"
      />

      <PanelCard
        title="项目与仓库列表"
        hint={<Tag>真实 GET /api/v1/projects</Tag>}
        extra={
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder="按名称 / 编号 / 描述筛选"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            style={{ width: 260 }}
          />
        }
      >
        {error ? (
          <PageError title="项目列表加载失败" message={error} onRetry={() => void refresh()} />
        ) : loading && projects.length === 0 ? (
          <PageLoading label="正在加载项目列表…" />
        ) : filtered.length > 0 ? (
          <Table rowKey="id" size="small" pagination={{ pageSize: 10 }} columns={columns} dataSource={filtered} />
        ) : (
          <div className="page-state-empty">
            <p>{keyword ? '没有匹配的项目。' : '当前账号暂无可见项目（真实接口返回空列表）。'}</p>
            <Link to="/system/projects">前往项目管理</Link>
          </div>
        )}
      </PanelCard>

      <PanelCard title="统一仓库分析规划（P2 不伪造能力）" hint={<Tag>后续阶段</Tag>}>
        <ul className="p2-list">
          <li>导入外部仓库 / 文件管理：PLANNED，后续阶段实现。</li>
          <li>AI 代码理解、缺陷定位、补丁生成与结果对比：依赖模型中心（P3）、Agent 中心（P5）与统一工作台（P8）。</li>
          <li>当前页面只提供真实项目选择与既有源码画像入口，不发起虚构的模型分析请求。</li>
        </ul>
      </PanelCard>
    </div>
  )
}