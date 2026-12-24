import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import { MobileOutlined, ReloadOutlined, SafetyCertificateOutlined, ThunderboltOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { errorMessage } from '../services/http'
import {
  createLabTask,
  getLabDevice,
  getPortalCatalog,
  getRedteamGuide,
  listLabDevices,
  listLabEvents,
  registerLabDevice,
  revokeAllConsents,
  setLabConsent,
  type DownloadItem,
  type LabDevice,
  type LabDeviceDetail,
  type LabEvent,
  type LabScope,
  type LabTaskKind,
  type RedteamGuide,
} from '../services/redteam'

const SCOPE_LABEL: Record<LabScope, string> = { photo: '照片样本', contact: '联系人样本', file: '文件样本' }
const SCOPE_TASK: Record<LabScope, LabTaskKind> = {
  photo: 'photo_sample',
  contact: 'contact_sample',
  file: 'file_sample',
}

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  PENDING: { color: 'default', text: '未上线' },
  ONLINE: { color: 'green', text: '在线' },
  OFFLINE: { color: 'orange', text: '离线' },
}

export default function RedteamDevicesPage() {
  const { message } = App.useApp()
  const [guide, setGuide] = useState<RedteamGuide | null>(null)
  const [devices, setDevices] = useState<LabDevice[]>([])
  const [events, setEvents] = useState<LabEvent[]>([])
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [loading, setLoading] = useState(false)
  const [detail, setDetail] = useState<LabDeviceDetail | null>(null)
  const [busy, setBusy] = useState(false)
  const [token, setToken] = useState<{ ref: string; value: string; notice: string } | null>(null)
  const [form] = Form.useForm()

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const [deviceRes, eventRes, catalog] = await Promise.all([listLabDevices(), listLabEvents(20), getPortalCatalog()])
      setDevices(deviceRes.items)
      setEvents(eventRes.items)
      setDownloads(catalog.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [message])

  useEffect(() => {
    getRedteamGuide().then(setGuide).catch((err) => message.error(errorMessage(err)))
    refresh()
  }, [message, refresh])

  const openDetail = async (ref: string) => {
    try {
      setDetail(await getLabDevice(ref))
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const onRegister = async (values: Record<string, string>) => {
    setBusy(true)
    try {
      const device = await registerLabDevice({
        os_family: values.os_family,
        model: values.model,
        os_version: values.os_version,
        agent_version: values.agent_version,
        note: values.note,
      })
      setToken({ ref: device.device_ref, value: device.device_token ?? '', notice: device.token_notice ?? '' })
      form.resetFields()
      await refresh()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onConsent = async (device: LabDevice, scope: LabScope, action: 'grant' | 'revoke') => {
    setBusy(true)
    try {
      await setLabConsent(device.device_ref, { scope, action, reason: action === 'grant' ? '管理员在设备中心授予' : '管理员撤销' })
      message.success(action === 'grant' ? `已授予「${SCOPE_LABEL[scope]}」` : `已撤销「${SCOPE_LABEL[scope]}」`)
      await refresh()
      if (detail?.device_ref === device.device_ref) await openDetail(device.device_ref)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onTask = async (device: LabDevice, kind: LabTaskKind) => {
    setBusy(true)
    try {
      const task = await createLabTask(device.device_ref, kind)
      message.success(`已下发 ${task.task_ref}（合成样本，等待设备领取）`)
      await refresh()
      if (detail?.device_ref === device.device_ref) await openDetail(device.device_ref)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onRevokeAll = async (device: LabDevice) => {
    setBusy(true)
    try {
      await revokeAllConsents(device.device_ref)
      message.success('已撤销该设备的全部测试范围')
      await refresh()
      if (detail?.device_ref === device.device_ref) await openDetail(device.device_ref)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const columns: TableColumnsType<LabDevice> = [
    {
      title: '设备',
      dataIndex: 'device_ref',
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{value}</Typography.Text>
          <Typography.Text type="secondary">
            {row.os_family} {row.model ? `· ${row.model}` : ''} {row.os_version ? `· ${row.os_version}` : ''}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (value: string, row) => {
        // 以心跳推导的 online 为准：数据库里的 status 可能停留在上一次在线，不能直接展示
        const key = row.last_heartbeat ? (row.online ? 'ONLINE' : 'OFFLINE') : 'PENDING'
        const tag = STATUS_TAG[key] ?? STATUS_TAG.PENDING
        return (
          <Space direction="vertical" size={0}>
            <Tag color={tag.color}>{tag.text}</Tag>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {row.seconds_since_heartbeat === null || row.seconds_since_heartbeat === undefined
                ? '从未心跳'
                : `${row.seconds_since_heartbeat} 秒前心跳`}
            </Typography.Text>
          </Space>
        )
      },
    },
    {
      title: '已授予范围',
      dataIndex: 'scopes',
      render: (scopes: LabScope[]) =>
        scopes.length ? scopes.map((scope) => <Tag key={scope}>{SCOPE_LABEL[scope]}</Tag>) : <Tag>未授予任何范围</Tag>,
    },
    {
      title: '授权与任务',
      width: 330,
      render: (_value, row) => (
        <Space wrap size={4}>
          {(Object.keys(SCOPE_LABEL) as LabScope[]).map((scope) =>
            row.scopes.includes(scope) ? (
              <Button key={`${scope}-off`} size="small" disabled={busy} onClick={() => onConsent(row, scope, 'revoke')}>
                撤销{SCOPE_LABEL[scope]}
              </Button>
            ) : (
              <Button key={`${scope}-on`} size="small" type="dashed" disabled={busy} onClick={() => onConsent(row, scope, 'grant')}>
                授予{SCOPE_LABEL[scope]}
              </Button>
            ),
          )}
          {(Object.keys(SCOPE_TASK) as LabScope[]).map((scope) => (
            <Button
              key={`${scope}-task`}
              size="small"
              type="primary"
              ghost
              disabled={busy || !row.scopes.includes(scope)}
              onClick={() => onTask(row, SCOPE_TASK[scope])}
            >
              下发{SCOPE_LABEL[scope]}任务
            </Button>
          ))}
          <Button size="small" onClick={() => openDetail(row.device_ref)}>
            详情
          </Button>
          <Button size="small" danger disabled={busy || row.scopes.length === 0} onClick={() => onRevokeAll(row)}>
            全部撤销
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="红方设备中心（同意优先）"
        subtitle="设备自己登记、自己心跳；每一项读取都要在这里显式授予，撤销立即生效；任务只产出合成样本"
        extra={
          <Button icon={<ReloadOutlined />} loading={loading} onClick={refresh}>
            刷新
          </Button>
        }
      />

      <Alert
        type="info"
        showIcon
        icon={<SafetyCertificateOutlined />}
        style={{ marginBottom: 16 }}
        message="这套设备中心不是远控"
        description={
          <Space direction="vertical" size={2}>
            <span>· 没有远程桌面、命令执行、隐藏安装、静默采集；不读真实相册/通讯录/文件内容</span>
            <span>· 设备不心跳就是离线，页面如实显示"多少秒前心跳"，不伪装在线</span>
            <span>· 授权撤销后，排队中的任务结果也会被拒收（不是只拦住新任务）</span>
          </Space>
        }
      />

      {token && (
        <Alert
          type="warning"
          showIcon
          closable
          onClose={() => setToken(null)}
          style={{ marginBottom: 16 }}
          message={`设备 ${token.ref} 的令牌（只显示这一次）`}
          description={
            <Space direction="vertical" size={4} style={{ width: '100%' }}>
              <Typography.Paragraph copyable={{ text: token.value }} style={{ marginBottom: 0 }}>
                <code>{token.value}</code>
              </Typography.Paragraph>
              <Typography.Text type="secondary">{token.notice}</Typography.Text>
            </Space>
          }
        />
      )}

      <PanelCard title="登记一台测试设备" hint="登记后把令牌写进设备本地配置，设备启动代理后才会变成在线">
        <Form form={form} layout="inline" onFinish={onRegister} initialValues={{ os_family: 'windows' }}>
          <Form.Item name="os_family" label="系统" rules={[{ required: true }]}>
            <Select
              style={{ width: 120 }}
              options={[
                { value: 'windows', label: 'Windows' },
                { value: 'android', label: 'Android' },
                { value: 'ios', label: 'iOS' },
              ]}
            />
          </Form.Item>
          <Form.Item name="model" label="型号">
            <Input placeholder="如 ThinkPad / Pixel 8" style={{ width: 180 }} />
          </Form.Item>
          <Form.Item name="os_version" label="系统版本">
            <Input placeholder="如 Windows 11 / Android 14" style={{ width: 170 }} />
          </Form.Item>
          <Form.Item name="note" label="备注">
            <Input placeholder="这台机器用来做什么测试" style={{ width: 220 }} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={busy} icon={<MobileOutlined />}>
              登记设备
            </Button>
          </Form.Item>
        </Form>
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard title="设备台账" hint={`${devices.length} 台`}>
        <Table
          rowKey="device_ref"
          size="small"
          loading={loading}
          dataSource={devices}
          columns={columns}
          pagination={false}
          locale={{ emptyText: <Empty description="还没有登记设备" /> }}
        />
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard title="客户端下载" hint="只列真实存在的构建产物；没构建就显示构建命令">
        <Table
          rowKey="os_family"
          size="small"
          pagination={false}
          dataSource={downloads}
          columns={[
            { title: '平台', dataIndex: 'label', width: 200 },
            {
              title: '产物',
              dataIndex: 'available',
              width: 160,
              render: (available: boolean, row) =>
                available ? <Tag color="green">{row.filename}</Tag> : <Tag>未构建</Tag>,
            },
            {
              title: '下载 / 构建方式',
              render: (_v, row) =>
                row.available && row.download_path ? (
                  <a href={row.download_path} target="_blank" rel="noreferrer">
                    下载 {row.filename}
                  </a>
                ) : (
                  <Typography.Text type="secondary">{row.build_hint}</Typography.Text>
                ),
            },
          ]}
        />
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard title="最近事件" hint="注册 / 心跳 / 授权 / 任务 / 结果，全部落库">
        <Table
          rowKey={(row) => `${row.created_at}-${row.event_type}-${row.message}`}
          size="small"
          pagination={false}
          dataSource={events}
          columns={[
            { title: '时间', dataIndex: 'created_at', width: 200 },
            { title: '设备', dataIndex: 'device_ref', width: 120, render: (v: string) => v ?? '—' },
            { title: '类型', dataIndex: 'event_type', width: 120, render: (v: string) => <Tag>{v}</Tag> },
            { title: '事件', dataIndex: 'message' },
          ]}
          locale={{ emptyText: <Empty description="还没有事件" /> }}
        />
      </PanelCard>

      <Drawer
        width={720}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail ? `设备详情 ${detail.device_ref}` : '设备详情'}
      >
        {detail && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="系统">{detail.os_family}</Descriptions.Item>
              <Descriptions.Item label="状态">{STATUS_TAG[detail.status]?.text ?? detail.status}</Descriptions.Item>
              <Descriptions.Item label="型号">{detail.model ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="系统版本">{detail.os_version ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="代理版本">{detail.agent_version ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="最后心跳">{detail.last_heartbeat ?? '从未心跳'}</Descriptions.Item>
              <Descriptions.Item label="登记人">{detail.owner ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="备注">{detail.note ?? '—'}</Descriptions.Item>
            </Descriptions>

            <PanelCard title="授权历史" hint="谁在什么时候授予/撤销了什么">
              <Table
                rowKey={(row) => `${row.created_at}-${row.scope}-${row.action}`}
                size="small"
                pagination={false}
                dataSource={detail.consents}
                columns={[
                  { title: '时间', dataIndex: 'created_at', width: 190 },
                  { title: '范围', dataIndex: 'scope', width: 110, render: (v: LabScope) => SCOPE_LABEL[v] ?? v },
                  {
                    title: '动作',
                    dataIndex: 'action',
                    width: 90,
                    render: (v: string) => <Tag color={v === 'grant' ? 'green' : 'red'}>{v === 'grant' ? '授予' : '撤销'}</Tag>,
                  },
                  { title: '操作人', dataIndex: 'actor', width: 120 },
                  { title: '原因', dataIndex: 'reason' },
                ]}
                locale={{ emptyText: <Empty description="还没有授权记录" /> }}
              />
            </PanelCard>

            <PanelCard title="任务与结果" hint="只跑合成样本；结果带证据哈希">
              <Table
                rowKey="task_ref"
                size="small"
                pagination={false}
                dataSource={detail.tasks}
                columns={[
                  { title: '任务号', dataIndex: 'task_ref', width: 140 },
                  { title: '类型', dataIndex: 'kind', width: 130 },
                  {
                    title: '状态',
                    dataIndex: 'status',
                    width: 100,
                    render: (v: string) => <Tag color={v === 'DONE' ? 'green' : v === 'REJECTED' ? 'red' : 'blue'}>{v}</Tag>,
                  },
                  {
                    title: '证据哈希 / 拒收原因',
                    render: (_v, row) =>
                      row.result?.evidence?.sha256 ? (
                        <Typography.Text code>{row.result.evidence.sha256.slice(0, 24)}…</Typography.Text>
                      ) : (
                        (row.reject_reason ?? '—')
                      ),
                  },
                ]}
                locale={{ emptyText: <Empty description="还没有任务" /> }}
              />
            </PanelCard>

            <PanelCard title="设备事件" hint="最近 30 条">
              <Space direction="vertical" size={2}>
                {detail.events.length === 0 && <Typography.Text type="secondary">还没有事件</Typography.Text>}
                {detail.events.map((event) => (
                  <Typography.Text key={`${event.created_at}-${event.message}`} style={{ fontSize: 12 }}>
                    {event.created_at} · {event.message}
                  </Typography.Text>
                ))}
              </Space>
            </PanelCard>
          </Space>
        )}
      </Drawer>

      {guide && (
        <Typography.Paragraph type="secondary" style={{ marginTop: 16 }}>
          <ThunderboltOutlined /> {guide.what_it_does}
        </Typography.Paragraph>
      )}
    </>
  )
}
