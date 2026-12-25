import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Form, Input, Modal, Select, Space, Table, Tag, Typography, message } from 'antd'
import { PlusOutlined, ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { ConnectionTag, DefenseLogTag } from '../components/RangeBits'
import {
  TARGET_TYPE_OPTIONS,
  activateRangeTarget,
  checkRangeTarget,
  createRangeTarget,
  listRangeTargets,
  type RangeTarget,
} from '../services/range'
import { listProjects } from '../services/projects'
import { errorMessage } from '../services/http'

export default function RangeTargetsPage() {
  const navigate = useNavigate()
  const [rows, setRows] = useState<RangeTarget[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [typeFilter, setTypeFilter] = useState<string | undefined>()
  const [statusFilter, setStatusFilter] = useState<string | undefined>()

  const [open, setOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm()
  const [projects, setProjects] = useState<{ label: string; value: string }[]>([])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await listRangeTargets({ target_type: typeFilter, connection_status: statusFilter })
      setRows(data.items)
      setTotal(data.total)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [typeFilter, statusFilter])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    void listProjects()
      .then((items) =>
        setProjects(items.map((p) => ({ label: `${p.campaign_id} · ${p.name}`, value: p.campaign_id }))),
      )
      .catch(() => setProjects([]))
  }, [])

  const runCheck = async (targetRef: string) => {
    setBusy(targetRef)
    try {
      const result = await checkRangeTarget(targetRef)
      message.success(`检查完成：${result.check.status}（${result.check.duration_ms} ms）`)
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const activate = async (targetRef: string) => {
    setBusy(targetRef)
    try {
      await activateRangeTarget(targetRef)
      message.success('已切换当前靶场目标')
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const submit = async () => {
    const values = await form.validateFields()
    setSubmitting(true)
    try {
      const created = await createRangeTarget({
        name: values.name,
        address: values.address,
        target_type: values.target_type,
        project_id: values.project_id ?? null,
        environment_note: values.environment_note ?? null,
        authorization_scope: {
          status: values.scope_status,
          references_note: values.scope_note ?? null,
          targets: String(values.scope_targets ?? '')
            .split(/[,，\s]+/)
            .map((item: string) => item.trim())
            .filter(Boolean),
        },
      })
      message.success(`已登记 ${created.target_ref}`)
      setOpen(false)
      form.resetFields()
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="靶场目标管理"
        subtitle="一个项目可以有多个目标，一个目标可以被多个测试任务引用。地址只接受 http/https；登记不等于授权，连通检查也不等于授权。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>
              新增远程目标
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="目标列表加载失败" description={error} style={{ marginBottom: 12 }} />}

      <PanelCard title="目标清单" hint={`共 ${total} 个目标；状态、时间、检查结果全部来自后端真实记录`}>
        <div className="filter-bar">
          <Select
            allowClear
            placeholder="目标类型"
            style={{ width: 180 }}
            value={typeFilter}
            onChange={setTypeFilter}
            options={TARGET_TYPE_OPTIONS.map((o) => ({ label: o.label, value: o.value }))}
          />
          <Select
            allowClear
            placeholder="连通状态"
            style={{ width: 160 }}
            value={statusFilter}
            onChange={setStatusFilter}
            options={[
              { label: '未检查', value: 'UNCHECKED' },
              { label: '可达', value: 'REACHABLE' },
              { label: '部分可用', value: 'DEGRADED' },
              { label: '不可达', value: 'UNREACHABLE' },
            ]}
          />
          <span className="filter-spacer" />
        </div>

        <Table
          size="small"
          rowKey="target_ref"
          loading={loading}
          dataSource={rows}
          pagination={{ pageSize: 12, showSizeChanger: false }}
          columns={[
            {
              title: '目标',
              dataIndex: 'name',
              render: (_, row) => (
                <div>
                  <Button type="link" size="small" style={{ padding: 0 }} onClick={() => navigate(`/range/targets/${row.target_ref}`)}>
                    {row.name}
                  </Button>
                  <div className="mono muted" style={{ fontSize: 12 }}>{row.target_ref}</div>
                </div>
              ),
            },
            { title: '类型', dataIndex: 'target_type_label', width: 110, render: (v) => <Tag>{v}</Tag> },
            {
              title: '地址',
              dataIndex: 'address',
              render: (v) => <span className="mono" style={{ fontSize: 12, wordBreak: 'break-all' }}>{v}</span>,
            },
            {
              title: '连通',
              dataIndex: 'connection_status',
              width: 120,
              render: (v, row) => <ConnectionTag status={v} label={row.connection_status_label} />,
            },
            {
              title: '防御日志',
              dataIndex: 'defense_log_status',
              width: 120,
              render: (v, row) => <DefenseLogTag status={v} label={row.defense_log_status_label} />,
            },
            {
              title: '授权范围',
              dataIndex: 'authorization_scope',
              width: 150,
              render: (scope: RangeTarget['authorization_scope']) =>
                scope?.status ? (
                  <Space direction="vertical" size={0}>
                    <Tag color="blue">{scope.status}</Tag>
                    <span className="muted" style={{ fontSize: 12 }}>{scope.targets.length} 个范围条目</span>
                  </Space>
                ) : (
                  <Tag>未登记</Tag>
                ),
            },
            {
              title: '最近检查',
              dataIndex: 'last_checked_at',
              width: 150,
              render: (v) => <span className="muted" style={{ fontSize: 12 }}>{v ? String(v).slice(0, 19).replace('T', ' ') : '未检查'}</span>,
            },
            {
              title: '操作',
              width: 240,
              render: (_, row) => (
                <Space size={4} wrap>
                  <Button size="small" icon={<ThunderboltOutlined />} loading={busy === row.target_ref} onClick={() => void runCheck(row.target_ref)}>
                    连接检查
                  </Button>
                  <Button size="small" disabled={row.is_active} loading={busy === row.target_ref} onClick={() => void activate(row.target_ref)}>
                    {row.is_active ? '切换中' : '切换'}
                  </Button>
                  <Button size="small" type="link" onClick={() => navigate(`/range/targets/${row.target_ref}`)}>
                    详情
                  </Button>
                </Space>
              ),
            },
          ]}
        />
      </PanelCard>

      <Modal
        title="新增远程目标"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => void submit()}
        confirmLoading={submitting}
        okText="登记目标"
        width={620}
      >
        <Form form={form} layout="vertical" initialValues={{ target_type: 'website', scope_status: 'pending' }}>
          <Form.Item name="name" label="目标名称" rules={[{ required: true, message: '填写一个能认出环境的名称' }]}>
            <Input placeholder="例如：靶场 A · Web 测试环境" />
          </Form.Item>
          <Form.Item
            name="address"
            label="目标地址"
            rules={[{ required: true, message: '填写 http/https 地址' }]}
            extra="只接受 http/https；裸域名或 IP 会自动按 https:443 解析"
          >
            <Input placeholder="https://lab.example.com" />
          </Form.Item>
          <Form.Item name="target_type" label="目标类型" rules={[{ required: true }]}>
            <Select options={TARGET_TYPE_OPTIONS.map((o) => ({ label: `${o.label} — ${o.hint}`, value: o.value }))} />
          </Form.Item>
          <Form.Item name="project_id" label="所属项目">
            <Select allowClear showSearch optionFilterProp="label" placeholder="选择已存在的项目" options={projects} />
          </Form.Item>
          <Form.Item name="environment_note" label="环境说明">
            <Input.TextArea rows={2} placeholder="例如：本机 vite 开发站点，仅用于连通检查演示" />
          </Form.Item>
          <Form.Item name="scope_status" label="授权范围状态" extra="这里只登记状态；真正的判定在执行前由后端结合项目授权一起跑">
            <Select
              options={[
                { label: 'pending · 待验证', value: 'pending' },
                { label: 'authorized · 已登记授权', value: 'authorized' },
                { label: 'expired · 已过期', value: 'expired' },
              ]}
            />
          </Form.Item>
          <Form.Item name="scope_targets" label="授权范围内的主机" extra="逗号或空格分隔；域名与 IP 分别登记，重定向到范围外会被判超范围">
            <Input placeholder="lab.example.com, 127.0.0.1" />
          </Form.Item>
          <Form.Item name="scope_note" label="授权依据">
            <Input placeholder="例如：AUTH-2026-1224-LOCAL-LOOPBACK" />
          </Form.Item>
          <Typography.Text className="muted" style={{ fontSize: 12 }}>
            提示：目标必须先登记再做范围校验；地址改动会把连通状态复位为未检查。
          </Typography.Text>
        </Form>
      </Modal>
    </div>
  )
}
