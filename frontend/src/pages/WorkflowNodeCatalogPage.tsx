import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { getNodeTypes, type NodeTypeGuide } from '../services/workflowEngine'
import { errorMessage } from '../services/http'
import { findPageCapability } from '../config/pageCapabilities'

interface NodeTypeRow {
  type: string
  description: string
  required_fields: string[]
  optional_fields?: string[]
}

interface FutureNodeRow {
  type: string
  label: string
  backendState: 'supported' | 'planned'
  note: string
}

const FUTURE_NODE_TYPES: FutureNodeRow[] = [
  { type: 'start', label: 'Start', backendState: 'supported', note: '当前后端支持：工作流起点。' },
  { type: 'end', label: 'End', backendState: 'supported', note: '当前后端支持：工作流终点。' },
  { type: 'tool', label: 'Tool', backendState: 'supported', note: '当前后端支持：调用已登记工具。' },
  { type: 'approval', label: 'Human Approval', backendState: 'supported', note: '当前后端支持：人工审批节点（后端类型名为 approval）。' },
  { type: 'agent', label: 'Agent', backendState: 'planned', note: '未来扩展：调用 Agent 智能体（P5 / P8 规划，P2 后端不支持执行）。' },
  { type: 'model', label: 'Model', backendState: 'planned', note: '未来扩展：调用本地/远程模型（P3 / P4 / P8 规划）。' },
  { type: 'knowledge_retrieval', label: 'Knowledge Retrieval', backendState: 'planned', note: '未来扩展：知识库检索（P6 / P8 规划）。' },
  { type: 'condition', label: 'Condition', backendState: 'planned', note: '未来扩展：条件判断。' },
  { type: 'branch', label: 'Branch', backendState: 'planned', note: '未来扩展：分支路由。' },
  { type: 'parallel', label: 'Parallel', backendState: 'planned', note: '未来扩展：并行节点。' },
  { type: 'loop', label: 'Loop', backendState: 'planned', note: '未来扩展：循环节点。' },
  { type: 'validation', label: 'Validation', backendState: 'planned', note: '未来扩展：结果校验节点。' },
  { type: 'transform', label: 'Transform', backendState: 'planned', note: '未来扩展：数据转换节点。' },
]

export default function WorkflowNodeCatalogPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [guide, setGuide] = useState<NodeTypeGuide | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setGuide(await getNodeTypes())
    } catch (err) {
      setGuide(null)
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const backendTypes = guide?.node_types ?? []
  const backendTypeSet = new Set(backendTypes.map((item) => item.type))

  const columns: TableColumnsType<NodeTypeRow> = [
    { title: '节点类型', dataIndex: 'type', width: 150, render: (value: string) => <Tag color="green" className="mono">{value}</Tag> },
    { title: '后端说明', dataIndex: 'description' },
    { title: '必填字段', dataIndex: 'required_fields', render: (value: string[]) => (value?.length ? value.map((v) => <Tag key={v} className="mono">{v}</Tag>) : '—') },
    { title: '可选字段', dataIndex: 'optional_fields', render: (value?: string[]) => (value?.length ? value.map((v) => <Tag key={v} className="mono">{v}</Tag>) : '—') },
  ]

  const futureColumns: TableColumnsType<FutureNodeRow> = [
    { title: '节点', dataIndex: 'label', width: 190, render: (value: string, row) => `${value} (${row.type})` },
    {
      title: '后端支持状态',
      dataIndex: 'backendState',
      width: 190,
      render: (value: 'supported' | 'planned', row) =>
        value === 'supported' && backendTypeSet.has(row.type) ? (
          <Tag color="green">当前后端已支持</Tag>
        ) : (
          <Tag color="default">PLANNED · 尚未支持执行</Tag>
        ),
    },
    { title: '说明', dataIndex: 'note' },
  ]

  return (
    <div className="page-wrap workflow-node-page" data-page-id={page?.id ?? 'workflows-node-config'}>
      <PageHeader
        title="节点配置与节点类型"
        subtitle="DAG 工作流中心 · 后端真实支持 start / tool / approval / end；其余节点类型仅作为未来扩展预留"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新真实节点类型
            </Button>
          </Space>
        }
      />

      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message="当前后端已支持的节点类型与未来规划节点必须区分"
        description="后端工作流引擎当前仅支持 start / tool / approval / end 四类节点（来自真实 GET /api/v1/workflows/node-types）。Agent、Condition、Parallel 等节点仅为前端口径的未来扩展预留，不代表后端已经支持执行。P2 不重写 Workflow Engine。"
      />

      {loading ? <PageLoading label="正在读取后端节点类型…" /> : null}
      {error ? <PageError title="节点类型加载失败" message={error} onRetry={() => void load()} /> : null}

      {guide ? (
        <>
          <PanelCard title="当前后端真实支持的节点类型" hint={<Tag color="green">GET /api/v1/workflows/node-types</Tag>}>
            <Table rowKey="type" size="small" pagination={false} columns={columns} dataSource={backendTypes} />
            <div className="muted" style={{ marginTop: 12 }}>
              失败策略：{guide.failure_policies?.join(' / ') || '—'}；运行状态：{guide.run_statuses?.join(' / ') || '—'}
            </div>
          </PanelCard>

          <PanelCard title="未来扩展节点类型清单" hint={<Tag>P2 仅信息架构，不宣称可执行</Tag>}>
            <Table rowKey="type" size="small" pagination={false} columns={futureColumns} dataSource={FUTURE_NODE_TYPES} />
            <div style={{ marginTop: 12 }}>
              <Link to="/workflows/designer">返回工作流设计器（现有真实编辑能力）</Link>
            </div>
          </PanelCard>
        </>
      ) : null}
    </div>
  )
}