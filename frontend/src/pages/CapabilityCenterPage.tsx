import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  ApiOutlined,
  CloudUploadOutlined,
  ExperimentOutlined,
  RadarChartOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import { listEnvironments } from '../services/environments'
import {
  getCapabilityInventory,
  healthCheckToolImport,
  importToolText,
  invokeCapability,
  listCapabilities,
  listToolImports,
  parseCapabilities,
  reviewToolImport,
} from '../services/capabilities'
import { detectAttackTools, getAttackToolSummary, listAttackTools } from '../services/attackTools'
import type {
  ApiEnvironment,
  AttackToolItem,
  AttackToolSummary,
  CapabilityCatalogItem,
  CapabilityInventory,
  CapabilityResult,
  ToolImportItem,
} from '../types/api'

const KIND_LABELS: Record<string, string> = {
  static_check: '静态检查',
  behavior_sim: '行为模拟',
  isolated_validation: '隔离验证',
}

const CATEGORY_LABELS: Record<string, string> = {
  network: '网络与 IP',
  web: '域名与 Web',
  data: '数据采集',
  identity: '身份认证',
  mobile: '移动设备',
  malware: '恶意行为',
  vuln: '漏洞与威胁',
  chain: '攻击链编排',
}

const STATUS_COLORS: Record<string, string> = {
  executed: 'green',
  dry_run: 'blue',
  blocked: 'orange',
  not_implemented: 'default',
  error: 'red',
}

const IMPORT_STATUS: Record<string, { color: string; text: string }> = {
  pending_review: { color: 'gold', text: '待审核' },
  approved: { color: 'green', text: '已注册' },
  rejected: { color: 'red', text: '已驳回' },
}

const HEALTH_TEXT: Record<string, string> = {
  adapter_ok: '适配通过',
  no_runner: '无对应执行器',
  not_adaptable: '不可适配',
  adapter_problem: '适配异常',
}

