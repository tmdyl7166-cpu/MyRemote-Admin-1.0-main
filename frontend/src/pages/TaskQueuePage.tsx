import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Tabs,
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  CloudSyncOutlined,
  PlusOutlined,
  ReloadOutlined,
  RetweetOutlined,
  StopOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import DataSourceTag from '../components/DataSourceTag'
import { errorMessage } from '../services/http'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import {
  cancelQueueJob,
  getQueueJob,
  getWorker,
  listQueueJobs,
  listWorkers,
  registerWorker,
  retryQueueJob,
  rotateWorkerToken,
  updateWorkerStatus,
} from '../services/taskQueue'
import type { QueueJob, QueueJobListResponse, QueueSummary, Worker, WorkerListResponse } from '../services/taskQueue'
import { formatDateTime } from '../utils/project'

const QUEUE_STATUS_META: Record<string, { color: string; label: string }> = {
  QUEUED: { color: 'gold', label: '排队中' },
  LEASED: { color: 'blue', label: '已领取' },
  RUNNING: { color: 'processing', label: '执行中' },
  SUCCEEDED: { color: 'green', label: '成功' },
  FAILED: { color: 'red', label: '失败' },
  CANCELLED: { color: 'default', label: '已取消' },
  TIMEOUT: { color: 'orange', label: '超时' },
  DEAD_LETTER: { color: 'magenta', label: '死信（重试耗尽）' },
}

const WORKER_STATUS_META: Record<string, { color: string; label: string }> = {
  online: { color: 'green', label: '在线' },
  offline: { color: 'default', label: '离线' },
  heartbeat_timeout: { color: 'orange', label: '心跳超时' },
  draining: { color: 'blue', label: '排空中' },
  disabled: { color: 'red', label: '已停用' },
}

const WORKER_EVENT_LABEL: Record<string, string> = {
  registered: '注册',
  heartbeat: '心跳恢复在线',
  status_changed: '状态变更',
  token_rotated: '令牌轮换',
  lease_renewed: '租约续期',
}

function QueueStatusTag({ status }: { status: string }) {
  const meta = QUEUE_STATUS_META[status] ?? { color: 'default', label: status }
  return <Tag color={meta.color}>{meta.label}</Tag>
}

function WorkerStatusTag({ status, reason }: { status: string; reason?: string }) {
  const meta = WORKER_STATUS_META[status] ?? { color: 'default', label: status }
  return (
    <Tooltip title={reason ?? ''}>
      <Tag color={meta.color}>{meta.label}</Tag>
    </Tooltip>
  )
}

/**
 * 任务队列与 Worker（TASK-QUEUE-001 / 迁移 0031）
 *
 * 数据全部来自 `/api/v1/task-queue/*` 与 `/api/v1/workers/*`：
 * - 队列条目是真实数据库行，状态由 Worker 领取/续租/回写驱动；
 * - 取消执行中的条目只会登记请求（effective=false），界面如实说明“本轮已产生结果”；
 * - Worker 不能人工设为 online，在线只能由心跳产生。
 */
