import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  Alert,
  App,
  Button,
  Form,
  Input,
  InputNumber,
  Select,
  Space,
  Table,
  type TableColumnsType,
} from 'antd'
import { ReloadOutlined, SendOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty, PageError, PageLoading } from '../components/PageStates'
import {
  CAPABILITY_OPTIONS,
  ModelStatusTag,
  capabilityLabel,
  formatNumber,
  formatTime,
  useModelViewer,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import {
  createTestRun,
  listInstances,
  listTestRuns,
  type ModelInstance,
  type ModelTestRun,
} from '../services/models'

function isFormValidationError(err: unknown): boolean {
  return typeof err === 'object' && err !== null && 'errorFields' in err
}

export default function ModelsTestRunsPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { message } = App.useApp()
  const { readOnlyRole } = useModelViewer()
  const [form] = Form.useForm()
  const selectedInstanceRef = Form.useWatch('instance_ref', form) as string | undefined

  const [runs, setRuns] = useState<ModelTestRun[]>([])
  const [total, setTotal] = useState(0)
  const [readyInstances, setReadyInstances] = useState<ModelInstance[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [instancesError, setInstancesError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitResult, setSubmitResult] = useState<ModelTestRun | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    setInstancesError(null)
    const [runsResult, instancesResult] = await Promise.allSettled([
      listTestRuns({ limit: 200 }, signal),
      listInstances({ status: 'READY', limit: 200 }, signal),
    ])
    if (signal?.aborted) return
    if (runsResult.status === 'fulfilled') {
      setRuns(Array.isArray(runsResult.value.items) ? runsResult.value.items : [])
      setTotal(runsResult.value.total ?? 0)
    } else {
      setError(errorMessage(runsResult.reason))
      setRuns([])
      setTotal(0)
    }
    if (instancesResult.status === 'fulfilled') {
      const items = Array.isArray(instancesResult.value.items) ? instancesResult.value.items : []
      setReadyInstances(items.filter((item) => item.status === 'READY'))
    } else {
      setInstancesError(errorMessage(instancesResult.reason))
      setReadyInstances([])
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  useEffect(() => {
    const selected = readyInstances.find((item) => item.instance_ref === selectedInstanceRef)
    if (!selected && selectedInstanceRef) form.setFieldValue('instance_ref', undefined)
  }, [readyInstances, selectedInstanceRef, form])

  const selectedInstance = useMemo(
    () => readyInstances.find((item) => item.instance_ref === selectedInstanceRef) ?? null,
    [readyInstances, selectedInstanceRef],
  )

  const submit = async () => {
    try {
      const values = await form.validateFields()
      const instance = readyInstances.find((item) => item.instance_ref === values.instance_ref)
      if (!instance || !instance.model_ref) {
        setSubmitError('所选实例缺少模型引用，无法发起测试；请刷新后重试。')
        return
      }
      setSubmitting(true)
      setSubmitError(null)
      setSubmitResult(null)
      const result = await createTestRun(instance.model_ref, {
        instance_ref: instance.instance_ref,
        test_type: 'chat_completion',
        prompt: String(values.prompt),
        max_tokens: Number(values.max_tokens ?? 64),
        temperature: Number(values.temperature ?? 0.2),
        ...(values.system_prompt ? { system_prompt: String(values.system_prompt) } : {}),
        ...(values.capability_key ? { capability_key: values.capability_key as string } : {}),
      })
      setSubmitResult(result)
      setSubmitting(false)
      message.success(result.status === 'SUCCEEDED' ? `推理测试成功：${result.test_run_ref}` : `推理测试完成但失败：${result.test_run_ref}`)
      form.setFieldValue('prompt', '')
      await load()
    } catch (err) {
      if (isFormValidationError(err)) return
      setSubmitting(false)
      setSubmitError(errorMessage(err))
    }
  }

  const columns: TableColumnsType<ModelTestRun> = [
    {
      title: '测试记录 / Trace',
      key: 'ref',
      width: 210,
      render: (_: unknown, row) => (
        <div>
          <div className="mono"><b>{row.test_run_ref}</b></div>
          <div className="mono muted">{row.trace_id ?? '—'}</div>
        </div>
      ),
    },
    {
      title: '模型 / 版本',
      key: 'model',
      width: 190,
      render: (_: unknown, row) => (
        <div>
          <div>{row.model_name ?? '—'} {row.version ? `v${row.version}` : ''}</div>
          <div className="mono muted">{row.model_ref ?? '—'}</div>
        </div>
      ),
    },
    {
      title: '实例 / 项目',
      key: 'instance',
      width: 210,
      render: (_: unknown, row) => (
        <div>
          <div className="mono">{row.instance_ref ?? '—'}</div>
          <div className="muted">{row.project_name ?? row.project_ref ?? 'GLOBAL 上下文'}</div>
        </div>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 120,
      render: (value: string) => <ModelStatusTag status={value} />,
    },
    {
      title: '延迟 (ms)',
      dataIndex: 'latency_ms',
      width: 110,
      render: (value: number | null) => (value === null ? '—' : value),
    },
    {
      title: '首 Token 延迟 (ms)',
      dataIndex: 'first_token_latency_ms',
      width: 150,
      render: (value: number | null) => (value === null ? <span className="muted">未采集（非流式）</span> : value),
    },
    {
      title: 'tokens/s',
      dataIndex: 'tokens_per_second',
      width: 105,
      render: (value: number | null) => formatNumber(value),
    },
    {
      title: 'Prompt / Completion tokens',
      key: 'tokens',
      width: 180,
      render: (_: unknown, row) => `${row.prompt_tokens ?? '—'} / ${row.completion_tokens ?? '—'}`,
    },
    {
      title: '结果 / 错误',
      key: 'result',
      width: 260,
      render: (_: unknown, row) => {
        if (row.error_code) {
          return (
            <div>
              <span className="mono">{row.error_code}</span>
              {row.error_message ? <div className="muted">{row.error_message}</div> : null}
            </div>
          )
        }
        const preview = row.result_summary && typeof row.result_summary.reply_preview === 'string'
          ? row.result_summary.reply_preview
          : null
        return preview ? <div className="muted" title={preview}>{preview.length > 80 ? `${preview.slice(0, 80)}…` : preview}</div> : '—'
      },
    },
    {
      title: '测试时间',
      dataIndex: 'created_at',
      width: 180,
      render: (value: string | null) => formatTime(value),
    },
  ]

  const replyPreview = submitResult?.result_summary && typeof submitResult.result_summary.reply_preview === 'string'
    ? submitResult.result_summary.reply_preview
    : null

  return (
    <div className="page-wrap models-test-runs-page" data-page-id={page?.id ?? 'models-test-runs'}>
      <PageHeader
        title="推理测试记录"
        subtitle="在 READY 模型实例上发起真实 chat_completion 推理测试，记录延迟、token 统计、错误与能力核验"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="测试必须调用真实运行时，不伪造成功结果"
        description="只有实例处于 READY 且运行时可用时才能得到 SUCCEEDED 记录；后端不会把 prompt 持久化，只保存回复预览、延迟、token 统计与错误信息。Windows 阶段不执行真实模型推理：没有已加载实例/运行时缺失时会如实失败。"
      />

      {instancesError ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="READY 实例列表加载失败，暂不能发起测试"
          description={instancesError}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      ) : null}

      <PanelCard title="发起推理测试" hint="POST /api/v1/models/{model_ref}/test-runs">
        {submitResult ? (
          submitResult.status === 'SUCCEEDED' ? (
            <Alert
              type="success"
              showIcon
              closable
              style={{ marginBottom: 12 }}
              message={`推理测试成功 · ${submitResult.test_run_ref}`}
              description={
                <>
                  延迟 {submitResult.latency_ms ?? '—'} ms · tokens/s {formatNumber(submitResult.tokens_per_second)} ·
                  prompt_tokens {submitResult.prompt_tokens ?? '—'} · completion_tokens {submitResult.completion_tokens ?? '—'} ·
                  首 token 延迟：{submitResult.first_token_latency_ms === null ? '未采集（非流式请求）' : `${submitResult.first_token_latency_ms} ms`}
                  {replyPreview ? <div style={{ marginTop: 6 }}>回复预览：{replyPreview}</div> : null}
                </>
              }
              onClose={() => setSubmitResult(null)}
            />
          ) : (
            <Alert
              type="error"
              showIcon
              closable
              style={{ marginBottom: 12 }}
              message={`推理测试失败 · ${submitResult.test_run_ref}`}
              description={`${submitResult.error_code ?? 'TEST_FAILED'}：${submitResult.error_message ?? '运行时未返回成功结果'}`}
              onClose={() => setSubmitResult(null)}
            />
          )
        ) : null}
        {submitError ? (
          <Alert type="error" showIcon closable style={{ marginBottom: 12 }} message="发起推理测试失败" description={submitError} onClose={() => setSubmitError(null)} />
        ) : null}

        {readOnlyRole ? (
          <Alert type="info" showIcon message="当前账号为只读角色，不能发起推理测试" description="需要 model.execute 权限；后端会强制校验实例所属项目与权限。" />
        ) : null}

        {!readOnlyRole && readyInstances.length === 0 ? (
          <Alert
            type="warning"
            showIcon
            message="当前没有 READY 状态的模型实例，无法发起推理测试"
            description="请先在模型实例页创建并加载实例；若运行时未配置，加载会如实失败，不会生成可测试的 READY 实例。"
            action={<Link to="/models/instances">前往模型实例</Link>}
          />
        ) : null}

        {!readOnlyRole && readyInstances.length > 0 ? (
          <Form
            form={form}
            layout="vertical"
            initialValues={{ max_tokens: 64, temperature: 0.2, test_type: 'chat_completion' }}
          >
            <Form.Item name="instance_ref" label="READY 模型实例" rules={[{ required: true, message: '请选择 READY 实例' }]}>
              <Select
                placeholder="选择已加载并处于 READY 的实例"
                options={readyInstances.map((item) => ({
                  value: item.instance_ref,
                  label: `${item.instance_ref} · ${item.model_name ?? item.model_ref ?? '模型'} v${item.version ?? '—'} · ${item.project_name ?? item.project_ref ?? 'GLOBAL 上下文'}`,
                }))}
              />
            </Form.Item>
            {selectedInstance ? (
              <div className="page-inline-hint" style={{ marginBottom: 12 }}>
                将调用模型 <b>{selectedInstance.model_name ?? '—'}</b>（<span className="mono">{selectedInstance.model_ref}</span>）·
                实例端点 {selectedInstance.host}:{selectedInstance.port} · 运行时 {selectedInstance.runtime}
              </div>
            ) : null}
            <Form.Item name="prompt" label="测试 Prompt" rules={[{ required: true, whitespace: true, message: '请输入测试 Prompt' }]}>
              <Input.TextArea rows={4} maxLength={8000} showCount placeholder="输入真实测试 Prompt；后端不会将其持久化到数据库或审计记录" />
            </Form.Item>
            <div className="form-row-2">
              <Form.Item name="max_tokens" label="max_tokens" rules={[{ required: true, message: '请输入 max_tokens' }]}>
                <InputNumber min={1} max={2048} style={{ width: '100%' }} />
              </Form.Item>
              <Form.Item name="temperature" label="temperature" rules={[{ required: true, message: '请输入 temperature' }]}>
                <InputNumber min={0} max={2} step={0.1} style={{ width: '100%' }} />
              </Form.Item>
            </div>
            <Form.Item
              name="capability_key"
              label="成功后核验的能力（可选）"
              extra="测试成功（SUCCEEDED）时将该能力写为 verified=true 并关联本次 test_run_ref；失败不会核验能力。"
            >
              <Select
                allowClear
                placeholder="不核验能力"
                options={CAPABILITY_OPTIONS.map((item) => ({ value: item.value, label: capabilityLabel(item.value) }))}
              />
            </Form.Item>
            <Form.Item name="system_prompt" label="System Prompt（可选）">
              <Input.TextArea rows={2} maxLength={2000} placeholder="可选；同样不会持久化到数据库或审计记录" />
            </Form.Item>
            <Button type="primary" icon={<SendOutlined />} loading={submitting} onClick={() => void submit()}>
              发起推理测试
            </Button>
          </Form>
        ) : null}
      </PanelCard>

      <PanelCard title="测试记录" hint={`共 ${total} 条`}>
        {error ? <PageError title="推理测试记录加载失败" message={error} onRetry={() => void load()} /> : null}
        {loading && runs.length === 0 && !error ? <PageLoading label="正在加载推理测试记录…" /> : null}
        {!loading && !error && runs.length === 0 ? (
          <PageEmpty description="暂无模型推理测试记录；只有真实发起测试后才产生记录（失败也会如实保留错误码）。">
            <Link to="/models/instances">前往模型实例</Link>
          </PageEmpty>
        ) : null}
        {runs.length > 0 ? (
          <Table<ModelTestRun>
            rowKey="test_run_ref"
            size="small"
            loading={loading}
            columns={columns}
            dataSource={runs}
            pagination={{ pageSize: 20, showSizeChanger: false }}
            scroll={{ x: 1640 }}
          />
        ) : null}
      </PanelCard>
    </div>
  )
}