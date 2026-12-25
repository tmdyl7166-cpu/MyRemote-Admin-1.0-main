import { Alert, Button, Col, Row, Space, Table, Tag, Typography } from 'antd'
import { ArrowLeftOutlined, PlusOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import FieldMatrix from '../components/FieldMatrix'
import { CARRIER_GAPS, CARRIER_RECORD_COLUMNS, CARRIER_STATUS_GROUPS, CARRIER_TYPES } from '../config/carrier'

/**
 * 载体记录：每个载体一份独立档案。
 * 四组状态（载体 / 链接 / 授权 / 测试会话）分开设计，避免「文件已生成」被读成「测试已完成」。
 */
export default function CarrierRecordsPage() {
  const navigate = useNavigate()

  return (
    <div className="page-wrap">
      <PageHeader
        title="载体记录"
        subtitle="每个测试载体一份独立档案：编号、任务、类型、平台、文件与哈希、公共链接、能力与授权清单、有效期与测试状态。当前没有任何真实载体。"
        extra={
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/app-factory')}>
              返回载体中心
            </Button>
            <Button type="primary" icon={<PlusOutlined />} disabled>
              新建载体（接口未实现）
            </Button>
          </Space>
        }
      />

      <PreviewOnlyBanner title="载体表还没建，这里只有记录结构" gaps={CARRIER_GAPS}>
        下面第一张表是「未来每条载体记录会长什么样」，不是"暂无数据"的列表；第二张表列出四组互相独立的状态，
        以后接真实构建与发布时，四组状态分别写入不同业务对象。
      </PreviewOnlyBanner>

      <PanelCard title="载体记录结构" hint="未来 GET /api/v1/carriers 的响应字段">
        <FieldMatrix columns={CARRIER_RECORD_COLUMNS} emptyReason="0 条：carriers 表未建、构建服务未实现" />
      </PanelCard>

      <PanelCard title="四组状态分开设计" hint="文件、链接、授权、测试会话互不代替">
        <Row gutter={[12, 12]}>
          {CARRIER_STATUS_GROUPS.map((group) => (
            <Col xs={24} md={12} xl={6} key={group.key}>
              <div className="artifact-card">
                <div className="artifact-card-head">
                  <Typography.Text strong>{group.label}</Typography.Text>
                  <Tag color="default">当前无记录</Tag>
                </div>
                <Space size={[4, 4]} wrap>
                  {group.states.map((state) => (
                    <Tag key={state}>{state}</Tag>
                  ))}
                </Space>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {group.note}
                </Typography.Text>
              </div>
            </Col>
          ))}
        </Row>
      </PanelCard>

      <PanelCard title="四种载体的字段差异" hint="同一张档案表 + 平台专属字段，不建三套软件管理模块">
        <Table
          rowKey="key"
          size="small"
          pagination={false}
          dataSource={CARRIER_TYPES}
          columns={[
            { title: '载体类型', dataIndex: 'label', width: 180 },
            { title: '平台', dataIndex: 'platform', width: 110, render: (v: string) => <Tag>{v}</Tag> },
            {
              title: '文件类型',
              dataIndex: 'extensions',
              width: 180,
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
              title: '当前状态',
              dataIndex: 'buildStatusLabel',
              width: 130,
              render: (v: string) => <Tag color={v.includes('预览') ? 'blue' : 'default'}>{v}</Tag>,
            },
          ]}
        />
      </PanelCard>

      <Alert
        type="info"
        showIcon
        message="载体与任务、证据、报告的关系"
        description={
          <span style={{ fontSize: 13 }}>
            一次测试 = 一个测试编号 → 一个载体（可选）+ 若干任务 → 每个任务产生证据 → 每次测试生成独立报告。
            载体只回答「测试机打开了什么」，不代替任务、证据与报告；这些对象仍然走 01 控制中心与 05 靶场的既有体系。
          </span>
        }
      />
    </div>
  )
}
