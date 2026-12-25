import { useEffect, useState } from 'react'
import { Alert, Button, Col, Form, Input, Row, Select, Space, Tag, Typography } from 'antd'
import { FileTextOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'
import { getRangeOverview, type RangeTarget } from '../services/range'
import { listProjects } from '../services/projects'
import { listAttackTools } from '../services/attackTools'
import { listCapabilities } from '../services/capabilities'
import { errorMessage } from '../services/http'

export const TEST_TYPES = [
  '目标连通性检测',
  '网页结构与公开资源采集',
  'Web 技术指纹识别',
  '授权 API 检查',
  '安全配置审计',
  '无害漏洞验证',
  '防御日志验证',
  '攻防效果对照',
  '综合测试',
]

/** 远程测试配置：只做配置收集与校验，不假装已经能调度执行。 */
export default function RangeTestConfigPage() {
  const navigate = useNavigate()
  const [form] = Form.useForm()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [projects, setProjects] = useState<{ label: string; value: string }[]>([])
  const [tools, setTools] = useState<{ label: string; value: string }[]>([])
  const [capabilities, setCapabilities] = useState<{ label: string; value: string }[]>([])
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void getRangeOverview()
      .then((data) => setTargets(data.targets))
      .catch((err) => setError(errorMessage(err)))
    void listProjects()
      .then((items) => setProjects(items.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.campaign_id }))))
      .catch(() => setProjects([]))
    void listAttackTools()
      .then((items) => setTools(items.slice(0, 80).map((t) => ({ label: `${t.tool_key} · ${t.name}`, value: t.tool_key }))))
      .catch(() => setTools([]))
    void listCapabilities()
      .then((items) => setCapabilities(items.map((c) => ({ label: `${c.capability_key} · ${c.name}`, value: c.capability_key }))))
      .catch(() => setCapabilities([]))
  }, [])

  const buildPreview = async () => {
    const values = await form.validateFields()
    const target = targets.find((t) => t.target_ref === values.target_ref)
    const withinScope = Boolean(
      target?.authorization_scope?.targets?.some((item) => target.address.includes(item)),
    )
    setPreview({
      所属项目: values.project_id,
      靶场目标: `${values.target_ref}（${target?.address ?? '—'}）`,
      目标类型: target?.target_type_label ?? '—',
      目标当前连通状态: target?.connection_status ?? '—',
      防御日志接入: target?.defense_log_status ?? '—',
      地址是否落在已登记范围内: withinScope ? '是（仍需跑一次现场判定）' : '否 / 未登记（会转人工审核）',
      测试类型: values.test_types,
      使用工具: values.tools ?? [],
      测试能力: values.capabilities ?? [],
      执行环境: values.execution_env,
      任务时间: values.schedule ?? '立即',
      结果保存方式: values.result_mode,
      防御日志关联方式: target?.defense_log_status === 'CONNECTED' ? '按测试编号回传关联' : '未接入（无法关联蓝方视角）',
      说明: '这是配置语义预览，不是已下发任务；当前没有靶场任务调度与独立执行节点。',
    })
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="远程测试配置"
        subtitle="把一次测试要说清楚的东西一次填完：项目、目标、类型、范围、工具、能力、执行环境、结果保存与日志关联。"
        extra={<Button onClick={() => navigate('/range/targets')}>先确认目标</Button>}
      />

      {error && <Alert type="error" showIcon message="加载项目/目标失败" description={error} style={{ marginBottom: 12 }} />}

      <NotConnected title="配置可以填，任务还不能真下发">
        目前没有远程靶场任务调度：没有 <span className="mono">range_tasks</span> 表、没有执行节点注册、没有执行器。下面提交只会生成一份配置语义预览，
        不会写入任务库，也不会向任何目标发起请求。真正的链路是 RANGE-04（执行节点）与 RANGE-05（授权采集）之后的批次。
      </NotConnected>

      <Form
        form={form}
        layout="vertical"
        initialValues={{ execution_env: 'control_plane', result_mode: 'evidence+db', test_types: ['目标连通性检测'] }}
      >
        <PanelCard title="测试配置" hint="字段顺序与后端业务对象对齐：项目 → 目标 → 范围 → 配置 → 调度">
          <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item name="project_id" label="所属项目" rules={[{ required: true, message: '选择项目' }]}>
                <Select showSearch optionFilterProp="label" options={projects} placeholder="选择项目" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="target_ref" label="靶场目标" rules={[{ required: true, message: '选择靶场目标' }]}>
                <Select
                  showSearch
                  optionFilterProp="label"
                  placeholder="选择已登记目标"
                  options={targets.map((t) => ({
                    label: `${t.target_ref} · ${t.name}（${t.connection_status_label}）`,
                    value: t.target_ref,
                  }))}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="target_version" label="目标版本 / 快照说明">
                <Input placeholder="例如：v2026-12-25 部署快照" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="test_types" label="测试类型" rules={[{ required: true, message: '至少选一种' }]}>
                <Select mode="multiple" options={TEST_TYPES.map((t) => ({ label: t, value: t }))} />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="scope_note" label="本次测试范围说明" extra="只读 GET、不提交表单、不碰后台这类边界写在这里">
                <Input placeholder="例如：只跑首页与静态资源，不登录，不做参数探测" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="tools" label="使用工具">
                <Select mode="multiple" allowClear options={tools} placeholder="来自现有工具目录（不新建第二套）" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="capabilities" label="测试能力">
                <Select mode="multiple" allowClear options={capabilities} placeholder="来自现有能力目录" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="execution_env" label="执行环境">
                <Select
                  options={[
                    { label: '控制中心进程内（当前唯一可用）', value: 'control_plane' },
                    { label: '独立执行节点（未实现）', value: 'execution_node' },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="schedule" label="任务时间">
                <Input placeholder="立即执行 / 2026-12-26 02:00" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="result_mode" label="结果保存方式">
                <Select
                  options={[
                    { label: '入库 + 证据归档', value: 'evidence+db' },
                    { label: '仅入库', value: 'db' },
                    { label: '仅落盘（不推荐）', value: 'file' },
                  ]}
                />
              </Form.Item>
            </Col>
          </Row>

          <Space>
            <Button type="primary" icon={<FileTextOutlined />} onClick={() => void buildPreview()}>
              生成配置预览
            </Button>
            <Button icon={<PlayCircleOutlined />} disabled>
              下发任务（未实现）
            </Button>
          </Space>
        </PanelCard>
      </Form>

      {preview && (
        <PanelCard title="配置语义预览（不入库）" hint="所有值都是刚才表单里的真实选择，没有默认编造">
          <div className="kv-grid">
            {Object.entries(preview).map(([key, value]) => (
              <div key={key}>
                <div className="muted" style={{ fontSize: 12 }}>{key}</div>
                <Typography.Text style={{ fontSize: 13 }}>
                  {Array.isArray(value) ? value.join('、') || '—' : String(value ?? '—')}
                </Typography.Text>
              </div>
            ))}
          </div>
          <Tag color="warning" style={{ marginTop: 10 }}>
            提示：配置不等于执行。连通、授权、下发、执行、拿到结果、保存证据是六个不同状态。
          </Tag>
        </PanelCard>
      )}
    </div>
  )
}
