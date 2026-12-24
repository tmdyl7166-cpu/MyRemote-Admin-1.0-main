import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Empty,
  Image,
  Input,
  InputNumber,
  Radio,
  Select,
  Slider,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  type TableColumnsType,
  type UploadFile,
} from 'antd'
import {
  AimOutlined,
  PictureOutlined,
  ReloadOutlined,
  SearchOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import InterpretationPanel from '../components/InterpretationPanel'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { listEnvironments } from '../services/environments'
import {
  createContentJob,
  getContentJob,
  getContentJobInterpretation,
  listContentJobs,
  listContentModes,
  previewContentJob,
} from '../services/contentMatch'
import type {
  ApiEnvironment,
  ContentJob,
  ContentMatchRow,
  ContentModesResponse,
  ContentPreview,
  Interpretation,
} from '../types/api'

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  PLANNED: { color: 'blue', text: '仅计划' },
  EXECUTED: { color: 'green', text: '已执行' },
  PARTIAL: { color: 'orange', text: '部分完成' },
  BLOCKED: { color: 'red', text: '被拦住' },
  ERROR: { color: 'red', text: '出错' },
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

function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(new Error('读取图片失败'))
    reader.readAsDataURL(file)
  })
}

export default function ContentMatchPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)

  const [modes, setModes] = useState<ContentModesResponse | null>(null)
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [environmentId, setEnvironmentId] = useState<string>()
  const [mode, setMode] = useState<'image' | 'keyword'>('image')
  const [queryText, setQueryText] = useState('')
  const [scope, setScope] = useState('')
  const [region, setRegion] = useState('')
  const [threshold, setThreshold] = useState(0.85)
  const [fileList, setFileList] = useState<UploadFile[]>([])
  const [imageBase64, setImageBase64] = useState<string | null>(null)
  const [preview, setPreview] = useState<ContentPreview | null>(null)
  const [job, setJob] = useState<ContentJob | null>(null)
  const [interpretation, setInterpretation] = useState<Interpretation | null>(null)
  const [history, setHistory] = useState<ContentJob[]>([])
  const [busy, setBusy] = useState<'preview' | 'run' | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoadError(null)
    try {
      const [guide, envs, jobs] = await Promise.all([listContentModes(), listEnvironments(), listContentJobs(20)])
      setModes(guide)
      setEnvironments(envs)
      setEnvironmentId((prev) => prev ?? envs[0]?.environment_id)
      setHistory(jobs)
    } catch (err) {
      setLoadError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const payload = useMemo(
    () => ({
      mode,
      environment_id: environmentId ?? '',
      query_text: queryText.trim() || null,
      scope: scope.trim() || null,
      region: region.trim() || null,
      threshold: mode === 'image' ? threshold : null,
    }),
    [mode, environmentId, queryText, scope, region, threshold],
  )

  const onPreview = async () => {
    if (!environmentId) {
      message.warning('先选择一个已授权环境')
      return
    }
    setBusy('preview')
    setPreview(null)
    try {
      const res = await previewContentJob(payload)
      setPreview(res)
      if (res.can_execute) message.success('闸门通过，可以执行')
      else message.warning(res.reason)
    } catch (err) {
      message.error(`生成方案失败：${errorMessage(err)}`)
    } finally {
      setBusy(null)
    }
  }

  const onRun = async () => {
    if (!environmentId) {
      message.warning('先选择一个已授权环境')
      return
    }
    if (mode === 'image' && !imageBase64) {
      message.warning('先上传一张参考图片')
      return
    }
    if (mode === 'keyword' && !queryText.trim()) {
      message.warning('先填写要匹配的名称')
      return
    }
    setBusy('run')
    setJob(null)
    setInterpretation(null)
    try {
      const res = await createContentJob({ ...payload, image_base64: mode === 'image' ? imageBase64 : null })
      setJob(res)
      setInterpretation(res.interpretation ?? null)
      const tone = res.status === 'EXECUTED' ? message.success : message.warning
      tone(`${res.job_id} · ${res.status}：${res.summary ?? ''}`)
      setHistory((prev) => [res, ...prev.filter((item) => item.job_id !== res.job_id)])
    } catch (err) {
      message.error(`执行失败：${errorMessage(err)}`)
    } finally {
      setBusy(null)
    }
  }

  const onOpenHistory = async (row: ContentJob) => {
    try {
      const detail = await getContentJob(row.job_id)
      setJob(detail)
      setMode(detail.mode === 'image' ? 'image' : 'keyword')
      setQueryText(detail.query_text ?? '')
      setScope(detail.scope ?? '')
      setRegion(detail.region ?? '')
      if (detail.threshold) setThreshold(detail.threshold)
      const text = await getContentJobInterpretation(detail.job_id)
      setInterpretation(text)
    } catch (err) {
      message.error(`读取任务详情失败：${errorMessage(err)}`)
    }
  }

  const matchRows: ContentMatchRow[] = job?.match_rows ?? job?.results?.matches ?? []

  const matchColumns: TableColumnsType<ContentMatchRow> = [
    {
      title: '命中内容',
      key: 'content',
      render: (_, row) => (
        <Space align="start" size={8}>
          {row.image_url && (
            <Image src={row.image_url} width={56} height={56} style={{ objectFit: 'cover', borderRadius: 6 }} preview />
          )}
          <Space direction="vertical" size={2}>
            {row.similarity !== null && row.similarity !== undefined && (
              <Tag color={row.similarity >= 0.95 ? 'green' : 'blue'}>相似度 {(row.similarity * 100).toFixed(2)}%</Tag>
            )}
            {row.snippet && (
              <Typography.Text style={{ fontSize: 12 }} ellipsis={{ tooltip: row.snippet }}>
                {row.snippet}
              </Typography.Text>
            )}
            {row.width && row.height && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                原图 {row.width}×{row.height}
              </Typography.Text>
            )}
          </Space>
        </Space>
      ),
    },
    {
      title: '来源 / 图片地址',
      key: 'url',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          {row.source_url && (
            <Typography.Text copyable style={{ fontSize: 12 }}>
              {row.source_url}
            </Typography.Text>
          )}
          {row.image_url && (
            <Typography.Text copyable type="secondary" style={{ fontSize: 12 }}>
              {row.image_url}
            </Typography.Text>
          )}
        </Space>
      ),
    },
    { title: '命中编号', dataIndex: 'match_id', key: 'match_id', width: 130 },
  ]

  const historyColumns: TableColumnsType<ContentJob> = [
    { title: '任务', dataIndex: 'job_id', key: 'job_id', width: 140 },
    {
      title: '模式 / 条件',
      key: 'cond',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Tag color={row.mode === 'image' ? 'purple' : 'cyan'}>{row.mode === 'image' ? '图片相似' : '名称匹配'}</Tag>
          <Typography.Text style={{ fontSize: 12 }}>
            {row.mode === 'image' ? `阈值 ${((row.threshold ?? 0.85) * 100).toFixed(0)}%` : `名称：${row.query_text ?? '—'}`}
          </Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            范围：{row.scope ?? '—'}
            {row.region ? ` · 地区：${row.region}` : ''}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '结果',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (value: string) => <Tag color={STATUS_TAG[value]?.color}>{STATUS_TAG[value]?.text ?? value}</Tag>,
    },
    {
      title: '说明',
      dataIndex: 'summary',
      key: 'summary',
      render: (value: string | null) => (
        <Typography.Text style={{ fontSize: 12 }} ellipsis={{ tooltip: value ?? '' }}>
          {value ?? '—'}
        </Typography.Text>
      ),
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

  return (
    <div>
      <PageHeader
        title="图片相似 / 名称匹配"
        subtitle="上传一张图，或输入一个名称，指定域名与地区范围，系统真实抓取页面并按相似度或关键词比对；结果会告诉你拿到了什么、能拿它做什么。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {!admin && (
        <Alert type="info" showIcon style={{ marginBottom: 12 }} message="观察者只读：可以查看历史任务与命中明细，不能发起抓取。" />
      )}
      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="加载模式说明或环境失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <PanelCard title="第一步：告诉我要找什么" hint="图片模式比相似度；名称模式比页面文本与图片说明">
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Radio.Group
            value={mode}
            onChange={(e) => {
              setMode(e.target.value)
              setPreview(null)
            }}
            optionType="button"
            buttonStyle="solid"
            options={[
              { value: 'image', label: '上传图片找相似' },
              { value: 'keyword', label: '输入名称做匹配' },
            ]}
          />
          {modes && <Alert type="info" showIcon message={modes.modes.find((item) => item.mode === mode)?.result} />}

          {mode === 'image' ? (
            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              <Upload
                accept="image/*"
                maxCount={1}
                fileList={fileList}
                beforeUpload={async (file) => {
                  try {
                    const base64 = await readAsBase64(file as unknown as File)
                    setImageBase64(base64)
                    setFileList([
                      { uid: String(Date.now()), name: (file as unknown as File).name, status: 'done', url: base64 },
                    ])
                    message.success('参考图片已加载，执行时会先算它的感知哈希')
                  } catch (err) {
                    message.error(errorMessage(err))
                  }
                  return false
                }}
                onRemove={() => {
                  setFileList([])
                  setImageBase64(null)
                }}
                listType="picture"
              >
                <Button icon={<PictureOutlined />}>上传参考图片</Button>
              </Upload>
              <Space wrap>
                <Typography.Text type="secondary">相似度下限：</Typography.Text>
                <Slider
                  style={{ width: 220 }}
                  min={0.5}
                  max={0.99}
                  step={0.01}
                  value={threshold}
                  onChange={setThreshold}
                  tooltip={{ formatter: (value) => `${((value ?? 0) * 100).toFixed(0)}%` }}
                />
                <InputNumber
                  min={0.5}
                  max={0.99}
                  step={0.01}
                  value={threshold}
                  onChange={(value) => setThreshold(value ?? 0.85)}
                  style={{ width: 90 }}
                />
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  越高越严；命中只是线索，仍需人工复核
                </Typography.Text>
              </Space>
            </Space>
          ) : (
            <Input.Search
              placeholder="要匹配的名称，例如：ACME 产品图"
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
              allowClear
            />
          )}

          <Space wrap>
            <Typography.Text type="secondary">在哪找（域名或网址）：</Typography.Text>
            <Input
              style={{ width: 340 }}
              placeholder="http://127.0.0.1:8020/gallery"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
            />
            <Typography.Text type="secondary">地区（可选）：</Typography.Text>
            <Input
              style={{ width: 160 }}
              placeholder="菲律宾 / 马尼拉"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
            />
          </Space>

          <Space wrap>
            <Typography.Text type="secondary">在哪个环境里跑：</Typography.Text>
            <Select
              style={{ width: 380 }}
              placeholder="选择已授权环境"
              value={environmentId}
              onChange={setEnvironmentId}
              options={environments.map((env) => ({
                value: env.environment_id,
                label: `${env.environment_id} · ${env.name}（${env.isolation_level}/${env.authorization_status}）`,
              }))}
            />
            <Button icon={<AimOutlined />} loading={busy === 'preview'} onClick={() => void onPreview()}>
              先看方案
            </Button>
            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              loading={busy === 'run'}
              disabled={!admin}
              onClick={() => void onRun()}
            >
              执行并取结果
            </Button>
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            只抓已登记在该环境里的目标，最多 {modes?.limits.max_pages ?? 3} 个页面、{modes?.limits.max_images ?? 24} 张图片；
            地区级检索需要外部测绘/搜索数据源，没有接入时任务会被拦下并说明原因。
          </Typography.Text>
        </Space>
      </PanelCard>

      {preview && (
        <div style={{ marginTop: 16 }}>
          <PanelCard title="第二步：这次会怎么做" hint={preview.scope_host ? `目标主机 ${preview.scope_host}` : undefined}>
            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              <Alert
                type={preview.can_execute ? 'info' : 'warning'}
                showIcon
                message={preview.can_execute ? '闸门通过，可以执行' : preview.reason}
              />
              {preview.steps.map((step) => (
                <Space key={step.step} align="start">
                  <Tag color={step.ok ? 'green' : 'default'}>{step.step}</Tag>
                  <Typography.Text delete={!step.ok}>{step.what}</Typography.Text>
                </Space>
              ))}
            </Space>
          </PanelCard>
        </div>
      )}

      {job && (
        <div style={{ marginTop: 16 }}>
          <PanelCard
            title={`第三步：执行结果（${job.job_id}）`}
            hint={job.results_hash ? `结果指纹 ${job.results_hash.slice(0, 16)}…` : undefined}
          >
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Space wrap>
                <Tag color={STATUS_TAG[job.status]?.color}>{STATUS_TAG[job.status]?.text ?? job.status}</Tag>
                <Typography.Text>{job.summary}</Typography.Text>
              </Space>
              {job.coverage && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  页面 {asText(job.coverage.pages_with_content)}/{asText(job.coverage.pages_requested)} 有内容 · 看到图片{' '}
                  {asText(job.coverage.images_seen)} 张 · 实际比对 {asText(job.coverage.images_compared)} 张
                  {job.coverage.pinning_waived ? ' · 经代理出网（IP 固定校验已豁免并记录）' : ''}
                </Typography.Text>
              )}
              {job.results?.pages && job.results.pages.length > 0 && (
                <Space direction="vertical" size={2} style={{ width: '100%' }}>
                  {job.results.pages.map((page) => (
                    <Typography.Text key={page.url} style={{ fontSize: 12 }}>
                      · {page.url} {page.error ? `（失败：${page.error}）` : `（HTTP ${page.status}，图片 ${page.images ?? 0}）`}
                    </Typography.Text>
                  ))}
                </Space>
              )}
              {matchRows.length === 0 ? (
                <Empty description="这次范围内没有命中" />
              ) : (
                <Table rowKey="match_id" size="small" dataSource={matchRows} columns={matchColumns} pagination={false} />
              )}
            </Space>
          </PanelCard>
        </div>
      )}

      {interpretation && (
        <div style={{ marginTop: 16 }}>
          <PanelCard title="第四步：这些结果意味着什么" hint="每句话都对应上面的真实证据">
            <InterpretationPanel data={interpretation} loading={busy === 'run'} />
          </PanelCard>
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <PanelCard title="历史任务" hint="点详情回看命中明细与解读">
          {history.length === 0 ? (
            <Empty description="还没有内容匹配任务" />
          ) : (
            <Table rowKey="job_id" size="small" dataSource={history} columns={historyColumns} pagination={false} />
          )}
        </PanelCard>
      </div>

      <div style={{ marginTop: 16 }}>
        <PanelCard title="范围与边界" hint="真实抓取，不编造结果">
          <Space direction="vertical" size={6} style={{ width: '100%' }}>
            <Typography.Text style={{ fontSize: 13 }}>
              <SearchOutlined /> 能做的：在已登记目标上按相似度/关键词做真实比对，输出可复核的来源 URL 与相似度。
            </Typography.Text>
            <Typography.Text style={{ fontSize: 13 }}>
              现在做不到的：{modes?.region_note ?? '地区级检索需要外部数据源'}
            </Typography.Text>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {modes?.gate_note}
            </Typography.Text>
          </Space>
        </PanelCard>
      </div>
    </div>
  )
}
