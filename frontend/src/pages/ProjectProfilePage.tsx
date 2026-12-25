import { useCallback, useEffect, useMemo, useState } from 'react'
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
  Tooltip,
  Typography,
  type TableColumnsType,
} from 'antd'
import {
  ArrowLeftOutlined,
  CloudDownloadOutlined,
  FileSearchOutlined,
  LinkOutlined,
  ReloadOutlined,
  SaveOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import { Link, useParams } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import KvGrid from '../components/KvGrid'
import StatCard from '../components/StatCard'
import DataSourceTag from '../components/DataSourceTag'
import StatusTag from '../components/StatusTag'
import { useAuth } from '../contexts/AuthContext'
import { errorMessage } from '../services/http'
import {
  createProjectSourceScan,
  getProjectProfile,
  getProjectSourceScan,
  listProjectSourceScans,
  saveProjectProfile,
  type ProjectProfile,
  type ProjectProfilePayload,
  type ProjectSourceScan,
  type ScanRisk,
} from '../services/projectProfile'
import { listProjectMembers, type ProjectMemberRow } from '../services/admin'
import { getDeveloperProjectOverview, type ProjectMonitorOverview } from '../services/developerCenter'

const SOURCE_KIND_OPTIONS = [
  { label: '本地仓库（只读扫描）', value: 'local_repo' },
  { label: '远端 Git（仅登记地址，本轮不拉取）', value: 'remote_git' },
  { label: '归档包', value: 'archive' },
  { label: '外部系统对接', value: 'external_system' },
]

const PROFILE_STATUS_LABEL: Record<string, string> = {
  absent: '未建档',
  draft: '草稿（未扫描）',
  scanned: '已扫描',
  pending_owner: '待补全（扫描被拦截）',
  failed: '扫描失败',
}

const SCAN_STATUS_COLOR: Record<string, string> = {
  SUCCEEDED: 'green',
  FAILED: 'red',
  BLOCKED: 'orange',
  PENDING: 'blue',
}

const SEVERITY_COLOR: Record<string, string> = { high: 'red', medium: 'orange', low: 'blue' }

interface ProfileFormValues {
  source_kind: string
  repo_path?: string
  repo_url?: string
  branch?: string
  credential_ref?: string
  build_hint?: string
  run_hint?: string
}

function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 12) : '—'
}

function RiskList({ risks }: { risks: ScanRisk[] }) {
  if (!risks.length) return <span className="muted">静态检查未发现本批规则覆盖的风险项</span>
  return (
    <Space direction="vertical" size={8} style={{ width: '100%' }}>
      {risks.map((risk) => (
        <div key={risk.type} className="kv-item" style={{ alignItems: 'flex-start' }}>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <Tag color={SEVERITY_COLOR[risk.severity] ?? 'default'}>{risk.severity}</Tag>
            <Typography.Text strong>{risk.type}</Typography.Text>
            <span className="muted">{risk.count} 处</span>
          </div>
          <div style={{ marginTop: 4, fontSize: 13 }}>{risk.note}</div>
          {!!risk.evidence?.length && (
            <div style={{ marginTop: 4, fontSize: 12 }} className="muted">
              证据：{risk.evidence.join('、')}
            </div>
          )}
        </div>
      ))}
    </Space>
  )
}

