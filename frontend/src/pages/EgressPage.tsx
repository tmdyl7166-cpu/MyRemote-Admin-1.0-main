import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Descriptions,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  ApiOutlined,
  CheckCircleOutlined,
  CloudDownloadOutlined,
  DeleteOutlined,
  GlobalOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import {
  activateEgressProfile,
  createEgressProfile,
  deactivateEgressProfile,
  deleteEgressProfile,
  getExitIp,
  listEgressProfiles,
  testEgressProfile,
  type EgressProfilePayload,
} from '../services/egress'
import type { EgressProfile, ExitIpResponse } from '../types/api'

const KIND_HINT: Record<string, string> = {
  proxy: '出口走的代理地址，例如 http://127.0.0.1:8080 或 socks5 代理网关。代理模式下无法校验对端 IP，必须确认该豁免才能启用。',
  proxy_pool_api: '代理池的取 IP 接口地址，例如 http://127.0.0.1:5010/get_all/；测试时会把返回里的 IP 解析出来。',
  ip_lookup: '用来查“我现在从哪个 IP 出网”的接口，例如 https://api.ipify.org?format=json。',
  certificate: '自签 CA 或双向 TLS 证书：填证书文件路径，不把证书内容存进数据库。',
}

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  unverified: { color: 'default', text: '未测试' },
  passed: { color: 'green', text: '测试通过' },
  failed: { color: 'red', text: '测试失败' },
}

const TEST_TARGET_HINT: Record<string, string> = {
  proxy: '测试目标填一个你能访问的网址（默认本机 8020）',
  proxy_pool_api: '测试目标可留空，直接测取 IP 接口',
  ip_lookup: '测试目标可留空，直接测查询接口',
  certificate: '测试目标填 https 地址，验证证书能不能校验通过',
}

