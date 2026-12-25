import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Space, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { DefenseLogTag, NotConnected } from '../components/RangeBits'
import { getRangeOverview, type RangeTarget } from '../services/range'
import { errorMessage } from '../services/http'

const SOURCE_TYPES = [
  { key: 'web_access', name: 'Web 访问日志', need: '目标站点（Nginx/Apache/应用）访问日志，含时间、来源、URL、状态码' },
  { key: 'app', name: '应用日志', need: '应用自身记录的错误、登录、异常请求' },
  { key: 'waf', name: 'WAF 日志', need: '规则命中记录、动作（放行/拦截）、规则编号' },
  { key: 'system', name: '系统事件', need: '认证、进程、网络异常等系统层事件' },
]

/** 蓝方防御日志接入：真实状态是「未接入」，页面如实展示每个数据源的接入条件。 */
export default function BlueTeamLogsPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const overview = await getRangeOverview()
      setTargets(overview.targets)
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

  return (
    <div className="page-wrap">
      <PageHeader
        title="防御日志接入"
        subtitle="蓝方页面显示必须来自目标环境真实回传的日志；没有回传就显示没有，不能用红方扫描结果反推。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => navigate('/blueteam/correlation')}>红蓝效果对照</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="加载失败" description={error} style={{ marginBottom: 12 }} />}

      <NotConnected title="采集组件与回传通道还没有（真实状态：0 条日志）">
        目标环境里没有部署日志采集组件，控制中心也没有日志接收接口与存储表。因此这里没有日志列表、没有告警列表。
        目标上的 <span className="mono">defense_log_status</span> 只能登记「是否接入」，登记成 CONNECTED 也必须真的收到日志才算数。
      </NotConnected>

      <PanelCard title="数据源登记要求" hint="每种日志都要能回答：从哪台机器、哪个路径、什么格式、多久回传一次">
        <Table
          size="small"
          rowKey="key"
          pagination={false}
          dataSource={SOURCE_TYPES.map((s) => ({ ...s, state: '未接入' }))}
          columns={[
            { title: '数据源', dataIndex: 'name', width: 150 },
            { title: '需要拿到什么', dataIndex: 'need' },
            { title: '当前状态', dataIndex: 'state', width: 110, render: (v: string) => <Tag>{v}</Tag> },
          ]}
        />
      </PanelCard>

      <PanelCard title="各靶场目标的日志接入状态" hint="来自 range_targets.defense_log_status，真实登记值">
        <Table
          size="small"
          rowKey="target_ref"
          loading={loading}
          dataSource={targets}
          pagination={false}
          columns={[
            { title: '目标', dataIndex: 'name' },
            { title: '编号', dataIndex: 'target_ref', render: (v) => <span className="mono">{v}</span> },
            { title: '地址', dataIndex: 'address', render: (v) => <span className="mono" style={{ fontSize: 12 }}>{v}</span> },
            {
              title: '日志接入',
              dataIndex: 'defense_log_status',
              width: 140,
              render: (v, row) => <DefenseLogTag status={v} label={row.defense_log_status_label} />,
            },
            {
              title: '实际日志条数',
              width: 140,
              render: () => <Typography.Text className="muted" style={{ fontSize: 12 }}>0（无采集通道）</Typography.Text>,
            },
          ]}
        />
      </PanelCard>

      <PanelCard title="接入后需要落地的能力" hint="RANGE-07 的验收口径">
        <ol style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
          <li>目标侧采集组件：读本地日志文件，按行解析，附目标编号与采集时间。</li>
          <li>独立回传通道：与控制中心认证后上传，不能把域名变成任意内网代理。</li>
          <li>存储：日志表 + 按测试编号可检索的索引。</li>
          <li>展示：本页替换成真实日志列表，可按时间、来源、状态码筛选。</li>
          <li>验收：一次真实访问后，本页出现对应日志行，且时间与红方检查记录可对齐。</li>
        </ol>
      </PanelCard>
    </div>
  )
}
