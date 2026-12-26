import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Descriptions, Space, Tag } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import UnifiedStatusTag, { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageError, PageLoading } from '../components/PageStates'
import { useBackend } from '../contexts/BackendContext'
import { findPageCapability } from '../config/pageCapabilities'
import { getAdminSystem } from '../services/admin'
import { errorMessage } from '../services/http'
import type { AdminSystemOverview } from '../types/api'
import type { UnifiedStatus } from '../config/status'

export default function SystemHealthPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { state, checking, refresh } = useBackend()
  const [system, setSystem] = useState<AdminSystemOverview | null>(null)
  const [loadingSystem, setLoadingSystem] = useState(true)
  const [systemError, setSystemError] = useState<string | null>(null)

  const loadSystem = useCallback(async () => {
    setLoadingSystem(true)
    setSystemError(null)
    try {
      setSystem(await getAdminSystem())
    } catch (err) {
      setSystem(null)
      setSystemError(errorMessage(err))
    } finally {
      setLoadingSystem(false)
    }
  }, [])

  useEffect(() => {
    void loadSystem()
  }, [loadSystem])

  const healthStatus: UnifiedStatus = checking
    ? 'RUNNING'
    : !state.connected
      ? 'FAILED'
      : state.database === 'ok'
        ? 'READY'
        : 'DEGRADED'

  return (
    <div className="page-wrap system-health-page" data-page-id={page?.id ?? 'system-health'}>
      <PageHeader
        title="系统健康"
        subtitle="系统管理中心 · 后端健康检查、数据库状态与管理员系统计数（真实接口）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Button
              icon={<ReloadOutlined />}
              loading={checking || loadingSystem}
              onClick={() => {
                void refresh()
                void loadSystem()
              }}
            >
              重新检查
            </Button>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="健康状态来自真实 /api/v1/health 与 /api/v1/admin/system"
        description="后端断开或数据库不可用时如实显示 FAILED / DEGRADED，不伪造连接成功，也不回退到演示数据。"
      />

      <PanelCard
        title="后端健康检查"
        hint={<Tag>GET /api/v1/health</Tag>}
        extra={<UnifiedStatusTag status={healthStatus} />}
      >
        <Descriptions bordered size="small" column={2}>
          <Descriptions.Item label="连接状态">{state.connected ? '已连接后端 API' : '未连接后端 API'}</Descriptions.Item>
          <Descriptions.Item label="数据库状态">
            {state.database === 'ok' ? <Tag color="green">ok</Tag> : state.database === 'unavailable' ? <Tag color="red">unavailable</Tag> : <Tag>未知</Tag>}
          </Descriptions.Item>
          <Descriptions.Item label="检查端点"><span className="mono">{state.endpoint}</span></Descriptions.Item>
          <Descriptions.Item label="最近检查时间">{state.checkedAt || '—'}</Descriptions.Item>
          <Descriptions.Item label="说明" span={2}>{state.message || '—'}</Descriptions.Item>
        </Descriptions>
      </PanelCard>

      <PanelCard
        title="管理员系统计数（真实）"
        hint={<Tag>GET /api/v1/admin/system</Tag>}
        extra={<Link to="/system">返回系统总览</Link>}
      >
        {loadingSystem && !system ? (
          <PageLoading label="正在读取管理员系统计数…" />
        ) : systemError ? (
          <PageError title="管理员系统接口加载失败" message={systemError} onRetry={() => void loadSystem()} />
        ) : system ? (
          <>
            <Space wrap size={[24, 8]} style={{ marginBottom: 12 }}>
              <span>用户总数：<b>{system.users.total}</b></span>
              <span>管理员：<b>{system.users.admins}</b></span>
              <span>观察者：<b>{system.users.observers}</b></span>
              <span>生成时间：<b>{system.generated_at?.replace('T', ' ').slice(0, 19) || '—'}</b></span>
            </Space>
            <Descriptions bordered size="small" column={1}>
              <Descriptions.Item label="Schema 说明">{system.schema_revision_note || '—'}</Descriptions.Item>
            </Descriptions>
          </>
        ) : null}
      </PanelCard>

      <PanelCard title="相关入口" hint={<Tag>系统管理中心</Tag>}>
        <Space wrap>
          <Link to="/system">系统总览</Link>
          <Link to="/system/developer-center">Developer Center</Link>
          <Link to="/system/audit">审计日志</Link>
          <Link to="/system/settings">系统设置</Link>
          <Link to="/ai-overview/runtime">AI 系统运行状态</Link>
        </Space>
      </PanelCard>
    </div>
  )
}