import type { BackendUser } from '../types/api'
import type { NavGroupKey } from './navigation'

/**
 * 四种固定身份（与 backend/platform/catalog.py 的四个身份工作台一致）：
 *   超级管理员 / 红方 / 蓝方 / 观察方
 *
 * 注意：身份视图只决定「界面先给谁看哪些工作区」，是体验层过滤。
 * 真正的权限判定始终在后端中间件；前端隐藏菜单不构成任何安全边界。
 */
export type IdentityKey = 'superadmin' | 'redteam' | 'blueteam' | 'observer'

export interface IdentityProfile {
  key: IdentityKey
  labelZh: string
  labelEn: string
  /** 该身份默认可见的工作区（顺序不影响侧边栏顺序） */
  workspaces: NavGroupKey[]
  /** 登录后默认落地页 */
  home: string
  /** 一句话职责 */
  duty: string
  /** 可写还是只读 */
  writeAccess: boolean
}

export const IDENTITIES: IdentityProfile[] = [
  {
    key: 'superadmin',
    labelZh: '超级管理员',
    labelEn: 'Super Admin',
    workspaces: ['control', 'redteam', 'blueteam', 'tools', 'range', 'observer'],
    home: '/control/overview',
    duty: '统一控制、配置与管理；唯一能改执行策略、授权与留存策略的身份',
    writeAccess: true,
  },
  {
    key: 'redteam',
    labelZh: '红方',
    labelEn: 'Red Team',
    workspaces: ['redteam', 'tools', 'range'],
    home: '/redteam/overview',
    duty: '在授权范围内组织测试活动、选择已登记工具与能力，并留痕',
    writeAccess: true,
  },
  {
    key: 'blueteam',
    labelZh: '蓝方',
    labelEn: 'Blue Team',
    workspaces: ['blueteam', 'tools', 'range'],
    home: '/blueteam',
    duty: '维护防御侧资产与数据源，产出日志、告警、事件与验证结论',
    writeAccess: true,
  },
  {
    key: 'observer',
    labelZh: '观察方',
    labelEn: 'Observer',
    workspaces: ['control', 'redteam', 'blueteam', 'tools', 'range', 'observer'],
    home: '/observer',
    duty: '跨工作区只读观察，不产出业务数据、不能修改任何配置',
    writeAccess: false,
  },
]

export const IDENTITY_BY_KEY: Record<IdentityKey, IdentityProfile> = IDENTITIES.reduce(
  (acc, item) => ({ ...acc, [item.key]: item }),
  {} as Record<IdentityKey, IdentityProfile>,
)

/**
 * 从后端账号推断身份：
 * - role=observer 或 roles 含 observer → 观察方
 * - 超级管理员（is_superuser 且 role 不是 observer）→ 超级管理员
 * - roles 含 redteam / blueteam → 对应红蓝方
 * - 其余管理员 → 超级管理员，普通用户 → 红方（最小可见面）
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

export function visibleWorkspaces(identity: IdentityKey, isAdmin: boolean): NavGroupKey[] {
  // 非管理员账号不允许切换身份视图，只按账号推断结果呈现
  if (!isAdmin) return IDENTITY_BY_KEY[identity].workspaces
  return IDENTITY_BY_KEY[identity].workspaces
}
