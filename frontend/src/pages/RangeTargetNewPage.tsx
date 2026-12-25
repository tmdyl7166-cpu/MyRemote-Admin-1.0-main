import { useEffect, useState } from 'react'
import { Alert, Button, Col, Form, Input, Row, Select, Space, Steps, Typography, message } from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { TARGET_TYPE_OPTIONS, createRangeTarget } from '../services/range'
import { listProjects } from '../services/projects'
import { errorMessage } from '../services/http'

/** 目标登记顺序：先登记目标 → 再登记范围 → 再做连通检查 → 最后判定授权。 */
export default function RangeTargetNewPage() {
  const navigate = useNavigate()
  const [form] = Form.useForm()
  const [projects, setProjects] = useState<{ label: string; value: string }[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void listProjects()
      .then((items) => setProjects(items.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.campaign_id }))))
      .catch(() => setProjects([]))
  }, [])

  const submit = async () => {
    const values = await form.validateFields()
    setSubmitting(true)
    setError(null)
    try {
      const created = await createRangeTarget({
        name: values.name,
        address: values.address,
        target_type: values.target_type,
        project_id: values.project_id ?? null,
        environment_note: values.environment_note ?? null,
        owner: values.owner ?? null,
        expires_at: values.expires_at ?? null,
        authorization_scope: {
          status: values.scope_status,
          reference: values.scope_reference ?? null,
          authorized_by: values.scope_authorized_by ?? null,
          expires_at: values.scope_expires_at ?? null,
          targets: String(values.scope_targets ?? '')
            .split(/[,，\s]+/)
            .map((item: string) => item.trim())
            .filter(Boolean),
          allowed_tests: values.allowed_tests ?? [],
          allowed_windows: [],
          notes: values.scope_notes ?? null,
        },
      })
      message.success(`目标已登记：${created.target_ref}`)
      navigate(`/range/targets/${created.target_ref}`)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="新增远程目标"
        subtitle="先登记目标身份，再登记授权范围，然后才做连通检查和授权判定。地址一变，之前的连通结果就作废。"
        extra={
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/range/targets')}>
            返回目标列表
          </Button>
        }
      />

      <PanelCard title="登记顺序" hint="四步都不许跳：跳步会让后面出现的数字没有依据">
        <Steps
          size="small"
          current={0}
          items={[
            { title: '登记目标', description: '名称 / 地址 / 类型 / 所属项目' },
            { title: '登记授权范围', description: '域名、IP、允许的测试类型与有效期' },
            { title: '连接检查', description: 'DNS → TCP → TLS → HTTP，失败写原因' },
            { title: '授权判定', description: '项目授权 + 目标范围，两者都要成立' },
          ]}
        />
      </PanelCard>

      {error && <Alert type="error" showIcon message="登记失败" description={error} style={{ marginBottom: 12 }} />}

      <Form form={form} layout="vertical" initialValues={{ target_type: 'website', scope_status: 'pending' }}>
        <PanelCard title="目标身份" hint="目标档案（Target Profile）：一个目标一条记录，可被多个测试任务引用">
          <Row gutter={16}>
            <Col xs={24} md={12}>
              <Form.Item name="name" label="目标名称" rules={[{ required: true, message: '填写目标名称' }]}>
                <Input placeholder="靶场 A · Web 测试环境" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                name="address"
                label="目标地址"
                rules={[{ required: true, message: '填写 http/https 地址' }]}
                extra="只允许 http/https；裸域名或 IP 自动补 https；不接受其它协议"
              >
                <Input placeholder="https://lab.example.com" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="target_type" label="目标类型" rules={[{ required: true }]}>
                <Select options={TARGET_TYPE_OPTIONS.map((o) => ({ label: `${o.label} — ${o.hint}`, value: o.value }))} />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="project_id" label="所属项目" extra="一个项目可以有多个目标">
                <Select allowClear showSearch optionFilterProp="label" placeholder="选择已存在的项目" options={projects} />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="owner" label="责任人">
                <Input placeholder="默认登记人" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="expires_at" label="目标有效期限" extra="到期后判定为暂停，需要重新确认">
                <Input placeholder="2027-06-30 或 2027-06-30T00:00:00" />
              </Form.Item>
            </Col>
            <Col span={24}>
              <Form.Item name="environment_note" label="环境说明">
                <Input.TextArea rows={2} placeholder="这台机器/这个站点是什么、谁能动、日志在哪" />
              </Form.Item>
            </Col>
          </Row>
        </PanelCard>

        <PanelCard title="授权范围" hint="授权范围（Target Scope）：这次到底允许访问什么，由谁授权，什么时候过期">
          <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item name="scope_status" label="范围状态">
                <Select
                  options={[
                    { label: 'pending · 待验证', value: 'pending' },
                    { label: 'authorized · 已登记授权', value: 'authorized' },
                    { label: 'expired · 已过期', value: 'expired' },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="scope_reference" label="授权依据编号">
                <Input placeholder="AUTH-2026-1224-LOCAL-LOOPBACK" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="scope_authorized_by" label="授权人">
                <Input placeholder="谁批准的这次测试" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="scope_targets" label="范围内主机" extra="逗号或空格分隔；重定向到范围外会被判超范围">
                <Input placeholder="lab.example.com, 127.0.0.1" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="scope_expires_at" label="授权有效期至">
                <Input placeholder="2027-06-30" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="allowed_tests" label="允许的测试类型" extra="不选表示只做连通检查与公开信息识别">
                <Select
                  mode="multiple"
                  allowClear
                  options={[
                    { label: '目标连通性检测', value: 'connectivity' },
                    { label: '网页结构与公开资源采集', value: 'public_resources' },
                    { label: 'Web 技术指纹识别', value: 'fingerprint' },
                    { label: '授权 API 检查', value: 'api_check' },
                    { label: '安全配置审计', value: 'config_audit' },
                    { label: '防御日志验证', value: 'defense_validation' },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="scope_notes" label="范围说明 / 限制">
                <Input placeholder="例如：只跑只读 GET，不提交表单，不碰后台" />
              </Form.Item>
            </Col>
          </Row>
          <Typography.Text className="muted" style={{ fontSize: 12 }}>
            范围未登记的目标不会被判定为可执行；超出范围的提交在执行前会被拒绝，不会先跑再补审批。
          </Typography.Text>
        </PanelCard>

        <Space>
          <Button type="primary" loading={submitting} onClick={() => void submit()}>
            登记目标
          </Button>
          <Button onClick={() => navigate('/range/targets')}>取消</Button>
        </Space>
      </Form>
    </div>
  )
}
