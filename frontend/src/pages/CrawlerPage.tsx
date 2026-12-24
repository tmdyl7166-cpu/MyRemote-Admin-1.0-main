import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Collapse,
  Empty,
  Input,
  InputNumber,
  Popover,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  AimOutlined,
  GlobalOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import InterpretationPanel from '../components/InterpretationPanel'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { listEnvironments } from '../services/environments'
import {
  createCrawlRun,
  getCrawlRun,
  getCrawlRunInterpretation,
  getCrawlerGuide,
  listCrawlRuns,
  previewCrawlRun,
} from '../services/crawler'
import type {
  ApiEnvironment,
  CrawlHitRow,
  CrawlImageRow,
  CrawlPageRow,
  CrawlRun,
  CrawlerGuide,
  CrawlerPreview,
  Interpretation,
} from '../types/api'

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  PLANNED: { color: 'blue', text: '仅计划' },
  EXECUTED: { color: 'green', text: '已执行' },
  BLOCKED: { color: 'red', text: '被拦住' },
  ERROR: { color: 'red', text: '出错' },
}

const ROBOTS_TEXT: Record<string, string> = {
  parsed: '已按 robots.txt 规则逐条判定',
  allow_all: '没有可用 robots.txt，按允许处理',
  disallow_all: 'robots.txt 判定为禁止抓取',
  ignored: '本次关闭了 robots 检查',
}

