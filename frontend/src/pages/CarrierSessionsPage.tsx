import { Alert, Button, Space, Tag, Typography } from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import FieldMatrix from '../components/FieldMatrix'
import SessionTimeline from '../components/SessionTimeline'
import { SESSION_COLUMNS, SESSION_STAGES } from '../config/carrier'

/** 测试会话监控：访问 → 授权 → 系统权限 → 执行 → 回传。缺数据只能写「未回传」。 */
export default function CarrierSessionsPage() {
  const navigate = useNavigate()

  return (
    <div className="page-wrap">
      <PageHeader
        title="测试会话监控"
        subtitle="一次测试从「测试机打开载体」到「结果回传」的全过程。访问时间、授权确认时间、系统权限状态、测试开始/结束时间分别记录，不合并成一句话。"
        extra={
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/app-factory')}>
            返回载体中心
          </Button>
        }
      />

      <PreviewOnlyBanner
        title="会话表与回传通道都还没有，这一页只能说明将来怎么记"
        gaps={[
          '没有 test_sessions / carrier_visits 表，也没有设备侧回传接口',
          '没有执行节点与任务调度，测试开始/结束时间无法产生',
          '蓝方事件编号恒为空：蓝方事件表未建',
        ]}
      >
        页面把「访问过」「确认了授权」「拿到了系统权限」「真正开始执行」「结果回传」拆成五个环节，
        每个环节都必须有回传数据才显示时间与结果。
      </PreviewOnlyBanner>

      <PanelCard title="会话时间线" hint="每个环节的判定依据都写在下面">
        <SessionTimeline stages={SESSION_STAGES} />
      </PanelCard>

      <PanelCard title="会话记录字段" hint="未来 GET /api/v1/test-sessions 的响应字段">
        <FieldMatrix columns={SESSION_COLUMNS} emptyReason="0 条：test_sessions 表未建、无回传通道" />
      </PanelCard>

      <Alert
        type="warning"
        showIcon
        message="不能用页面打开时间冒充执行时间"
        description={
          <div style={{ fontSize: 13 }}>
            <div>「测试机打开了链接」不等于「测试已经执行」；「用户点了确认」不等于「系统权限已授予」。</div>
            <div style={{ marginTop: 6 }}>
              因此本页要求：<Tag color="blue">访问时间</Tag>、<Tag color="cyan">授权确认时间</Tag>、
              <Tag color="gold">系统权限状态</Tag>、<Tag color="purple">测试开始/结束时间</Tag>、
              <Tag color="green">实际返回结果</Tag> 五个字段各自独立，缺一个就写「未回传」。
            </div>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              这些字段的写入口在设备代理与执行节点，不在前端。
            </Typography.Text>
          </div>
        }
      />

      <PanelCard title="红蓝关联" hint="同一测试编号下两侧对照">
        <Space direction="vertical" size={6} style={{ width: '100%', fontSize: 13 }}>
          <div>红方：活动编号来自 <span className="mono">/api/v1/redteam/activity-ledger</span>（真实存在，5 条活动）</div>
          <div>蓝方：事件编号来自 <span className="mono">defense_events</span>（表未建，恒为 null）</div>
          <div>结论：一侧缺失时只能写「不可判定」，不能写「未检测」或「未执行」</div>
          <Button size="small" onClick={() => navigate('/blueteam/correlation')}>
            查看红蓝效果对照页
          </Button>
        </Space>
      </PanelCard>
    </div>
  )
}
