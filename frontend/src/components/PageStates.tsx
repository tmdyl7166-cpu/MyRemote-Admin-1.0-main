import type { ReactNode } from 'react'
import { Alert, Button, Empty, Result, Spin } from 'antd'
import { ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'

export function PageLoading({ label = '正在加载真实后端数据…' }: { label?: string }) {
  return (
    <div className="page-state" role="status" aria-live="polite">
      <Spin size="large" />
      <div className="page-state-text">{label}</div>
    </div>
  )
}

export function PageError({
  title = '数据加载失败',
  message,
  onRetry,
}: {
  title?: string
  message: string
  onRetry?: () => void
}) {
  return (
    <Alert
      type="error"
      showIcon
      className="page-state-alert"
      message={title}
      description={message}
      action={
        onRetry ? (
          <Button size="small" icon={<ReloadOutlined />} onClick={onRetry}>
            重试
          </Button>
        ) : undefined
      }
    />
  )
}

export function PageEmpty({
  description = '暂无真实数据',
  children,
}: {
  description?: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="page-state page-empty">
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={description}>
        {children}
      </Empty>
    </div>
  )
}

export function PermissionDeniedPage({ pageTitle }: { pageTitle?: string }) {
  const navigate = useNavigate()
  return (
    <div className="page-wrap permission-denied" data-testid="permission-denied">
      <Result
        status="403"
        icon={<SafetyCertificateOutlined />}
        title="无权限访问"
        subTitle={
          pageTitle
            ? `当前账号无权访问管理员专属页面「${pageTitle}」。前端菜单与路由已拦截，后端仍会执行权威 RBAC 校验。`
            : '当前账号无权访问该管理员专属页面。前端菜单与路由已拦截，后端仍会执行权威 RBAC 校验。'
        }
        extra={
          <Button type="primary" onClick={() => navigate('/ai-overview')}>
            返回 AI 系统总览
          </Button>
        }
      />
    </div>
  )
}

export function PageStateHint({ children }: { children: ReactNode }) {
  return <div className="page-inline-hint">{children}</div>
}