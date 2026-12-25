import { useEffect, useMemo, useState } from 'react'
import { Alert, Button, Col, Row, Space, Spin, Table, Tag, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { errorMessage } from '../services/http'
import { listProjects } from '../services/projects'
import { listTasks } from '../services/tasks'
import { listEvidence } from '../services/evidence'
import { getRangeOverview } from '../services/range'
import { getInfoCapabilities } from '../services/infoCapability'
import { getActivityLedger } from '../services/redteamLedger'
import { listLabDevices } from '../services/redteam'
import type { ApiEvidence, ApiProject, ApiTask } from '../types/api'
import type { InfoOverview } from '../services/infoCapability'
import type { RangeOverview } from '../services/range'
import type { LedgerResponse } from '../services/redteamLedger'

interface WorkspaceHealth {
  key: string
  code: string
  name: string
  real: string
  preview: string
  state: 'real' | 'partial' | 'preview'
  path: string
}

/**
 * 01 控制中心「全局总览」：只做聚合，全部数字来自现有真实接口。
 * 不新增业务表、不复制红蓝数据，只回答「五个工作区各自有多少真实记录」。
 */
export default function ControlOverviewPage() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<ApiProject[]>([])
  const [tasks, setTasks] = useState<ApiTask[]>([])
  const [evidence, setEvidence] = useState<ApiEvidence[]>([])
  const [range, setRange] = useState<RangeOverview | null>(null)
  const [info, setInfo] = useState<InfoOverview | null>(null)
  const [ledger, setLedger] = useState<LedgerResponse | null>(null)
  const [devices, setDevices] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<string[]>([])

  const load = () => {
    setLoading(true)
    const failed: string[] = []
    void Promise.all([
      listProjects().then(setProjects).catch((err) => failed.push(`项目：${errorMessage(err)}`)),
      listTasks().then(setTasks).catch((err) => failed.push(`任务：${errorMessage(err)}`)),
      listEvidence({ limit: 50 }).then(setEvidence).catch((err) => failed.push(`证据：${errorMessage(err)}`)),
      getRangeOverview().then(setRange).catch((err) => failed.push(`靶场：${errorMessage(err)}`)),
      getInfoCapabilities().then(setInfo).catch((err) => failed.push(`信息能力：${errorMessage(err)}`)),
      getActivityLedger({ limit: 1 }).then(setLedger).catch((err) => failed.push(`活动台账：${errorMessage(err)}`)),
      listLabDevices(1)
        .then((res) => setDevices(res.total))
        .catch((err) => failed.push(`设备：${errorMessage(err)}`)),
    ]).finally(() => {
      setErrors(failed)
      setLoading(false)
    })
  }

  useEffect(load, [])

  const taskByStatus = useMemo(() => {
    const map: Record<string, number> = {}
    tasks.forEach((task) => {
      map[task.status] = (map[task.status] ?? 0) + 1
    })
    return map
  }, [tasks])

  const workspaces: WorkspaceHealth[] = [
    {
      key: 'control',
      code: '01',
      name: '开发与运维控制中心',
      real: `项目 ${projects.length} · 任务 ${tasks.length} · 证据 ${evidence.length} · 审批策略与审计已接`,
      preview: '用户与权限的大部分写入口已实现；全局事件页仍以任务事件为主',
      state: 'real',
      path: '/developer-center',
    },
    {
      key: 'redteam',
      code: '02',
      name: '红方测试工作区',
      real: `活动台账 ${ledger?.total ?? '—'} 条 · 设备 ${devices ?? '—'} 台 · 信息能力 12 类（真实记录 ${info?.records_total ?? 0} 条）`,
      preview: '测试载体中心（HTML/APK/IPA/Windows）仅界面预览，无构建与发布',
      state: 'partial',
      path: '/redteam/overview',
    },
    {
      key: 'blueteam',
      code: '03',
      name: '蓝方工作区',
      real: `靶场目标中已接入防御日志 ${range?.targets.filter((t) => t.defense_log_status === 'CONNECTED').length ?? 0} 个`,
      preview: '八个业务区域均为页面窗口：无 defense_* 表、无日志通道、无规则引擎',
      state: 'preview',
      path: '/blueteam',
    },
    {
      key: 'tools',
      code: '04',
      name: '工具调用中心',
      real: '工具目录、能力目录、出口与证书已接真实接口',
      preview: '能力执行页与结果留存的覆盖仍在补齐',
      state: 'real',
      path: '/tools',
    },
    {
      key: 'range',
      code: '05',
      name: '远程靶场',
      real: `目标 ${range?.total ?? '—'} 个 · 可达 ${range?.targets.filter((t) => t.connection_status === 'REACHABLE').length ?? '—'} 个 · 检查 ${range?.recent_checks?.length ?? '—'} 条`,
      preview: '执行节点、任务调度、目标侧日志采集未实现',
      state: 'partial',
      path: '/range',
    },
  ]

  return (
    <div className="page-wrap">
      <PageHeader
        title="全局总览"
        subtitle="跨五个工作区的业务总览：数字全部来自现有真实接口，预览型页面单独标注，不与真实功能混在一起。"
        extra={
          <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
            刷新
          </Button>
        }
      />

      {errors.length > 0 && (
        <Alert type="error" showIcon message="部分数据加载失败" description={errors.join('；')} style={{ marginBottom: 12 }} />
      )}

      <Spin spinning={loading}>
        <div className="stat-grid">
          <StatCard title="项目" value={projects.length} foot="test_campaigns" color="#2563eb" />
          <StatCard title="任务" value={tasks.length} foot={`${Object.keys(taskByStatus).length} 种状态`} color="#7c3aed" />
          <StatCard title="证据" value={evidence.length} foot="evidence_records（最多取 50 条计数）" color="#16a34a" />
          <StatCard title="靶场目标" value={range?.total ?? 0} foot={`可达 ${range?.targets.filter((t) => t.connection_status === 'REACHABLE').length ?? 0}`} color="#0891b2" />
          <StatCard title="红方活动" value={ledger?.total ?? 0} foot="activity-ledger 真实总数" color="#d97706" />
          <StatCard title="信息结果记录" value={info?.records_total ?? 0} foot="info_capability_records 真实行数" color="#dc2626" />
        </div>

        <PanelCard title="五个工作区的真实状态" hint="real = 有真实数据；partial = 部分真实；preview = 只有界面窗口">
          <Table
            rowKey="key"
            size="small"
            pagination={false}
            dataSource={workspaces}
            columns={[
              {
                title: '工作区',
                dataIndex: 'name',
                width: 220,
                render: (name: string, row: WorkspaceHealth) => (
                  <Space direction="vertical" size={0}>
                    <Typography.Link onClick={() => navigate(row.path)}>
                      <span className="mono" style={{ marginRight: 6 }}>{row.code}</span>
                      {name}
                    </Typography.Link>
                  </Space>
                ),
              },
              {
                title: '状态',
                dataIndex: 'state',
                width: 110,
                render: (state: WorkspaceHealth['state']) => (
                  <Tag color={state === 'real' ? 'green' : state === 'partial' ? 'blue' : 'gold'}>
                    {state === 'real' ? '真实可用' : state === 'partial' ? '部分真实' : '仅界面预览'}
                  </Tag>
                ),
              },
              { title: '真实数据', dataIndex: 'real' },
              { title: '仍为预览/未实现', dataIndex: 'preview' },
            ]}
          />
        </PanelCard>

        <Row gutter={[12, 12]}>
          <Col xs={24} xl={12}>
            <PanelCard title="任务状态分布" hint="所有项目的统一任务表">
              {Object.keys(taskByStatus).length ? (
                <Space size={[6, 6]} wrap>
                  {Object.entries(taskByStatus).map(([status, count]) => (
                    <Tag key={status}>{status} · {count}</Tag>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="secondary">当前没有任务记录</Typography.Text>
              )}
            </PanelCard>
          </Col>
          <Col xs={24} xl={12}>
            <PanelCard title="信息能力分布" hint="12 类信息的能力状态">
              {info ? (
                <Space size={[6, 6]} wrap>
                  {Object.entries(info.by_capability_status).map(([code, count]) => (
                    <Tag key={code} color={code === 'CONNECTED' ? 'green' : code === 'RESERVED' ? 'blue' : 'default'}>
                      {info.by_capability_status_label[code] ?? code} · {count}
                    </Tag>
                  ))}
                  <Tag color="gold">真实记录 {info.records_total} 条</Tag>
                </Space>
              ) : (
                <Typography.Text type="secondary">信息能力接口未返回</Typography.Text>
              )}
            </PanelCard>
          </Col>
        </Row>
      </Spin>
    </div>
  )
}
