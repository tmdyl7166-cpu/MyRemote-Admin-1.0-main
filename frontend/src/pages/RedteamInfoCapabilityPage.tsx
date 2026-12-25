import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Col, Row, Space, Spin, Table, Tag, Typography } from 'antd'
import {
  ApartmentOutlined,
  AppstoreOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { errorMessage } from '../services/http'
import {
  CAPABILITY_STATUS_COLOR,
  RESULT_STATUS_COLOR,
  SENSITIVITY_COLOR,
  getInfoCapabilities,
  type InfoCategorySummary,
  type InfoOverview,
} from '../services/infoCapability'

export default function RedteamInfoCapabilityPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<InfoOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setData(await getInfoCapabilities())
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const reserved = data?.by_capability_status?.RESERVED ?? 0
  const notDeveloped = data?.by_capability_status?.NOT_DEVELOPED ?? 0

  const columns = [
    {
      title: '信息类别',
      dataIndex: 'name',
      width: 210,
      render: (_: unknown, row: InfoCategorySummary) => (
        <Space direction="vertical" size={0}>
          <Space size={6}>
            <Typography.Text className="mono">{row.code}</Typography.Text>
            <Typography.Link onClick={() => navigate(`/redteam/info-capabilities/${row.key}`)}>{row.name}</Typography.Link>
            {row.high_sensitivity ? <Tag color="red">高敏</Tag> : null}
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.purpose}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '包含字段',
      dataIndex: 'fields',
      width: 260,
      render: (_: unknown, row: InfoCategorySummary) => (
        <Space size={[4, 4]} wrap>
          {row.fields.slice(0, 4).map((field) => (
            <Tag key={field.key}>{field.label}</Tag>
          ))}
          {row.field_count > 4 ? <Tag>+{row.field_count - 4}</Tag> : null}
        </Space>
      ),
    },
    {
      title: '能力状态',
      dataIndex: 'capability_status',
      width: 130,
      render: (_: unknown, row: InfoCategorySummary) => (
        <Space direction="vertical" size={0}>
          <Tag color={CAPABILITY_STATUS_COLOR[row.capability_status] ?? 'default'}>{row.capability_status_label}</Tag>
          <Typography.Text type="secondary" style={{ fontSize: 11 }}>
            {row.capability_reason}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '结果状态',
      dataIndex: 'result_status',
      width: 110,
      render: (_: unknown, row: InfoCategorySummary) =>
        row.result_status ? (
          <Tag color={RESULT_STATUS_COLOR[row.result_status] ?? 'default'}>{row.result_status_label}</Tag>
        ) : (
          <Typography.Text type="secondary">无记录</Typography.Text>
        ),
    },
    {
      title: '真实记录',
      dataIndex: 'records_total',
      width: 90,
      render: (value: number) => <Typography.Text strong>{value}</Typography.Text>,
    },
    {
      title: '声明的数据来源（现场核对）',
      dataIndex: 'sources',
      width: 280,
      render: (_: unknown, row: InfoCategorySummary) =>
        row.sources.length ? (
          <Space direction="vertical" size={2}>
            {row.sources.map((source) => (
              <Space key={source.ref} size={6}>
                <Typography.Text className="mono" style={{ fontSize: 12 }}>
                  {source.ref}
                </Typography.Text>
                {source.exists ? (
                  <Tag color="green">存在 · {source.rows ?? 0} 行</Tag>
                ) : (
                  <Tag color="default">不存在</Tag>
                )}
              </Space>
            ))}
          </Space>
        ) : (
          <Typography.Text type="secondary">无可用来源表</Typography.Text>
        ),
    },
    {
      title: '敏感度',
      dataIndex: 'sensitivity',
      width: 90,
      render: (_: unknown, row: InfoCategorySummary) => (
        <Tag color={SENSITIVITY_COLOR[row.sensitivity] ?? 'default'}>{row.sensitivity_label}</Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 110,
      render: (_: unknown, row: InfoCategorySummary) => (
        <Button size="small" onClick={() => navigate(`/redteam/info-capabilities/${row.key}`)}>
          字段结构
        </Button>
      ),
    },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="信息获取能力"
        subtitle="红方在授权测试环境中理论上具备哪些信息识别、采集、提取和整理能力。本模块只展示能力规划与结果结构：不部署、不运行、不真实收集任何内容。"
        extra={
          <Space>
            <Button icon={<AppstoreOutlined />} onClick={() => navigate('/redteam/software-library')}>
              跨平台软件档案
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="信息获取能力加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        <div className="stat-grid">
          <StatCard title="信息类别" value={data?.categories_total ?? 0} icon={<AppstoreOutlined />} color="#2563eb" foot="12 类共用统一结果结构" />
          <StatCard title="字段位合计" value={data?.fields_total ?? 0} icon={<ApartmentOutlined />} color="#7c3aed" foot="每类自己的字段，按类别展示" />
          <StatCard title="已预留" value={reserved} icon={<DatabaseOutlined />} color="#0891b2" foot="结构就位、数据来源未接入" />
          <StatCard title="未开发" value={notDeveloped} icon={<ExperimentOutlined />} color="#64748b" foot="只有界面规划，没有数据结构" />
          <StatCard title="真实结果记录" value={data?.records_total ?? 0} icon={<SafetyCertificateOutlined />} color="#16a34a" foot="info_capability_records 实际行数" />
        </div>

        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="这一页现在不可能有数据，这是设计如此"
          description={
            <span style={{ fontSize: 13 }}>
              {data?.note ?? '本页只展示能力规划与结构。'}
              采集能力实现后，只要把结果写进 <Typography.Text className="mono">info_capability_records</Typography.Text>
              ，这一页和每类的详情页会直接显示真实记录（状态、证据、留存、审核），不需要重新设计页面。
            </span>
          }
        />

        <PanelCard title="九态状态口径" hint="能力级 4 态 + 结果级 5 态；页面上的每个状态都来自后端现场推导，不是文案写死">
          <Table
            rowKey="code"
            size="small"
            pagination={false}
            dataSource={data?.taxonomy ?? []}
            columns={[
              {
                title: '状态',
                dataIndex: 'label',
                width: 130,
                render: (label: string, row: { code: string; level: string }) => (
                  <Tag color={row.level === 'capability' ? CAPABILITY_STATUS_COLOR[row.code] ?? 'default' : RESULT_STATUS_COLOR[row.code] ?? 'default'}>
                    {label}
                  </Tag>
                ),
              },
              {
                title: '层级',
                dataIndex: 'level',
                width: 110,
                render: (level: string) => (level === 'capability' ? '能力级' : '结果级'),
              },
              { title: '含义', dataIndex: 'meaning' },
            ]}
          />
        </PanelCard>

        <PanelCard title="12 类信息能力" hint="点击类别名或「字段结构」查看该类统一字段、数据来源探测与结果位">
          <Table
            rowKey="key"
            size="small"
            loading={loading}
            dataSource={data?.categories ?? []}
            columns={columns}
            pagination={false}
            scroll={{ x: 1400 }}
          />
        </PanelCard>

        <Row gutter={12}>
          <Col span={12}>
            <PanelCard title="高敏类别的处理规则" hint="联系人 / 账号与身份 / 密钥与凭据">
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
                <li>只允许合成样本（SAMPLE）或脱敏信息（REDACTED）用于展示与验证</li>
                <li>真实采集必须发生在明确授权的测试环境内，并写入授权依据与审批单号</li>
                <li>凭据类只记字段名与掩码，禁止保存、导出、复用任何真实密钥</li>
                <li>留存需管理员审核（允许留存 / 拒绝留存），并写明保存位置与期限</li>
              </ul>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                当前高敏类别共 {data?.high_sensitivity_total ?? 0} 类，全部处于「未开发」或「已预留」，没有任何真实数据。
              </Typography.Text>
            </PanelCard>
          </Col>
          <Col span={12}>
            <PanelCard title="数据来源口径" hint="真实 / 合成样本 / 脱敏，三者不能混为一谈">
              <Space size={[6, 6]} wrap style={{ marginBottom: 8 }}>
                {(data?.source_types ?? []).map((item) => (
                  <Tag key={item.code} color={item.code === 'REAL' ? 'green' : item.code === 'SAMPLE' ? 'blue' : 'gold'}>
                    {item.code} · {item.label}
                  </Tag>
                ))}
              </Space>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
                <li>REAL：有真实请求与响应作为证据，才能写成「实际获取」</li>
                <li>SAMPLE：合成样本，只能证明流程通，不能当目标真实信息</li>
                <li>REDACTED：脱敏数据，必须标注脱敏规则与来源</li>
              </ul>
            </PanelCard>
          </Col>
        </Row>
      </Spin>
    </div>
  )
}