function asText(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

export default function CrawlerPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)

  const [guide, setGuide] = useState<CrawlerGuide | null>(null)
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [environmentId, setEnvironmentId] = useState<string>()
  const [seedUrl, setSeedUrl] = useState('')
  const [keyword, setKeyword] = useState('')
  const [maxPages, setMaxPages] = useState(3)
  const [maxDepth, setMaxDepth] = useState(1)
  const [delayMs, setDelayMs] = useState(500)
  const [respectRobots, setRespectRobots] = useState(true)
  const [preview, setPreview] = useState<CrawlerPreview | null>(null)
  const [run, setRun] = useState<CrawlRun | null>(null)
  const [interpretation, setInterpretation] = useState<Interpretation | null>(null)
  const [history, setHistory] = useState<CrawlRun[]>([])
  const [busy, setBusy] = useState<'preview' | 'run' | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoadError(null)
    try {
      const [capability, envs, runs] = await Promise.all([
        getCrawlerGuide(),
        listEnvironments(),
        listCrawlRuns(20),
      ])
      setGuide(capability)
      setEnvironments(envs)
      setEnvironmentId((prev) => prev ?? envs[0]?.environment_id)
      setDelayMs((prev) => prev || capability.limits.default_delay_ms)
      setHistory(runs)
    } catch (err) {
      setLoadError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const payload = useMemo(
    () => ({
      environment_id: environmentId ?? '',
      seed_url: seedUrl.trim(),
      keyword: keyword.trim() || null,
      max_pages: maxPages,
      max_depth: maxDepth,
      delay_ms: delayMs,
      respect_robots: respectRobots,
    }),
    [environmentId, seedUrl, keyword, maxPages, maxDepth, delayMs, respectRobots],
  )

  const onPreview = async () => {
    if (!environmentId) {
      message.warning('先选择一个已授权环境')
      return
    }
    if (!seedUrl.trim()) {
      message.warning('先填要采集的入口地址')
      return
    }
    setBusy('preview')
    setPreview(null)
    try {
      const res = await previewCrawlRun(payload)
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
    if (!seedUrl.trim()) {
      message.warning('先填要采集的入口地址')
      return
    }
    setBusy('run')
    setRun(null)
    setInterpretation(null)
    try {
      const res = await createCrawlRun(payload)
      setRun(res)
      setInterpretation(res.interpretation ?? null)
      const tone = res.status === 'EXECUTED' ? message.success : message.warning
      tone(`${res.run_id} · ${res.status}：${res.summary ?? ''}`)
      setHistory((prev) => [res, ...prev.filter((item) => item.run_id !== res.run_id)])
    } catch (err) {
      message.error(`执行失败：${errorMessage(err)}`)
    } finally {
      setBusy(null)
    }
  }

  const onOpenHistory = async (row: CrawlRun) => {
    try {
      const detail = await getCrawlRun(row.run_id)
      setRun(detail)
      setSeedUrl(detail.seed_url ?? '')
      setKeyword(detail.keyword ?? '')
      if (detail.limits) {
        setMaxPages(detail.limits.max_pages)
        setMaxDepth(detail.limits.max_depth)
        setDelayMs(detail.limits.delay_ms)
        setRespectRobots(detail.limits.respect_robots)
      }
      const text = await getCrawlRunInterpretation(detail.run_id)
      setInterpretation(text)
    } catch (err) {
      message.error(`读取任务详情失败：${errorMessage(err)}`)
    }
  }

  const pageColumns: TableColumnsType<CrawlPageRow> = [
    {
      title: '页面',
      key: 'page',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text copyable style={{ fontSize: 12 }}>
            {row.url}
          </Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            深度 {row.depth} · HTTP {row.status} · {row.bytes} 字节
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '标题 / 失败原因',
      key: 'title',
      render: (_, row) =>
        row.error ? (
          <Typography.Text type="danger" style={{ fontSize: 12 }}>
            {row.error}
          </Typography.Text>
        ) : (
          <Typography.Text style={{ fontSize: 12 }}>{row.title || '（无标题）'}</Typography.Text>
        ),
    },
    {
      title: '内容量',
      key: 'stats',
      width: 160,
      render: (_, row) =>
        row.error ? (
          <Tag>未取到</Tag>
        ) : (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            正文 {row.text_length ?? 0} 字 · 链接 {row.links ?? 0} · 图片 {row.images ?? 0}
          </Typography.Text>
        ),
    },
  ]

  const imageColumns: TableColumnsType<CrawlImageRow> = [
    {
      title: '图片地址',
      key: 'url',
      render: (_, row) => (
        <Typography.Text copyable style={{ fontSize: 12 }}>
          {row.url}
        </Typography.Text>
      ),
    },
    {
      title: '说明（alt）',
      dataIndex: 'alt',
      key: 'alt',
      render: (value: string) => (
        <Typography.Text type={value ? undefined : 'secondary'} style={{ fontSize: 12 }}>
          {value || '（没有 alt）'}
        </Typography.Text>
      ),
    },
    {
      title: '来源页面',
      key: 'page',
      render: (_, row) => (
        <Typography.Text copyable type="secondary" style={{ fontSize: 12 }}>
          {row.page}
        </Typography.Text>
      ),
    },
  ]

  const hitColumns: TableColumnsType<CrawlHitRow> = [
    {
      title: '命中在哪',
      key: 'type',
      width: 110,
      render: (_, row) => (
        <Tag color={row.type === 'text' ? 'blue' : row.type === 'image_alt' ? 'purple' : 'cyan'}>
          {row.type === 'text' ? '正文' : row.type === 'image_alt' ? '图片说明' : '链接文字'}
        </Tag>
      ),
    },
    {
      title: '上下文',
      key: 'snippet',
      render: (_, row) => (
        <Typography.Text style={{ fontSize: 12 }} ellipsis={{ tooltip: row.snippet }}>
          {row.snippet}
        </Typography.Text>
      ),
    },
    {
      title: '位置',
      key: 'url',
      render: (_, row) => (
        <Typography.Text copyable type="secondary" style={{ fontSize: 12 }}>
          {row.page || row.url}
        </Typography.Text>
      ),
    },
  ]

  const historyColumns: TableColumnsType<CrawlRun> = [
    { title: '任务', dataIndex: 'run_id', key: 'run_id', width: 130 },
    {
      title: '入口 / 条件',
      key: 'seed',
      width: 250,
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text style={{ fontSize: 12 }}>{row.seed_url}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            最多 {row.limits?.max_pages ?? '—'} 页 / 深度 {row.limits?.max_depth ?? '—'}
            {row.keyword ? ` · 名称：${row.keyword}` : ''}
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
      width: 360,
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

  const coverage = run?.coverage ?? null
  const skipped = run?.skipped ?? []
  const robotsMode = run?.robots?.mode

  return (
    <div>
      <PageHeader
        title="爬虫采集"
        subtitle="填一个已登记的入口地址，真实抓页面、抽图片与链接；需要时再按名称标注命中。结果会说明拿到了什么、能拿去干什么。"
        extra={
          <Space>
            <Popover
              trigger="click"
              title="这个爬虫的能力与边界"
              content={
                <div style={{ maxWidth: 360 }}>
                  {guide ? (
                    <Space direction="vertical" size={6}>
                      <Typography.Text style={{ fontSize: 12 }}>{guide.what_it_does}</Typography.Text>
                      <Typography.Text strong style={{ fontSize: 12 }}>
                        能拿到
                      </Typography.Text>
                      {guide.what_you_get.map((item) => (
                        <Typography.Text key={item} style={{ fontSize: 12 }}>
                          · {item}
                        </Typography.Text>
                      ))}
                      <Typography.Text strong style={{ fontSize: 12 }}>
                        做不到
                      </Typography.Text>
                      {guide.what_it_wont_do.map((item) => (
                        <Typography.Text key={item} type="secondary" style={{ fontSize: 12 }}>
                          · {item}
                        </Typography.Text>
                      ))}
                    </Space>
                  ) : (
                    <Typography.Text type="secondary">说明加载中…</Typography.Text>
                  )}
                </div>
              }
            >
              <Button type="text">能力与边界</Button>
            </Popover>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      />

      {!admin && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="观察者只读：可以查看历史采集结果与解读，不能发起采集。"
        />
      )}
      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="加载爬虫说明或环境失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <PanelCard title="第一步：从哪儿开始抓" hint="入口必须是该环境已登记的目标主机；只爬同源">
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Space wrap>
            <Typography.Text type="secondary">入口地址：</Typography.Text>
            <Input
              style={{ width: 420 }}
              placeholder="http://127.0.0.1:8031/gallery.html"
              value={seedUrl}
              onChange={(e) => setSeedUrl(e.target.value)}
              allowClear
            />
            <Typography.Text type="secondary">想找的名称（可选）：</Typography.Text>
            <Input
              style={{ width: 220 }}
              placeholder="例如：ACME"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              allowClear
            />
          </Space>

          <Space wrap>
            <Typography.Text type="secondary">最多抓几页：</Typography.Text>
            <InputNumber
              min={1}
              max={guide?.limits.max_pages ?? 10}
              value={maxPages}
              onChange={(value) => setMaxPages(value ?? 3)}
              style={{ width: 80 }}
            />
            <Typography.Text type="secondary">跟几层链接：</Typography.Text>
            <InputNumber
              min={0}
              max={guide?.limits.max_depth ?? 3}
              value={maxDepth}
              onChange={(value) => setMaxDepth(value ?? 1)}
              style={{ width: 80 }}
            />
            <Typography.Text type="secondary">同主机间隔(ms)：</Typography.Text>
            <InputNumber
              min={0}
              max={guide?.limits.max_delay_ms ?? 5000}
              step={100}
              value={delayMs}
              onChange={(value) => setDelayMs(value ?? 500)}
              style={{ width: 100 }}
            />
            <Typography.Text type="secondary">遵守 robots.txt：</Typography.Text>
            <Switch checked={respectRobots} onChange={setRespectRobots} />
          </Space>

          <Space wrap>
            <Typography.Text type="secondary">在哪个环境里跑：</Typography.Text>
            <Select
              style={{ width: 400 }}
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
              开始采集
            </Button>
          </Space>

          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            上限：{guide?.limits.max_pages ?? 10} 页 / 深度 {guide?.limits.max_depth ?? 3} / 单页{' '}
            {Math.round((guide?.limits.max_page_bytes ?? 524288) / 1024)} KiB。{guide?.region_note}
          </Typography.Text>
        </Space>
      </PanelCard>

      {preview && (
        <div style={{ marginTop: 16 }}>
          <PanelCard
            title="第二步：这次会怎么做"
            hint={preview.scope_host ? `目标主机 ${preview.scope_host}` : undefined}
          >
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
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                跑完会给你：{preview.what_you_will_get.join('；')}
              </Typography.Text>
            </Space>
          </PanelCard>
        </div>
      )}

      {run && (
        <div style={{ marginTop: 16 }}>
          <PanelCard
            title={`第三步：采集结果（${run.run_id}）`}
            hint={run.results_hash ? `结果指纹 ${run.results_hash.slice(0, 16)}…` : undefined}
          >
            <Space direction="vertical" size={12} style={{ width: '100%' }}>
              <Space wrap>
                <Tag color={STATUS_TAG[run.status]?.color}>{STATUS_TAG[run.status]?.text ?? run.status}</Tag>
                <Typography.Text>{run.summary}</Typography.Text>
              </Space>

              {coverage && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  页面 {asText(coverage.pages_ok)}/{asText(coverage.pages_requested)} 成功 · 失败{' '}
                  {asText(coverage.pages_failed)} · 字节 {asText(coverage.bytes_total)} · 图片{' '}
                  {asText(coverage.images_seen)} · 链接 {asText(coverage.links_seen)}
                  {coverage.truncated ? ' · 已触达上限并截断' : ''}
                  {coverage.pinning_waived ? ' · 经代理出网（IP 固定校验已豁免并记录）' : ''}
                </Typography.Text>
              )}

              {run.robots && (
                <Alert
                  type={run.robots.mode === 'disallow_all' ? 'warning' : 'info'}
                  showIcon
                  message={`robots.txt：${ROBOTS_TEXT[run.robots.mode ?? ''] ?? run.robots.mode ?? '未知'}`}
                  description={
                    <Space direction="vertical" size={2}>
                      <Typography.Text style={{ fontSize: 12 }}>{run.robots.reason ?? '—'}</Typography.Text>
                      {(run.robots.disallow ?? []).length > 0 && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          禁止路径：{(run.robots.disallow ?? []).join('、')}
                        </Typography.Text>
                      )}
                      {coverage?.sitemap_url_count ? (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          sitemap 自报 {asText(coverage.sitemap_url_count)} 条 URL（只做对照，不逐条抓）
                        </Typography.Text>
                      ) : null}
                    </Space>
                  }
                />
              )}

              {(run.pages ?? []).length === 0 ? (
                <Empty description="这次没有抓到任何页面（原因见上方说明）" />
              ) : (
                <Table
                  rowKey={(row) => row.url}
                  size="small"
                  dataSource={run.pages ?? []}
                  columns={pageColumns}
                  pagination={false}
                />
              )}

              {(run.images ?? []).length > 0 && (
                <>
                  <Typography.Text strong style={{ fontSize: 13 }}>
                    图片清单（可直接拿去「图片相似」页比对）
                  </Typography.Text>
                  <Table
                    rowKey={(row) => row.url}
                    size="small"
                    dataSource={run.images ?? []}
                    columns={imageColumns}
                    pagination={{ pageSize: 8, size: 'small' }}
                  />
                </>
              )}

              {run.keyword && (
                <>
                  <Typography.Text strong style={{ fontSize: 13 }}>
                    「{run.keyword}」命中 {(run.hits ?? []).length} 处
                  </Typography.Text>
                  {(run.hits ?? []).length === 0 ? (
                    <Empty description="本次范围内没有命中该名称" />
                  ) : (
                    <Table
                      rowKey={(row) => `${row.type}-${row.url}-${row.snippet}`}
                      size="small"
                      dataSource={run.hits ?? []}
                      columns={hitColumns}
                      pagination={false}
                    />
                  )}
                </>
              )}

              {skipped.length > 0 && (
                <Collapse
                  size="small"
                  items={[
                    {
                      key: 'skipped',
                      label: `被跳过的 ${skipped.length} 个 URL（点开看原因）`,
                      children: (
                        <Space direction="vertical" size={2} style={{ width: '100%' }}>
                          {skipped.map((item, index) => (
                            <Typography.Text key={`${item.url}-${index}`} style={{ fontSize: 12 }}>
                              · {item.url} —— {item.reason}
                            </Typography.Text>
                          ))}
                        </Space>
                      ),
                    },
                  ]}
                />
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
        <PanelCard title="历史采集" hint="点详情回看页面清单、图片与命中">
          {history.length === 0 ? (
            <Empty description="还没有采集任务" />
          ) : (
            <Table
              rowKey="run_id"
              size="small"
              tableLayout="fixed"
              dataSource={history}
              columns={historyColumns}
              pagination={false}
            />
          )}
        </PanelCard>
      </div>

      <div style={{ marginTop: 16 }}>
        <PanelCard title="范围与边界" hint="真实抓取，不编造页面">
          <Space direction="vertical" size={6} style={{ width: '100%' }}>
            <Typography.Text style={{ fontSize: 13 }}>
              <GlobalOutlined /> 能做的：在已登记目标上按同源广度优先抓页，产出页面/图片/链接/命中清单，并留 robots 判定与跳过原因。
            </Typography.Text>
            <Typography.Text style={{ fontSize: 13 }}>
              做不到的：不执行 JS、不登录、不提交表单、不跨主机、不猜目录；{guide?.region_note}
            </Typography.Text>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {guide?.gate_note}
            </Typography.Text>
          </Space>
        </PanelCard>
      </div>
    </div>
  )
}
