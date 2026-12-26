import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Alert, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { ModelStatusTag, formatTime } from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import {
  getRuntimeCapabilities,
  getRuntimeStatus,
  type RuntimeCapabilities,
  type RuntimeStatus,
} from '../services/models'

interface ParamRow {
  key: string
  min: number
  max: number
  default: number
}

export default function ModelsRuntimePage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const [status, setStatus] = useState<RuntimeStatus | null>(null)
  const [capabilities, setCapabilities] = useState<RuntimeCapabilities | null>(null)
  const [capError, setCapError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    setCapError(null)
    try {
      const statusResult = await getRuntimeStatus(signal)
      if (signal?.aborted) return
      setStatus(statusResult)
    } catch (err) {
      if (signal?.aborted) return
      setError(errorMessage(err))
      setStatus(null)
    }
    try {
      const capResult = await getRuntimeCapabilities(signal)
      if (signal?.aborted) return
      setCapabilities(capResult)
    } catch (err) {
      if (signal?.aborted) return
      setCapError(errorMessage(err))
      setCapabilities(null)
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  const paramRows: ParamRow[] = capabilities
    ? Object.entries(capabilities.supported_parameters ?? {}).map(([key, value]) => ({
        key,
        min: value.min,
        max: value.max,
        default: value.default,
      }))
    : []

  const paramColumns: TableColumnsType<ParamRow> = [
    { title: '参数', dataIndex: 'key', render: (value: string) => <span className="mono">{value}</span> },
    { title: '最小值', dataIndex: 'min', width: 110 },
    { title: '最大值', dataIndex: 'max', width: 110 },
    { title: '默认值', dataIndex: 'default', width: 110 },
  ]

  const limitEntries = capabilities?.inference_limits ? Object.entries(capabilities.inference_limits) : []

  return (
    <div className="page-wrap models-runtime-page" data-page-id={page?.id ?? 'models-runtime'}>
      <PageHeader
        title="模型运行时"
        subtitle="正式 llama.cpp 适配器检测结果、运行时能力与受控存储状态（不伪造依赖可用性）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              重新检测
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="检测结果来自真实依赖探测"
        description="后端只允许回环地址监听，并只接受显式配置的 llama.cpp 可执行文件路径；本页不显示服务器绝对路径。Windows 阶段不执行真实模型推理（runtime_poc_status 保持 RUNTIME_NOT_TESTED）；找不到 llama-server 时状态如实显示为 NOT_CONFIGURED / UNAVAILABLE，启动实例会返回依赖缺失错误。"
      />

      {error ? <PageError title="运行时状态加载失败" message={error} onRetry={() => void load()} /> : null}
      {loading && !status && !error ? <PageLoading label="正在检测 llama.cpp 运行时…" /> : null}

      {status ? (
        <>
          {status.available ? (
            <Alert
              type="success"
              showIcon
              style={{ marginBottom: 16 }}
              message="llama.cpp 运行时检测就绪"
              description={`已检测到 ${status.executable_name}${status.version ? `（${status.version}）` : ''}，监听地址 ${status.host}，端口范围 ${status.port_range}。检测就绪不代表已完成真实模型推理验证。`}
            />
          ) : status.status === 'NOT_CONFIGURED' ? (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
              message="llama.cpp 运行时尚未配置（NOT_CONFIGURED）"
              description={`${status.detail_code ? `${status.detail_code}：` : ''}${status.detail}。配置 MODEL_RUNTIME_EXECUTABLE 为真实 llama-server 绝对路径后重启后端再检测；平台不会自动下载或安装运行时。`}
            />
          ) : (
            <Alert
              type="error"
              showIcon
              style={{ marginBottom: 16 }}
              message="llama.cpp 运行时不可用（UNAVAILABLE）"
              description={`${status.detail_code ? `${status.detail_code}：` : ''}${status.detail}。此时加载模型会失败并返回依赖缺失错误，不会伪造成功。`}
            />
          )}

          <div className="stat-grid p2-stat-grid">
            <StatCard title="运行时状态" value={<ModelStatusTag status={status.status} />} foot={status.runtime} />
            <StatCard title="检测版本" value={status.version ?? '未检测到'} color="#0ea5e9" foot={`可执行文件：${status.executable_name}`} />
            <StatCard title="活跃实例" value={status.active_instances} foot={`运行中 ${status.running_instances} / 不健康 ${status.unhealthy_instances}`} />
            <StatCard title="真实推理验证" value={<ModelStatusTag status={status.runtime_poc_status} />} color="#7c3aed" foot="Windows 阶段不执行真实推理" />
          </div>

          <div className="two-col">
            <PanelCard title="运行时状态详情" hint={status.runtime}>
              <div className="kv-grid">
                <div>
                  <span className="muted">状态</span>
                  <div><ModelStatusTag status={status.status} /></div>
                </div>
                <div>
                  <span className="muted">available</span>
                  <div>{status.available ? 'true' : 'false'}</div>
                </div>
                <div>
                  <span className="muted">版本</span>
                  <div>{status.version ?? '—'}</div>
                </div>
                <div>
                  <span className="muted">可执行文件名</span>
                  <div>{status.executable_name}</div>
                </div>
                <div>
                  <span className="muted">已配置可执行路径</span>
                  <div>{status.executable_configured ? '是' : '否'}</div>
                </div>
                <div>
                  <span className="muted">可执行文件可用</span>
                  <div>{status.executable_available ? '是' : '否'}</div>
                </div>
                <div>
                  <span className="muted">监听主机（仅回环）</span>
                  <div>{status.host}</div>
                </div>
                <div>
                  <span className="muted">端口范围</span>
                  <div>{status.port_range}</div>
                </div>
                <div>
                  <span className="muted">详情码</span>
                  <div className="mono">{status.detail_code ?? '—'}</div>
                </div>
                <div>
                  <span className="muted">检测时间</span>
                  <div>{formatTime(status.checked_at)}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">详情说明</span>
                  <div>{status.detail}</div>
                </div>
              </div>
            </PanelCard>

            <PanelCard title="模型存储状态" hint="受控存储根目录">
              <div className="kv-grid">
                <div>
                  <span className="muted">存储可用</span>
                  <div><ModelStatusTag status={status.storage.available ? 'AVAILABLE' : 'UNAVAILABLE'} /></div>
                </div>
                <div>
                  <span className="muted">已配置</span>
                  <div>{status.storage.configured ? '是' : '否'}</div>
                </div>
                <div>
                  <span className="muted">错误码</span>
                  <div className="mono">{status.storage.error_code ?? '—'}</div>
                </div>
                <div style={{ gridColumn: '1 / -1' }}>
                  <span className="muted">说明</span>
                  <div>{status.storage.detail || '—'}</div>
                </div>
              </div>
            </PanelCard>
          </div>

          {capError ? (
            <Alert type="warning" showIcon style={{ marginBottom: 16 }} message="运行时能力信息加载失败" description={capError} />
          ) : null}

          {capabilities ? (
            <>
              <PanelCard title="运行时能力" hint={capabilities.runtime}>
                <div className="kv-grid">
                  <div>
                    <span className="muted">检测版本</span>
                    <div>{capabilities.detected_version ?? '未检测到'}</div>
                  </div>
                  <div>
                    <span className="muted">默认监听主机</span>
                    <div>{capabilities.default_host}</div>
                  </div>
                  <div>
                    <span className="muted">端口范围</span>
                    <div>{capabilities.port_range}</div>
                  </div>
                  <div>
                    <span className="muted">真实推理验证状态</span>
                    <div><ModelStatusTag status={capabilities.runtime_poc_status ?? status.runtime_poc_status} /></div>
                  </div>
                  <div>
                    <span className="muted">支持格式</span>
                    <div>
                      {(capabilities.supported_formats ?? []).length
                        ? capabilities.supported_formats.map((item) => <Tag key={item}>{item}</Tag>)
                        : '—'}
                    </div>
                  </div>
                  <div>
                    <span className="muted">支持推理类型</span>
                    <div>
                      {(capabilities.supported_inference_types ?? []).length
                        ? capabilities.supported_inference_types.map((item) => <Tag key={item}>{item}</Tag>)
                        : '—'}
                    </div>
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <span className="muted">GPU 加速</span>
                    <div>{capabilities.gpu_acceleration || '未验证（当前环境未执行真实模型推理）'}</div>
                  </div>
                  <div style={{ gridColumn: '1 / -1' }}>
                    <span className="muted">说明</span>
                    <div>{capabilities.notes || '—'}</div>
                  </div>
                </div>
              </PanelCard>

              <PanelCard title="运行时参数范围" hint="启动参数白名单与取值范围">
                {paramRows.length ? (
                  <Table<ParamRow>
                    rowKey="key"
                    size="small"
                    columns={paramColumns}
                    dataSource={paramRows}
                    pagination={false}
                    scroll={{ x: 480 }}
                  />
                ) : (
                  <span className="muted">未返回参数范围</span>
                )}
                {limitEntries.length ? (
                  <div className="kv-grid" style={{ marginTop: 12 }}>
                    {limitEntries.map(([key, value]) => (
                      <div key={key}>
                        <span className="muted">{key}</span>
                        <div>{String(value)}</div>
                      </div>
                    ))}
                  </div>
                ) : null}
              </PanelCard>
            </>
          ) : null}
        </>
      ) : null}
    </div>
  )
}