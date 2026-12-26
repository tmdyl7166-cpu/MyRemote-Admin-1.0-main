import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, type TableColumnsType } from 'antd'
import { ReloadOutlined, ExperimentOutlined, DatabaseOutlined, PlayCircleOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import { ModelStatusTag, formatNumber, formatTime } from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import { getModelsOverview, type ModelsOverview, type ModelTestRun } from '../services/models'

const SUB_PAGES = [
  ['/models/library', '模型库'],
  ['/models/files', '模型文件管理'],
  ['/models/versions', '模型版本'],
  ['/models/instances', '模型实例'],
  ['/models/runtime', '模型运行时'],
  ['/models/capabilities', '模型能力'],
  ['/models/test-runs', '推理测试记录'],
  ['/models/resources', '模型资源占用'],
] as const

export default function ModelsOverviewPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [data, setData] = useState<ModelsOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    try {
      const overview = await getModelsOverview(signal)
      if (signal?.aborted) return
      setData(overview)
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

  const runColumns: TableColumnsType<ModelTestRun> = [
    { title: '测试记录', dataIndex: 'test_run_ref', width: 170, render: (value: string) => <span className="mono">{value}</span> },
    {
      title: '模型',
      key: 'model',
      render: (_: unknown, row) => (
        <span>
          {row.model_name ?? '—'} {row.version ? <span className="muted">v{row.version}</span> : null}
        </span>
      ),
    },
    { title: '状态', dataIndex: 'status', width: 130, render: (value: string) => <ModelStatusTag status={value} /> },
    { title: '延迟 (ms)', dataIndex: 'latency_ms', width: 110, render: (value: number | null) => (value === null ? '—' : value) },
    { title: 'tokens/s', dataIndex: 'tokens_per_second', width: 110, render: (value: number | null) => formatNumber(value) },
    { title: '时间', dataIndex: 'created_at', width: 180, render: (value: string | null) => formatTime(value) },
  ]

  return (
    <div className="page-wrap models-overview-page" data-page-id={page?.id ?? 'models-overview'}>
      <PageHeader
        title="模型总览"
        subtitle="本地模型中心 · 模型文件、版本、实例、运行时、能力与测试的真实状态聚合"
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
        message="本地模型运行时：真实接入，运行验证状态如实展示"
        description="模型权重仅保存在受控存储目录（仓库外），不进入 Git 或数据库。Windows 阶段不执行真实模型推理；若当前环境未安装 llama-server，运行时状态将显示 NOT_CONFIGURED / UNAVAILABLE，不会伪造加载或推理成功。"
      />

      {error && data ? (
        <Alert type="warning" showIcon style={{ marginBottom: 16 }} message="刷新失败，以下为上次成功加载的数据" description={error} />
      ) : null}

      {loading && !data ? <PageLoading label="正在加载模型中心真实总览…" /> : null}
      {error && !data ? <PageError title="模型总览加载失败" message={error} onRetry={() => void load()} /> : null}

      {data ? (
        <>
          <div className="stat-grid p2-stat-grid">
            <StatCard title="已登记模型" value={data.total_models} icon={<DatabaseOutlined />} foot={`可用模型 ${data.available_models} 个`} />
            <StatCard title="模型实例" value={data.total_instances} icon={<PlayCircleOutlined />} color="#0ea5e9" foot={`运行中 ${data.running_instances} / 活跃 ${data.active_instances}`} />
            <StatCard title="异常实例" value={data.abnormal_instances} icon={<ExperimentOutlined />} color={data.abnormal_instances > 0 ? '#dc2626' : '#16a34a'} foot={`已加载模型 ${data.loaded_models}`} />
            <StatCard title="推理测试记录" value={data.total_test_runs} icon={<ExperimentOutlined />} color="#7c3aed" foot="仅统计真实测试记录" />
          </div>

          {data.total_models === 0 ? (
            <PanelCard title="尚未登记任何模型" hint="空状态来自真实统计">
              <PageEmpty
                description="当前没有登记模型。请先在「模型文件管理」中扫描受控存储目录并登记 GGUF 文件；本平台不自动下载模型，也不伪造示例模型。"
              >
                <Space wrap>
                  <Link to="/models/files">前往模型文件管理</Link>
                  <Link to="/models/runtime">查看模型运行时</Link>
                </Space>
              </PageEmpty>
            </PanelCard>
          ) : null}

          <div className="two-col">
            <PanelCard
              title="本地模型运行时"
              hint={data.runtime.runtime}
              extra={<Link to="/models/runtime">查看运行时详情</Link>}
            >
              <div className="kv-grid">
                <div>
                  <span className="muted">运行时状态</span>
                  <div><ModelStatusTag status={data.runtime.status} /></div>
                </div>
                <div>
                  <span className="muted">可用</span>
                  <div>{data.runtime.available ? '是（检测就绪）' : '否（依赖未就绪）'}</div>
                </div>
                <div>
                  <span className="muted">版本</span>
                  <div>{data.runtime.version ?? '未检测到'}</div>
                </div>
                <div>
                  <span className="muted">监听地址</span>
                  <div>{data.runtime.host}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">说明</span>
                  <div>{data.runtime.detail}</div>
                </div>
                <div>
                  <span className="muted">真实推理验证状态</span>
                  <div><ModelStatusTag status="RUNTIME_NOT_TESTED" label={data.runtime_poc_status} /></div>
                </div>
              </div>
            </PanelCard>

            <PanelCard title="模型存储目录" hint="受控存储（不暴露绝对路径）">
              <div className="kv-grid">
                <div>
                  <span className="muted">是否可用</span>
                  <div><ModelStatusTag status={data.storage.available ? 'AVAILABLE' : 'UNAVAILABLE'} /></div>
                </div>
                <div>
                  <span className="muted">配置状态</span>
                  <div>{data.storage.configured ? '已配置受控根目录' : '未配置'}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">存储说明</span>
                  <div>{data.storage.detail || '—'}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">统计生成时间</span>
                  <div>{formatTime(data.generated_at)}</div>
                </div>
              </div>
            </PanelCard>
          </div>

          <PanelCard
            title="最近推理测试记录"
            hint={`共 ${data.total_test_runs} 条`}
            extra={<Link to="/models/test-runs">前往推理测试</Link>}
          >
            {data.recent_test_runs.length === 0 ? (
              <PageEmpty description="暂无模型测试记录；只有真实调用运行时推理后才产生记录。" />
            ) : (
              <Table<ModelTestRun>
                rowKey="test_run_ref"
                size="small"
                columns={runColumns}
                dataSource={data.recent_test_runs}
                pagination={false}
                scroll={{ x: 760 }}
              />
            )}
          </PanelCard>

          <PanelCard title="模型中心子页面" hint="全部使用真实后端 API">
            <Space wrap>
              {SUB_PAGES.map(([route, label]) => (
                <Link key={route} to={route}>{label}</Link>
              ))}
            </Space>
          </PanelCard>
        </>
      ) : null}
    </div>
  )
}