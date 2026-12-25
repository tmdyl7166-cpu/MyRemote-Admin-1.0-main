import { Alert, Button, Col, Row, Space, Table, Tag, Typography } from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import ConsentPreview, { CONSENT_STATE_META, ConsentStateTable, type ConsentState } from '../components/ConsentPreview'
import { CONSENT_PREVIEW_ITEMS } from '../config/carrier'

/** HTML 测试载体：测试机打开链接后看到的页面与授权弹窗（效果预览，链接未发布） */
export default function CarrierHtmlPreviewPage() {
  const navigate = useNavigate()
  const requested = CONSENT_PREVIEW_ITEMS.filter((item) => item.requested).length
  const ready = CONSENT_PREVIEW_ITEMS.filter((item) => item.state === 'TEST_READY').length

  return (
    <div className="page-wrap">
      <PageHeader
        title="HTML 载体预览"
        subtitle="测试机打开 HTML 测试链接后看到的授权说明页。本页只预览页面结构与授权状态区分方式，链接未发布、没有任何真实测试数据。"
        extra={
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/app-factory')}>
            返回载体中心
          </Button>
        }
      />

      <PreviewOnlyBanner
        title="这是页面效果预览，不是已发布的载体"
        gaps={[
          '没有载体发布服务：页面没有真实 URL、没有二维码、没有过期与撤销接口',
          '页面里的测试编号、项目名都是占位文本，不会写入任何数据库',
          '授权条目的状态是结构示例，用于说明六种状态如何区分，不代表任何人的真实授权',
        ]}
      >
        HTML 是最先需要做出效果预览的入口：先把「一次性确认」和「系统权限逐项授予」分开显示，
        以后接入真实载体时不需要重新设计页面。
      </PreviewOnlyBanner>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={14}>
          <PanelCard title="测试机侧页面" hint="一次性确认按钮当前不可用：没有真实载体">
            <ConsentPreview testRef="" projectName="" items={CONSENT_PREVIEW_ITEMS} />
          </PanelCard>
        </Col>
        <Col xs={24} xl={10}>
          <PanelCard title="这一页要表达的三件事" hint="授权口径先说清楚，页面才不会骗人">
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 2 }}>
              <li>
                <b>一次确认 ≠ 全部放行</b>：确认只代表「本次测试范围已确认」，系统相册/通讯录/文件权限还要在设备上单独授予。
              </li>
              <li>
                <b>申请 ≠ 已确认</b>：页面逐项显示未选择 / 已选择 / 用户已确认 / 系统权限待处理 / 系统权限拒绝 / 测试可用。
              </li>
              <li>
                <b>可撤销</b>：撤销动作会写回红方活动台账，并让该载体链接失效。
              </li>
            </ul>
            <div style={{ marginTop: 12 }}>
              <Space size={[6, 6]} wrap>
                <Tag color="blue">本次申请 {requested} 类</Tag>
                <Tag color="green">条件已具备 {ready} 类</Tag>
                <Tag>其余为未选择 / 待处理</Tag>
              </Space>
            </div>
          </PanelCard>

          <PanelCard title="授权状态口径" hint="六种状态，逐项可追溯">
            <Table
              rowKey="state"
              size="small"
              pagination={false}
              dataSource={(Object.keys(CONSENT_STATE_META) as ConsentState[]).map((state) => ({
                state,
                ...CONSENT_STATE_META[state],
              }))}
              columns={[
                {
                  title: '状态',
                  dataIndex: 'label',
                  width: 140,
                  render: (label: string, row: { color: string }) => <Tag color={row.color}>{label}</Tag>,
                },
                { title: '含义', dataIndex: 'meaning' },
              ]}
            />
          </PanelCard>
        </Col>
      </Row>

      <PanelCard title="逐项授权结果" hint="与预览弹窗同源：同一份数据渲染，避免两处口径不一致">
        <ConsentStateTable items={CONSENT_PREVIEW_ITEMS} />
        <Alert
          type="info"
          showIcon
          style={{ marginTop: 12 }}
          message="状态是结构示例"
          description={
            <Typography.Text style={{ fontSize: 13 }}>
              这些条目用于说明「同一页面上不同信息类别可以处于不同授权状态」。
              真实载体生成后，状态由 <span className="mono">carrier_consents</span> 与设备权限回传决定，前端不再写死。
            </Typography.Text>
          }
        />
      </PanelCard>

      <PanelCard title="后续真正实现时需要补的页面能力" hint="现在只有效果，没有链路">
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 2 }}>
          <li>载体发布：生成短链与二维码、设置有效期、支持撤销（对应 carrier 表 + 发布服务）</li>
          <li>访问记录：谁在什么时间用什么设备打开（carrier_visits）</li>
          <li>授权确认：逐项确认、拒绝、部分授权与撤销（carrier_consents）</li>
          <li>系统权限：设备侧原生权限结果回传（device_permissions）</li>
          <li>测试会话：开始/结束时间、返回结果与红蓝编号关联（test_sessions）</li>
        </ul>
      </PanelCard>
    </div>
  )
}
