import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  ModelStatusTag,
  formatBytes,
  formatTime,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import {
  getInstanceStatus,
  getRuntimeStatus,
  listInstances,
  type ModelInstance,
  type ResourceMetrics,
  type RuntimeStatus,
} from '../services/models'

interface ResourceRow extends ModelInstance {
  effective_status?: string
  effective_error_code?: string | null
  sampled_at?: string | null
  sampled_metrics?: ResourceMetrics | null
  sample_failed?: string | null
}

const ACTIVE_FOR_SAMPLE = ['READY', 'UNHEALTHY', 'LOADING']

function metricOf(row: ResourceRow): ResourceMetrics | null {
  return row.sampled_metrics ?? row.live?.metrics ?? row.resource_summary ?? null
}

export default function ModelsResourcesPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [rows, setRows] = useState<ResourceRow[]>([])
  const [runtime, setRuntime] = useState<RuntimeStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [sampledAt, setSampledAt] = useState<string | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    try {
      const [instancesResp, runtimeResp] = await Promise.all([
        listInstances({ limit: 200 }, signal),
        getRuntimeStatus(signal),
      ])
      if (signal?.aborted) return
      setRuntime(runtimeResp)
      const items = Array.isArray(instancesResp.items) ? instancesResp.items : []
      const sampleTargets = items.filter((item) => item.pid && ACTIVE_FOR_SAMPLE.includes(item.status)).slice(0, 20)
      const sampleMap = new Map<string, { live?: ModelInstance; failed?: string }>()
      await Promise.all(
        sampleTargets.map(async (item) => {
          try {
            const live = await getInstanceStatus(item.instance_ref, signal)
            sampleMap.set(item.instance_ref, { live })
          } catch (err) {
            sampleMap.set(item.instance_ref, { failed: errorMessage(err) })
          }
        }),
      )
      if (signal?.aborted) return
      const next: ResourceRow[] = items.map((item) => {
        const sample = sampleMap.get(item.instance_ref)
        if (!sample) return { ...item }
        if (sample.failed) return { ...item, sample_failed: sample.failed }
        const live = sample.live
        return {
          ...item,
          effective_status: live?.effective_status ?? live?.status,
          effective_error_code: live?.effective_error_code ?? live?.live?.error_code ?? item.error_code,
          sampled_at: live?.live?.checked_at ?? live?.last_health_check ?? null,
          sampled_metrics: live?.live?.metrics ?? null,
        }
      })
      setRows(next)
      setSampledAt(new Date().toISOString())
    } catch (err) {
      if (signal?.aborted) return
      setError(errorMessage(err))
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  const summary = useMemo(() => {
    const active = rows.filter((row) => ACTIVE_FOR_SAMPLE.includes(row.effective_status ?? row.status))
    let memory = 0
    let memoryCount = 0
    let cpu = 0
    let cpuCount = 0
    let gpuCount = 0
    rows.forEach((row) => {
      const metrics = metricOf(row)
      if (!metrics?.available) return
      if (typeof metrics.memory_rss_bytes === 'number') {
        memory += metrics.memory_rss_bytes
        memoryCount += 1
      }
      if (typeof metrics.cpu_time_seconds === 'number') {
        cpu += metrics.cpu_time_seconds
        cpuCount += 1
      }
      if (metrics.gpu_available === true && typeof metrics.gpu_memory_bytes === 'number') gpuCount += 1
    })
    return {
      total: rows.length,
      active: active.length,
      memory: memoryCount > 0 ? formatBytes(memory) : '未采集',
      memoryCount,
      cpu: cpuCount > 0 ? `${cpu.toFixed(2)} s` : '未采集',
      cpuCount,
      gpuCount,
      sampled: rows.filter((row) => Boolean(row.sampled_at)).length,
    }
  }, [rows])

  const columns: TableColumnsType<ResourceRow> = [
    {
      title: '实例 / 模型',
      key: 'instance',
      width: 230,
      render: (_: unknown, row) => (
        <div>
          <div className="mono"><b>{row.instance_ref}</b></div>
          <div>{row.model_name ?? '—'} {row.version ? `· v${row.version}` : ''}</div>
        </div>
      ),
    },
    {
      title: '实时状态',
      key: 'status',
      width: 160,
      render: (_: unknown, row) => {
        const status = row.effective_status ?? row.status
        return (
          <Space direction="vertical" size={2}>
            <ModelStatusTag status={status} />
            {row.sample_failed ? <span className="muted">采样失败</span> : null}
          </Space>
        )
      },
    },
    {
      title: '项目',
      key: 'project',
      width: 170,
      render: (_: unknown, row) => (row.project_ref ? (row.project_name ? `${row.project_name}（${row.project_ref}）` : row.project_ref) : 'GLOBAL 上下文'),
    },
    {
      title: '端点 / PID / 运行时',
      key: 'runtime',
      width: 190,
      render: (_: unknown, row) => (
        <div>
          <div>{row.host && row.port ? `${row.host}:${row.port}` : '无端点'}</div>
          <div className="muted">PID {row.pid ?? '—'} · {row.runtime}</div>
        </div>
      ),
    },
    {
      title: '内存 RSS',
      key: 'memory',
      width: 130,
      render: (_: unknown, row) => {
        const metrics = metricOf(row)
        return metrics?.available && typeof metrics.memory_rss_bytes === 'number' ? formatBytes(metrics.memory_rss_bytes) : '—'
      },
    },
    {
      title: 'CPU 时间',
      key: 'cpu',
      width: 120,
      render: (_: unknown, row) => {
        const metrics = metricOf(row)
        return metrics?.available && typeof metrics.cpu_time_seconds === 'number' ? `${metrics.cpu_time_seconds.toFixed(2)} s` : '—'
      },
    },
    {
      title: 'GPU 显存',
      key: 'gpu',
      width: 180,
      render: (_: unknown, row) => {
        const metrics = metricOf(row)
        if (!metrics?.available) return '—'
        if (metrics.gpu_available === true && typeof metrics.gpu_memory_bytes === 'number') {
          return formatBytes(metrics.gpu_memory_bytes)
        }
        return <span className="muted">未采集（GPU 不可用）</span>
      },
    },
    {
      title: '采样说明 / 错误',
      key: 'detail',
      width: 260,
      render: (_: unknown, row) => {
        const metrics = metricOf(row)
        const detail = row.sample_failed ?? metrics?.detail ?? null
        const errCode = row.effective_error_code && row.effective_error_code !== row.error_code
          ? row.effective_error_code
          : row.error_code
        return (
          <div>
            {detail ? <div className="muted">{detail}</div> : null}
            {errCode ? <div><span className="mono">{errCode}</span>{row.error_message ? `：${row.error_message}` : ''}</div> : null}
            {!detail && !errCode ? <span className="muted">—</span> : null}
          </div>
        )
      },
    },
    {
      title: '最近采样时间',
      key: 'sampled',
      width: 180,
      render: (_: unknown, row) => formatTime(row.sampled_at ?? row.live?.checked_at ?? row.last_health_check),
    },
  ]

  return (
    <div className="page-wrap models-resources-page" data-page-id={page?.id ?? 'models-resources'}>
      <PageHeader
        title="模型资源占用"
        subtitle="模型实例真实进程的内存、CPU 时间、端点与 GPU 采集状态（来自后端进程监控）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新采样
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="只展示真实采集到的指标，不显示虚构 CPU/内存/显存数字"
        description="资源数据来自后端受监督进程监控与只读 GET 实例状态核实（每次最多采样 20 个带 PID 的活跃实例）；GPU 显存采集依赖运行时适配器，当前环境未提供时如实显示「未采集」。采样失败或实例不可达会保留错误说明。"
      />

      {error ? <PageError title="模型资源占用加载失败" message={error} onRetry={() => void load()} /> : null}
      {loading && rows.length === 0 && !error ? <PageLoading label="正在加载模型实例与采样资源…" /> : null}

      {!loading && !error && rows.length === 0 ? (
        <PanelCard title="模型资源占用">
          <PageEmpty description="暂无模型实例，因此没有可展示的真实资源占用。请先创建并加载模型实例；未运行时不会伪造资源数字。">
            <Space>
              <Link to="/models/instances">前往模型实例</Link>
              <Link to="/models/runtime">查看运行时状态</Link>
            </Space>
          </PageEmpty>
        </PanelCard>
      ) : null}

      {rows.length > 0 || runtime ? (
        <>
          <div className="stat-grid p2-stat-grid">
            <StatCard title="实例总数" value={summary.total} foot={`已实时采样 ${summary.sampled} 个`} />
            <StatCard title="活跃实例" value={summary.active} color="#2563eb" foot="READY / UNHEALTHY / LOADING" />
            <StatCard title="内存 RSS 合计" value={summary.memory} color="#0ea5e9" foot={summary.memoryCount > 0 ? `来自 ${summary.memoryCount} 个真实采样` : '无可用采样'} />
            <StatCard title="CPU 时间合计" value={summary.cpu} color="#7c3aed" foot={summary.cpuCount > 0 ? `来自 ${summary.cpuCount} 个真实采样` : '无可用采样'} />
          </div>

          <div className="two-col">
            <PanelCard title="运行时与采集能力" hint={runtime?.runtime ?? 'llama.cpp'} extra={<Link to="/models/runtime">运行时详情</Link>}>
              {runtime ? (
                <div className="kv-grid">
                  <div>
                    <span className="muted">运行时状态</span>
                    <div><ModelStatusTag status={runtime.status} /></div>
                  </div>
                  <div>
                    <span className="muted">版本</span>
                    <div>{runtime.version ?? '未检测到'}</div>
                  </div>
                  <div>
                    <span className="muted">活跃 / 运行中 / 不健康</span>
                    <div>{runtime.active_instances} / {runtime.running_instances} / {runtime.unhealthy_instances}</div>
                  </div>
                  <div>
                    <span className="muted">GPU 指标采集</span>
                    <div>{summary.gpuCount > 0 ? `${summary.gpuCount} 个实例有 GPU 指标` : '未采集（当前无 GPU 采样数据）'}</div>
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <span className="muted">说明</span>
                    <div>{runtime.detail}</div>
                  </div>
                </div>
              ) : (
                <span className="muted">运行时状态加载失败或未返回</span>
              )}
            </PanelCard>

            <PanelCard title="本页采样时刻" hint="真实查询时间">
              <div className="kv-grid">
                <div>
                  <span className="muted">采样时间</span>
                  <div>{formatTime(sampledAt)}</div>
                </div>
                <div>
                  <span className="muted">带指标实例</span>
                  <div>{summary.memoryCount + summary.cpuCount > 0 ? `${Math.max(summary.memoryCount, summary.cpuCount)} 个` : '0 个'}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">口径</span>
                  <div>进程内存为 RSS 采样值，CPU 为累计 CPU 时间；未运行的实例不产生实时指标，也不会以 0 或估算值代替。</div>
                </div>
              </div>
            </PanelCard>
          </div>

          {rows.length > 0 ? (
            <PanelCard title="实例资源明细" hint={`共 ${rows.length} 个实例`}>
              <Table<ResourceRow>
                rowKey="instance_ref"
                size="small"
                loading={loading}
                columns={columns}
                dataSource={rows}
                pagination={{ pageSize: 20, showSizeChanger: false }}
                scroll={{ x: 1440 }}
              />
            </PanelCard>
          ) : null}
        </>
      ) : null}
    </div>
  )
}