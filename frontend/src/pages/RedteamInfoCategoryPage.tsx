import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Descriptions, Space, Spin, Table, Tag, Typography } from 'antd'
import { ArrowLeftOutlined, AppstoreAddOutlined, ReloadOutlined } from '@ant-design/icons'
import { useNavigate, useParams } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import InfoCategoryTree from '../components/InfoCategoryTree'
import { errorMessage } from '../services/http'
import {
  CAPABILITY_STATUS_COLOR,
  RESULT_STATUS_COLOR,
  SENSITIVITY_COLOR,
  getInfoCapabilities,
  getInfoCategory,
  type InfoCategoryDetail,
  type InfoCategorySummary,
  type InfoRecord,
} from '../services/infoCapability'

export default function RedteamInfoCategoryPage() {
  const { key = '' } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState<InfoCategoryDetail | null>(null)
  const [categories, setCategories] = useState<InfoCategorySummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!key) return
    setLoading(true)
    try {
      const [detail, overview] = await Promise.all([getInfoCategory(key), getInfoCapabilities()])
      setData(detail)
      setCategories(overview.categories)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [key])

  useEffect(() => {
    void load()
  }, [load])

  const sample = data?.sample_structure

  return (
    <div className="page-wrap">
      <PageHeader
        title={data ? `${data.code} · ${data.name}` : '信息类别'}
        subtitle="这一类信息的统一结果结构、声明的数据来源与结果位。结构先定好，采集能力实现后同一位置直接显示真实记录。"
        extra={
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/redteam/info-capabilities')}>
              返回能力列表
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="类别详情加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        {data ? (
          <div className="info-layout">
            <InfoCategoryTree
              categories={categories}
              activeKey={data.key}
              onSelect={(next) => navigate(`/redteam/info-capabilities/${next}`)}
            />
            <div>
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 12 }}
              message={`当前状态：${data.capability_status_label} —— ${data.capability_reason}`}
              description={
                <span style={{ fontSize: 13 }}>
                  本页没有任何采集动作：不发起请求、不读取目标、不生成样例数据。结果位现在是 0 条，等采集能力实现并写入
                  <Typography.Text className="mono"> info_capability_records </Typography.Text>
                  后，这张表会直接显示真实记录。
                </span>
              }
            />

            <PanelCard title="类别档案" hint="状态与来源行数全部来自后端现场核对">
              <Descriptions column={3} size="small" bordered>
                <Descriptions.Item label="类别编号">
                  <span className="mono">{data.code}</span>
                </Descriptions.Item>
                <Descriptions.Item label="能力状态">
                  <Tag color={CAPABILITY_STATUS_COLOR[data.capability_status] ?? 'default'}>{data.capability_status_label}</Tag>
                </Descriptions.Item>
                <Descriptions.Item label="结果状态">
                  {data.result_status ? (
                    <Tag color={RESULT_STATUS_COLOR[data.result_status] ?? 'default'}>{data.result_status_label}</Tag>
                  ) : (
                    <Typography.Text type="secondary">无记录（0 条）</Typography.Text>
                  )}
                </Descriptions.Item>
                <Descriptions.Item label="用途" span={2}>
                  {data.purpose}
                </Descriptions.Item>
                <Descriptions.Item label="敏感度">
                  <Tag color={SENSITIVITY_COLOR[data.sensitivity] ?? 'default'}>{data.sensitivity_label}</Tag>
                  {data.high_sensitivity ? <Tag color="red">高敏类别</Tag> : null}
                </Descriptions.Item>
                <Descriptions.Item label="授权依据" span={3}>
                  {data.authorization}
                </Descriptions.Item>
                <Descriptions.Item label="留存口径" span={3}>
                  {data.retention}
                </Descriptions.Item>
                <Descriptions.Item label="真实记录" span={3}>
                  <Typography.Text strong>{data.records_total}</Typography.Text> 条（info_capability_records 实际行数）
                </Descriptions.Item>
              </Descriptions>
            </PanelCard>

            <PanelCard title="统一结果结构（字段）" hint={`共 ${data.field_count} 个字段位；不同类别字段不同，但管理字段一致`}>
              <Table
                rowKey="key"
                size="small"
                pagination={false}
                dataSource={data.fields}
                columns={[
                  { title: '字段', dataIndex: 'key', width: 180, render: (value: string) => <span className="mono">{value}</span> },
                  { title: '展示名称', dataIndex: 'label', width: 180 },
                  { title: '类型', dataIndex: 'type', width: 100 },
                  { title: '说明', dataIndex: 'note' },
                ]}
              />
            </PanelCard>

            <PanelCard title="声明的数据来源（现场核对）" hint="exists / rows 是数据库现场查询结果，不是文档声明">
              <Table
                rowKey="ref"
                size="small"
                pagination={false}
                dataSource={data.sources}
                locale={{ emptyText: '该类没有可用的数据来源表：只能等采集能力实现' }}
                columns={[
                  { title: '来源', dataIndex: 'ref', width: 200, render: (value: string) => <span className="mono">{value}</span> },
                  {
                    title: '是否存在',
                    dataIndex: 'exists',
                    width: 120,
                    render: (value: boolean) => (value ? <Tag color="green">存在</Tag> : <Tag>不存在</Tag>),
                  },
                  {
                    title: '实际行数',
                    dataIndex: 'rows',
                    width: 110,
                    render: (value: number | null) => (value === null ? '—' : value),
                  },
                  { title: '这个来源能说明什么', dataIndex: 'note' },
                ]}
              />
            </PanelCard>

            <PanelCard title="结果位（统一结构）" hint="列头就是未来真实记录的展示结构，采集器写库后这里直接出数据">
              <Table<InfoRecord>
                rowKey="record_ref"
                size="small"
                pagination={false}
                dataSource={data.records}
                locale={{
                  emptyText: `0 条：该类采集能力尚未实现（${data.capability_status_label}）`,
                }}
                columns={[
                  { title: '记录编号', dataIndex: 'record_ref', width: 150, render: (value: string) => <span className="mono">{value}</span> },
                  { title: '标题', dataIndex: 'title' },
                  {
                    title: '来源类型',
                    dataIndex: 'source_type_label',
                    width: 130,
                    render: (value: string, row) => <Tag color={row.source_type === 'REAL' ? 'green' : row.source_type === 'SAMPLE' ? 'blue' : 'gold'}>{value}</Tag>,
                  },
                  {
                    title: '获取状态',
                    dataIndex: 'status_label',
                    width: 110,
                    render: (value: string, row) => <Tag color={RESULT_STATUS_COLOR[row.status] ?? 'default'}>{value}</Tag>,
                  },
                  {
                    title: '敏感度',
                    dataIndex: 'sensitivity_label',
                    width: 90,
                    render: (value: string, row) => <Tag color={SENSITIVITY_COLOR[row.sensitivity] ?? 'default'}>{value}</Tag>,
                  },
                  { title: '证据编号', dataIndex: 'evidence_id', width: 150, render: (value: string | null) => value ?? '—' },
                  {
                    title: '是否保存',
                    dataIndex: 'is_stored',
                    width: 90,
                    render: (value: boolean) => (value ? <Tag color="green">已保存</Tag> : <Tag>未保存</Tag>),
                  },
                  { title: '审核', dataIndex: 'review_status_label', width: 110 },
                ]}
              />
            </PanelCard>

            <PanelCard title="结构示例" hint="只有字段位、没有任何数据：用于确认「采集能力实现后长什么样」">
              <Space size={[6, 6]} wrap style={{ marginBottom: 8 }}>
                <Tag color="blue">结构示例</Tag>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {sample?.note}
                </Typography.Text>
              </Space>
              <Descriptions column={3} size="small" bordered>
                <Descriptions.Item label="记录编号">
                  <Typography.Text type="secondary">（写入后生成）</Typography.Text>
                </Descriptions.Item>
                <Descriptions.Item label="类别">{sample?.category_label}</Descriptions.Item>
                <Descriptions.Item label="标题">
                  <Typography.Text type="secondary">（写入后显示）</Typography.Text>
                </Descriptions.Item>
                {data.fields.map((field) => (
                  <Descriptions.Item key={field.key} label={field.label}>
                    <Typography.Text type="secondary">（{field.type}）</Typography.Text>
                  </Descriptions.Item>
                ))}
              </Descriptions>
              <div style={{ marginTop: 12 }}>
                <Typography.Text strong style={{ fontSize: 13 }}>
                  每条记录都必须带的管理字段
                </Typography.Text>
                <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
                  {(sample?.management_fields ?? []).map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </PanelCard>

            <PanelCard title="缺口与下一步" hint="不把「有界面」当成「有能力」">
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
                {data.blockers.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
              <Typography.Paragraph style={{ marginTop: 8, marginBottom: 0, fontSize: 13 }}>
                <Typography.Text strong>下一步：</Typography.Text>
                {data.next_step}
              </Typography.Paragraph>
            </PanelCard>

            {data.platform_profiles && data.platform_profiles.length > 0 && (
              <PanelCard title="跨平台软件档案（这一类信息的子区域）" hint="Android / iOS / Windows 共用一套字段，不建三套模块">
                <Table
                  rowKey="platform"
                  size="small"
                  pagination={false}
                  dataSource={data.platform_profiles}
                  columns={[
                    { title: '平台', dataIndex: 'platform', width: 110, render: (value: string) => <Tag color="blue">{value}</Tag> },
                    {
                      title: '文件类型',
                      dataIndex: 'package_types',
                      width: 200,
                      render: (values: string[]) => (
                        <Space size={4} wrap>
                          {values.map((value) => (
                            <Tag key={value} className="mono">{value}</Tag>
                          ))}
                        </Space>
                      ),
                    },
                    {
                      title: '平台专属字段',
                      dataIndex: 'fields',
                      render: (fields: { key: string; label: string }[]) => (
                        <Space size={[4, 4]} wrap>
                          {fields.map((field) => (
                            <Tag key={field.key}>{field.label}</Tag>
                          ))}
                        </Space>
                      ),
                    },
                    {
                      title: '构建状态',
                      dataIndex: 'status_label',
                      width: 100,
                      render: (value: string) => <Tag color="gold">{value}</Tag>,
                    },
                  ]}
                />
                <Button
                  style={{ marginTop: 10 }}
                  icon={<AppstoreAddOutlined />}
                  onClick={() => navigate('/redteam/software-library')}
                >
                  打开跨平台软件档案
                </Button>
              </PanelCard>
            )}
            </div>
          </div>
        ) : null}
      </Spin>
    </div>
  )
}
