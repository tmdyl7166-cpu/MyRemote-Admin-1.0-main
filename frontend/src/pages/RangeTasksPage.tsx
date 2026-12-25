import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tabs, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'
import { listTasks } from '../services/tasks'
import { getRangeOverview, type RangeTarget } from '../services/range'
import { errorMessage } from '../services/http'
import type { ApiTask } from '../types/api'

const STATUS_COLOR: Record<string, string> = {
  DRAFT: 'default',
  PENDING_APPROVAL: 'gold',
  APPROVED: 'blue',
  EXECUTING: 'processing',
  COMPLETED: 'success',
  FAILED: 'error',
  REJECTED: 'red',
  CANCELLED: 'default',
  PAUSED: 'warning',
}

const STAGES = ['待验证', '等待执行', '执行中', '结果整理', '已完成']
const ABNORMAL = ['授权失败', '目标不可达', '执行失败', '等待人工处理', '已取消', '已超时']

export default function RangeTasksPage() {
  const navigate = useNavigate()
  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [taskRows, overview] = await Promise.all([listTasks(), getRangeOverview()])
      setTasks(taskRows)
      setTargets(overview.targets)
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

  return (
    <div className="page-wrap">
      <PageHeader
        title="任务管理与执行监控"
        subtitle="现存任务系统的真实任务清单 + 靶场目标当前状态。靶场维度任务调度尚未接入，两者不混算。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/range/test-config')}>远程测试配置</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Tabs
        items={[
          {
            key: 'monitor',
            label: '靶场任务监控口径',
            children: (
              <>
                <NotConnected title="靶场任务执行尚未落地">
                  现在没有任何一条真实任务是由「远程靶场目标」发起并执行的：没有 <span className="mono">range_tasks</span>、
                  没有执行节点、没有执行器回传。下面给的是口径定义与当前真实的目标状态，不用假任务填充表格。
                </NotConnected>
                <PanelCard title="任务状态口径" hint="后续 range 任务必须落在这两组状态里，不能只写「成功/失败」">
                  <div className="kv-grid">
                    <div>
                      <div className="muted" style={{ fontSize: 12 }}>正常流程</div>
                      <Space size={4} wrap>
                        {STAGES.map((s) => (
                          <Tag key={s} color="blue">{s}</Tag>
                        ))}
                      </Space>
                    </div>
                    <div>
                      <div className="muted" style={{ fontSize: 12 }}>异常状态</div>
                      <Space size={4} wrap>
                        {ABNORMAL.map((s) => (
                          <Tag key={s} color="red">{s}</Tag>
                        ))}
                      </Space>
                    </div>
                  </div>
                </PanelCard>
                <PanelCard title="目标当前状态（真实）" hint="如果目标不可达，任务应显示「目标不可达」，而不是假设已经执行">
                  <Table
                    size="small"
                    rowKey="target_ref"
                    dataSource={targets}
                    pagination={false}
                    columns={[
                      { title: '目标', dataIndex: 'name' },
                      { title: '编号', dataIndex: 'target_ref', render: (v) => <span className="mono">{v}</span> },
                      { title: '连通', dataIndex: 'connection_status_label', render: (v) => <Tag>{v}</Tag> },
                      { title: '防御日志', dataIndex: 'defense_log_status_label', render: (v) => <Tag>{v}</Tag> },
                      {
                        title: '最近检查',
                        dataIndex: 'last_checked_at',
                        render: (v) => <span className="muted">{v ? String(v).slice(0, 19).replace('T', ' ') : '未检查'}</span>,
                      },
                    ]}
                  />
                </PanelCard>
              </>
            ),
          },
          {
            key: 'existing',
            label: `现有任务系统（${tasks.length}）`,
            children: (
              <PanelCard title="现有测试任务" hint="来自 GET /api/v1/tasks，是控制中心真实任务，不是靶场任务">
                <Table
                  size="small"
                  rowKey="task_id"
                  loading={loading}
                  dataSource={tasks}
                  pagination={{ pageSize: 10, showSizeChanger: false }}
                  columns={[
                    { title: '任务', dataIndex: 'name', render: (v, row) => <Typography.Text style={{ fontSize: 13 }}>{v}<div className="mono muted" style={{ fontSize: 12 }}>{row.task_id}</div></Typography.Text> },
                    { title: '项目', dataIndex: 'campaign_name', render: (v) => v ?? '—' },
                    { title: '目标', dataIndex: 'target', render: (v) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
                    { title: '状态', dataIndex: 'status', render: (v) => <Tag color={STATUS_COLOR[v] ?? 'default'}>{v}</Tag> },
                    { title: '创建时间', dataIndex: 'created_at', render: (v) => <span className="muted">{String(v).slice(0, 19).replace('T', ' ')}</span> },
                    { title: '操作', render: (_, row) => <Button size="small" type="link" onClick={() => navigate('/tasks')}>{row.task_id ? '去任务页' : '—'}</Button> },
                  ]}
                />
              </PanelCard>
            ),
          },
        ]}
      />
    </div>
  )
}
