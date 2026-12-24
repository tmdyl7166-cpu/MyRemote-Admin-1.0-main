import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Card,
  Empty,
  Input,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import { AimOutlined, ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import InterpretationPanel from '../components/InterpretationPanel'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { listEnvironments } from '../services/environments'
import {
  createAnalysisPlan,
  createAnalysisRun,
  getAnalysisRun,
  getAnalysisRunInterpretation,
  listAnalysisInputs,
  listAnalysisRuns,
} from '../services/analysis'
import type {
  AnalysisFinding,
  AnalysisInputGuide,
  AnalysisPlan,
  AnalysisRun,
  AnalysisStep,
  AnalysisStepResult,
  ApiEnvironment,
  Interpretation,
} from '../types/api'

const RUN_STATUS: Record<string, { color: string; text: string }> = {
  EXECUTED: { color: 'green', text: '已执行' },
  PARTIAL: { color: 'orange', text: '部分执行' },
  BLOCKED: { color: 'red', text: '被拦住' },
  PLANNED: { color: 'blue', text: '仅方案' },
  ERROR: { color: 'red', text: '执行出错' },
}

const STEP_STATUS: Record<string, { color: string; text: string }> = {
  executed: { color: 'green', text: '已执行' },
  blocked: { color: 'orange', text: '未执行' },
  error: { color: 'red', text: '出错' },
}

function asText(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function findingText(finding: AnalysisFinding): string {
  const detail = asText(finding.detail ?? finding.kind) || '（无描述）'
  const severity = finding.severity ? `严重度 ${asText(finding.severity)}` : ''
  return severity ? `${detail} · ${severity}` : detail
}

export default function TargetAnalysisPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)

  const [guides, setGuides] = useState<AnalysisInputGuide[]>([])
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [environmentId, setEnvironmentId] = useState<string>()
  const [value, setValue] = useState('')
  const [plan, setPlan] = useState<AnalysisPlan | null>(null)
  const [run, setRun] = useState<AnalysisRun | null>(null)
  const [history, setHistory] = useState<AnalysisRun[]>([])
  const [busy, setBusy] = useState<'plan' | 'run' | null>(null)
  const [interpretation, setInterpretation] = useState<Interpretation | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoadError(null)
    try {
      const [guideList, envs, runs] = await Promise.all([
        listAnalysisInputs(),
        listEnvironments(),
        listAnalysisRuns(20),
      ])
      setGuides(guideList)
      setEnvironments(envs)
      setEnvironmentId((prev) => prev ?? envs[0]?.environment_id)
      setHistory(runs)
    } catch (err) {
      setLoadError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const onPlan = async () => {
    if (!value.trim()) {
      message.warning('先填写要分析的内容')
      return
    }
    setBusy('plan')
    setRun(null)
    try {
      const res = await createAnalysisPlan({
        input_value: value.trim(),
        environment_id: environmentId,
      })
      setPlan(res)
      message.success(res.summary)
    } catch (err) {
      message.error(`生成方案失败：${errorMessage(err)}`)
    } finally {
      setBusy(null)
    }
  }

  const onRun = async () => {
    if (!value.trim()) {
      message.warning('先填写要分析的内容')
      return
    }
    if (!environmentId) {
      message.warning('执行前先选择一个已授权环境')
      return
    }
    setBusy('run')
    try {
      const res = await createAnalysisRun({ input_value: value.trim(), environment_id: environmentId })
      setRun(res)
      setPlan(res.plan)
      setInterpretation(null)
      setHistory((prev) => [res, ...prev.filter((item) => item.run_id !== res.run_id)])
      const tone = res.status === 'EXECUTED' ? message.success : message.warning
      tone(`${res.run_id} · ${res.status}：${res.summary}`)
      try {
        setInterpretation(await getAnalysisRunInterpretation(res.run_id))
      } catch {
        // 解读是附加信息，取不到不影响执行结果本身
      }
    } catch (err) {
      message.error(`执行失败：${errorMessage(err)}`)
    } finally {
      setBusy(null)
    }
  }

  const onOpenHistory = async (row: AnalysisRun) => {
    try {
      const detail = await getAnalysisRun(row.run_id)
      setRun(detail)
      setPlan(detail.plan)
      setValue(detail.input_value)
      setInterpretation(null)
      try {
        setInterpretation(await getAnalysisRunInterpretation(detail.run_id))
      } catch {
        // 解读是附加信息，取不到不影响历史结果展示
      }
    } catch (err) {
      message.error(`读取运行详情失败：${errorMessage(err)}`)
    }
  }

  const stepColumns: TableColumnsType<AnalysisStep> = useMemo(
    () => [
      { title: '步骤', dataIndex: 'step_no', key: 'no', width: 60 },
      {
        title: '这一步做什么',
        dataIndex: 'plain_purpose',
        key: 'purpose',
        render: (text: string, row) => (
          <Space direction="vertical" size={2}>
            <Typography.Text strong>{row.title}</Typography.Text>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {text}
            </Typography.Text>
          </Space>
        ),
      },
      {
        title: '能拿到什么',
        dataIndex: 'plain_results',
        key: 'results',
        render: (text: string) => <Typography.Text style={{ fontSize: 12 }}>{text}</Typography.Text>,
      },
      {
        title: '现在能跑吗',
        key: 'executable',
        width: 190,
        render: (_, row) =>
          row.executable ? (
            <Tag color="green">可以执行</Tag>
          ) : (
            <Space direction="vertical" size={2}>
              <Tag color="orange">暂不能执行</Tag>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {row.blocked_reason ?? '原因未说明'}
              </Typography.Text>
              {row.requires_tools.length > 0 && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  需要工具：{row.requires_tools.join('、')}
                </Typography.Text>
              )}
            </Space>
          ),
      },
    ],
    [],
  )

  const historyColumns: TableColumnsType<AnalysisRun> = [
    { title: '运行编号', dataIndex: 'run_id', key: 'run_id', width: 160 },
    {
      title: '分析对象',
      dataIndex: 'input_value',
      key: 'input',
      render: (text: string, row) => `${text}（${row.input_type}）`,
    },
    {
      title: '结果',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (value: string) => <Tag color={RUN_STATUS[value]?.color}>{RUN_STATUS[value]?.text ?? value}</Tag>,
    },
    {
      title: '执行步数',
      key: 'steps',
      width: 110,
      render: (_, row) => `${row.step_executed}/${row.step_total}`,
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 170,
      render: (value: string) => (value ? new Date(value).toLocaleString() : '—'),
    },
    {
      title: '操作',
      key: 'action',
      width: 80,
      render: (_, row) => (
        <Button type="link" size="small" onClick={() => void onOpenHistory(row)}>
          详情
        </Button>
      ),
    },
  ]

  const resultFor = (step: AnalysisStep): AnalysisStepResult | undefined =>
    run?.results.find((item) => item.step_no === step.step_no)

  return (
    <div>
      <PageHeader
        title="目标分析与执行"
        subtitle="输入一段内容（域名、网址、IP、网段或地区），先看系统给出的检查方案，再决定是否执行；每一步都只展示做什么、能拿到什么、现在能不能跑。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {!admin && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="观察者只读：可以查看方案与历史记录，不能触发执行。"
        />
      )}

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="加载输入说明或环境失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <PanelCard title="第一步：告诉我要测什么" hint="支持域名、网址、IP、网段与地区；不确定就先用示例">
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Space wrap>
            {guides.map((guide) => (
              <Button
                key={guide.input_type}
                size="small"
                onClick={() => setValue(guide.example)}
                title={guide.plain}
              >
                {guide.label}（例：{guide.example}）
              </Button>
            ))}
          </Space>
          <Input.Search
            placeholder="例如：example.com / http://127.0.0.1:8020/ / 127.0.0.1:8020 / 10.0.0.0/24 / 菲律宾 马尼拉"
            enterButton={false}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            allowClear
          />
          <Space wrap>
            <Typography.Text type="secondary">在哪个环境里测：</Typography.Text>
            <Select
              style={{ width: 360 }}
              placeholder="选择已授权环境"
              value={environmentId}
              onChange={setEnvironmentId}
              options={environments.map((env) => ({
                value: env.environment_id,
                label: `${env.environment_id} · ${env.name}（${env.isolation_level}/${env.authorization_status}）`,
              }))}
            />
            <Button icon={<AimOutlined />} loading={busy === 'plan'} onClick={() => void onPlan()}>
              先看方案
            </Button>
            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              loading={busy === 'run'}
              disabled={!admin}
              onClick={() => void onRun()}
            >
              生成方案并执行
            </Button>
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            执行只作用于已登记在所选环境里的目标；未登记、未授权或隔离未验证时，系统会拦住并说明原因，不会偷偷跑。
          </Typography.Text>
        </Space>
      </PanelCard>

      {plan && (
        <div style={{ marginTop: 16 }}>
          <PanelCard
            title="第二步：系统给出的方案"
            hint={plan.gate ? `环境检查：${plan.gate.env_ok ? '通过' : plan.gate.env_reason}` : undefined}
          >
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Alert
                type={plan.executable_steps > 0 ? 'info' : 'warning'}
                showIcon
                message={plan.summary}
                description={
                  plan.gate
                    ? `识别为「${plan.input_type}」；环境闸门：${plan.gate.env_ok ? '通过' : plan.gate.env_reason || '未选择环境'}；目标登记：${plan.gate.target_reason}`
                    : undefined
                }
              />
              <Table
                rowKey="step_no"
                size="small"
                dataSource={plan.steps}
                columns={stepColumns}
                pagination={false}
              />
            </Space>
          </PanelCard>
        </div>
      )}

      {run && (
        <div style={{ marginTop: 16 }}>
          <PanelCard
            title={`第三步：执行结果（${run.run_id}）`}
            hint={`结果指纹 ${run.results_hash.slice(0, 16)}… · 执行 ${run.step_executed}/${run.step_total} 步`}
          >
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Space wrap>
                <Tag color={RUN_STATUS[run.status]?.color}>{RUN_STATUS[run.status]?.text ?? run.status}</Tag>
                <Typography.Text>{run.summary}</Typography.Text>
              </Space>
              {run.plan.steps.map((step) => {
                const result = resultFor(step)
                return (
                  <Card
                    key={step.step_no}
                    size="small"
                    title={`第 ${step.step_no} 步 · ${step.title}`}
                    extra={
                      result ? (
                        <Tag color={STEP_STATUS[result.status]?.color}>
                          {STEP_STATUS[result.status]?.text ?? result.status}
                        </Tag>
                      ) : (
                        <Tag>无结果</Tag>
                      )
                    }
                  >
                    <Space direction="vertical" size={6} style={{ width: '100%' }}>
                      {!result && (
                        <Typography.Text type="secondary">这一步没有产生结果记录。</Typography.Text>
                      )}
                      {result && <Typography.Text>{result.summary}</Typography.Text>}
                      {result?.error && <Alert type="error" showIcon message={result.error} />}
                      {result && result.findings.length > 0 && (
                        <Space direction="vertical" size={2} style={{ width: '100%' }}>
                          {result.findings.map((finding, index) => (
                            <Typography.Text key={`${step.step_no}-f-${index}`} style={{ fontSize: 12 }}>
                              · {findingText(finding)}
                            </Typography.Text>
                          ))}
                        </Space>
                      )}
                      {result && result.findings.length === 0 && result.status === 'executed' && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          这一步执行完成，没有命中项（结果以真实响应为准，不等于“完全没有问题”）。
                        </Typography.Text>
                      )}
                      {result?.evidence.map((evidence, index) => (
                        <Typography.Paragraph
                          key={`${step.step_no}-e-${index}`}
                          style={{ background: 'rgba(15,23,42,0.04)', padding: 8, marginBottom: 0, fontSize: 12 }}
                        >
                          {asText(evidence.type) || '证据'}：{asText(evidence.content) || asText(evidence)}
                        </Typography.Paragraph>
                      ))}
                    </Space>
                  </Card>
                )
              })}
            </Space>
          </PanelCard>
        </div>
      )}

      {run && (
        <div style={{ marginTop: 16 }}>
          <PanelCard title="这轮结果怎么用" hint="用自然语言说明：拿到了什么、现在能做什么、还差什么">
            <InterpretationPanel data={interpretation} loading={busy === 'run'} />
          </PanelCard>
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <PanelCard title="历史运行" hint="点详情可以回看当时的方案与逐步结果">
          {history.length === 0 ? (
            <Empty description="还没有运行记录" />
          ) : (
            <Table
              rowKey="run_id"
              size="small"
              dataSource={history}
              columns={historyColumns}
              pagination={false}
            />
          )}
        </PanelCard>
      </div>
    </div>
  )
}
