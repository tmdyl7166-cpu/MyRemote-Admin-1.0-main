import { Space, Table, Tag, Typography } from 'antd'

export type ConsentState =
  | 'NOT_SELECTED'
  | 'SELECTED'
  | 'USER_CONFIRMED'
  | 'SYSTEM_PENDING'
  | 'SYSTEM_DENIED'
  | 'TEST_READY'

export const CONSENT_STATE_META: Record<ConsentState, { label: string; color: string; meaning: string }> = {
  NOT_SELECTED: { label: '未选择', color: 'default', meaning: '不在本次授权范围' },
  SELECTED: { label: '已选择', color: 'blue', meaning: '已列入授权申请' },
  USER_CONFIRMED: { label: '用户已确认', color: 'cyan', meaning: '测试人员确认了范围' },
  SYSTEM_PENDING: { label: '系统权限待处理', color: 'gold', meaning: '尚需平台原生授权' },
  SYSTEM_DENIED: { label: '系统权限拒绝', color: 'red', meaning: '平台不允许访问' },
  TEST_READY: { label: '测试可用', color: 'green', meaning: '实际访问条件已具备' },
}

export interface ConsentItem {
  code: string
  label: string
  subtype: string
  state: ConsentState
  /** 本项目是否已申请该项（申请 ≠ 已确认） */
  requested: boolean
}

interface ConsentPreviewProps {
  testRef: string
  projectName: string
  items: ConsentItem[]
}

/**
 * HTML 测试载体打开后的授权页面预览。
 * 一次性确认只代表"范围已确认"，不代表操作系统/平台权限已开放；
 * 每个信息类别单独显示六种授权状态，逐项可追溯。
 */
export default function ConsentPreview({ testRef, projectName, items }: ConsentPreviewProps) {
  const confirmed = items.filter((item) => item.state === 'USER_CONFIRMED' || item.state === 'TEST_READY').length
  return (
    <div className="consent-frame">
      <div className="consent-chrome">
        <span className="consent-dot red" />
        <span className="consent-dot amber" />
        <span className="consent-dot green" />
        <span className="mono consent-url">http://test-carrier.local/c/{testRef || '（载体编号生成后填入）'}</span>
        <Tag color="gold" style={{ marginLeft: 'auto' }}>结构预览 · 未发布</Tag>
      </div>
      <div className="consent-body">
        <div className="consent-brand">
          <span className="consent-brand-mark">ART</span>
          <div>
            <div className="consent-title">授权测试说明</div>
            <div className="consent-sub">MyRemote-Admin 安全测试与攻防管理系统</div>
          </div>
        </div>

        <div className="consent-kv">
          <div>
            <span>测试编号</span>
            <b className="mono">{testRef || '（生成载体时写入）'}</b>
          </div>
          <div>
            <span>测试项目</span>
            <b>{projectName || '（选择测试目标后带入）'}</b>
          </div>
          <div>
            <span>测试目的</span>
            <b>在授权范围内验证指定信息类别的识别与防护效果</b>
          </div>
          <div>
            <span>有效时间</span>
            <b>（创建载体时设置）</b>
          </div>
        </div>

        <div className="consent-section-title">本次申请查看的信息类别</div>
        <ul className="consent-list">
          {items.map((item) => {
            const meta = CONSENT_STATE_META[item.state]
            return (
              <li key={item.code} className={item.state === 'NOT_SELECTED' ? 'muted' : ''}>
                <span className="mono">{item.code}</span>
                <span className="consent-item-name">{item.label}</span>
                <span className="muted" style={{ fontSize: 12 }}>{item.subtype}</span>
                <Tag color={meta.color} style={{ marginLeft: 'auto' }}>{meta.label}</Tag>
              </li>
            )
          })}
        </ul>

        <div className="consent-actions">
          <button type="button" className="consent-btn ghost" disabled>拒绝并退出</button>
          <button type="button" className="consent-btn primary" disabled>
            确认授权范围（{confirmed}/{items.length} 项已确认）
          </button>
        </div>
        <div className="consent-foot">
          确认后仅代表本次测试范围已确认；系统权限仍需在设备上单独授予。可随时撤销，撤销记录写入红方活动台账。
        </div>
        <div className="consent-foot">管理员联系方式与撤销说明在正式载体发布时填入。</div>
      </div>
      <div className="consent-watermark">界面预览</div>
    </div>
  )
}

interface ConsentStateTableProps {
  items: ConsentItem[]
}

/** 授权状态逐项表：和预览弹窗同源，避免"预览里说可用、表里说没申请" */
export function ConsentStateTable({ items }: ConsentStateTableProps) {
  return (
    <Table
      rowKey="code"
      size="small"
      pagination={false}
      dataSource={items}
      columns={[
        { title: '类别', dataIndex: 'code', width: 80, render: (v: string) => <span className="mono">{v}</span> },
        { title: '信息类别', dataIndex: 'label', width: 180 },
        { title: '具体内容', dataIndex: 'subtype' },
        {
          title: '是否已申请',
          dataIndex: 'requested',
          width: 110,
          render: (v: boolean) => (v ? <Tag color="blue">已列入申请</Tag> : <Tag>未申请</Tag>),
        },
        {
          title: '授权状态',
          dataIndex: 'state',
          width: 160,
          render: (state: ConsentState) => {
            const meta = CONSENT_STATE_META[state]
            return (
              <Space direction="vertical" size={0}>
                <Tag color={meta.color}>{meta.label}</Tag>
                <Typography.Text type="secondary" style={{ fontSize: 11 }}>{meta.meaning}</Typography.Text>
              </Space>
            )
          },
        },
      ]}
    />
  )
}