export default function TaskQueuePage() {
  const { message, modal } = App.useApp()
  const { session } = useAuth()
  const canManage = isAdminUser(session?.user)

  const [jobs, setJobs] = useState<QueueJobListResponse | null>(null)
  const [jobsLoading, setJobsLoading] = useState(true)
  const [jobsError, setJobsError] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<string | undefined>()

  const [workers, setWorkers] = useState<WorkerListResponse | null>(null)
  const [workersLoading, setWorkersLoading] = useState(true)
  const [workersError, setWorkersError] = useState<string | null>(null)

  const [summary, setSummary] = useState<QueueSummary | null>(null)

  const [jobDetail, setJobDetail] = useState<QueueJob | null>(null)
  const [jobDetailError, setJobDetailError] = useState<string | null>(null)

  const [workerDetail, setWorkerDetail] = useState<Worker | null>(null)
  const [workerDetailError, setWorkerDetailError] = useState<string | null>(null)

  const [registerOpen, setRegisterOpen] = useState(false)
  const [registering, setRegistering] = useState(false)
  const [registerError, setRegisterError] = useState<string | null>(null)
  const [form] = Form.useForm()

  const [tokenInfo, setTokenInfo] = useState<{ workerRef: string; token: string; notice?: string } | null>(null)
  const [acting, setActing] = useState(false)

  const loadJobs = useCallback(async () => {
    setJobsLoading(true)
    setJobsError(null)
    try {
      const res = await listQueueJobs({ status: statusFilter })
      setJobs(res)
      setSummary(res.summary)
    } catch (err) {
      setJobs(null)
      setJobsError(errorMessage(err))
    } finally {
      setJobsLoading(false)
    }
  }, [statusFilter])

  const loadWorkers = useCallback(async () => {
    setWorkersLoading(true)
    setWorkersError(null)
    try {
      const res = await listWorkers()
      setWorkers(res)
    } catch (err) {
      setWorkers(null)
      setWorkersError(errorMessage(err))
    } finally {
      setWorkersLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadJobs()
  }, [loadJobs])

  useEffect(() => {
    void loadWorkers()
  }, [loadWorkers])

  // 排队与租约是随时间变化的：30 秒自动刷新，避免界面停留在过期状态
  useEffect(() => {
    const timer = window.setInterval(() => {
      void loadJobs()
      void loadWorkers()
    }, 30000)
    return () => window.clearInterval(timer)
  }, [loadJobs, loadWorkers])

  const openJob = async (jobRef: string) => {
    setJobDetailError(null)
    try {
      const res = await getQueueJob(jobRef)
      setJobDetail(res)
    } catch (err) {
      setJobDetailError(errorMessage(err))
    }
  }

  const openWorker = async (workerRef: string) => {
    setWorkerDetailError(null)
    try {
      const res = await getWorker(workerRef)
      setWorkerDetail(res)
    } catch (err) {
      setWorkerDetailError(errorMessage(err))
    }
  }

  const handleCancel = (job: QueueJob) => {
    modal.confirm({
      title: `取消队列条目 ${job.job_ref}？`,
      content:
        job.status === 'RUNNING' || job.status === 'LEASED'
          ? '该条目正在执行：取消只会登记请求，本轮已产生的执行结果会被标记为“已取消”，不会中断已在跑的进程内调用。'
          : '排队中的条目会被立即取消，不会再被 Worker 领取。',
      okText: '确认取消',
      cancelText: '返回',
      onOk: async () => {
        setActing(true)
        try {
          const res = await cancelQueueJob(job.job_ref)
          if (res.effective === false) {
            message.warning(res.detail ?? '已登记取消请求，但执行已在进行中')
          } else {
            message.success(`已取消 ${job.job_ref}`)
          }
          await loadJobs()
        } catch (err) {
          message.error(errorMessage(err))
        } finally {
          setActing(false)
        }
      },
    })
  }

  const handleRetry = (job: QueueJob) => {
    modal.confirm({
      title: `重新入队 ${job.job_ref}？`,
      content: '只有未结束（QUEUED/LEASED/RUNNING）之外且任务仍可执行的条目才能重试；失败原因会原样显示。',
      okText: '重新入队',
      cancelText: '返回',
      onOk: async () => {
        setActing(true)
        try {
          const res = await retryQueueJob(job.job_ref)
          message.success(`已重新入队 ${res.job_ref}（第 ${res.attempt} 次尝试）`)
          await loadJobs()
        } catch (err) {
          message.error(errorMessage(err))
        } finally {
          setActing(false)
        }
      },
    })
  }

  const handleWorkerStatus = (worker: Worker, status: 'offline' | 'draining' | 'disabled') => {
    modal.confirm({
      title: `把 ${worker.worker_ref} 设为 ${WORKER_STATUS_META[status]?.label ?? status}？`,
      content: 'Worker 的 online 只能由心跳产生；停用后不再领取任务，重新启用需管理员恢复。',
      okText: '确认',
      cancelText: '返回',
      onOk: async () => {
        setActing(true)
        try {
          await updateWorkerStatus(worker.worker_ref, status)
          message.success('状态已更新')
          await loadWorkers()
          if (workerDetail?.worker_ref === worker.worker_ref) await openWorker(worker.worker_ref)
        } catch (err) {
          message.error(errorMessage(err))
        } finally {
          setActing(false)
        }
      },
    })
  }

  const handleRotate = (worker: Worker) => {
    modal.confirm({
      title: `轮换 ${worker.worker_ref} 的令牌？`,
      content: '旧令牌立即失效；新明文令牌只显示一次，请立刻配置到 Worker 本机。',
      okText: '轮换',
      cancelText: '返回',
      onOk: async () => {
        setActing(true)
        try {
          const res = await rotateWorkerToken(worker.worker_ref)
          if (res.token) {
            setTokenInfo({ workerRef: res.worker_ref, token: res.token, notice: res.token_notice })
          }
          await loadWorkers()
        } catch (err) {
          message.error(errorMessage(err))
        } finally {
          setActing(false)
        }
      },
    })
  }

  const submitRegister = async () => {
    let values: Record<string, unknown>
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    setRegistering(true)
    setRegisterError(null)
    try {
      const res = await registerWorker({
        name: String(values.name ?? ''),
        host: values.host ? String(values.host) : undefined,
        version: values.version ? String(values.version) : undefined,
        max_concurrency: typeof values.max_concurrency === 'number' ? values.max_concurrency : undefined,
        capability_tags: values.capability_tags
          ? String(values.capability_tags)
              .split(',')
              .map((tag) => tag.trim())
              .filter(Boolean)
          : undefined,
        notes: values.notes ? String(values.notes) : undefined,
      })
      if (res.token) {
        setTokenInfo({ workerRef: res.worker_ref, token: res.token, notice: res.token_notice })
      }
      setRegisterOpen(false)
      form.resetFields()
      message.success('Worker 已注册')
      await loadWorkers()
    } catch (err) {
      setRegisterError(errorMessage(err))
    } finally {
      setRegistering(false)
    }
  }

  const jobColumns: TableColumnsType<QueueJob> = [
    {
      title: '条目',
      dataIndex: 'job_ref',
      width: 210,
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Link onClick={() => void openJob(value)}>{value}</Typography.Link>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.task_id ?? row.task_pk}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '任务',
      dataIndex: 'task_name',
      render: (value: string | null, row) => (
        <Space direction="vertical" size={0}>
          <span>{value ?? '（任务已删除）'}</span>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            任务状态 {row.task_status ?? '—'}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 150,
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <QueueStatusTag status={value} />
          {row.lease_expired ? (
            <Typography.Text type="warning" style={{ fontSize: 12 }}>
              租约已过期
            </Typography.Text>
          ) : null}
          {row.cancel_requested ? (
            <Typography.Text type="warning" style={{ fontSize: 12 }}>
              已登记取消请求
            </Typography.Text>
          ) : null}
        </Space>
      ),
    },
    { title: '优先级', dataIndex: 'priority', width: 80 },
    {
      title: '尝试',
      dataIndex: 'attempt',
      width: 90,
      render: (value: number, row) => `${value}/${row.max_attempts}`,
    },
    {
      title: 'Worker',
      dataIndex: 'worker_ref',
      width: 150,
      render: (value: string | null) => value ?? '—',
    },
    {
      // 0032：执行代次 —— 每次领取 +1，旧代次回写会被后端拒绝
      title: '代次',
      dataIndex: 'generation',
      width: 80,
      render: (value: number) => `G${value ?? 1}`,
    },
    {
      // 0032：派发要求 —— 空表示不限制；有值说明只派给具备该能力的 Worker
      title: '派发要求',
      dataIndex: 'requirements',
      width: 200,
      render: (value: Record<string, unknown> | null) => {
        const entries = Object.entries(value ?? {})
        if (!entries.length) return <Typography.Text type="secondary">不限制</Typography.Text>
        return (
          <Space size={[4, 4]} wrap>
            {entries.map(([key, item]) => (
              <Tag key={key} color="blue" style={{ fontSize: 11 }}>
                {key}={Array.isArray(item) ? item.join('/') : String(item)}
              </Tag>
            ))}
          </Space>
        )
      },
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 170,
      render: (value: string | null, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text style={{ fontSize: 12 }}>建 {formatDateTime(value)}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            结 {formatDateTime(row.finished_at)}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '失败原因',
      dataIndex: 'last_error',
      ellipsis: true,
      render: (value: string | null) =>
        value ? (
          <Tooltip title={value}>
            <Typography.Text type="danger" style={{ fontSize: 12 }}>
              {value}
            </Typography.Text>
          </Tooltip>
        ) : (
          '—'
        ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 150,
      render: (_, row) => {
        const open = ['QUEUED', 'LEASED', 'RUNNING'].includes(row.status)
        return (
          <Space size={4}>
            <Button
              size="small"
              danger
              icon={<StopOutlined />}
              disabled={!open || acting}
              onClick={() => handleCancel(row)}
            >
              取消
            </Button>
            <Button
              size="small"
              icon={<RetweetOutlined />}
              disabled={open || acting}
              onClick={() => handleRetry(row)}
            >
              重试
            </Button>
          </Space>
        )
      },
    },
  ]

  const workerColumns: TableColumnsType<Worker> = [
    {
      title: 'Worker',
      dataIndex: 'worker_ref',
      width: 220,
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Link onClick={() => void openWorker(value)}>{value}</Typography.Link>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.name}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 150,
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <WorkerStatusTag status={value} reason={row.status_reason} />
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.heartbeat_age_seconds === null ? '无心跳' : `${row.heartbeat_age_seconds}s 前心跳`}
          </Typography.Text>
        </Space>
      ),
    },
    { title: '主机', dataIndex: 'host', width: 140, render: (value: string | null) => value ?? '—' },
    {
      title: '并发',
      dataIndex: 'max_concurrency',
      width: 110,
      render: (value: number, row) => `${row.running_tasks}/${value}（余 ${row.available_slots}）`,
    },
    {
      // 0032：Worker 本机自检上报的能力；未上报显示"未上报"，不假装具备
      title: '节点能力',
      dataIndex: 'os_name',
      width: 230,
      render: (_: string | null, row) => {
        if (!row.capabilities_reported) {
          return <Typography.Text type="warning">未上报</Typography.Text>
        }
        return (
          <Space direction="vertical" size={2}>
            <Typography.Text style={{ fontSize: 12 }}>
              {[row.os_name, row.arch, row.cpu_cores ? `${row.cpu_cores} 核` : null, row.memory_mb ? `${Math.round(row.memory_mb / 1024)}GB` : null]
                .filter(Boolean)
                .join(' · ') || '—'}
            </Typography.Text>
            <Space size={[4, 4]} wrap>
              {row.declared_tools.length
                ? row.declared_tools.map((tool) => (
                    <Tag key={tool} color="green" style={{ fontSize: 11 }}>
                      {tool}
                    </Tag>
                  ))
                : null}
              {row.environments.map((env) => (
                <Tag key={env} style={{ fontSize: 11 }}>
                  {env}
                </Tag>
              ))}
            </Space>
          </Space>
        )
      },
    },
    {
      title: '能力标签',
      dataIndex: 'capability_tags',
      render: (value: string[] | null) =>
        value && value.length ? value.map((tag) => <Tag key={tag}>{tag}</Tag>) : '—',
    },
    {
      title: '令牌',
      dataIndex: 'token_hint',
      width: 120,
      render: (value: string | null) => value ?? '—',
    },
    {
      title: '操作',
      key: 'actions',
      width: 230,
      render: (_, row) => (
        <Space size={4} wrap>
          <Button
            size="small"
            disabled={!canManage || acting || row.configured_status === 'draining'}
            onClick={() => handleWorkerStatus(row, 'draining')}
          >
            排空
          </Button>
          <Button
            size="small"
            danger
            disabled={!canManage || acting || row.configured_status === 'disabled'}
            onClick={() => handleWorkerStatus(row, 'disabled')}
          >
            停用
          </Button>
          <Button
            size="small"
            disabled={!canManage || acting || row.configured_status === 'offline'}
            onClick={() => handleWorkerStatus(row, 'offline')}
          >
            置离线
          </Button>
          <Button size="small" disabled={!canManage || acting} onClick={() => handleRotate(row)}>
            轮换令牌
          </Button>
        </Space>
      ),
    },
  ]

  const summaryCards = summary ? (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
      <StatCard title="队列条目" value={summary.total} foot="数据库真实行" />
      <StatCard title="排队中" value={summary.by_status.QUEUED ?? 0} foot="等待 Worker 领取" />
      <StatCard title="执行中" value={(summary.by_status.LEASED ?? 0) + (summary.by_status.RUNNING ?? 0)} foot="已领取 + 运行" />
      <StatCard title="租约过期" value={summary.expired_leases} foot="等待巡检重排" />
      <StatCard title="死信" value={summary.by_status.DEAD_LETTER ?? 0} foot="重试耗尽，需人工处理" />
      <StatCard title="Worker 在线" value={summary.workers?.by_status.online ?? 0} foot={`共 ${summary.workers_total} 个`} />
    </div>
  ) : null

  return (
    <div className="page-wrap">
      <PageHeader
        title="任务队列与 Worker"
        subtitle="持久化任务队列、Worker 注册与心跳、租约续期、取消与重试。所有状态来自数据库真实行，执行结果来自真实调用。"
        extra={
          <Space>
            <DataSourceTag source="real" text="Real · /task-queue · /workers" />
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                void loadJobs()
                void loadWorkers()
              }}
            >
              刷新
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              disabled={!canManage}
              onClick={() => {
                setRegisterError(null)
                setRegisterOpen(true)
              }}
            >
              注册 Worker
            </Button>
          </Space>
        }
      />

      {jobsError ? (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="队列数据加载失败"
          description={jobsError}
        />
      ) : null}
      {summaryCards}

      <Tabs
        defaultActiveKey="jobs"
        style={{ marginTop: 16 }}
        items={[
          {
            key: 'jobs',
            label: `队列条目${jobs ? `（${jobs.total}）` : ''}`,
            children: (
              <PanelCard
                title="队列条目"
                extra={
                  <Select
                    allowClear
                    placeholder="按状态筛选"
                    style={{ width: 180 }}
                    value={statusFilter}
                    onChange={(value) => setStatusFilter(value)}
                    options={Object.keys(QUEUE_STATUS_META).map((key) => ({
                      value: key,
                      label: QUEUE_STATUS_META[key].label,
                    }))}
                  />
                }
              >
                <Table<QueueJob>
                  rowKey="job_ref"
                  size="small"
                  loading={jobsLoading}
                  dataSource={jobs?.items ?? []}
                  columns={jobColumns}
                  pagination={{ pageSize: 10, showSizeChanger: false }}
                  locale={{ emptyText: '当前没有队列条目（新任务执行时才会入队）' }}
                />
              </PanelCard>
            ),
          },
          {
            key: 'workers',
            label: `Worker${workers ? `（${workers.total}）` : ''}`,
            children: (
              <PanelCard title="Worker 台账">
                {workersError ? (
                  <Alert type="error" showIcon message="Worker 数据加载失败" description={workersError} />
                ) : null}
                <Table<Worker>
                  rowKey="worker_ref"
                  size="small"
                  loading={workersLoading}
                  dataSource={workers?.items ?? []}
                  columns={workerColumns}
                  pagination={{ pageSize: 10, showSizeChanger: false }}
                  locale={{ emptyText: '还没有注册的 Worker' }}
                />
              </PanelCard>
            ),
          },
        ]}
      />

      <Drawer
        open={jobDetail !== null || jobDetailError !== null}
        width={620}
        title={jobDetail ? `队列条目 ${jobDetail.job_ref}` : '队列条目'}
        onClose={() => {
          setJobDetail(null)
          setJobDetailError(null)
        }}
      >
        {jobDetailError ? (
          <Alert type="error" showIcon message="加载失败" description={jobDetailError} />
        ) : jobDetail ? (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="状态">
                <QueueStatusTag status={jobDetail.status} />
              </Descriptions.Item>
              <Descriptions.Item label="任务">
                {jobDetail.task_id ?? jobDetail.task_pk}（{jobDetail.task_status ?? '—'}）
              </Descriptions.Item>
              <Descriptions.Item label="任务名">{jobDetail.task_name ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="项目">{jobDetail.campaign_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="Worker">{jobDetail.worker_ref ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="执行记录">{jobDetail.execution_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="尝试次数">
                {jobDetail.attempt}/{jobDetail.max_attempts}
              </Descriptions.Item>
              <Descriptions.Item label="租约到期">{formatDateTime(jobDetail.lease_expires_at)}</Descriptions.Item>
              <Descriptions.Item label="超时设置">{jobDetail.timeout_seconds}s</Descriptions.Item>
              <Descriptions.Item label="开始">{formatDateTime(jobDetail.started_at)}</Descriptions.Item>
              <Descriptions.Item label="结束">{formatDateTime(jobDetail.finished_at)}</Descriptions.Item>
              <Descriptions.Item label="失败原因">
                {jobDetail.last_error ? (
                  <Typography.Text type="danger">{jobDetail.last_error}</Typography.Text>
                ) : (
                  '—'
                )}
              </Descriptions.Item>
            </Descriptions>
            <Space>
              <Button
                danger
                icon={<StopOutlined />}
                disabled={!['QUEUED', 'LEASED', 'RUNNING'].includes(jobDetail.status) || acting}
                onClick={() => handleCancel(jobDetail)}
              >
                取消
              </Button>
              <Button
                icon={<RetweetOutlined />}
                disabled={['QUEUED', 'LEASED', 'RUNNING'].includes(jobDetail.status) || acting}
                onClick={() => handleRetry(jobDetail)}
              >
                重新入队
              </Button>
            </Space>
          </Space>
        ) : null}
      </Drawer>

      <Drawer
        open={workerDetail !== null || workerDetailError !== null}
        width={620}
        title={workerDetail ? `Worker ${workerDetail.worker_ref}` : 'Worker'}
        onClose={() => {
          setWorkerDetail(null)
          setWorkerDetailError(null)
        }}
      >
        {workerDetailError ? (
          <Alert type="error" showIcon message="加载失败" description={workerDetailError} />
        ) : workerDetail ? (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="状态">
                <WorkerStatusTag status={workerDetail.status} reason={workerDetail.status_reason} />
              </Descriptions.Item>
              <Descriptions.Item label="名称">{workerDetail.name}</Descriptions.Item>
              <Descriptions.Item label="主机">{workerDetail.host ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="进程">{workerDetail.process_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="版本">{workerDetail.version ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="绑定节点">{workerDetail.node_ref ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="并发">
                {workerDetail.running_tasks}/{workerDetail.max_concurrency}
              </Descriptions.Item>
              <Descriptions.Item label="最后心跳">
                {formatDateTime(workerDetail.last_heartbeat_at)}
              </Descriptions.Item>
              <Descriptions.Item label="令牌">{workerDetail.token_hint ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="令牌轮换">{formatDateTime(workerDetail.token_rotated_at)}</Descriptions.Item>
            </Descriptions>

            <PanelCard title={`未结束条目（${workerDetail.open_jobs?.length ?? 0}）`}>
              <Table<QueueJob>
                rowKey="job_ref"
                size="small"
                pagination={false}
                dataSource={workerDetail.open_jobs ?? []}
                columns={[
                  { title: '条目', dataIndex: 'job_ref' },
                  { title: '状态', dataIndex: 'status', render: (value: string) => <QueueStatusTag status={value} /> },
                  { title: '任务', dataIndex: 'task_id' },
                ]}
                locale={{ emptyText: '该 Worker 当前没有未结束条目' }}
              />
            </PanelCard>

            <PanelCard title="历史">
              <Table
                rowKey="event_id"
                size="small"
                pagination={false}
                dataSource={workerDetail.events ?? []}
                columns={[
                  {
                    title: '事件',
                    dataIndex: 'event_type',
                    render: (value: string) => WORKER_EVENT_LABEL[value] ?? value,
                  },
                  { title: '操作者', dataIndex: 'actor_name', render: (value: string | null) => value ?? '系统' },
                  { title: '时间', dataIndex: 'created_at', render: (value: string | null) => formatDateTime(value) },
                ]}
                locale={{ emptyText: '暂无历史' }}
              />
            </PanelCard>
          </Space>
        ) : null}
      </Drawer>

      <Modal
        open={registerOpen}
        title="注册 Worker"
        okText="注册"
        cancelText="取消"
        confirmLoading={registering}
        onOk={() => void submitRegister()}
        onCancel={() => setRegisterOpen(false)}
      >
        {registerError ? <Alert type="error" showIcon message="注册失败" description={registerError} style={{ marginBottom: 12 }} /> : null}
        <Form form={form} layout="vertical" initialValues={{ max_concurrency: 1 }}>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入 Worker 名称' }]}>
            <Input placeholder="例如 lab-worker-01" maxLength={120} />
          </Form.Item>
          <Form.Item name="host" label="主机">
            <Input placeholder="可选，例如 win-node-01" maxLength={120} />
          </Form.Item>
          <Form.Item name="version" label="版本">
            <Input placeholder="可选，例如 1.0.0" maxLength={40} />
          </Form.Item>
          <Form.Item name="max_concurrency" label="最大并发" rules={[{ required: true, message: '请输入并发上限' }]}>
            <InputNumber min={1} max={16} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="capability_tags" label="能力标签（逗号分隔）">
            <Input placeholder="例如 web_security, ios" />
          </Form.Item>
          <Form.Item name="notes" label="备注">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={tokenInfo !== null}
        title="Worker 令牌（只显示一次）"
        okText="我已保存"
        onOk={() => setTokenInfo(null)}
        onCancel={() => setTokenInfo(null)}
        cancelButtonProps={{ style: { display: 'none' } }}
      >
        <Alert
          type="warning"
          showIcon
          icon={<CloudSyncOutlined />}
          message={tokenInfo?.workerRef}
          description={tokenInfo?.notice ?? '明文令牌不会再次显示；请立即写入 Worker 本机配置，不要贴进日志或文档。'}
          style={{ marginBottom: 12 }}
        />
        <Typography.Paragraph copyable={{ text: tokenInfo?.token }} code>
          {tokenInfo?.token}
        </Typography.Paragraph>
      </Modal>
    </div>
  )
}
