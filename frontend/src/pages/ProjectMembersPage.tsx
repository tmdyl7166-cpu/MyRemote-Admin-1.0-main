import { useCallback, useEffect, useMemo, useState } from 'react'
import { Alert, App, Button, Form, Modal, Popconfirm, Select, Space, Table, Tag, Typography } from 'antd'
import {
  DeploymentUnitOutlined,
  ProjectOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  TeamOutlined,
  UserAddOutlined,
} from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { apiRequest, errorMessage } from '../services/http'
import {
  assignProjectMember,
  assignScopeOwner,
  getProjectScopeHandover,
  listAdminRoles,
  listProjectMembers,
  listUnassignedScope,
  removeProjectMember,
  setProjectMemberActive,
  type AdminRoleRow,
  type ProjectMemberRow,
  type ScopeGroup,
} from '../services/admin'

/**
 * 项目成员与角色管理（TASK-AUTH-002 / 005 前端）
 *
 * 全部数据来自真实接口，未使用任何静态模拟数据：
 * - GET    /admin/roles                 角色与权限矩阵
 * - GET    /admin/members?campaign_id=  项目成员（含停用）
 * - POST   /admin/members              添加成员（分配项目角色）
 * - PATCH  /admin/members/{id}         启用 / 停用
 * - DELETE /admin/members/{id}         移除
 * - GET    /admin/project-scope/handover   授权初始化清单（只读，不自动分配）
 * - GET    /admin/project-scope/unassigned 待归属数据
 * - POST   /admin/project-scope/assign     显式归属
 * - GET    /developer-center/audit?action=member  成员操作记录（真实审计）
 *
 * 权限：后端全部要求超级管理员。前端不做"隐藏菜单就算控制"，
 * 非管理员会看到后端真实返回的 403 内容。
 *
 * 注意：后端**没有"修改角色"接口**（语义上改角色 = 移除旧角色 + 分配新角色），
 * 本页按该语义实现，并在界面上明确提示，不擅自扩展接口语义。
 */

const ROLE_TEXT: Record<string, string> = {
  superadmin: '超级管理员（全局）',
  redteam: '红方',
  blueteam: '蓝方',
  observer: '观察方',
}

const ROLE_COLOR: Record<string, string> = {
  superadmin: 'purple',
  redteam: 'red',
  blueteam: 'blue',
  observer: 'default',
}

interface HandoverProject {
  campaign_id: string
  campaign_code?: string | null
  name: string
  status?: string | null
  member_count: number
}

interface HandoverUser {
  user_id: string
  username: string
  display_name?: string | null
  legacy_role?: string | null
  is_superuser: boolean
  is_active: boolean
}

interface AuditRow {
  audit_id: string
  action: string
  target_type: string
  target_ref?: string | null
  actor_name?: string | null
  result?: string | null
  created_at?: string | null
  after?: Record<string, unknown> | null
}

