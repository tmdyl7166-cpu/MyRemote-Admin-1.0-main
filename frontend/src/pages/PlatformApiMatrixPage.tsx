import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Button, Input, Select, Space, Spin, Table, Tag } from 'antd'
import { ApiOutlined, CheckCircleOutlined, CloseCircleOutlined, ReloadOutlined, TableOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { getPlatformApiMatrix, type ApiMatrix, type ApiMatrixRow, type WorkspaceKey } from '../services/platform'
import { errorMessage } from '../services/http'

const WORKSPACE_TEXT: Record<WorkspaceKey, string> = {
  yeling: '夜灵全局',
  redteam: '红方',
  blueteam: '蓝方',
  observer: '观察方',
}

const WORKSPACE_COLOR: Record<WorkspaceKey, string> = {
  yeling: 'geekblue',
  redteam: 'volcano',
  blueteam: 'cyan',
  observer: 'purple',
}

const METHOD_COLOR: Record<string, string> = {
  GET: 'blue',
  POST: 'green',
  PATCH: 'orange',
  PUT: 'orange',
  DELETE: 'red',
}

export default function PlatformApiMatrixPage() {
  const navigate = useNavigate()
  const [matrix, setMatrix] = useState<ApiMatrix | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [workspace, setWorkspace] = useState<string>('all')
  const [moduleKey, setModuleKey] = useState<string>('all')
  const [method, setMethod] = useState<string>('all')
  const [registered, setRegistered] = useState<string>('all')
  const [keyword, setKeyword] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await getPlatformApiMatrix()
      setMatrix(data)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const rows = useMemo(() => matrix?.rows ?? [], [matrix])

  const moduleOptions = useMemo(() => {
    const seen = new Map<string, string>()
    rows
      .filter((row) => workspace === 'all' || row.workspace === workspace)
      .forEach((row) => seen.set(row.module_key, row.module_title))
    return Array.from(seen.entries()).map(([value, label]) => ({ value, label }))
  }, [rows, workspace])

  const methods = useMemo(() => Array.from(new Set(rows.map((row) => row.method))).sort(), [rows])

  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return rows.filter((row) => {
      if (workspace !== 'all' && row.workspace !== workspace) return false
      if (moduleKey !== 'all' && row.module_key !== moduleKey) return false
      if (method !== 'all' && row.method !== method) return false
      if (registered === 'yes' && !row.registered) return false
      if (registered === 'no' && row.registered) return false
      if (kw) {
        const haystack = `${row.path} ${row.func_name ?? ''} ${row.module_title} ${row.permission_level ?? ''}`.toLowerCase()
        if (!haystack.includes(kw)) return false
      }
      return true
    })
  }, [rows, workspace, moduleKey, method, registered, keyword])

  const summary = matrix?.summary
  const filteredRegistered = filtered.filter((row) => row.registered).length

  const resetFilters = () => {
    setWorkspace('all')
    setModuleKey('all')
    setMethod('all')
    setRegistered('all')
    setKeyword('')
  }

  const columns = [
    {
      title: '工作台',
      dataIndex: 'workspace',
      width: 100,
      filters: (Object.keys(WORKSPACE_TEXT) as WorkspaceKey[]).map((key) => ({ text: WORKSPACE_TEXT[key], value: key })),
      onFilter: (value: unknown, row: ApiMatrixRow) => row.workspace === value,
      render: (value: WorkspaceKey) => <Tag color={WORKSPACE_COLOR[value]}>{WORKSPACE_TEXT[value]}</Tag>,
    },
    {
      title: '模块',
      dataIndex: 'module_title',
      width: 170,
      render: (value: string, row: ApiMatrixRow) => (
        <span>
          {value}
          <div className="muted mono" style={{ fontSize: 11 }}>{row.module_key}</div>
        </span>
      ),
    },
    {
      title: '方法',
      dataIndex: 'method',
      width: 80,
      render: (value: string) => <Tag color={METHOD_COLOR[value] ?? 'default'}>{value}</Tag>,
    },
    {
      title: '路径',
      dataIndex: 'path',
      render: (value: string) => <span className="mono" style={{ fontSize: 12 }}>{value}</span>,
    },
    {
      title: '注册状态',
      dataIndex: 'registered',
      width: 110,
      render: (value: boolean) =>
        value ? <Tag color="green">已注册</Tag> : <Tag color="red">未注册</Tag>,
    },
    {
      title: '权限等级',
      dataIndex: 'permission_level',
      width: 120,
      render: (value: string | null) =>
        value ? <Tag>{value}</Tag> : <span className="muted">UNKNOWN</span>,
    },
    {
      title: '处理函数',
      dataIndex: 'func_name',
      width: 180,
      render: (value: string | null) => <span className="mono" style={{ fontSize: 12 }}>{value ?? '—'}</span>,
    },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="统一 API 表"
        subtitle="目录里声明过的每一条接口：方法 + 路径 + 是否真的注册在运行中的后端"
        extra={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              重新核对
            </Button>
            <Button icon={<TableOutlined />} onClick={() => navigate('/platform')}>
              返回平台结构
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="这张表只回答一件事：声明的接口到底存不存在"
        description={
          <div style={{ lineHeight: 1.7 }}>
            接口身份 = <span className="mono">HTTP 方法 + 规范化路径</span>（路径参数统一成 <span className="mono">{'{}'}</span>），
            所以同一路径的 GET / PATCH 是两行。「已注册」表示该接口能在后端启动快照 <span className="mono">api_endpoints</span> 里命中真实路由；
            「未注册」表示代码里还没有这条接口，页面上对应的按钮或查询现在不可用。
            {summary ? ` 当前后端真实注册端点 ${summary.registry_active_endpoints} 条，其中 ${summary.rows} 条被本目录声明并核对。` : ''}
          </div>
        }
      />

      {error && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="统一 API 表加载失败"
          description={error}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      {summary && (
        <div className="stat-grid" style={{ marginBottom: 12 }}>
          <StatCard title="声明接口行数" value={summary.rows} icon={<ApiOutlined />} color="#2563eb" foot="方法 + 路径去重后的行数" />
          <StatCard title="已注册" value={summary.registered} icon={<CheckCircleOutlined />} color="#16a34a" foot="真实路由可命中" />
          <StatCard title="未注册" value={summary.missing} icon={<CloseCircleOutlined />} color="#dc2626" foot="代码里还没有这条接口" />
          <StatCard
            title="已筛选行数"
            value={filtered.length}
            icon={<TableOutlined />}
            color="#7c3aed"
            foot={`其中已注册 ${filteredRegistered} 条`}
          />
        </div>
      )}

      <PanelCard title="筛选" hint="按工作台、模块、方法、注册状态或关键词缩小范围">
        <div className="filter-bar">
          <Select
            style={{ minWidth: 150 }}
            value={workspace}
            onChange={(value) => {
              setWorkspace(value)
              setModuleKey('all')
            }}
            options={[
              { value: 'all', label: '全部工作台' },
              ...Object.entries(WORKSPACE_TEXT).map(([value, label]) => ({ value, label })),
            ]}
          />
          <Select
            style={{ minWidth: 190 }}
            value={moduleKey}
            onChange={setModuleKey}
            options={[{ value: 'all', label: '全部模块' }, ...moduleOptions]}
          />
          <Select
            style={{ minWidth: 130 }}
            value={method}
            onChange={setMethod}
            options={[{ value: 'all', label: '全部方法' }, ...methods.map((m) => ({ value: m, label: m }))]}
          />
          <Select
            style={{ minWidth: 140 }}
            value={registered}
            onChange={setRegistered}
            options={[
              { value: 'all', label: '注册状态不限' },
              { value: 'yes', label: '只看已注册' },
              { value: 'no', label: '只看未注册' },
            ]}
          />
          <Input
            allowClear
            style={{ width: 240 }}
            placeholder="搜索路径 / 函数 / 模块"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <Button onClick={resetFilters}>重置</Button>
          <span className="filter-spacer" />
          <span className="muted" style={{ fontSize: 12 }}>
            共 {filtered.length} 行
          </span>
        </div>
      </PanelCard>

      <div style={{ marginTop: 12 }}>
        {loading && !matrix ? (
          <div style={{ padding: 40, textAlign: 'center' }}>
            <Spin /> <span className="muted">正在读取声明接口与真实注册表…</span>
          </div>
        ) : (
          <Table<ApiMatrixRow>
            className="matrix-table"
            size="small"
            rowKey="identity"
            loading={loading}
            dataSource={filtered}
            columns={columns as never}
            scroll={{ x: 1120 }}
            pagination={{ pageSize: 20, showSizeChanger: true, showTotal: (total) => `共 ${total} 条接口` }}
            locale={{ emptyText: '没有匹配的接口行' }}
          />
        )}
      </div>
    </div>
  )
}
