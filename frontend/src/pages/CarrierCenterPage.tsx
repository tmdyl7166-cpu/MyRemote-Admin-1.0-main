import { useEffect, useMemo, useState } from 'react'
import { Alert, Button, Checkbox, Col, Descriptions, Row, Select, Space, Spin, Steps, Table, Tag, Typography } from 'antd'
import { AppstoreAddOutlined, ArrowRightOutlined, FileDoneOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import { errorMessage } from '../services/http'
import { listProjects } from '../services/projects'
import { listRangeTargets, type RangeTarget } from '../services/range'
import { getInfoCapabilities, CAPABILITY_STATUS_COLOR, type InfoCategorySummary } from '../services/infoCapability'
import { listCapabilities } from '../services/capabilities'
import { listAttackTools } from '../services/attackTools'
import type { ApiProject, AttackToolItem, CapabilityCatalogItem } from '../types/api'
import { CARRIER_GAPS, CARRIER_PREVIEW_FIELDS, CARRIER_TYPES } from '../config/carrier'

/**
 * 测试载体生成中心（界面预览）。
 * 五步向导里能选的只有「已有的真实项目 / 靶场目标 / 信息类别 / 能力」，
 * 第 5 步只把这些选择拼成结构预览，不生成文件、不发布链接、不写库。
 */
export default function CarrierCenterPage() {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [categories, setCategories] = useState<InfoCategorySummary[]>([])
  const [capabilities, setCapabilities] = useState<CapabilityCatalogItem[]>([])
  const [tools, setTools] = useState<AttackToolItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [projectId, setProjectId] = useState<string | undefined>()
  const [targetRef, setTargetRef] = useState<string | undefined>()
  const [carrierType, setCarrierType] = useState<'html' | 'android' | 'ios' | 'windows'>('html')
  const [selectedCategories, setSelectedCategories] = useState<string[]>(['website', 'network'])

  useEffect(() => {
    void (async () => {
      setLoading(true)
      const failures: string[] = []
      await Promise.all([
        listProjects()
          .then((rows) => {
            setProjects(rows)
            if (rows[0]) setProjectId(rows[0].id)
          })
          .catch((err) => failures.push(`项目列表：${errorMessage(err)}`)),
        listRangeTargets()
          .then((res) => {
            setTargets(res.items)
            if (res.items[0]) setTargetRef(res.items[0].target_ref)
          })
          .catch((err) => failures.push(`靶场目标：${errorMessage(err)}`)),
        getInfoCapabilities()
          .then((overview) => setCategories(overview.categories))
          .catch((err) => failures.push(`信息类别：${errorMessage(err)}`)),
        listCapabilities()
          .then(setCapabilities)
          .catch((err) => failures.push(`能力目录：${errorMessage(err)}`)),
        listAttackTools()
          .then(setTools)
          .catch((err) => failures.push(`工具目录：${errorMessage(err)}`)),
      ])
      setError(failures.length ? failures.join('；') : null)
      setLoading(false)
    })()
  }, [])

  const spec = CARRIER_TYPES.find((item) => item.key === carrierType)!
  const project = projects.find((item) => item.id === projectId)
  const target = targets.find((item) => item.target_ref === targetRef)

  const matchedCapabilities = useMemo(() => {
    const keys = new Set(selectedCategories)
    return capabilities
      .filter((capability) => {
        const haystack = `${capability.capability_key} ${capability.name ?? ''} ${capability.category ?? ''}`.toLowerCase()
        return [...keys].some((key) => haystack.includes(key)) || capability.status === 'available'
      })
      .slice(0, 8)
  }, [capabilities, selectedCategories])

  const matchedTools = tools.filter((tool) => tool.status === 'installed').slice(0, 6)

  const steps = [
    { title: '选择测试目标', description: '项目 / 靶场 / 设备 / 有效期' },
    { title: '选择载体类型', description: 'HTML / Android / iOS / Windows' },
    { title: '选择信息类别', description: '复用 12 类信息目录' },
    { title: '匹配红方能力', description: '能力与工具映射' },
    { title: '生成预览信息', description: '结构预览，不生成文件' },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="测试载体生成中心"
        subtitle="为一次授权测试准备载体：HTML 测试链接与 Android / iOS / Windows 测试包。当前只提供创建向导与页面效果预览，不生成真实文件、不发布公共链接。"
        extra={
          <Space>
            <Button icon={<AppstoreAddOutlined />} onClick={() => navigate('/app-factory/preview/html')}>
              HTML 载体预览
            </Button>
            <Button icon={<FileDoneOutlined />} onClick={() => navigate('/app-factory/records')}>
              载体记录
            </Button>
          </Space>
        }
      />

      <PreviewOnlyBanner
        title="载体生成能力尚未实现，本页是创建流程的界面预览"
        gaps={CARRIER_GAPS}
      >
        第 1–4 步能选到的项目、靶场目标、信息类别、能力与工具都来自真实接口；第 5 步只把这些选择拼成结构预览。
        页面不会生成任何安装包、HTML 文件或公共链接。
      </PreviewOnlyBanner>

      {error && <Alert type="error" showIcon message="部分真实数据加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        <PanelCard title="创建流程" hint="五步向导：每一步的选择都会被第 5 步汇总">
          <Steps current={step} size="small" items={steps} style={{ marginBottom: 20 }} />

          {step === 0 && (
            <Row gutter={[16, 16]}>
              <Col xs={24} md={8}>
                <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>所属项目（真实数据）</div>
                <Select
                  style={{ width: '100%' }}
                  value={projectId}
                  onChange={setProjectId}
                  options={projects.map((item) => ({ value: item.id, label: `${item.campaign_id ?? item.id.slice(0, 8)} · ${item.name}` }))}
                  placeholder="没有可用项目"
                />
              </Col>
              <Col xs={24} md={8}>
                <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>远程靶场目标（真实数据）</div>
                <Select
                  style={{ width: '100%' }}
                  value={targetRef}
                  onChange={setTargetRef}
                  options={targets.map((item) => ({ value: item.target_ref, label: `${item.target_ref} · ${item.address}` }))}
                  placeholder="没有登记目标"
                />
              </Col>
              <Col xs={24} md={8}>
                <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>测试任务 / 测试编号</div>
                <Select disabled style={{ width: '100%' }} value="none" options={[{ value: 'none', label: '由后端生成（任务表已有，载体表未建）' }]} />
              </Col>
              <Col span={24}>
                <Descriptions size="small" bordered column={3}>
                  <Descriptions.Item label="项目授权范围">
                    {project
                      ? ((project.scope?.targets as string[] | undefined)?.length
                          ? `${(project.scope?.targets as string[]).length} 个目标`
                          : '授权范围内暂无目标')
                      : '—'}
                  </Descriptions.Item>
                  <Descriptions.Item label="目标地址">{target?.address ?? '—'}</Descriptions.Item>
                  <Descriptions.Item label="目标连通状态">{target?.connection_status ?? '—'}</Descriptions.Item>
                  <Descriptions.Item label="测试环境">靶场隔离网络（environments 表真实存在）</Descriptions.Item>
                  <Descriptions.Item label="测试设备">设备测试中心登记设备</Descriptions.Item>
                  <Descriptions.Item label="测试有效时间">创建载体时设置（当前无载体表）</Descriptions.Item>
                </Descriptions>
              </Col>
            </Row>
          )}

          {step === 1 && (
            <div className="card-grid">
              {CARRIER_TYPES.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  className={`wizard-card${carrierType === item.key ? ' selected' : ''}`}
                  onClick={() => setCarrierType(item.key)}
                  style={{
                    textAlign: 'left',
                    cursor: 'pointer',
                    borderColor: carrierType === item.key ? '#2563eb' : '#e2e8f0',
                    boxShadow: carrierType === item.key ? '0 0 0 2px rgba(37,99,235,.12)' : 'none',
                  }}
                >
                  <Space direction="vertical" size={6} style={{ width: '100%' }}>
                    <Space>
                      <Typography.Text strong>{item.label}</Typography.Text>
                      <Tag color={item.previewReady ? 'blue' : 'default'}>{item.buildStatusLabel}</Tag>
                    </Space>
                    <Space size={4} wrap>
                      {item.extensions.map((ext) => (
                        <Tag key={ext} className="mono">{ext}</Tag>
                      ))}
                    </Space>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {item.note}
                    </Typography.Text>
                  </Space>
                </button>
              ))}
            </div>
          )}

          {step === 2 && (
            <>
              <Alert
                type="info"
                showIcon
                style={{ marginBottom: 12 }}
                message="信息类别直接复用红方信息获取中心的 12 类目录"
                description="这里勾选的是「本次申请查看什么」，不代表已经能采集；每类右侧是它当前真实的能力状态。"
              />
              <Table
                rowKey="key"
                size="small"
                pagination={false}
                dataSource={categories}
                columns={[
                  {
                    title: '选择',
                    width: 70,
                    render: (_, row: InfoCategorySummary) => (
                      <Checkbox
                        checked={selectedCategories.includes(row.key)}
                        onChange={(event) =>
                          setSelectedCategories((prev) =>
                            event.target.checked ? [...prev, row.key] : prev.filter((key) => key !== row.key),
                          )
                        }
                      />
                    ),
                  },
                  { title: '编号', dataIndex: 'code', width: 70, render: (v: string) => <span className="mono">{v}</span> },
                  { title: '信息类别', dataIndex: 'name', width: 170 },
                  { title: '包含内容', dataIndex: 'purpose' },
                  {
                    title: '当前能力状态',
                    dataIndex: 'capability_status',
                    width: 140,
                    render: (_: unknown, row: InfoCategorySummary) => (
                      <Space direction="vertical" size={0}>
                        <Tag color={CAPABILITY_STATUS_COLOR[row.capability_status] ?? 'default'}>{row.capability_status_label}</Tag>
                        <Typography.Text type="secondary" style={{ fontSize: 11 }}>{row.records_total} 条记录</Typography.Text>
                      </Space>
                    ),
                  },
                  {
                    title: '敏感度',
                    dataIndex: 'sensitivity_label',
                    width: 90,
                  },
                ]}
              />
            </>
          )}

          {step === 3 && (
            <>
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="能力映射只展示现状：没有页面的能力不会被写成「可执行」"
                description="下面每一行都来自真实能力目录与工具台账；「页面展示结构」列回答这类能力在界面上有没有位置，「缺什么」列写清前置条件。"
              />
              <Table
                rowKey="capability_key"
                size="small"
                pagination={false}
                dataSource={matchedCapabilities}
                locale={{ emptyText: '能力目录没有返回可匹配的条目' }}
                columns={[
                  {
                    title: '能力',
                    dataIndex: 'capability_key',
                    width: 200,
                    render: (v: string, row: CapabilityCatalogItem) => (
                      <Space direction="vertical" size={0}>
                        <span className="mono">{v}</span>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>{row.name ?? '—'}</Typography.Text>
                      </Space>
                    ),
                  },
                  { title: '分类', dataIndex: 'category', width: 120, render: (v?: string) => v ?? '—' },
                  {
                    title: '状态',
                    dataIndex: 'status',
                    width: 110,
                    render: (v: string) => <Tag color={v === 'available' ? 'green' : 'default'}>{v}</Tag>,
                  },
                  {
                    title: '对应工具',
                    width: 200,
                    render: () => (
                      <Space size={[4, 4]} wrap>
                        {matchedTools.slice(0, 2).map((tool) => (
                          <Tag key={tool.tool_key} className="mono">{tool.tool_key}</Tag>
                        ))}
                        {!matchedTools.length ? <Typography.Text type="secondary">未匹配</Typography.Text> : null}
                      </Space>
                    ),
                  },
                  {
                    title: '页面展示结构',
                    width: 150,
                    render: () => <Tag color="gold">字段已预留 · 无执行页</Tag>,
                  },
                  {
                    title: '尚缺什么',
                    render: () => '执行节点、任务调度与结果落库（RANGE-04/05 未实现）',
                  },
                ]}
              />
            </>
          )}

          {step === 4 && (
            <>
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="这是结构预览，不是文件"
                description={`载体类型 ${spec.label}（${spec.extensions.join(' / ')}）。下面每一项都是「将来会由后端填写」的字段，现在没有真实值。`}
              />
              <div className="wizard-preview">
                {CARRIER_PREVIEW_FIELDS.map((field) => (
                  <div className="kv" key={field.key}>
                    <span>{field.label}</span>
                    <span>
                      {field.key === 'carrier_type'
                        ? spec.label
                        : field.key === 'target_platform'
                          ? spec.platform
                          : field.key === 'authorization_scope'
                            ? selectedCategories.length
                              ? `已选 ${selectedCategories.length} 类：${selectedCategories
                                  .map((key) => categories.find((item) => item.key === key)?.code ?? key)
                                  .join(' / ')}`
                              : '（第 3 步未勾选）'
                            : field.key === 'capabilities'
                              ? matchedCapabilities.length
                                ? `${matchedCapabilities.length} 项（见第 4 步）`
                                : '（无匹配）'
                              : field.value}
                    </span>
                  </div>
                ))}
              </div>
              <Space style={{ marginTop: 16 }}>
                <Button type="primary" disabled>
                  生成载体（后端接口未实现）
                </Button>
                <Button onClick={() => navigate('/app-factory/preview/html')}>查看 HTML 载体页面效果</Button>
                <Button onClick={() => navigate('/app-factory/records')}>查看载体记录结构</Button>
              </Space>
            </>
          )}

          <div style={{ marginTop: 20, display: 'flex', justifyContent: 'space-between' }}>
            <Button disabled={step === 0} onClick={() => setStep((s) => Math.max(0, s - 1))}>
              上一步
            </Button>
            <Button
              type="primary"
              disabled={step === 4}
              onClick={() => setStep((s) => Math.min(4, s + 1))}
              icon={<ArrowRightOutlined />}
            >
              下一步
            </Button>
          </div>
        </PanelCard>

        <PanelCard title="载体类型与文件结构" hint="三个平台的字段都在同一套卡片里，不建三套模块">
          <div className="card-grid">
            {CARRIER_TYPES.map((item) => (
              <div key={item.key} className="artifact-card">
                <div className="artifact-card-head">
                  <Space size={6}>
                    <Typography.Text strong>{item.label}</Typography.Text>
                    <Tag>{item.platform}</Tag>
                  </Space>
                  <Tag color={item.previewReady ? 'blue' : 'default'}>{item.buildStatusLabel}</Tag>
                </div>
                <ul className="artifact-card-fields">
                  {item.fields.map((field) => (
                    <li key={field.key}>
                      <span>{field.label}</span>
                      <span className="mono" style={{ fontSize: 11, color: '#94a3b8' }}>{field.key}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </PanelCard>
      </Spin>
    </div>
  )
}
