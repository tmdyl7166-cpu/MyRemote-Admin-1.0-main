import { Typography } from 'antd'

/** 开发者品牌与业务范围（统一维护，登录页与侧边栏共用同一份文案，避免两处不一致）。 */
export const DEV_SLOGAN = '夜深孤人罪，灵归万重楼'
export const DEV_SERVICES = ['各类程序，软件，平台三方搭建', '国际收款商户，pos机定制代办', '美区数据，发信，通道代收']
export const DEV_CONTACT_LABEL = '开发者：http://t.me/lygg666'
export const DEV_CONTACT_URL = 'https://t.me/lygg666'

interface BrandPromoProps {
  /** 深色底（登录页左侧 / 侧边栏）用浅色字，浅色底用灰字 */
  dark?: boolean
  /** 紧凑模式：只展示口号 + 业务三行 + 联系方式，不显示分隔线 */
  compact?: boolean
}

/**
 * 广告位：开发者署名与业务范围。
 * 纯展示组件，不携带任何业务逻辑，也不发起请求。
 */
export default function BrandPromo({ dark = false, compact = false }: BrandPromoProps) {
  const dim = dark ? 'rgba(255,255,255,0.62)' : '#6b7280'
  const strong = dark ? 'rgba(255,255,255,0.92)' : '#374151'
  return (
    <div
      data-testid="brand-promo"
      style={{
        marginTop: compact ? 8 : 16,
        paddingTop: compact ? 8 : 12,
        borderTop: compact ? 'none' : `1px dashed ${dark ? 'rgba(255,255,255,0.18)' : '#e5e7eb'}`,
        display: 'flex',
        flexDirection: 'column',
        gap: 4,
      }}
    >
      <div style={{ fontSize: compact ? 12 : 13, fontWeight: 600, letterSpacing: 1, color: strong }}>
        {DEV_SLOGAN}
      </div>
      {DEV_SERVICES.map((item) => (
        <div key={item} style={{ fontSize: compact ? 11 : 12, color: dim, lineHeight: 1.6 }}>
          · {item}
        </div>
      ))}
      <a
        href={DEV_CONTACT_URL}
        target="_blank"
        rel="noreferrer noopener"
        style={{ fontSize: compact ? 11 : 12, color: dark ? '#7dd3fc' : '#2563eb', textDecoration: 'none' }}
      >
        {DEV_CONTACT_LABEL}
      </a>
    </div>
  )
}

/** 顶栏/抽屉里显示「展示名（用户名）」的小工具，展示名为空时回退用户名。 */
export function displayNameOf(user?: { username: string; display_name?: string | null } | null): string {
  if (!user) return '未登录'
  const name = (user.display_name ?? '').trim()
  return name || user.username
}

export function UserNameText({
  user,
  fontSize = 13,
}: {
  user?: { username: string; display_name?: string | null } | null
  fontSize?: number
}) {
  const name = displayNameOf(user)
  const hasDisplay = Boolean((user?.display_name ?? '').trim())
  return (
    <Typography.Text strong style={{ fontSize }}>
      {name}
      {hasDisplay && user ? (
        <Typography.Text type="secondary" style={{ fontSize: fontSize - 2, marginLeft: 6 }}>
          @{user.username}
        </Typography.Text>
      ) : null}
    </Typography.Text>
  )
}
