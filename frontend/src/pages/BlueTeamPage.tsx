import { useEffect, useState } from 'react'
import { Alert, Col, Row, Space, Table, Tag, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { Button } from 'antd'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { NotConnected } from '../components/RangeBits'
import { getRangeOverview, type RangeTarget } from '../services/range'
import { getPlatformCatalog, type PlatformModule } from '../services/platform'
import { errorMessage } from '../services/http'

/** 蓝方防御工作台总览：蓝方是独立工作区，不是红方结果的展示页。 */
export default function BlueTeamPage() {
  const navigate = useNavigate()
  const [modules, setModules] = useState<PlatformModule[]>([])
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void getPlatformCatalog()
      .then((catalog) => setModules(catalog.modules.filter((m) => m.workspace === 'blueteam')))
      .catch((err) => setError(errorMessage(err)))
    void getRangeOverview()
      .then((overview) => setTargets(overview.targets))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const tablesPresent = modules.reduce((sum, m) => sum + m.counts.tables_present, 0)
  const endpointsRegistered = modules.reduce((sum, m) => sum + m.counts.endpoints_registered, 0)
  const logConnected = targets.filter((t) => t.defense_log_status === 'CONNECTED').length

  return (
    <div className="page-wrap">
      <PageHeader
        title="蓝方防御工作台"
        subtitle="蓝方的数据来自目标环境自己的日志与告警，不能由红方扫描结果推断。两侧数据互不伪造。"
        extra={
          <Space>
            <Button onClick={() => navigate('/blueteam/logs')}>防御日志接入</Button>
            <Button onClick={() => navigate('/blueteam/correlation')}>红蓝效果对照</Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="蓝方数据加载失败" description={error} style={{ marginBottom: 12 }} />}

      <div className="stat-grid">
        <StatCard title="蓝方模块" value={modules.length} color="#2563eb" foot="来自平台结构目录" />
        <StatCard title="真实数据表" value={tablesPresent} color="#dc2626" foot="蓝方表存在数（0 表示只有声明）" />
        <StatCard title="已注册接口" value={endpointsRegistered} color="#7c3aed" foot="声明接口中真实挂载的数量" />
        <StatCard title="已接入防御日志的目标" value={logConnected} color="#d97706" foot={`靶场目标共 ${targets.length} 个`} />
      </div>

      <NotConnected title="蓝方业务底座还没建">
        蓝方需要的资产、数据源、日志、告警、事件、检测规则、响应处置、防御验证这些表<b>一张都还没有</b>；
        没有日志采集组件、没有回传通道、没有规则引擎。因此这一页只展示「模块声明 + 真实落地情况」，
        不画假告警、不造假事件。
      </NotConnected>

      <PanelCard title="蓝方模块清单与真实状态" hint="状态来自后端现场核对：声明接口是否注册、声明表是否存在">
        <Table
          size="small"
          rowKey="key"
          dataSource={modules}
          pagination={false}
          columns={[
            { title: '模块', dataIndex: 'title', width: 180 },
            { title: '作用', dataIndex: 'purpose' },
            {
              title: '落地状态',
              dataIndex: 'status_label',
              width: 150,
              render: (v: string) => <Tag color={v.includes('已核对') ? 'green' : v.includes('部分') ? 'gold' : 'default'}>{v}</Tag>,
            },
            {
              title: '表 / 接口',
              width: 130,
              render: (_, row) => (
                <span className="mono" style={{ fontSize: 12 }}>
                  {row.counts.tables_present}/{row.counts.tables_declared} 表 · {row.counts.endpoints_registered}/{row.counts.endpoints_declared} 接口
                </span>
              ),
            },
          ]}
        />
      </PanelCard>

      <Row gutter={[12, 12]}>
        <Col xs={24} xl={12}>
          <PanelCard title="蓝方必须自己产出的数据" hint="这四类数据不能从红方侧复制">
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
              <li>目标环境的 Web 访问日志、应用日志、WAF 日志（谁在什么时候访问了什么）</li>
              <li>规则匹配产生的告警，以及多个告警关联成的事件</li>
              <li>响应处置动作与执行记录（阻断、限速、封禁各自留痕）</li>
              <li>防御验证结论：同一测试编号下，防御侧到底有没有检测到、有没有误报漏报</li>
            </ul>
          </PanelCard>
        </Col>
        <Col xs={24} xl={12}>
          <PanelCard title="关联口径" hint="红蓝两侧靠统一编号与时间对齐，不靠推测">
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
              <li>统一使用：测试编号 + 任务编号 + 目标编号 + 时间</li>
              <li>蓝方没有告警 <b>不等于</b> 红方没有执行</li>
              <li>红方有扫描结果 <b>不等于</b> 蓝方已经检测到</li>
              <li>关联结论只有三种：已检测 / 未检测 / 不可判定（缺一侧数据）</li>
            </ul>
            <Typography.Text className="muted" style={{ fontSize: 12 }}>
              现有可用的红方记录：靶场连通检查（range_checks）与红方活动台账（/redteam/activity-ledger）。
            </Typography.Text>
          </PanelCard>
        </Col>
      </Row>
    </div>
  )
}
