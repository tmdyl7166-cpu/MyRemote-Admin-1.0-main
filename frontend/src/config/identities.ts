import type { BackendUser } from '../types/api'

/**
 * 账号身份辅助定义（兼容既有测试与后续账号身份展示）。
 *
 * P2 起前端不再使用“身份视图”过滤侧边栏：全部一级/二级模块统一展示，
 * 管理员专属页面由页面能力注册表 permission=admin + 路由守卫 + 后端 Admin 鉴权控制。
 * 这里仅保留账号身份推断与职责说明，不构成任何权限边界。
 */
export type IdentityKey = 'superadmin' | 'redteam' | 'blueteam' | 'observer'

export interface IdentityProfile {
  key: IdentityKey
  labelZh: string
  labelEn: string
  /** 统一信息架构下默认关注的模块 id（仅描述，不用于前端裁剪菜单） */
  workspaces: string[]
  /** 登录后默认落地页（统一为平台总览） */
  home: string
  duty: string
  writeAccess: boolean
}

export const IDENTITIES: IdentityProfile[] = [
  {
    key: 'superadmin',
    labelZh: '超级管理员',
    labelEn: 'Super Admin',
    workspaces: ['ai-overview', 'models', 'providers', 'agents', 'workflows', 'capabilities', 'knowledge', 'ai-workbench', 'research', 'execution', 'evaluations', 'system'],
    home: '/ai-overview',
    duty: '统一管理平台模块、权限、执行策略与系统配置',
    writeAccess: true,
  },
  {
    key: 'redteam',
    labelZh: '红方',
    labelEn: 'Red Team',
    workspaces: ['ai-overview', 'ai-workbench', 'research', 'execution'],
    home: '/ai-overview',
    duty: '在授权范围内使用平台工具、工作流与研究能力开展安全研究并留痕',
    writeAccess: true,
  },
  {
    key: 'blueteam',
    labelZh: '蓝方',
    labelEn: 'Blue Team',
    workspaces: ['ai-overview', 'ai-workbench', 'research', 'execution'],
    home: '/ai-overview',
    duty: '在授权范围内使用专业研究模块与平台执行能力开展防御验证',
    writeAccess: true,
  },
  {
    key: 'observer',
    labelZh: '观察者',
    labelEn: 'Observer',
    workspaces: ['ai-overview', 'ai-workbench', 'research', 'execution'],
    home: '/ai-overview',
    duty: '按项目与账号权限只读查看平台数据，不能修改配置或执行写操作',
    writeAccess: false,
  },
]

export const IDENTITY_BY_KEY: Record<IdentityKey, IdentityProfile> = IDENTITIES.reduce(
  (acc, item) => ({ ...acc, [item.key]: item }),
  {} as Record<IdentityKey, IdentityProfile>,
)

/**
 * 从后端账号推断身份：
 * - role=observer 或 roles 含 observer → observer
 * - roles 含 blueteam / redteam → 对应身份
 * - 超级管理员（is_superuser 且 role 不是 observer）→ superadmin
 * - 其余普通用户 → redteam（最小可见面，仅用于描述）
 */
export function identityOfUser(user: BackendUser | null | undefined): IdentityKey {
  if (!user) return 'observer'
  const roles = (user.roles ?? []).map((role) => String(role).toLowerCase())
  if (user.role === 'observer' || roles.includes('observer')) return 'observer'
  if (roles.includes('blueteam') || roles.includes('blue')) return 'blueteam'
  if (roles.includes('redteam') || roles.includes('red')) return 'redteam'
  if (user.is_superuser || user.role === 'admin') return 'superadmin'
  return 'redteam'
}

export function visibleWorkspaces(identity: IdentityKey, _isAdmin: boolean): string[] {
  return IDENTITY_BY_KEY[identity].workspaces
}