import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Checkbox,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Select,
  Space,
  Spin,
  Steps,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd'
import { AuditOutlined, CheckCircleOutlined, ExperimentOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import {
  getActivityLedger,
  getApprovalPolicy,
  previewApproval,
  type ApprovalPolicy,
  type ApprovalPreview,
  type LedgerResponse,
  type LedgerRow,
} from '../services/redteamLedger'
import { errorMessage } from '../services/http'

const STAGES = ['计划执行', '申请获批', '已下发', '已执行', '已获得结果', '已保存证据']

function stageIndex(row: LedgerRow): number {
  return Math.max(0, STAGES.indexOf(row.status.label))
}

export default function RedteamActivityLedgerPage() {
  const [ledger, setLedger] = useState<LedgerResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [source, setSource] = useState<string>('')
  const [selected, setSelected] = useState<LedgerRow | null>(null)

  const [policy, setPolicy] = useState<ApprovalPolicy | null>(null)
  const [policyError, setPolicyError] = useState<string | null>(null)
  const [preview, setPreview] = useState<ApprovalPreview | null>(null)
  const [previewing, setPreviewing] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await getActivityLedger({ limit: 100, source: source as '' })
      setLedger(data)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [source])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    let cancelled = false
    void getApprovalPolicy()
      .then((data) => {
        if (!cancelled) {
          setPolicy(data)
          setPolicyError(null)
        }
      })
      .catch((err) => {
        if (!cancelled) setPolicyError(errorMessage(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

  const summary = ledger?.summary
  const rows = ledger?.items ?? []

  const runPreview = async (values: {
    project_id?: string
    targets?: string
    data_categories?: string[]
    is_new_subject?: boolean
    device_ref?: string
  }) => {
    setPreviewing(true)
    try {
      const data = await previewApproval({
        project_id: values.project_id?.trim() || undefined,
        targets: (values.targets ?? '')
          .split(/[,，\s]+/)
          .map((item) => item.trim())
          .filter(Boolean),
        data_categories: values.data_categories ?? [],
        is_new_subject: Boolean(values.is_new_subject),
        device_ref: values.device_ref?.trim() || undefined,
      })
      setPreview(data)
      setPreviewError(null)
    } catch (err) {
      setPreviewError(errorMessage(err))
    } finally {
      setPreviewing(false)
    }
  }

  const columns = useMemo(
    () => [
      {
        title: '活动编号',
        dataIndex: 'activity_id',
        width: 150,
        render: (value: string, row: LedgerRow) => (
          <Space direction="vertical" size={0}>
            <span className="mono" style={{ fontSize: 12 }}>{value}</span>
            <span className="muted" style={{ fontSize: 11 }}>{row.source_label}</span>
          </Space>
        ),
      },
      {
        title: '测试手段类别',
        dataIndex: 'technique_category',
        width: 150,
        render: (value: string) => <Tag color="blue">{value}</Tag>,
      },
      {
        title: '项目',
        dataIndex: 'project',
        width: 150,
        render: (value: LedgerRow['project']) =>
          value.code ? (
            <Space direction="vertical" size={0}>
              <span className="mono" style={{ fontSize: 12 }}>{value.code}</span>
              <span className="muted" style={{ fontSize: 11 }}>{value.name}</span>
            </Space>
          ) : (
            <span className="muted">不绑定项目</span>
          ),
      },
      {
        title: '设备 / 目标',
        dataIndex: 'device',
        width: 170,
        render: (value: LedgerRow['device']) =>
          value.ref ? (
            <Space direction="vertical" size={0}>
              <span className="mono" style={{ fontSize: 12 }}>{value.ref}</span>
              <span className="muted" style={{ fontSize: 11 }}>
                {[value.os_family, value.model].filter(Boolean).join(' · ') || '未登记型号'}
              </span>
            </Space>
          ) : (
            <Space direction="vertical" size={0}>
              <span className="mono" style={{ fontSize: 12 }}>{value.target ?? '未登记目标'}</span>
              <span className="muted" style={{ fontSize: 11 }}>{value.platform ?? '—'}</span>
            </Space>
          ),
      },
      {
        title: '设备影响',
        dataIndex: 'device_impact',
        width: 150,
        render: (value: LedgerRow['device_impact']) =>
          value.recorded ? <Tag color="gold">{value.summary}</Tag> : <Tag>未上报</Tag>,
      },
      {
        title: '当前状态',
        dataIndex: 'status',
        width: 130,
        render: (value: LedgerRow['status']) => (
          <Space direction="vertical" size={2}>
            <Tag color={value.label === '已保存证据' ? 'green' : value.label === '计划执行' ? 'default' : 'blue'}>
              {value.label}
            </Tag>
            <span className="muted" style={{ fontSize: 11 }}>原始状态 {value.code}</span>
          </Space>
        ),
      },
      {
        title: '产出数据',
        dataIndex: 'data_produced',
        width: 130,
        render: (value: LedgerRow['data_produced']) =>
          value.evidence_count ? (
            <Space direction="vertical" size={0}>
              <span>{value.evidence_count} 条证据</span>
              <span className="muted" style={{ fontSize: 11 }}>{value.data_types.join('、') || '未登记类别'}</span>
            </Space>
          ) : (
            <span className="muted">{value.result_present ? '仅结果，无证据入库' : '暂无产出'}</span>
          ),
      },
      {
        title: '留存缓存',
        dataIndex: 'retention',
        width: 200,
        render: (value: LedgerRow['retention']) => (
          <span className="muted" style={{ fontSize: 12 }}>{value.summary}</span>
        ),
      },
      {
        title: '授权依据',
        dataIndex: 'authorization',
        width: 190,
        render: (value: LedgerRow['authorization']) => (
          <Space direction="vertical" size={0}>
            <Tag color={value.basis === 'none' ? 'red' : 'green'}>
              {value.basis === 'device_consent' ? '设备逐项同意' : value.basis === 'project_authorization' ? '项目授权' : '无授权依据'}
            </Tag>
            <span className="muted" style={{ fontSize: 11 }}>{value.summary}</span>
          </Space>
        ),
      },
      {
        title: '',
        key: 'action',
        width: 80,
        render: (_: unknown, row: LedgerRow) => (
          <Button size="small" type="link" onClick={() => setSelected(row)}>
            全链路
          </Button>
        ),
      },
    ],
    [],
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="红方测试活动全链路台账"
        subtitle="每条活动：用了什么手段、涉及哪台设备、设备受到什么影响、现在到哪一步、产出了什么数据、留了什么缓存、依据哪条授权"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            重新读取
          </Button>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="六态严格分开，未发生的就显示未发生"
        description="计划执行 / 申请获批 / 已下发 / 已执行 / 已获得结果 / 已保存证据是六种不同状态：审批通过不等于已执行，已下发不等于已拿到数据，设备登记不等于在线。设备影响只有设备侧回传才算；没有证据入库就写“未保存缓存”。"
      />

      {error && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="活动台账读取失败"
          description={error}
          action={<Button size="small" onClick={() => void load()}>重试</Button>}
        />
      )}

      {summary && (
        <div className="stat-grid" style={{ marginBottom: 12 }}>
          <StatCard title="活动总数" value={ledger?.total ?? 0} icon={<ExperimentOutlined />} color="#2563eb" foot={`本页展示 ${rows.length} 条`} />
          <StatCard
            title="有授权依据"
            value={summary.with_authorization_basis}
            icon={<SafetyCertificateOutlined />}
            color="#16a34a"
            foot="项目授权或设备逐项同意"
          />
          <StatCard title="有证据入库" value={summary.with_evidence} icon={<CheckCircleOutlined />} color="#7c3aed" foot="evidence_records 真实行数" />
          <StatCard
            title="已保存证据阶段"
            value={summary.stage_counts?.['已保存证据'] ?? 0}
            icon={<AuditOutlined />}
            color="#0891b2"
            foot="六态中最靠后的一档"
          />
        </div>
      )}

      <Tabs
        items={[
          {
            key: 'ledger',
            label: '活动台账',
            children: (
              <div>
                <div className="filter-bar" style={{ marginBottom: 12 }}>
                  <Select
                    style={{ minWidth: 180 }}
                    value={source}
                    onChange={(value) => setSource(value)}
                    options={[
                      { value: '', label: '全部来源' },
                      { value: 'device_task', label: '设备合成样本任务' },
                      { value: 'project_task', label: '项目测试任务' },
                    ]}
                  />
                  <span className="filter-spacer" />
                  <span className="muted" style={{ fontSize: 12 }}>
                    共 {ledger?.total ?? 0} 条
                  </span>
                </div>
                {loading && !ledger ? (
                  <div style={{ padding: 40, textAlign: 'center' }}>
                    <Spin /> <span className="muted">正在聚合现有任务、设备、授权与证据…</span>
                  </div>
                ) : rows.length === 0 ? (
                  <Empty description="没有任何测试活动记录" />
                ) : (
                  <Table<LedgerRow>
                    className="matrix-table"
                    size="small"
                    rowKey="activity_id"
                    loading={loading}
                    dataSource={rows}
                    columns={columns as never}
                    scroll={{ x: 1500 }}
                    pagination={{ pageSize: 20, showSizeChanger: true }}
                  />
                )}
                {ledger?.dimension_gaps?.length ? (
                  <PanelCard title="已知口径缺口" hint="这些维度的数据现在可能为空，页面不会替你补">
                    <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.8 }}>
                      {ledger.dimension_gaps.map((gap) => (
                        <li key={gap}>{gap}</li>
                      ))}
                    </ul>
                  </PanelCard>
                ) : null}
              </div>
            ),
          },
          {
            key: 'approval',
            label: '预先授权自动批准',
            children: (
              <div>
                <Alert
                  type="warning"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="范围内自动批准，超范围/敏感数据/新对象必须人工审核"
                  description={policy?.precedence_note ?? '按策略规则评估：拒绝 > 人工审核 > 自动批准'}
                />
                {policyError && <Alert type="error" showIcon message="策略说明书读取失败" description={policyError} style={{ marginBottom: 12 }} />}

                <div className="two-col">
                  <PanelCard title="预演一次申请" hint="全部依据真实项目授权与设备同意记录">
                    <Form layout="vertical" onFinish={(values) => void runPreview(values)}>
                      <Form.Item label="项目编号（campaign_id 或内部 id）" name="project_id">
                        <Input placeholder="例如 PRJ-XXXXXXXX，留空表示没有项目授权" allowClear />
                      </Form.Item>
                      <Form.Item label="申请目标（逗号或空格分隔）" name="targets">
                        <Input placeholder="例如 127.0.0.1, demo.local" allowClear />
                      </Form.Item>
                      <Form.Item label="数据类别" name="data_categories">
                        <Select
                          mode="multiple"
                          allowClear
                          placeholder="选择要申请的数据类别"
                          options={[
                            { value: 'system_info', label: '系统基本信息（非敏感）' },
                            { value: 'synthetic_file', label: '合成文件样本（非敏感）' },
                            ...(policy?.sensitive_categories ?? []).map((item) => ({
                              value: item.key,
                              label: `${item.label}（敏感，必须人工审核）`,
                            })),
                          ]}
                        />
                      </Form.Item>
                      <Form.Item label="设备编号（可选）" name="device_ref">
                        <Input placeholder="例如 RT-XXXXXXXX" allowClear />
                      </Form.Item>
                      <Form.Item name="is_new_subject" valuePropName="checked">
                        <Checkbox>这是新测试对象（首次登记）</Checkbox>
                      </Form.Item>
                      <Button type="primary" htmlType="submit" loading={previewing}>
                        评估
                      </Button>
                    </Form>

                    {previewError && <Alert type="error" showIcon message="评估失败" description={previewError} style={{ marginTop: 12 }} />}

                    {preview && (
                      <div style={{ marginTop: 12 }}>
                        <Alert
                          type={preview.decision === 'AUTO_APPROVE' ? 'success' : preview.decision === 'DENY' ? 'error' : 'warning'}
                          showIcon
                          message={`${preview.decision_label} · ${preview.reason}`}
                          description={
                            <div style={{ lineHeight: 1.7 }}>
                              {preview.matched_rules.map((rule) => (
                                <div key={`${rule.rule}-${rule.reason}`}>
                                  <Tag>{rule.rule}</Tag>
                                  {rule.reason}
                                </div>
                              ))}
                              <div className="muted" style={{ marginTop: 6 }}>
                                {preview.write_path_note}
                              </div>
                            </div>
                          }
                        />
                        <Descriptions size="small" bordered column={2} style={{ marginTop: 10 }}>
                          <Descriptions.Item label="项目授权状态">{preview.evidence.authorization_status ?? '未登记'}</Descriptions.Item>
                          <Descriptions.Item label="授权到期">{preview.evidence.expires_at ?? '未登记'}</Descriptions.Item>
                          <Descriptions.Item label="授权目标">
                            {preview.evidence.authorized_targets.join('、') || '无'}
                          </Descriptions.Item>
                          <Descriptions.Item label="超出范围">
                            {preview.evidence.outside_targets.join('、') || '无'}
                          </Descriptions.Item>
                          <Descriptions.Item label="敏感类别" span={2}>
                            {preview.evidence.sensitive_categories.join('、') || '无'}
                          </Descriptions.Item>
                          <Descriptions.Item label="已撤销类别" span={2}>
                            {preview.evidence.revoked_scopes.join('、') || '无'}
                          </Descriptions.Item>
                        </Descriptions>
                      </div>
                    )}
                  </PanelCard>

                  <PanelCard title="策略规则" hint={policy?.policy_version ?? '读取中'}>
                    {policy ? (
                      <Table
                        size="small"
                        rowKey="id"
                        pagination={false}
                        dataSource={policy.rules}
                        columns={[
                          { title: '规则', dataIndex: 'id', width: 60 },
                          { title: '名称', dataIndex: 'name', width: 180 },
                          {
                            title: '决定',
                            dataIndex: 'decision',
                            width: 120,
                            render: (value: string) => (
                              <Tag color={value === 'AUTO_APPROVE' ? 'green' : value === 'DENY' ? 'red' : 'gold'}>
                                {value === 'AUTO_APPROVE' ? '自动批准' : value === 'DENY' ? '拒绝' : '人工审核'}
                              </Tag>
                            ),
                          },
                          { title: '说明', dataIndex: 'detail' },
                        ]}
                      />
                    ) : (
                      <Spin />
                    )}
                    {policy?.boundary?.length ? (
                      <div style={{ marginTop: 10 }}>
                        <Typography.Text strong>边界</Typography.Text>
                        <ul style={{ margin: '4px 0 0', paddingLeft: 18, lineHeight: 1.8 }}>
                          {policy.boundary.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </PanelCard>
                </div>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        width={820}
        title={selected ? `${selected.activity_id} · 全链路` : '活动详情'}
      >
        {selected && (
          <Space direction="vertical" size={14} style={{ width: '100%' }}>
            <Steps
              size="small"
              current={stageIndex(selected)}
              items={STAGES.map((label) => ({ title: label }))}
              style={{ marginBottom: 4 }}
            />
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="来源">{selected.source_label}</Descriptions.Item>
              <Descriptions.Item label="原始状态">{selected.status.code}</Descriptions.Item>
              <Descriptions.Item label="测试手段类别">{selected.technique_category}</Descriptions.Item>
              <Descriptions.Item label="项目">
                {selected.project.code ? `${selected.project.code} · ${selected.project.name}` : '不绑定项目'}
              </Descriptions.Item>
              <Descriptions.Item label="设备 / 目标">
                {selected.device.ref ?? selected.device.target ?? '未登记'}
              </Descriptions.Item>
              <Descriptions.Item label="设备状态 / 心跳">
                {selected.device.status ?? '—'} / {selected.device.last_heartbeat ?? '尚未收到心跳'}
              </Descriptions.Item>
              <Descriptions.Item label="设备影响" span={2}>
                <Tag color={selected.device_impact.recorded ? 'gold' : 'default'}>{selected.device_impact.summary}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="产出数据" span={2}>
                {selected.data_produced.evidence_count} 条证据
                {selected.data_produced.data_types.length ? ` · ${selected.data_produced.data_types.join('、')}` : ' · 未登记类别'}
              </Descriptions.Item>
              <Descriptions.Item label="留存缓存" span={2}>{selected.retention.summary}</Descriptions.Item>
              <Descriptions.Item label="授权依据" span={2}>{selected.authorization.summary}</Descriptions.Item>
            </Descriptions>

            {selected.authorization.active_scopes?.length ? (
              <div>
                <Typography.Text strong>设备生效授权项</Typography.Text>
                <div style={{ marginTop: 4 }}>
                  {selected.authorization.active_scopes.map((scope) => (
                    <Tag key={scope} color="green">{scope}</Tag>
                  ))}
                </div>
              </div>
            ) : null}

            {selected.authorization.history?.length ? (
              <div>
                <Typography.Text strong>授权变更历史（grant / revoke）</Typography.Text>
                <Table
                  style={{ marginTop: 6 }}
                  size="small"
                  rowKey={(row) => `${row.scope}-${row.action}-${row.at}`}
                  pagination={false}
                  dataSource={selected.authorization.history}
                  columns={[
                    { title: '范围', dataIndex: 'scope' },
                    {
                      title: '动作',
                      dataIndex: 'action',
                      render: (value: string) => <Tag color={value === 'grant' ? 'green' : 'red'}>{value}</Tag>,
                    },
                    { title: '操作者', dataIndex: 'actor' },
                    { title: '时间', dataIndex: 'at' },
                    { title: '原因', dataIndex: 'reason' },
                  ]}
                />
              </div>
            ) : null}

            {selected.missing_dimensions.length ? (
              <Alert
                type="warning"
                showIcon
                message="这一条还有缺口（不会用示例值补齐）"
                description={
                  <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.8 }}>
                    {selected.missing_dimensions.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                }
              />
            ) : null}

            {selected.timeline.length ? (
              <div>
                <Typography.Text strong>设备事件时间线</Typography.Text>
                <ul style={{ margin: '6px 0 0', paddingLeft: 18, lineHeight: 1.8 }}>
                  {selected.timeline.slice(-12).map((event, index) => (
                    <li key={`${event.event_type}-${index}`}>
                      <span className="mono" style={{ fontSize: 12 }}>{event.at ?? '—'}</span> · {event.event_type} · {event.message}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </Space>
        )}
      </Drawer>
    </div>
  )
}