export default function ProjectMembersPage() {
  const { message } = App.useApp()
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [forbidden, setForbidden] = useState<string | null>(null)
  const [roles, setRoles] = useState<AdminRoleRow[]>([])
  const [members, setMembers] = useState<ProjectMemberRow[]>([])
  const [projects, setProjects] = useState<HandoverProject[]>([])
  const [usersWithoutProject, setUsersWithoutProject] = useState<HandoverUser[]>([])
  const [scopeGroups, setScopeGroups] = useState<ScopeGroup[]>([])
  const [scopePolicy, setScopePolicy] = useState('')
  const [audits, setAudits] = useState<AuditRow[]>([])
  const [projectFilter, setProjectFilter] = useState<string | undefined>(undefined)
  const [addOpen, setAddOpen] = useState(false)
  const [assigning, setAssigning] = useState<{ resource: string; ref: string } | null>(null)
  const [reassigning, setReassigning] = useState<ProjectMemberRow | null>(null)
  const [addForm] = Form.useForm()
  const [reassignForm] = Form.useForm()
  const [assignForm] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [roleRes, memberRes, handoverRes, scopeRes, auditRes] = await Promise.all([
        listAdminRoles(),
        listProjectMembers(projectFilter),
        getProjectScopeHandover(),
        listUnassignedScope(),
        apiRequest<{ items: AuditRow[]; total: number }>('/developer-center/audit?action=member&limit=50'),
      ])
      setRoles(roleRes.items)
      setMembers(memberRes.items)
      setProjects(handoverRes.projects)
      setUsersWithoutProject(handoverRes.users_without_project as unknown as HandoverUser[])
      setScopeGroups(scopeRes.groups)
      setScopePolicy(scopeRes.policy)
      setAudits(auditRes.items)
      setForbidden(null)
    } catch (err) {
      const status = (err as { status?: number }).status
      if (status === 403) {
        // 展示后端真实 403 文案，而不是前端自己编一句"无权限"
        setForbidden(errorMessage(err))
        setMembers([])
        setRoles([])
        setProjects([])
        setScopeGroups([])
        setAudits([])
      } else {
        message.error(errorMessage(err))
      }
    } finally {
      setLoading(false)
    }
  }, [message, projectFilter])

  useEffect(() => {
    load()
  }, [load])

  const projectRoles = useMemo(() => roles.filter((role) => role.scope === 'PROJECT'), [roles])
  const projectOptions = useMemo(
    () =>
      projects.map((project) => ({
        value: project.campaign_id,
        label: `${project.name}（${project.campaign_code ?? project.campaign_id.slice(0, 8)}）· ${project.member_count} 人`,
      })),
    [projects],
  )

  const onCreate = async (values: { campaign_id: string; username: string; role_code: string }) => {
    setBusy(true)
    try {
      const row = await assignProjectMember(values)
      message.success(`已把 ${row.username ?? values.username} 加入项目，角色 ${ROLE_TEXT[values.role_code] ?? values.role_code}`)
      setAddOpen(false)
      addForm.resetFields()
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onToggleActive = async (row: ProjectMemberRow, isActive: boolean) => {
    setBusy(true)
    try {
      await setProjectMemberActive(row.id, isActive)
      message.success(isActive ? '已启用该成员关系' : '已停用，该账号立即失去这个项目的访问权')
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onRemove = async (row: ProjectMemberRow) => {
    setBusy(true)
    try {
      await removeProjectMember(row.id)
      message.success('已移除该成员关系')
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onReassign = async (values: { role_code: string }) => {
    if (!reassigning) return
    if (values.role_code === reassigning.role_code) {
      message.info('角色未变化，无需调整')
      return
    }
    setBusy(true)
    try {
      // 后端没有"改角色"接口：先移除旧关系，再按新角色分配（两次调用都各自写审计）
      await removeProjectMember(reassigning.id)
      await assignProjectMember({
        campaign_id: reassigning.campaign_id,
        username: reassigning.username ?? '',
        role_code: values.role_code,
      })
      message.success(`已把 ${reassigning.username} 的角色改为 ${ROLE_TEXT[values.role_code] ?? values.role_code}`)
      setReassigning(null)
      reassignForm.resetFields()
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const onAssignScope = async (values: { campaign_id: string }) => {
    if (!assigning) return
    setBusy(true)
    try {
      const result = await assignScopeOwner({ ...assigning, campaign_id: values.campaign_id })
      message.success(`已归属到项目 ${result.campaign_code ?? result.project_id}`)
      setAssigning(null)
      assignForm.resetFields()
      await load()
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (forbidden) {
    return (
      <>
        <PageHeader title="项目成员与角色" subtitle="项目成员关系、角色权限与授权初始化清单" />
        <Alert
          type="warning"
          showIcon
          message="403 · 当前账号没有权限"
          description={`后端返回：${forbidden}。成员与角色管理只对超级管理员开放，请用超级管理员账号登录后操作。`}
        />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="项目成员与角色"
        subtitle="同一套 RBAC：项目成员关系决定能进哪些项目，角色决定在里面能做什么（本页只调用现有接口）"
        extra={
          <Space>
            <Select
              allowClear
              style={{ width: 300 }}
              placeholder="按项目过滤成员"
              value={projectFilter}
              onChange={setProjectFilter}
              options={projectOptions}
            />
            <Button icon={<ReloadOutlined />} loading={loading} onClick={load}>
              刷新
            </Button>
            <Button type="primary" icon={<UserAddOutlined />} onClick={() => setAddOpen(true)}>
              添加成员
            </Button>
          </Space>
        }
      />

      <PanelCard
        title={
          <span>
            <TeamOutlined /> 项目成员
          </span>
        }
        hint={`${members.length} 条成员关系${projectFilter ? '（已按项目过滤）' : ''}`}
      >
        <Table
          rowKey="id"
          size="small"
          loading={loading}
          pagination={{ pageSize: 10, hideOnSinglePage: true }}
          dataSource={members}
          columns={[
            {
              title: '成员',
              render: (_v, row) => (
                <Space direction="vertical" size={0}>
                  <Typography.Text strong>{row.username ?? '（用户已删除）'}</Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {row.display_name ?? '未设置展示名'}
                  </Typography.Text>
                </Space>
              ),
            },
            {
              title: '项目',
              width: 240,
              render: (_v, row) => (
                <Space direction="vertical" size={0}>
                  <Typography.Text>{row.project_name ?? '（项目不存在）'}</Typography.Text>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {row.campaign_code ?? row.campaign_id}
                  </Typography.Text>
                </Space>
              ),
            },
            {
              title: '角色',
              width: 140,
              render: (_v, row) => (
                <Tag color={ROLE_COLOR[row.role_code ?? ''] ?? 'default'}>
                  {ROLE_TEXT[row.role_code ?? ''] ?? row.role_name ?? row.role_code ?? '未知'}
                </Tag>
              ),
            },
            {
              title: '状态',
              width: 100,
              render: (_v, row) => (
                <Tag color={row.is_active ? 'green' : 'red'}>{row.is_active ? '启用' : '已停用'}</Tag>
              ),
            },
            {
              title: '最近变更',
              width: 190,
              render: (_v, row) => (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {row.updated_at ?? row.created_at ?? '—'}
                </Typography.Text>
              ),
            },
            {
              title: '操作',
              width: 240,
              render: (_v, row) => (
                <Space size={4} wrap>
                  <Button size="small" onClick={() => setReassigning(row)}>
                    改角色
                  </Button>
                  <Button size="small" loading={busy} onClick={() => onToggleActive(row, !row.is_active)}>
                    {row.is_active ? '停用' : '启用'}
                  </Button>
                  <Popconfirm
                    title="移除后该账号立即失去这个项目"
                    description="移除是物理删除成员关系；只想临时收回权限请用「停用」。"
                    okText="确认移除"
                    cancelText="取消"
                    onConfirm={() => onRemove(row)}
                  >
                    <Button size="small" danger>
                      移除
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
          locale={{ emptyText: '还没有任何项目成员关系：用「添加成员」按项目分配角色' }}
        />
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard
        title={
          <span>
            <SafetyCertificateOutlined /> 角色与权限详情
          </span>
        }
        hint={`${roles.length} 个角色（GLOBAL 只有 superadmin，其余通过项目成员关系分配）`}
      >
        <Table
          rowKey="code"
          size="small"
          pagination={false}
          dataSource={roles}
          columns={[
            {
              title: '角色',
              width: 200,
              render: (_v, row) => (
                <Space direction="vertical" size={0}>
                  <Space size={6}>
                    <Tag color={ROLE_COLOR[row.code] ?? 'default'}>{row.name}</Tag>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {row.code}
                    </Typography.Text>
                  </Space>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {row.scope === 'GLOBAL' ? '全局作用域' : '项目作用域'}
                  </Typography.Text>
                </Space>
              ),
            },
            {
              title: '权限码',
              render: (_v, row) => (
                <Space size={[4, 4]} wrap>
                  {row.permissions.map((code) => (
                    <Tag key={code} color={code.endsWith('.write') ? 'gold' : 'default'}>
                      {code}
                    </Tag>
                  ))}
                </Space>
              ),
            },
            {
              title: '数量',
              width: 90,
              render: (_v, row) => <Typography.Text strong>{row.permission_count}</Typography.Text>,
            },
          ]}
        />
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard
        title={
          <span>
            <ProjectOutlined /> 授权初始化清单
          </span>
        }
        hint="只输出清单，系统不会自动给任何账号分配项目"
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="为什么需要管理员确认"
          description="项目成员关系决定业务数据的可见范围。系统不会把历史账号自动塞进某个项目，也不会直接改数据库；下面的账号需要管理员在「添加成员」里逐个指定项目与角色（每次都会写审计）。"
        />
        <Table
          rowKey="user_id"
          size="small"
          pagination={{ pageSize: 8, hideOnSinglePage: true }}
          dataSource={usersWithoutProject}
          columns={[
            { title: '账号', dataIndex: 'username', width: 200 },
            {
              title: '展示名',
              width: 160,
              render: (_v, row) => row.display_name ?? '—',
            },
            {
              title: '旧字段角色',
              width: 140,
              render: (_v, row) => <Tag>{row.legacy_role ?? '—'}</Tag>,
            },
            {
              title: '说明',
              render: (_v, row) =>
                row.is_superuser
                  ? '超级管理员是 GLOBAL 作用域，不需要项目成员关系'
                  : '没有有效项目成员关系：登录后看不到任何项目业务数据，需要管理员分配',
            },
          ]}
          locale={{ emptyText: '所有账号都已有项目归属' }}
        />
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard
        title={
          <span>
            <DeploymentUnitOutlined /> 待归属历史数据
          </span>
        }
        hint={scopePolicy || '历史数据不自动猜测归属'}
      >
        {scopeGroups.length === 0 ? (
          <Typography.Text type="secondary">没有待归属数据（或当前没有权限查看）</Typography.Text>
        ) : (
          <Space direction="vertical" style={{ width: '100%' }} size={12}>
            {scopeGroups.map((group) => (
              <div key={group.resource}>
                <Space style={{ marginBottom: 6 }}>
                  <Typography.Text strong>{group.resource}</Typography.Text>
                  <Tag color={group.unassigned ? 'orange' : 'green'}>
                    待归属 {group.unassigned} 条
                  </Tag>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    表 {group.table}
                  </Typography.Text>
                </Space>
                {group.items.length > 0 && (
                  <Table
                    rowKey="ref"
                    size="small"
                    pagination={false}
                    dataSource={group.items}
                    columns={[
                      { title: '编号', dataIndex: 'ref', width: 180 },
                      { title: '内容', render: (_v, row) => row.label ?? '—' },
                      {
                        title: '环境推导提示',
                        width: 260,
                        render: (_v, row) =>
                          row.derivable_project_hint ? (
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              {row.derivable_project_hint.project_name ?? row.derivable_project_hint.campaign_id}
                              （仅提示，不自动采用）
                            </Typography.Text>
                          ) : (
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              无可推导项目
                            </Typography.Text>
                          ),
                      },
                      {
                        title: '操作',
                        width: 110,
                        render: (_v, row) => (
                          <Button
                            size="small"
                            onClick={() => {
                              setAssigning({ resource: group.resource, ref: row.ref })
                              assignForm.resetFields()
                            }}
                          >
                            归属
                          </Button>
                        ),
                      },
                    ]}
                  />
                )}
              </div>
            ))}
          </Space>
        )}
      </PanelCard>

      <div style={{ height: 16 }} />

      <PanelCard title="成员操作记录" hint="来自 audit_log（action 以 member 开头），只追加不改写">
        <Table
          rowKey="audit_id"
          size="small"
          loading={loading}
          pagination={{ pageSize: 10, hideOnSinglePage: true }}
          dataSource={audits}
          columns={[
            { title: '时间', dataIndex: 'created_at', width: 190 },
            { title: '动作', dataIndex: 'action', width: 150 },
            { title: '操作人', dataIndex: 'actor_name', width: 130 },
            {
              title: '对象',
              render: (_v, row) => (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {row.target_type}
                  {row.target_ref ? ` · ${row.target_ref}` : ''}
                </Typography.Text>
              ),
            },
            {
              title: '结果',
              width: 90,
              render: (_v, row) => <Tag color={row.result === 'success' ? 'green' : 'red'}>{row.result ?? '—'}</Tag>,
            },
          ]}
          locale={{ emptyText: '还没有成员相关审计记录' }}
        />
      </PanelCard>

      <Modal
        open={addOpen}
        title="添加项目成员"
        okText="分配"
        confirmLoading={busy}
        onCancel={() => setAddOpen(false)}
        onOk={() => addForm.submit()}
      >
        <Form form={addForm} layout="vertical" onFinish={onCreate}>
          <Form.Item name="campaign_id" label="项目" rules={[{ required: true, message: '请选择项目' }]}>
            <Select options={projectOptions} placeholder="选择要分配的项目" />
          </Form.Item>
          <Form.Item name="username" label="登录名" rules={[{ required: true, message: '请填写要分配的账号' }]}>
            <Select
              showSearch
              placeholder="选择账号（不接受 user_id 冒充）"
              options={usersWithoutProject
                .filter((user) => !user.is_superuser)
                .map((user) => ({ value: user.username, label: `${user.username}（${user.display_name ?? '未设置展示名'}）` }))}
            />
          </Form.Item>
          <Form.Item name="role_code" label="项目角色" rules={[{ required: true, message: '请选择角色' }]}>
            <Select
              options={projectRoles.map((role) => ({
                value: role.code,
                label: `${role.name}（${role.permission_count} 个权限码，${
                  role.code === 'observer' ? '只读' : '可写'
                }）`,
              }))}
            />
          </Form.Item>
          <Alert
            type="warning"
            showIcon
            message="只有 PROJECT 作用域角色可以分配"
            description="superadmin 是全局身份，不能通过项目成员关系获得；观察方在任何项目里都只能读。"
          />
        </Form>
      </Modal>

      <Modal
        open={Boolean(reassigning)}
        title={reassigning ? `修改 ${reassigning.username} 在「${reassigning.project_name}」的角色` : '修改角色'}
        okText="确认修改"
        confirmLoading={busy}
        onCancel={() => setReassigning(null)}
        onOk={() => reassignForm.submit()}
      >
        <Form form={reassignForm} layout="vertical" onFinish={onReassign}>
          <Form.Item name="role_code" label="新角色" rules={[{ required: true, message: '请选择新角色' }]}>
            <Select
              options={projectRoles.map((role) => ({
                value: role.code,
                label: `${role.name}（${role.permission_count} 个权限码）`,
              }))}
            />
          </Form.Item>
          <Alert
            type="info"
            showIcon
            message="改角色的真实做法"
            description="后端没有「直接改角色」的接口，本页按语义执行：先移除旧成员关系，再按新角色分配。两次操作都会写审计，可在下方操作记录里查到。"
          />
        </Form>
      </Modal>

      <Modal
        open={Boolean(assigning)}
        title={assigning ? `归属 ${assigning.resource} · ${assigning.ref}` : '归属待归属数据'}
        okText="确认归属"
        confirmLoading={busy}
        onCancel={() => setAssigning(null)}
        onOk={() => assignForm.submit()}
      >
        <Form form={assignForm} layout="vertical" onFinish={onAssignScope}>
          <Form.Item name="campaign_id" label="归属到项目" rules={[{ required: true, message: '请选择项目' }]}>
            <Select options={projectOptions} />
          </Form.Item>
          <Alert
            type="warning"
            showIcon
            message="归属后该项目成员即可看到这条记录"
            description="系统不会自动猜测历史数据的项目；这里的选择是管理员显式确认，会写入 audit_log（action=project_scope.assign）。"
          />
        </Form>
      </Modal>
    </>
  )
}