export default function CapabilityCenterPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)

  const [capabilities, setCapabilities] = useState<CapabilityCatalogItem[]>([])
  const [inventory, setInventory] = useState<CapabilityInventory | null>(null)
  const [environments, setEnvironments] = useState<ApiEnvironment[]>([])
  const [imports, setImports] = useState<ToolImportItem[]>([])
  const [attackTools, setAttackTools] = useState<AttackToolItem[]>([])
  const [toolSummary, setToolSummary] = useState<AttackToolSummary | null>(null)
  const [toolGroup, setToolGroup] = useState<string>()
  const [detecting, setDetecting] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [targetEnv, setTargetEnv] = useState<string>()
  const [targetUrl, setTargetUrl] = useState('')
  const [dryRun, setDryRun] = useState(false)
  const [invoking, setInvoking] = useState(false)
  const [result, setResult] = useState<CapabilityResult | null>(null)

  const [importForm] = Form.useForm<{
    filename: string
    declared_plugin_key?: string
    notes?: string
    content: string
  }>()
  const [importing, setImporting] = useState(false)
  const [busyImport, setBusyImport] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const [capPayload, inv, envs, importList, tools, toolStats] = await Promise.all([
        listCapabilities(),
        getCapabilityInventory(),
        listEnvironments(),
        listToolImports(),
        listAttackTools(),
        getAttackToolSummary(),
      ])
      setCapabilities(parseCapabilities(capPayload))
      setInventory(inv)
      setEnvironments(envs)
      setImports(importList)
      setAttackTools(tools)
      setToolSummary(toolStats)
      setTargetEnv((prev) => prev ?? envs[0]?.environment_id)
    } catch (err) {
      setLoadError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const selected = useMemo(
    () => capabilities.find((c) => c.capability_key === selectedKey) ?? null,
    [capabilities, selectedKey],
  )

  const runnerOptions = useMemo(
    () => (inventory?.runners_registered ?? []).map((key) => ({ value: key, label: key })),
    [inventory],
  )

  const onInvoke = async () => {
    if (!selected) return
    if (!targetEnv) {
      message.warning('先选择一个已登记环境')
      return
    }
    setInvoking(true)
    setResult(null)
    try {
      const payload: { environment_id: string; target_url?: string; dry_run: boolean } = {
        environment_id: targetEnv,
        dry_run: dryRun,
      }
      if (targetUrl.trim()) payload.target_url = targetUrl.trim()
      const res = await invokeCapability(selected.capability_key, payload)
      setResult(res)
      const tone = res.status === 'executed' || res.status === 'dry_run' ? message.success : message.warning
      tone(`${selected.capability_key} → ${res.status}：${res.summary}`)
    } catch (err) {
      message.error(`调用失败：${errorMessage(err)}`)
    } finally {
      setInvoking(false)
    }
  }

  const onCreateImport = async () => {
    try {
      const values = await importForm.validateFields()
      setImporting(true)
      const created = await importToolText(values)
      setImports((prev) => [created, ...prev.filter((i) => i.import_id !== created.import_id)])
      message.success(`已登记 ${created.import_id}（只存不执行），语言 ${created.language}`)
      importForm.resetFields(['content'])
    } catch (err) {
      // 表单校验失败时 antd 抛出 { errorFields }，不是请求错误
      if (err && typeof err === 'object' && 'errorFields' in (err as Record<string, unknown>)) return
      message.error(`导入失败：${errorMessage(err)}`)
    } finally {
      setImporting(false)
    }
  }

  const onHealthCheck = async (item: ToolImportItem) => {
    setBusyImport(item.import_id)
    try {
      const res = await healthCheckToolImport(item.import_id)
      setImports((prev) => prev.map((i) => (i.import_id === item.import_id ? res.import : i)))
      const ok = res.health_check.status === 'adapter_ok'
      ok
        ? message.success(`适配检查通过：${res.health_check.plugin_key}`)
        : message.warning(`适配检查未通过：${HEALTH_TEXT[res.health_check.status] ?? res.health_check.status}`)
    } catch (err) {
      message.error(`健康检查失败：${errorMessage(err)}`)
    } finally {
      setBusyImport(null)
    }
  }

  const onReview = async (item: ToolImportItem, decision: 'approve' | 'reject') => {
    setBusyImport(item.import_id)
    try {
      const res = await reviewToolImport(item.import_id, decision)
      message.success(
        decision === 'approve'
          ? `已注册为工具 ${res.registered_tool?.tool_id ?? ''}`
          : `已驳回 ${item.import_id}`,
      )
      const [importList] = await Promise.all([listToolImports()])
      setImports(importList)
    } catch (err) {
      message.error(`审核失败：${errorMessage(err)}`)
    } finally {
      setBusyImport(null)
    }
  }

  const onDetectTools = async () => {
    setDetecting(true)
    try {
      const res = await detectAttackTools(toolGroup)
      const [tools, stats] = await Promise.all([listAttackTools(), getAttackToolSummary()])
      setAttackTools(tools)
      setToolSummary(stats)
      message.success(
        `已真实探测 ${res.checked} 个工具：已安装 ${res.installed.length} 个${
          res.installed.length ? `（${res.installed.join('、')}）` : ''
        }`,
      )
    } catch (err) {
      message.error(`探测失败：${errorMessage(err)}`)
    } finally {
      setDetecting(false)
    }
  }

  const capColumns: TableColumnsType<CapabilityCatalogItem> = [
    {
      title: '能做什么',
      key: 'purpose',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong>{row.name}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.plain_purpose ?? row.description ?? '（缺少说明）'}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '能拿到什么',
      dataIndex: 'plain_results',
      key: 'results',
      render: (value: string | null) => (
        <Typography.Text style={{ fontSize: 12 }}>{value ?? '—'}</Typography.Text>
      ),
    },
    {
      title: '现在能用吗',
      key: 'usable',
      width: 130,
      render: (_, row) => {
        if (row.status !== 'available') return <Tag>还没做</Tag>
        if (row.executable) return <Tag color="green">可以执行</Tag>
        return <Tag color="orange">缺执行条件</Tag>
      },
    },
    {
      title: '操作',
      key: 'action',
      width: 90,
      render: (_, row) => (
        <Button type="link" size="small" onClick={() => setSelectedKey(row.capability_key)}>
          调用
        </Button>
      ),
    },
  ]

  const toolColumns: TableColumnsType<AttackToolItem> = [
    {
      title: '工具',
      key: 'name',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong>{row.name}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.group_label} · {row.phase}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '干什么',
      dataIndex: 'plain_purpose',
      key: 'purpose',
      render: (value: string) => <Typography.Text style={{ fontSize: 12 }}>{value}</Typography.Text>,
    },
    {
      title: '装上后能拿到什么',
      dataIndex: 'plain_results',
      key: 'results',
      render: (value: string) => <Typography.Text style={{ fontSize: 12 }}>{value}</Typography.Text>,
    },
    {
      title: '本机状态',
      key: 'status',
      width: 230,
      render: (_, row) =>
        row.status === 'installed' ? (
          <Space direction="vertical" size={2}>
            <Tag color="green">已安装</Tag>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {row.detected_version ?? row.detected_path}
            </Typography.Text>
          </Space>
        ) : (
          <Space direction="vertical" size={2}>
            <Tag>未安装</Tag>
            {row.detected_version && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {row.detected_version}
              </Typography.Text>
            )}
          </Space>
        ),
    },
    {
      title: '安全边界',
      dataIndex: 'safety_note',
      key: 'safety',
      render: (value: string | null) => (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {value ?? '—'}
        </Typography.Text>
      ),
    },
  ]

  const importColumns: TableColumnsType<ToolImportItem> = [
    {
      title: '导入编号',
      dataIndex: 'import_id',
      key: 'id',
      render: (value: string, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text strong>{value}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.filename} · {row.size_bytes} B
          </Typography.Text>
        </Space>
      ),
    },
    { title: '语言', dataIndex: 'language', key: 'language', width: 90 },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 90,
      render: (value: string) => (
        <Tag color={IMPORT_STATUS[value]?.color}>{IMPORT_STATUS[value]?.text ?? value}</Tag>
      ),
    },
    {
      title: '适配检查',
      key: 'health',
      width: 130,
      render: (_, row) =>
        row.health_check ? (
          <Tag color={row.health_check.status === 'adapter_ok' ? 'green' : 'orange'}>
            {HEALTH_TEXT[row.health_check.status] ?? row.health_check.status}
          </Tag>
        ) : (
          <Tag>未检查</Tag>
        ),
    },
    {
      title: '依赖 / 风险',
      key: 'risk',
      render: (_, row) => (
        <Space direction="vertical" size={2}>
          <Typography.Text style={{ fontSize: 12 }}>
            依赖：{row.dependencies.length ? row.dependencies.join('、') : '无'}
          </Typography.Text>
          <Typography.Text type={row.risk_flags.length ? 'danger' : 'secondary'} style={{ fontSize: 12 }}>
            风险：{row.risk_flags.length ? row.risk_flags.map((f) => f.code).join('、') : '无'}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 220,
      render: (_, row) => (
        <Space size={4} wrap>
          <Button
            size="small"
            disabled={!admin || busyImport === row.import_id}
            onClick={() => void onHealthCheck(row)}
          >
            适配检查
          </Button>
          <Button
            size="small"
            type="primary"
            disabled={!admin || row.status === 'approved' || busyImport === row.import_id}
            onClick={() => void onReview(row, 'approve')}
          >
            通过
          </Button>
          <Button
            size="small"
            danger
            disabled={!admin || row.status === 'rejected' || busyImport === row.import_id}
            onClick={() => void onReview(row, 'reject')}
          >
            驳回
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        title="攻方能力中心"
        subtitle="统一能力目录与调用契约（A1）+ 工具导入、识别、审批注册（A3 第一层）。所有调用只作用于已登记目标，未实现能力如实标注。"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            刷新
          </Button>
        }
      />

      {!admin && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="观察者只读：可以查看能力目录与导入记录，不能调用能力或审批工具。"
        />
      )}

      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="能力数据加载失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      {inventory && inventory.misconfigured_available_capabilities.length > 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message="存在声明可执行但缺少执行器的能力"
          description={inventory.misconfigured_available_capabilities.join('、')}
        />
      )}

      <div className="stat-grid" style={{ marginBottom: 16 }}>
        <StatCard
          title="可执行能力"
          value={inventory?.available ?? '—'}
          icon={<ThunderboltOutlined />}
          color="#16a34a"
          foot={`执行器 ${inventory?.runners_registered.length ?? 0} 个 · 只读探针 ${
            inventory?.probes_registered.length ?? 0
          } 个`}
        />
        <StatCard
          title="未实现能力"
          value={inventory?.planned ?? '—'}
          icon={<ExperimentOutlined />}
          color="#64748b"
          foot="调用只返回 not_implemented"
        />
        <StatCard
          title="能力总数"
          value={inventory?.total ?? '—'}
          icon={<ApiOutlined />}
          foot={`覆盖 ${Object.keys(inventory?.by_category ?? {}).length} 个分类`}
        />
        <StatCard
          title="待审核导入"
          value={imports.filter((i) => i.status === 'pending_review').length}
          icon={<CloudUploadOutlined />}
          color="#d97706"
          foot={`累计导入 ${imports.length} 条`}
        />
      </div>

      <Tabs
        items={[
          {
            key: 'catalog',
            label: '能力目录',
            children: (
              <PanelCard title="能力目录（来自 capability_catalog 表）" hint="available 必须绑定真实执行器">
                <Table
                  rowKey="capability_key"
                  size="small"
                  loading={loading}
                  dataSource={capabilities}
                  columns={capColumns}
                  pagination={false}
                />
              </PanelCard>
            ),
          },
          {
            key: 'tools',
            label: '工具台账',
            children: (
              <PanelCard
                title="工具台账（真实探测，不安装任何东西）"
                hint={
                  toolSummary
                    ? `共 ${toolSummary.total} 个，已安装 ${toolSummary.installed} 个${
                        toolSummary.last_probe_at
                          ? ` · 最近探测 ${new Date(toolSummary.last_probe_at).toLocaleString()}`
                          : ' · 尚未探测'
                      }`
                    : '按真实探测结果展示'
                }
                extra={
                  <Space wrap>
                    <Select
                      allowClear
                      placeholder="按用途筛选"
                      style={{ width: 160 }}
                      value={toolGroup}
                      onChange={setToolGroup}
                      options={Object.entries(toolSummary?.by_group ?? {}).map(([key, stat]) => ({
                        value: key,
                        label: `${stat.label}（${stat.installed}/${stat.total}）`,
                      }))}
                    />
                    <Button
                      icon={<RadarChartOutlined />}
                      loading={detecting}
                      disabled={!admin}
                      onClick={() => void onDetectTools()}
                    >
                      重新探测本机
                    </Button>
                  </Space>
                }
              >
                <Table
                  rowKey="tool_key"
                  size="small"
                  loading={loading}
                  dataSource={
                    toolGroup ? attackTools.filter((tool) => tool.group_key === toolGroup) : attackTools
                  }
                  columns={toolColumns}
                  pagination={{ pageSize: 12, showSizeChanger: false }}
                />
              </PanelCard>
            ),
          },
          {
            key: 'intake',
            label: '工具接入',
            children: (
              <Space direction="vertical" size={16} style={{ width: '100%' }}>
                <PanelCard
                  title="导入测试工具"
                  hint="只做静态识别并落盘登记，平台不会执行导入的文件"
                >
                  <Form form={importForm} layout="vertical" disabled={!admin}>
                    <Space wrap align="start">
                      <Form.Item
                        name="filename"
                        label="文件名"
                        rules={[{ required: true, message: '填写文件名（含扩展名）' }]}
                      >
                        <Input placeholder="probe_tool.py" style={{ width: 220 }} />
                      </Form.Item>
                      <Form.Item name="declared_plugin_key" label="声明适配执行器">
                        <Select
                          allowClear
                          options={runnerOptions}
                          placeholder="选择后端已注册的 runner"
                          style={{ width: 240 }}
                        />
                      </Form.Item>
                      <Form.Item name="notes" label="备注">
                        <Input placeholder="用途、来源" style={{ width: 260 }} />
                      </Form.Item>
                    </Space>
                    <Form.Item
                      name="content"
                      label="脚本内容（文本，≤256 KiB）"
                      rules={[{ required: true, message: '粘贴脚本内容' }]}
                    >
                      <Input.TextArea rows={6} placeholder="# 粘贴要登记的测试脚本内容" />
                    </Form.Item>
                    <Button
                      type="primary"
                      icon={<CloudUploadOutlined />}
                      loading={importing}
                      disabled={!admin}
                      onClick={() => void onCreateImport()}
                    >
                      导入并分析
                    </Button>
                  </Form>
                </PanelCard>

                <PanelCard title="导入记录" hint="通过审核后才会写入 test_tools">
                  <Table
                    rowKey="import_id"
                    size="small"
                    loading={loading}
                    dataSource={imports}
                    columns={importColumns}
                    pagination={false}
                  />
                </PanelCard>
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        open={Boolean(selected)}
        width={620}
        onClose={() => {
          setSelectedKey(null)
          setResult(null)
        }}
        title={selected ? `${selected.capability_key} · ${selected.name}` : '能力调用'}
      >
        {selected && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Space direction="vertical" size={4} style={{ width: '100%' }}>
              <Typography.Text strong>能做什么</Typography.Text>
              <Typography.Text type="secondary">
                {selected.plain_purpose ?? selected.description ?? '（缺少说明）'}
              </Typography.Text>
              <Typography.Text strong style={{ marginTop: 8 }}>
                能拿到什么
              </Typography.Text>
              <Typography.Text type="secondary">{selected.plain_results ?? '—'}</Typography.Text>
              {selected.plan_hint && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  使用提示：{selected.plan_hint}
                </Typography.Text>
              )}
            </Space>

            <Descriptions size="small" column={1} bordered title="技术细节">
              <Descriptions.Item label="能力标识">{selected.capability_key}</Descriptions.Item>
              <Descriptions.Item label="分类">
                {CATEGORY_LABELS[selected.category] ?? selected.category}
              </Descriptions.Item>
              <Descriptions.Item label="执行方式">{KIND_LABELS[selected.kind] ?? selected.kind}</Descriptions.Item>
              <Descriptions.Item label="状态">
                {selected.status === 'available'
                  ? selected.executable
                    ? '可执行'
                    : '缺少执行条件'
                  : '未实现'}
              </Descriptions.Item>
              <Descriptions.Item label="执行器 / 探针">
                {selected.runner_key ?? (selected.probe_key ? `只读探针 ${selected.probe_key}` : '—')}
              </Descriptions.Item>
              <Descriptions.Item label="需要的工具">
                {selected.requires_tools && selected.requires_tools.length
                  ? selected.requires_tools.join('、')
                  : '无'}
              </Descriptions.Item>
              <Descriptions.Item label="需授权">{selected.requires_authorization ? '是' : '否'}</Descriptions.Item>
              <Descriptions.Item label="输入契约">
                {Object.keys(selected.input_contract).length
                  ? JSON.stringify(selected.input_contract)
                  : '无'}
              </Descriptions.Item>
            </Descriptions>

            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              <Typography.Text type="secondary">
                目标地址必须已在所选环境中登记；未登记会被后端拒绝（422）。
              </Typography.Text>
              <Select
                placeholder="选择环境"
                value={targetEnv}
                onChange={setTargetEnv}
                style={{ width: '100%' }}
                options={environments.map((env) => ({
                  value: env.environment_id,
                  label: `${env.environment_id} · ${env.name}（${env.isolation_level}/${env.authorization_status}）`,
                }))}
              />
              <Input
                placeholder="http://127.0.0.1:8020/（仅需目标的 web 类能力）"
                value={targetUrl}
                onChange={(e) => setTargetUrl(e.target.value)}
              />
              <Space>
                <Switch checked={dryRun} onChange={setDryRun} />
                <Typography.Text>只校验不发送请求（dry run）</Typography.Text>
              </Space>
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                loading={invoking}
                disabled={!admin || selected.status !== 'available' || !selected.executable}
                onClick={() => void onInvoke()}
              >
                执行能力
              </Button>
              {selected.status !== 'available' && (
                <Alert
                  type="info"
                  showIcon
                  message="该能力尚未实现"
                  description="后端会返回 status=not_implemented，不会产生任何 findings/evidence。"
                />
              )}
            </Space>

            {result && (
              <PanelCard title="统一调用结果">
                <Space direction="vertical" size={8} style={{ width: '100%' }}>
                  <Space wrap>
                    <Tag color={STATUS_COLORS[result.status] ?? 'default'}>{result.status}</Tag>
                    <Typography.Text>{result.summary}</Typography.Text>
                  </Space>
                  {result.error && <Alert type="error" showIcon message={result.error} />}
                  {result.findings.map((finding, index) => (
                    <Typography.Text key={`${finding.kind}-${index}`}>
                      · {finding.kind}：{finding.detail}（{finding.severity}）
                    </Typography.Text>
                  ))}
                  {result.evidence.map((evidence, index) => (
                    <Typography.Paragraph
                      key={`${evidence.type}-${index}`}
                      style={{ background: 'rgba(15,23,42,0.04)', padding: 8, marginBottom: 4, fontSize: 12 }}
                    >
                      {evidence.type}：{evidence.content}
                    </Typography.Paragraph>
                  ))}
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    metrics：{JSON.stringify(result.metrics)} · {result.finished_at}
                  </Typography.Text>
                </Space>
              </PanelCard>
            )}
          </Space>
        )}
      </Drawer>
    </div>
  )
}
