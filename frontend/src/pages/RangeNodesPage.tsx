import { Alert, Button, Table, Tag, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'

const FIELDS: { field: string; why: string }[] = [
  { field: 'node_ref / node_name', why: '节点唯一编号与人类可读名称，用于任务分配与追溯' },
  { field: 'node_version', why: '执行器版本；版本不一致时结果格式可能不同，必须能核对' },
  { field: 'online_status / last_heartbeat', why: '在线与否、最后一次心跳；离线节点不能接任务' },
  { field: 'capabilities', why: '节点实际具备的能力（采集 / 配置检查 / 日志回传），能力不足要直接拒单' },
  { field: 'resources', why: 'CPU / 内存 / 并发上限，避免一个节点被塞满导致任务超时被当成失败' },
  { field: 'current_tasks', why: '正在执行的任务编号，用于避免重复派发' },
  { field: 'logs_path', why: '节点日志位置，失败时能拿到节点侧证据而不是只看控制中心' },
  { field: 'update_status', why: '升级/回滚状态；升级中的节点应暂停接单' },
]

/** 执行节点管理：能力未落地，页面如实说明设计字段与当前状态。 */
export default function RangeNodesPage() {
  const navigate = useNavigate()
  return (
    <div className="page-wrap">
      <PageHeader
        title="执行节点管理"
        subtitle="控制中心只做管理与编排；实际测试由独立执行节点承担，Codespaces 重启或休眠不影响靶场与历史数据。"
        extra={<Button onClick={() => navigate('/range')}>返回靶场总览</Button>}
      />

      <NotConnected title="执行节点机制尚未实现（真实状态：0 个节点）">
        数据库里没有 <span className="mono">range_nodes</span> 表，后端没有节点注册/心跳/派发/回传接口，也没有节点侧执行器。
        因此这一页不列出任何「在线节点」「节点任务」，也不做假的资源图。当前所有任务（若有）都只能在控制中心进程内执行。
      </NotConnected>

      <PanelCard title="节点登记必须包含的字段" hint="RANGE-04 的实现清单：少任何一项都会导致「任务发出去了但不知道谁在跑」">
        <Table
          size="small"
          rowKey="field"
          pagination={false}
          dataSource={FIELDS}
          columns={[
            { title: '字段', dataIndex: 'field', width: 260, render: (v) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            { title: '为什么必须有', dataIndex: 'why' },
          ]}
        />
      </PanelCard>

      <PanelCard title="当前实际执行位置" hint="不是设计愿景，是现在的真实情况">
        <Table
          size="small"
          rowKey="item"
          pagination={false}
          dataSource={[
            { item: '控制中心（本机 uvicorn）', state: '在跑', detail: 'FastAPI 处理接口；靶场连通检查就在这里同步执行' },
            { item: '独立执行节点', state: '不存在', detail: '无表、无接口、无进程' },
            { item: '任务派发通道', state: '不存在', detail: '没有队列、没有领取协议、没有回传校验' },
            { item: '节点日志回传', state: '不存在', detail: '没有日志通道，失败原因只能来自控制中心侧异常' },
          ]}
          columns={[
            { title: '对象', dataIndex: 'item' },
            { title: '状态', dataIndex: 'state', width: 120, render: (v: string) => <Tag color={v === '在跑' ? 'green' : 'default'}>{v}</Tag> },
            { title: '说明', dataIndex: 'detail' },
          ]}
        />
        <Typography.Text className="muted" style={{ fontSize: 12 }}>
          说明：连通检查是控制中心发起的真实网络请求（DNS/TCP/TLS/HTTP），它不是「节点执行」，两者不要混称。
        </Typography.Text>
      </PanelCard>

      {/*
        说明：这里不接 /range/* 之外的数据；节点表不存在，所以也没有列表请求。
      */}
      <Alert
        type="info"
        showIcon
        message="下一步（RANGE-04）"
        description="建 range_nodes 表 + 注册/心跳/派发/回传四个接口 + 节点侧最小执行器（只做连通检查与授权采集），验收标准是：控制中心能把一次检查派给指定节点，并收到该节点真实回传的状态与结果。"
      />
    </div>
  )
}
