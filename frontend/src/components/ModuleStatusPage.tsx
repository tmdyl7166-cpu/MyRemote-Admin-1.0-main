import { Alert, Button, Space, Tag } from 'antd'
import { ApiOutlined, ClockCircleOutlined, ReloadOutlined } from '@ant-design/icons'
import PageHeader from './PageHeader'
import PanelCard from './PanelCard'
import { useBackend } from '../contexts/BackendContext'

interface ModuleStatusPageProps {
  title: string
  subtitle: string
  /** 规划中的页面功能（仅布局与字段设计，未接入后端） */
  plannedFeatures: string[]
  /** 该模块缺失的后端 API 清单（供 Phase 1.4+ 使用） */
  apiGaps: string[]
  /** 当前阶段说明 */
  note?: string
}

/**
 * 尚未接入后端业务的页面统一状态组件。
 * 原则：保留页面与导航，明确显示“尚未接入”，不展示虚构数据，不提供假写入入口。
 */
export default function ModuleStatusPage({ title, subtitle, plannedFeatures, apiGaps, note }: ModuleStatusPageProps) {
  const { state: backend, refresh, checking } = useBackend()

  return (
    <div className="page-wrap">
      <PageHeader
        title={title}
        subtitle={subtitle}
        extra={
          <Button icon={<ReloadOutlined />} loading={checking} onClick={() => void refresh()}>
            刷新后端状态
          </Button>
        }
      />
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 16 }}
        message="该业务中心尚未接入后端 API"
        description={
          note ??
          '当前页面仅保留模块定位与后续字段设计。后端尚未提供对应模型、接口与业务逻辑，因此不展示任何演示记录、测试结果、漏洞、防御拦截、余额或报告，也不提供会产生“已保存”错觉的操作入口。'
        }
      />
      <Space wrap style={{ marginBottom: 16 }}>
        <Tag icon={<ClockCircleOutlined />} color="gold">尚未接入</Tag>
        <Tag icon={<ApiOutlined />} color={backend.connected ? 'success' : 'default'}>
          后端 API：{backend.connected ? '已连接（本模块接口未实现）' : '未连接'}
        </Tag>
      </Space>

      <div className="two-col">
        <PanelCard title="规划功能（仅字段与布局设计）" hint={<Tag>后续开发</Tag>}>
          <ol style={{ paddingLeft: 20, margin: 0, fontSize: 13, lineHeight: 2 }}>
            {plannedFeatures.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
          <div className="muted" style={{ marginTop: 12 }}>
            以上操作在对应后端 API 完成前全部不可用，不产生真实业务结果。
          </div>
        </PanelCard>
        <PanelCard title="后端 API 缺口清单" hint={<Tag>供 Phase 1.4 / 1.5 / 1.6 使用</Tag>}>
          <ul style={{ paddingLeft: 20, margin: 0, fontSize: 13, lineHeight: 2 }}>
            {apiGaps.map((item) => (
              <li key={item}><span className="mono" style={{ fontSize: 12 }}>{item}</span></li>
            ))}
          </ul>
        </PanelCard>
      </div>
    </div>
  )
}