function asText(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

export default function EgressPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const admin = isAdminUser(session?.user)

  const [profiles, setProfiles] = useState<EgressProfile[]>([])
  const [exitIp, setExitIp] = useState<ExitIpResponse | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [form] = Form.useForm<EgressProfilePayload & { kind: string }>()
  const kind = Form.useWatch('kind', form) ?? 'proxy'

  const load = useCallback(async () => {
    setLoadError(null)
    try {
      const [list, ip] = await Promise.all([listEgressProfiles(), getExitIp()])
      setProfiles(list.profiles)
      setExitIp(ip)
    } catch (err) {
      setLoadError(errorMessage(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const onCreate = async () => {
    try {
      const values = await form.validateFields()
      const created = await createEgressProfile(values)
      message.success(`${created.profile_id} 已创建（${created.kind_label}）`)
      setFormOpen(false)
      form.resetFields()
      await load()
    } catch (err) {
      if (err && typeof err === 'object' && 'errorFields' in err) return
      message.error(`创建失败：${errorMessage(err)}`)
    }
  }

  const runAction = async (key: string, action: () => Promise<string>) => {
    setBusy(key)
    try {
      message.success(await action())
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(null)
    }
  }

  const columns: TableColumnsType<EgressProfile> = useMemo(
    () => [
      {
        title: '配置',
        key: 'name',
        render: (_, row) => (
          <Space direction="vertical" size={2}>
            <Space size={6}>
              <Typography.Text strong>{row.name}</Typography.Text>
              {row.is_active && <Tag color="green">当前生效</Tag>}
            </Space>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {row.profile_id} · {row.kind_label}
            </Typography.Text>
          </Space>
        ),
      },
      {
        title: '地址 / 文件',
        key: 'endpoint',
        render: (_, row) => (
          <Space direction="vertical" size={2}>
            <Typography.Text style={{ fontSize: 12 }}>{row.endpoint ?? '—'}</Typography.Text>
            {row.ca_bundle_path && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                CA：{row.ca_bundle_path}
              </Typography.Text>
            )}
            {row.client_cert_path && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                客户端证书：{row.client_cert_path}
              </Typography.Text>
            )}
            {row.auth_ref && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                凭据引用：{row.auth_ref}（{row.auth_configured ? '已取到' : '环境变量未设置'}）
              </Typography.Text>
            )}
          </Space>
        ),
      },
      {
        title: '状态',
        key: 'status',
        width: 130,
        render: (_, row) => (
          <Space direction="vertical" size={2}>
            <Tag color={STATUS_TAG[row.status]?.color}>{STATUS_TAG[row.status]?.text ?? row.status}</Tag>
            {row.last_test_at && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {new Date(row.last_test_at).toLocaleString()}
              </Typography.Text>
            )}
          </Space>
        ),
      },
      {
        title: '操作',
        key: 'actions',
        width: 240,
        render: (_, row) => (
          <Space wrap size={4}>
            <Button
              size="small"
              icon={<ThunderboltOutlined />}
              loading={busy === `test-${row.profile_id}`}
              disabled={!admin}
              onClick={() =>
                void runAction(`test-${row.profile_id}`, async () => {
                  const res = await testEgressProfile(row.profile_id)
                  const ok = res.result.ok === true
                  return `${row.profile_id} 测试${ok ? '通过' : '失败'}：${asText(res.result.detail)}`
                })
              }
            >
              测试
            </Button>
            {row.is_active ? (
              <Button
                size="small"
                loading={busy === `off-${row.profile_id}`}
                disabled={!admin}
                onClick={() =>
                  void runAction(`off-${row.profile_id}`, async () => {
                    const res = await deactivateEgressProfile(row.profile_id)
                    return res.detail
                  })
                }
              >
                停用
              </Button>
            ) : (
              <Button
                size="small"
                type="primary"
                loading={busy === `on-${row.profile_id}`}
                disabled={!admin}
                onClick={() =>
                  void runAction(`on-${row.profile_id}`, async () => {
                    const res = await activateEgressProfile(row.profile_id)
                    return res.detail
                  })
                }
              >
                启用
              </Button>
            )}
            <Popconfirm
              title="删除这个配置？"
              onConfirm={() =>
                void runAction(`del-${row.profile_id}`, async () => {
                  await deleteEgressProfile(row.profile_id)
                  return `${row.profile_id} 已删除`
                })
              }
              disabled={!admin}
            >
              <Button size="small" danger icon={<DeleteOutlined />} disabled={!admin} />
            </Popconfirm>
          </Space>
        ),
      },
    ],
    [admin, busy],
  )

  const lastTest = profiles.find((row) => row.last_test_result)?.last_test_result

  return (
    <div>
      <PageHeader
        title="攻击方出口与证书"
        subtitle="给自己配出口：走哪个代理、代理池从哪个接口取 IP、用哪个接口查公网 IP、自签 CA 或双向 TLS 证书放哪。只存引用和路径，密码与密钥永远不落库。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<CloudDownloadOutlined />}
              disabled={!admin}
              onClick={() => {
                form.resetFields()
                form.setFieldsValue({ kind: 'proxy', verify_tls: true, waiver_acknowledged: false })
                setFormOpen(true)
              }}
            >
              新建配置
            </Button>
          </Space>
        }
      />

      {!admin && <Alert type="info" showIcon message="观察者只读：可以查看配置与测试结论，不能新建、启用或删除。" style={{ marginBottom: 12 }} />}
      {loadError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
          message="加载出口配置失败"
          description={loadError}
          action={
            <Button size="small" onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <PanelCard title="当前出口" hint="同一个类型同时只有一个生效项">
        <Descriptions size="small" column={2} bordered>
          <Descriptions.Item label="生效代理">
            {exitIp?.active_proxy ? `${exitIp.active_proxy.name}（${exitIp.active_proxy.endpoint}）` : '未配置，直连出网'}
          </Descriptions.Item>
          <Descriptions.Item label="入口 IP 查询">
            {exitIp?.configured ? `已配置 · 当前 ${exitIp.ip ?? '未解析出'}（${exitIp.detail}）` : '未配置'}
          </Descriptions.Item>
          <Descriptions.Item label="IP 固定校验">
            {exitIp?.active_proxy
              ? '代理模式：对端 IP 固定校验被豁免，结果里会标注 pinning_waived=true'
              : '直连模式：请求仍按目标固定解析 IP 校验'}
          </Descriptions.Item>
          <Descriptions.Item label="密钥口径">
            数据库只存环境变量名（auth_ref）与证书文件路径，密码 / API Key / 私钥不入库、不回显
          </Descriptions.Item>
        </Descriptions>
      </PanelCard>

      <div style={{ marginTop: 16 }}>
        <PanelCard title={`配置列表（${profiles.length}）`} hint="先测试通过，再启用；启用后所有真实抓取都走这个出口">
          {profiles.length === 0 ? (
            <Empty description="还没有出口配置，点右上角「新建配置」" />
          ) : (
            <Table rowKey="profile_id" size="small" dataSource={profiles} columns={columns} pagination={false} />
          )}
        </PanelCard>
      </div>

      {lastTest && (
        <div style={{ marginTop: 16 }}>
          <PanelCard title="最近一次测试结论" hint="测试是真实请求，失败原因原样展示">
            <Alert
              type={lastTest.ok ? 'success' : 'error'}
              showIcon
              icon={lastTest.ok ? <CheckCircleOutlined /> : undefined}
              message={asText(lastTest.detail) || '（无描述）'}
              description={
                <Space direction="vertical" size={2}>
                  <Typography.Text style={{ fontSize: 12 }}>目标：{asText(lastTest.target) || '—'}</Typography.Text>
                  {lastTest.exit_ip ? (
                    <Typography.Text style={{ fontSize: 12 }}>出口 IP：{asText(lastTest.exit_ip)}</Typography.Text>
                  ) : null}
                  {lastTest.pinning_waived === true && (
                    <Typography.Text style={{ fontSize: 12 }}>已记录豁免：{asText(lastTest.waiver_note)}</Typography.Text>
                  )}
                </Space>
              }
            />
          </PanelCard>
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <PanelCard title="四种配置分别是什么" hint="按需要配，不用全配">
          <Space direction="vertical" size={8} style={{ width: '100%' }}>
            {Object.entries(KIND_HINT).map(([key, text]) => (
              <Space key={key} align="start">
                {key === 'certificate' ? <SafetyCertificateOutlined /> : key === 'ip_lookup' ? <GlobalOutlined /> : <ApiOutlined />}
                <Typography.Text>
                  <Typography.Text strong>{key}</Typography.Text>：{text}
                </Typography.Text>
              </Space>
            ))}
          </Space>
        </PanelCard>
      </div>

      <Modal
        open={formOpen}
        title="新建出口配置"
        onCancel={() => setFormOpen(false)}
        onOk={() => void onCreate()}
        okText="创建"
        destroyOnClose
      >
        <Form form={form} layout="vertical" initialValues={{ kind: 'proxy', verify_tls: true }}>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '给配置起个名字' }]}>
            <Input placeholder="例如：住宅代理-菲律宾 / 自签 CA" />
          </Form.Item>
          <Form.Item name="kind" label="类型" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'proxy', label: '出口代理（proxy）' },
                { value: 'proxy_pool_api', label: '代理池 API（proxy_pool_api）' },
                { value: 'ip_lookup', label: '出口 IP 查询（ip_lookup）' },
                { value: 'certificate', label: '证书 / 自签 CA（certificate）' },
              ]}
            />
          </Form.Item>
          <Alert type="info" showIcon style={{ marginBottom: 12 }} message={KIND_HINT[kind]} />
          {kind !== 'certificate' && (
            <Form.Item
              name="endpoint"
              label="接口地址"
              rules={[{ required: true, message: '填写 http/https 地址' }]}
            >
              <Input placeholder={kind === 'proxy' ? 'http://127.0.0.1:8080' : 'https://api.ipify.org?format=json'} />
            </Form.Item>
          )}
          <Form.Item name="auth_ref" label="凭据引用（环境变量名）" extra="代理密码 / 池 API Key 只写环境变量名，例如 MY_PROXY_CRED=user:pass">
            <Input placeholder="MY_PROXY_CRED" />
          </Form.Item>
          {(kind === 'certificate' || kind === 'proxy') && (
            <Form.Item name="ca_bundle_path" label="CA 证书文件路径">
              <Input placeholder="D:\certs\ca.pem" />
            </Form.Item>
          )}
          {(kind === 'certificate' || kind === 'proxy') && (
            <>
              <Form.Item name="client_cert_path" label="客户端证书路径（双向 TLS）">
                <Input placeholder="D:\certs\client.pem" />
              </Form.Item>
              <Form.Item name="client_key_path" label="客户端私钥路径">
                <Input placeholder="D:\certs\client.key" />
              </Form.Item>
            </>
          )}
          <Form.Item name="verify_tls" label="校验 TLS 证书" valuePropName="checked">
            <Switch />
          </Form.Item>
          {kind === 'proxy' && (
            <Form.Item
              name="waiver_acknowledged"
              label="确认「对端 IP 固定校验豁免」"
              valuePropName="checked"
              extra="代理模式下对端是代理而不是目标，无法校验目标 IP；确认后测试结果会固定记录该豁免"
              rules={[
                {
                  validator: (_, value) =>
                    value ? Promise.resolve() : Promise.reject(new Error('代理配置必须确认该豁免')),
                },
              ]}
            >
              <Switch />
            </Form.Item>
          )}
          <Form.Item name="notes" label="备注">
            <Input.TextArea rows={2} placeholder="服务商、用途、过期时间等" />
          </Form.Item>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {TEST_TARGET_HINT[kind]}
          </Typography.Text>
        </Form>
      </Modal>
    </div>
  )
}