export default function ProjectProfilePage() {
  const { id } = useParams<{ id: string }>()
  const { message } = App.useApp()
  const { session } = useAuth()
  const canManage = session?.user.is_superuser === true || session?.user.role === 'admin'

  const [profile, setProfile] = useState<ProjectProfile | null>(null)
  const [profileLoading, setProfileLoading] = useState(true)
  const [profileError, setProfileError] = useState<string | null>(null)

  const [scans, setScans] = useState<ProjectSourceScan[]>([])
  const [scansError, setScansError] = useState<string | null>(null)

  const [overview, setOverview] = useState<ProjectMonitorOverview | null>(null)
  const [overviewError, setOverviewError] = useState<string | null>(null)

  const [members, setMembers] = useState<ProjectMemberRow[] | null>(null)
  const [membersError, setMembersError] = useState<string | null>(null)

  const [detail, setDetail] = useState<ProjectSourceScan | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [scanning, setScanning] = useState(false)
  const [form] = Form.useForm<ProfileFormValues>()

  const loadProfile = useCallback(async () => {
    if (!id) return
    setProfileLoading(true)
    setProfileError(null)
    try {
      const data = await getProjectProfile(id)
      setProfile(data)
    } catch (err) {
      setProfileError(errorMessage(err))
    } finally {
      setProfileLoading(false)
    }
  }, [id])

  const loadScans = useCallback(async () => {
    if (!id) return
    setScansError(null)
    try {
      const data = await listProjectSourceScans(id, 20)
      setScans(data.items)
    } catch (err) {
      setScansError(errorMessage(err))
    }
  }, [id])

  const loadOverview = useCallback(async () => {
    if (!id) return
    setOverviewError(null)
    try {
      const data = await getDeveloperProjectOverview(id)
      setOverview(data)
    } catch (err) {
      setOverviewError(errorMessage(err))
    }
  }, [id])

  const loadMembers = useCallback(async () => {
    if (!id) return
    setMembersError(null)
    try {
      const data = await listProjectMembers(id)
      setMembers(data.items)
    } catch (err) {
      // 普通成员没有管理员接口权限是正常情况，降级为提示，不当作页面错误
      setMembers(null)
      setMembersError(errorMessage(err))
    }
  }, [id])

  useEffect(() => {
    void loadProfile()
    void loadScans()
    void loadOverview()
    void loadMembers()
  }, [loadProfile, loadScans, loadOverview, loadMembers])

  const openEdit = () => {
    if (!profile) return
    form.setFieldsValue({
      source_kind: profile.source_kind ?? 'local_repo',
      repo_path: profile.repo_path ?? '',
      repo_url: profile.repo_url ?? '',
      branch: profile.branch ?? '',
      credential_ref: '',
      build_hint: profile.build_hint ?? '',
      run_hint: profile.run_hint ?? '',
    })
    setEditing(true)
  }

  const onSubmit = async () => {
    if (!id) return
    const values = await form.validateFields()
    const payload: ProjectProfilePayload = {
      source_kind: values.source_kind,
      repo_path: values.repo_path?.trim() || undefined,
      repo_url: values.repo_url?.trim() || undefined,
      branch: values.branch?.trim() || undefined,
      build_hint: values.build_hint?.trim() || undefined,
      run_hint: values.run_hint?.trim() || undefined,
    }
    if (values.credential_ref?.trim()) payload.credential_ref = values.credential_ref.trim()
    setSaving(true)
    try {
      const updated = await saveProjectProfile(id, payload)
      setProfile(updated)
      setEditing(false)
      message.success('项目源码档案已保存（写入后端数据库）')
    } catch (err) {
      message.error(`保存失败：${errorMessage(err)}`)
    } finally {
      setSaving(false)
    }
  }

  const onScan = async () => {
    if (!id) return
    setScanning(true)
    try {
      const scan = await createProjectSourceScan(id, { trigger: 'manual' })
      if (scan.status === 'SUCCEEDED') {
        message.success(`静态扫描完成：${scan.file_total ?? 0} 个源码文件`)
      } else {
        message.warning(`扫描未完成（${scan.status}）：${scan.error ?? '原因见扫描明细'}`)
      }
      await Promise.all([loadProfile(), loadScans()])
      setDetail(scan)
    } catch (err) {
      message.error(`扫描失败：${errorMessage(err)}`)
    } finally {
      setScanning(false)
    }
  }

  const openScanDetail = async (scanId: string) => {
    if (!id) return
    setDetailLoading(true)
    try {
      const data = await getProjectSourceScan(id, scanId)
      setDetail(data)
    } catch (err) {
      message.error(`扫描明细加载失败：${errorMessage(err)}`)
    } finally {
      setDetailLoading(false)
    }
  }

  const columns: TableColumnsType<ProjectSourceScan> = [
    { title: '扫描编号', dataIndex: 'scan_id', width: 160 },
    {
      title: '状态',
      dataIndex: 'status',
      width: 110,
      render: (v: string) => <Tag color={SCAN_STATUS_COLOR[v] ?? 'default'}>{v}</Tag>,
    },
    { title: 'Commit', dataIndex: 'commit_sha', width: 130, render: (v: string | null) => <code>{shortSha(v)}</code> },
    { title: '源码文件', dataIndex: 'file_total', width: 100, render: (v: number | null) => v ?? '—' },
    { title: '触发', dataIndex: 'trigger', width: 90 },
    { title: '执行人', dataIndex: 'created_by', width: 120, render: (v: string | null) => v ?? '—' },
    { title: '完成时间', dataIndex: 'finished_at', width: 180, render: (v: string | null) => (v ? v.replace('T', ' ').slice(0, 19) : '—') },
    {
      title: '操作',
      key: 'actions',
      width: 90,
      fixed: 'right',
      render: (_, row) => (
        <Button type="link" size="small" onClick={() => void openScanDetail(row.scan_id)}>
          明细
        </Button>
      ),
    },
  ]

  const countEntries = useMemo(() => Object.entries(overview?.counts ?? {}), [overview])
  const techStack = profile?.tech_stack ?? []
  const entrypoints = profile?.entrypoints ?? []
  const notImplemented = profile?.capabilities?.not_implemented ?? []
  const implemented = profile?.capabilities?.implemented ?? []

  if (!id) {
    return <Alert type="error" showIcon message="缺少项目标识" description="请从项目列表进入项目档案页。" />
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title={`Project Intelligence · 项目档案 ${profile ? profile.project.campaign_id : ''}`}
        subtitle="项目 → 源码仓库 → Commit → 技术栈 → 静态扫描结果；只读 Git，不执行仓库代码"
        extra={
          <Space wrap>
            <Link to="/projects">
              <Button icon={<ArrowLeftOutlined />}>返回项目列表</Button>
            </Link>
            <Button icon={<ReloadOutlined />} onClick={() => { void loadProfile(); void loadScans(); void loadOverview() }} loading={profileLoading}>
              刷新
            </Button>
            <Tooltip title={canManage ? undefined : '需要 developer.center.project.manage（仅管理员）'}>
              <Button icon={<SaveOutlined />} onClick={openEdit} disabled={!canManage || !profile}>
                配置源码档案
              </Button>
            </Tooltip>
            <Tooltip title={canManage ? '只读扫描：不装依赖、不构建、不跑仓库代码' : '需要 developer.center.project.manage（仅管理员）'}>
              <Button
                type="primary"
                icon={<FileSearchOutlined />}
                onClick={() => void onScan()}
                loading={scanning}
                disabled={!canManage || !profile?.repo_path}
              >
                立即静态扫描
              </Button>
            </Tooltip>
          </Space>
        }
      />

      {profileError && (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="项目档案加载失败"
          description={`${profileError}（若是越权访问，后端会直接返回 404，不区分"不存在"与"无权限"）`}
          action={<Button size="small" onClick={() => void loadProfile()}>重试</Button>}
        />
      )}

      {profile && (
        <>
          <div className="stat-grid">
            <StatCard
              title="档案状态"
              value={PROFILE_STATUS_LABEL[profile.profile_status] ?? profile.profile_status}
              icon={<LinkOutlined />}
              color="#2563eb"
              foot={profile.exists ? 'project_profiles 真实记录' : '尚未建立档案'}
            />
            <StatCard
              title="当前 Commit"
              value={shortSha(profile.commit_sha)}
              icon={<CloudDownloadOutlined />}
              color="#16a34a"
              foot={profile.branch ? `分支 ${profile.branch}` : '仅只读 git 查询'}
            />
            <StatCard
              title="技术栈"
              value={techStack.length}
              icon={<FileSearchOutlined />}
              color="#7c3aed"
              foot={techStack.slice(0, 2).join(' / ') || '待扫描识别'}
            />
            <StatCard
              title="扫描记录"
              value={scans.length}
              icon={<WarningOutlined />}
              color="#d97706"
              foot={profile.last_scanned_at ? `最近 ${profile.last_scanned_at.replace('T', ' ').slice(0, 19)}` : '尚无扫描'}
            />
          </div>

          <PanelCard title="项目源码档案" hint={<DataSourceTag source="real" />}>
            <KvGrid
              items={[
                { label: '项目', value: `${profile.project.name}（${profile.project.campaign_id}）` },
                { label: '项目状态', value: <StatusTag status={profile.project.status} /> },
                { label: '来源类型', value: profile.source_kind ?? '—' },
                { label: '本地仓库路径', value: profile.repo_path ? <code>{profile.repo_path}</code> : '未配置' },
                { label: '远端地址（仅登记）', value: profile.repo_url ?? '—' },
                { label: '分支', value: profile.branch ?? '—' },
                { label: 'Commit', value: <code>{profile.commit_sha ?? '—'}</code> },
                { label: '凭据引用', value: profile.has_credential_ref ? '已配置（引用形式，不回显）' : '未配置' },
                { label: '构建提示', value: profile.build_hint ?? '—' },
                { label: '运行提示', value: profile.run_hint ?? '—' },
                { label: '档案更新时间', value: profile.updated_at ? profile.updated_at.replace('T', ' ').slice(0, 19) : '—' },
                { label: '最近扫描', value: profile.last_scan_id ?? '—' },
              ]}
            />
            {profile.pending_reason && (
              <Alert
                style={{ marginTop: 12 }}
                type="warning"
                showIcon
                message="档案待补全的原因"
                description={profile.pending_reason}
              />
            )}
            {!profile.repo_path && (
              <Alert
                style={{ marginTop: 12 }}
                type="info"
                showIcon
                message="尚未配置本地仓库路径，静态扫描会被拦截（状态记 BLOCKED 并写明原因）"
                description="远端 Git 地址本轮只登记、不拉取；静态扫描只接受本机绝对路径目录。"
              />
            )}
            <div style={{ marginTop: 12 }}>
              <Typography.Text strong>静态识别的技术栈</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {techStack.length ? techStack.map((item) => <Tag key={item} color="blue">{item}</Tag>) : <span className="muted">尚未识别（先执行一次静态扫描）</span>}
              </div>
            </div>
            <div style={{ marginTop: 12 }}>
              <Typography.Text strong>入口点</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {entrypoints.length ? (
                  entrypoints.map((item, idx) => (
                    <div key={`${item.path ?? idx}`} style={{ fontSize: 13 }}>
                      <Tag>{item.kind ?? 'entry'}</Tag>
                      <code>{item.path ?? '—'}</code>
                      {item.note ? <span className="muted">（{item.note}）</span> : null}
                    </div>
                  ))
                ) : (
                  <span className="muted">未识别到入口文件</span>
                )}
              </div>
            </div>
          </PanelCard>

          <PanelCard title="扫描历史" hint={<DataSourceTag source="real" />} extra={<span className="muted">只读静态扫描，不执行仓库代码</span>}>
            {scansError && <Alert type="error" showIcon message="扫描历史加载失败" description={scansError} style={{ marginBottom: 12 }} />}
            <Table
              rowKey="scan_id"
              size="middle"
              columns={columns}
              dataSource={scans}
              scroll={{ x: 980 }}
              pagination={{ pageSize: 5, showSizeChanger: false }}
              locale={{ emptyText: <Empty description="尚无扫描记录" /> }}
            />
          </PanelCard>

          <PanelCard title="项目关联的业务记录" hint={<DataSourceTag source="real" />} extra={<span className="muted">GET /developer-center/project/overview</span>}>
            {overviewError ? (
              <Alert
                type="warning"
                showIcon
                message="业务计数不可用"
                description={`${overviewError}（需要该项目上的 developer.center.project.read 与成员关系）`}
              />
            ) : (
              <>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                  {countEntries.map(([key, value]) => (
                    <Tag key={key} style={{ padding: '4px 10px', fontSize: 13 }}>
                      {key}: <strong>{value}</strong>
                    </Tag>
                  ))}
                  {!countEntries.length && <span className="muted">正在加载项目业务计数…</span>}
                </div>
                {overview?.note && <div className="muted" style={{ marginTop: 8, fontSize: 12 }}>{overview.note}</div>}
              </>
            )}
          </PanelCard>

          <PanelCard title="项目成员" hint={<DataSourceTag source="real" />} extra={<Link to="/access-control/members"><Button size="small" type="link">成员管理</Button></Link>}>
            {membersError && <Alert type="warning" showIcon message="成员列表不可用" description={membersError} />}
            {!membersError && members && (
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={members}
                locale={{ emptyText: <Empty description="该项目暂无成员关系" /> }}
                columns={[
                  { title: '用户名', dataIndex: 'username', width: 160 },
                  { title: '角色', dataIndex: 'role_code', width: 120 },
                  { title: '状态', dataIndex: 'is_active', width: 100, render: (v: boolean) => (v ? <Tag color="green">生效</Tag> : <Tag>已停用</Tag>) },
                  { title: '分配人', dataIndex: 'assigned_by', width: 140, render: (v: string | null) => v ?? '—' },
                ]}
              />
            )}
            {!membersError && !members && <div className="muted">正在加载成员…</div>}
          </PanelCard>

          <PanelCard title="本轮已落地 / 未实现能力" hint={<DataSourceTag source="real" />}>
            <Descriptions size="small" column={1} bordered>
              <Descriptions.Item label="已落地（可验证）">
                <Space direction="vertical" size={4}>
                  {implemented.map((item) => (
                    <div key={item.key} style={{ fontSize: 13 }}>
                      <Tag color="green">已落地</Tag>
                      {item.label}
                      {item.evidence ? <span className="muted">（{item.evidence}）</span> : null}
                    </div>
                  ))}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="未实现（显式标注）">
                <Space direction="vertical" size={4}>
                  {notImplemented.map((item) => (
                    <div key={item.key} style={{ fontSize: 13 }}>
                      <Tag color="red">{item.status ?? 'NOT_IMPLEMENTED'}</Tag>
                      {item.label}
                    </div>
                  ))}
                </Space>
              </Descriptions.Item>
            </Descriptions>
            <div className="muted" style={{ marginTop: 8, fontSize: 12 }}>
              页面出现某个区块不代表该能力已完成；以上状态来自后端返回的能力清单，未实现项不在本轮范围内。
            </div>
          </PanelCard>
        </>
      )}

      {!profile && profileLoading && <div className="muted">正在加载项目档案…</div>}

      <Drawer
        title={detail ? `扫描明细 · ${detail.scan_id}` : '扫描明细'}
        open={!!detail}
        onClose={() => setDetail(null)}
        width={720}
        extra={<DataSourceTag source="real" />}
      >
        {detailLoading && !detail && <div className="muted">正在加载扫描明细…</div>}
        {detail && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <KvGrid
              items={[
                { label: '状态', value: <Tag color={SCAN_STATUS_COLOR[detail.status] ?? 'default'}>{detail.status}</Tag> },
                { label: '触发方式', value: detail.trigger },
                { label: '源码路径', value: detail.source_path ? <code>{detail.source_path}</code> : '—' },
                { label: '分支 / Commit', value: `${detail.branch ?? '—'} / ${shortSha(detail.commit_sha)}` },
                { label: '源码文件数', value: detail.file_total ?? '—' },
                { label: '证据编号', value: detail.evidence_id ?? '—' },
                { label: '执行人', value: detail.created_by ?? '—' },
                { label: '耗时', value: `${detail.started_at ?? '—'} → ${detail.finished_at ?? '—'}` },
              ]}
            />
            {detail.error && <Alert type="warning" showIcon message="扫描未成功的原因" description={detail.error} />}

            <div>
              <Typography.Text strong>语言构成</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {(detail.languages ?? []).length ? (
                  (detail.languages ?? []).map((item) => (
                    <Tag key={item.name} color="geekblue">
                      {item.name} · {item.files} 文件 · {Math.round((item.share ?? 0) * 100)}%
                    </Tag>
                  ))
                ) : (
                  <span className="muted">—</span>
                )}
              </div>
            </div>

            <div>
              <Typography.Text strong>依赖清单（只读解析，未安装）</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {(detail.dependencies ?? []).length ? (
                  (detail.dependencies ?? []).map((dep) => (
                    <div key={dep.file} style={{ fontSize: 13, marginBottom: 6 }}>
                      <Tag>{dep.manager}</Tag>
                      <code>{dep.file}</code>
                      <span className="muted"> · {dep.count ?? '—'} 项</span>
                      <div className="muted" style={{ fontSize: 12 }}>{dep.packages?.slice(0, 12).join('、') || dep.note || '—'}</div>
                    </div>
                  ))
                ) : (
                  <span className="muted">未发现依赖清单文件</span>
                )}
              </div>
            </div>

            <div>
              <Typography.Text strong>配置文件</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {(detail.configs ?? []).length ? (detail.configs ?? []).map((item) => <Tag key={item}>{item}</Tag>) : <span className="muted">—</span>}
              </div>
            </div>

            <div>
              <Typography.Text strong>入口点</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {(detail.entrypoints ?? []).length ? (
                  (detail.entrypoints ?? []).map((item, idx) => (
                    <div key={`${item.path ?? idx}`} style={{ fontSize: 13 }}>
                      <Tag>{item.kind ?? 'entry'}</Tag>
                      <code>{item.path ?? '—'}</code>
                    </div>
                  ))
                ) : (
                  <span className="muted">未识别到入口文件</span>
                )}
              </div>
            </div>

            <div>
              <Typography.Text strong>模块（顶层目录）</Typography.Text>
              <div style={{ marginTop: 6 }}>
                {(detail.modules ?? []).length ? (
                  (detail.modules ?? []).map((item) => (
                    <Tag key={item.name}>
                      {item.name} · {item.files}
                    </Tag>
                  ))
                ) : (
                  <span className="muted">—</span>
                )}
              </div>
            </div>

            <div>
              <Typography.Text strong>静态风险</Typography.Text>
              <div style={{ marginTop: 8 }}>
                <RiskList risks={detail.risks ?? []} />
              </div>
            </div>
          </Space>
        )}
      </Drawer>

      <Drawer
        title="配置项目源码档案"
        open={editing}
        onClose={() => setEditing(false)}
        width={560}
        extra={
          <Space>
            <Button onClick={() => setEditing(false)}>取消</Button>
            <Button type="primary" loading={saving} onClick={() => void onSubmit()}>
              保存
            </Button>
          </Space>
        }
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="只保存配置与引用"
          description="凭据只接受引用标识（如 vault://… 或密钥管理中的 key 名），不接受 Token 明文；远端地址本轮只登记、不拉取。"
        />
        <Form form={form} layout="vertical" requiredMark={false}>
          <Form.Item label="来源类型" name="source_kind" rules={[{ required: true, message: '请选择来源类型' }]}>
            <Select options={SOURCE_KIND_OPTIONS} />
          </Form.Item>
          <Form.Item label="本地仓库路径（绝对路径）" name="repo_path" extra="静态扫描只读取该目录下的源码文件">
            <Input placeholder="D:\\path\\to\\repo" />
          </Form.Item>
          <Form.Item label="远端仓库地址（仅登记）" name="repo_url" extra="本轮不 clone、不 fetch">
            <Input placeholder="https://example.com/org/repo.git" />
          </Form.Item>
          <Form.Item label="分支" name="branch">
            <Input placeholder="main" />
          </Form.Item>
          <Form.Item label="凭据引用（可选）" name="credential_ref" extra="仅保存引用标识，禁止填写明文 Token">
            <Input placeholder="vault://projects/demo/git-readonly" />
          </Form.Item>
          <Form.Item label="构建提示（人工填写，本轮不执行构建）" name="build_hint">
            <Input placeholder="例如：npm ci && npm run build（仅提示，未执行）" />
          </Form.Item>
          <Form.Item label="运行提示（人工填写，本轮不启动服务）" name="run_hint">
            <Input placeholder="例如：npm run dev（仅提示，未执行）" />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  )
}
