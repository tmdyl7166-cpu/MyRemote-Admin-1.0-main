import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from 'antd'
import { LockOutlined, ReloadOutlined, SafetyCertificateOutlined, TeamOutlined, UnlockOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { isAdminUser, useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import {
  createAdminUser,
  listAdminUsers,
  listLimits,
  listPermissionCatalog,
  resetLimits,
  updateAdminUser,
  updateLimits,
  type AdminUserRow,
  type PermissionItem,
  type PlatformLimit,
} from '../services/admin'

const ROLE_TEXT: Record<string, string> = {
  admin: '管理员',
  operator: '普通测试用户',
  observer: '只读观察者',
}

const ROLE_COLOR: Record<string, string> = { admin: 'blue', operator: 'gold', observer: 'default' }

export default function AccessControlPage() {
  const { message } = App.useApp()
  const { session } = useAuth()
  const superuser = Boolean(session?.user.is_superuser)
  const [limits, setLimits] = useState<PlatformLimit[]>([])
  const [users, setUsers] = useState<AdminUserRow[]>([])
  const [catalog, setCatalog] = useState<PermissionItem[]>([])
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<AdminUserRow | null>(null)
  const [createForm] = Form.useForm()
  const [editForm] = Form.useForm()

  const load = useCallback(async () => {
    if (!superuser) return
    setLoading(true)
    try {
      const [limitRes, userRes, catalogRes] = await Promise.all([
        listLimits(),
        listAdminUsers(),
        listPermissionCatalog(),
      ])
      setLimits(limitRes.items)
      setUsers(userRes.items)
      setCatalog(catalogRes.items)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [message, superuser])

  useEffect(() => {
    load()
  }, [load])

  const groups = useMemo(() => {
    const map = new Map<string, PlatformLimit[]>()
    for (const item of limits) {
      const list = map.get(item.group) ?? []
      list.push(item)
      map.set(item.group, list)
    }
    return Array.from(map.entries())
  }, [limits])

  const saveLimit = async (item: PlatformLimit, value: boolean | number | string) => {
    setBusy(true)
    try {
      await updateLimits({ [item.key]: value })
      message.success(`「${item.label}」已更新，下一次请求即按新值判定`)
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onReset = async () => {
    setBusy(true)
    try {
      await resetLimits()
      message.success('已解除全部自定义限制，回到默认值')
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onCreate = async (values: Record<string, unknown>) => {
    setBusy(true)
    try {
      await createAdminUser({
        username: String(values.username),
        password: String(values.password),
        display_name: values.display_name ? String(values.display_name) : undefined,
        role: values.role as 'admin' | 'observer' | 'operator',
        permissions: (values.permissions as string[]) ?? [],
      })
      message.success('账号已创建')
      setCreateOpen(false)
      createForm.resetFields()
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onEdit = async (values: Record<string, unknown>) => {
    if (!editing) return
    setBusy(true)
    try {
      await updateAdminUser(editing.username, {
        display_name: values.display_name ? String(values.display_name) : undefined,
        role: values.role as string,
        permissions: (values.permissions as string[]) ?? [],
        password: values.password ? String(values.password) : undefined,
      })
      message.success('已更新，下一次登录/写操作即按新权限判定')
      setEditing(null)
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (!superuser || !isAdminUser(session?.user)) {
    return (
      <>
        <PageHeader title="限制中心与权限分配" subtitle="仅超级管理员可用" />
        <Alert
          type="warning"
          showIcon
          message="当前账号没有权限"
          description="这个页面用于设置平台级限制、解除限制和给普通用户分配模块权限，只有超级管理员（is_superuser）能操作。"
        />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="限制中心与权限分配"
        subtitle="超级管理员（夜灵）可以设置任何一项限制、一键解除全部限制，并给普通用户按模块分配写权限"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
              刷新
            </Button>
            <Button danger icon={<UnlockOutlined />} loading={busy} onClick={onReset}>
              解除全部限制
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        icon={<SafetyCertificateOutlined />}
        style={{ marginBottom: 16 }}
        message="这里的开关都是真开关"
        description="每一项都在后端代码里被真实读取：只读维护模式会拦住写请求；排队上限会让第 N+1 个任务返回 409；密码长度会真的拒绝短密码。解除限制＝删掉自定义值回到默认，默认值本身也会起作用。"
      />

      {groups.map(([group, items]) => (
        <PanelCard key={group} title={group} hint={`${items.length} 项`}>
          <Table
            rowKey="key"
            size="small"
            pagination={false}
            dataSource={items}
            columns={[
              {
                title: '限制项',
                dataIndex: 'label',
                width: 220,
                render: (label: string, row) => (
                  <Space direction="vertical" size={0}>
                    <Typography.Text strong>{label}</Typography.Text>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {row.key}
                    </Typography.Text>
                  </Space>
                ),
              },
              { title: '说明', dataIndex: 'description' },
              {
                title: '当前值',
                dataIndex: 'value',
                width: 150,
                render: (value: boolean | number | string, row) =>
                  typeof value === 'boolean' ? (
                    <Switch
                      checked={value}
                      loading={busy}
                      checkedChildren="开"
                      unCheckedChildren="关"
                      onChange={(next) => saveLimit(row, next)}
                    />
                  ) : (
                    <InputNumber
                      min={0}
                      defaultValue={Number(value)}
                      onBlur={(event) => {
                        const next = Number(event.target.value)
                        if (Number.isFinite(next) && next !== Number(value)) saveLimit(row, next)
                      }}
                    />
                  ),
              },
              {
                title: '默认 / 来源',
                width: 170,
                render: (_v, row) => (
                  <Space direction="vertical" size={0}>
                    <Typography.Text>{String(row.default)}</Typography.Text>
                    <Tag color={row.source === 'db' ? 'orange' : 'default'}>
                      {row.source === 'db' ? '已自定义' : '默认值'}
                    </Tag>
                  </Space>
                ),
              },
              {
                title: '最后修改',
                width: 180,
                render: (_v, row) => (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {row.updated_by ? `${row.updated_by} · ` : ''}
                    {row.updated_at ?? '—'}
                  </Typography.Text>
                ),
              },
            ]}
          />
        </PanelCard>
      ))}

      <div style={{ height: 16 }} />

      <PanelCard
        title={
          <span>
            <TeamOutlined /> 账号与模块权限
          </span>
        }
        hint={`${users.length} 个账号`}
        extra={
          <Button type="primary" icon={<LockOutlined />} onClick={() => setCreateOpen(true)}>
            新建账号
          </Button>
        }
      >
        <Table
          rowKey="username"
          size="small"
          pagination={false}
          dataSource={users}
          columns={[
            {
              title: '账号',
              dataIndex: 'username',
              render: (username: string, row) => (
                <Space direction="vertical" size={0}>
                  <Typography.Text strong>{username}</Typography.Text>
                  <Typography.Text type="secondary">{row.display_name ?? '未设置展示名'}</Typography.Text>
                </Space>
              ),
            },
            {
              title: '角色',
              dataIndex: 'role',
              width: 150,
              render: (role: string) => <Tag color={ROLE_COLOR[role]}>{ROLE_TEXT[role] ?? role}</Tag>,
            },
            {
              title: '模块写权限',
              dataIndex: 'permissions',
              render: (permissions: string[], row) =>
                row.role !== 'operator' ? (
                  <Typography.Text type="secondary">{row.role === 'admin' ? '管理员不受模块限制' : '只读，无可写模块'}</Typography.Text>
                ) : permissions.length ? (
                  permissions.map((key) => <Tag key={key}>{catalog.find((c) => c.key === key)?.label ?? key}</Tag>)
                ) : (
                  <Tag>未授予（不能写）</Tag>
                ),
            },
            {
              title: '状态',
              dataIndex: 'is_active',
              width: 100,
              render: (active: boolean) => <Tag color={active ? 'green' : 'red'}>{active ? '启用' : '停用'}</Tag>,
            },
            {
              title: '操作',
              width: 110,
              render: (_v, row) => (
                <Button
                  size="small"
                  onClick={() => {
                    setEditing(row)
                    editForm.setFieldsValue({
                      display_name: row.display_name ?? '',
                      role: row.role,
                      permissions: row.permissions,
                      password: '',
                    })
                  }}
                >
                  编辑
                </Button>
              ),
            },
          ]}
        />
      </PanelCard>

      <Modal
        open={createOpen}
        title="新建账号"
        okText="创建"
        confirmLoading={busy}
        onCancel={() => setCreateOpen(false)}
        onOk={() => createForm.submit()}
      >
        <Form form={createForm} layout="vertical" onFinish={onCreate} initialValues={{ role: 'operator', permissions: [] }}>
          <Form.Item name="username" label="登录名" rules={[{ required: true }]}>
            <Input placeholder="如 yeling-user" />
          </Form.Item>
          <Form.Item name="display_name" label="展示名">
            <Input placeholder="界面上显示的名字" />
          </Form.Item>
          <Form.Item name="password" label="初始密码（至少 8 位）" rules={[{ required: true, min: 8 }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item name="role" label="角色" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'observer', label: '只读观察者（只能看）' },
                { value: 'operator', label: '普通测试用户（按模块授予写权限）' },
                { value: 'admin', label: '管理员（不受模块限制）' },
              ]}
            />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(prev, next) => prev.role !== next.role}>
            {({ getFieldValue }) =>
              getFieldValue('role') === 'operator' ? (
                <Form.Item name="permissions" label="模块写权限">
                  <Checkbox.Group
                    options={catalog.map((item) => ({ value: item.key, label: `${item.label}（${item.what}）` }))}
                  />
                </Form.Item>
              ) : null
            }
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={Boolean(editing)}
        title={editing ? `编辑账号 ${editing.username}` : '编辑账号'}
        okText="保存"
        confirmLoading={busy}
        onCancel={() => setEditing(null)}
        onOk={() => editForm.submit()}
      >
        <Form form={editForm} layout="vertical" onFinish={onEdit}>
          <Form.Item name="display_name" label="展示名">
            <Input />
          </Form.Item>
          <Form.Item name="role" label="角色">
            <Select
              options={[
                { value: 'observer', label: '只读观察者' },
                { value: 'operator', label: '普通测试用户' },
                { value: 'admin', label: '管理员' },
              ]}
            />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(prev, next) => prev.role !== next.role}>
            {({ getFieldValue }) =>
              getFieldValue('role') === 'operator' ? (
                <Form.Item name="permissions" label="模块写权限">
                  <Checkbox.Group
                    options={catalog.map((item) => ({ value: item.key, label: `${item.label}（${item.what}）` }))}
                  />
                </Form.Item>
              ) : null
            }
          </Form.Item>
          <Form.Item name="password" label="重置密码（留空不改，至少 8 位）">
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </>
  )
}
