import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Space, Tag, Typography } from 'antd'
import { ApiOutlined, ClockCircleOutlined, LockOutlined } from '@ant-design/icons'
import PageHeader from './PageHeader'
import PanelCard from './PanelCard'
import UnifiedStatusTag, { FeatureStatusTag, featureStatusDisplay } from './UnifiedStatusTag'
import { PageStateHint } from './PageStates'
import { findModuleById } from '../config/navigation'
import { findPageCapability, isPlannedCapability } from '../config/pageCapabilities'
import { unifiedStatusOfFeature } from '../config/status'

/**
 * 未来功能入口统一页面骨架。
 *
 * 页面内容全部来自页面能力注册表（真实状态、后端 API 缺口、后续依赖、字段结构、空状态说明）；
 * 不展示任何虚构统计，不提供可用写操作或触发真实请求的按钮。
 */
export default function PlannedModulePage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)

  if (!page) {
    return (
      <div className="page-wrap">
        <Alert
          type="error"
          showIcon
          message="页面能力未登记"
          description="该路由未在页面能力注册表中找到定义，无法确认功能状态与数据来源。"
        />
      </div>
    )
  }

  const module = findModuleById(page.moduleId)
  const planned = isPlannedCapability(page)
  const unifiedStatus = unifiedStatusOfFeature(page.featureStatus)

  return (
    <div className="page-wrap planned-module-page" data-page-id={page.id} data-feature-status={page.featureStatus}>
      <PageHeader
        title={page.title}
        subtitle={`${page.moduleLabel} · ${page.businessDescription}`}
        extra={
          <Space wrap>
            <FeatureStatusTag status={page.featureStatus} />
            <UnifiedStatusTag status={unifiedStatus} />
          </Space>
        }
      />

      <Alert
        className="page-state-alert"
        type={planned ? 'warning' : 'info'}
        showIcon
        icon={planned ? <ClockCircleOutlined /> : <ApiOutlined />}
        message={
          planned
            ? '当前功能尚未接入后端 API（P2 仅建立页面入口与信息架构）'
            : '页面能力登记信息'
        }
        description={page.notes ?? page.emptyState}
      />

      <div className="planned-meta-grid">
        <PanelCard title="真实状态与操作边界">
          <div className="kv-grid">
            <div>
              <span className="muted">功能状态</span>
              <div>{featureStatusDisplay(page.featureStatus)}</div>
            </div>
            <div>
              <span className="muted">统一状态</span>
              <div>
                <UnifiedStatusTag status={unifiedStatus} />
              </div>
            </div>
            <div>
              <span className="muted">是否允许操作</span>
              <div>{page.allowOperations ? <Tag color="green">允许（沿用既有后端授权）</Tag> : <Tag>不允许 / 只读</Tag>}</div>
            </div>
            <div>
              <span className="muted">所需权限</span>
              <div>
                <Tag icon={<LockOutlined />}>{page.permission}</Tag>
              </div>
            </div>
            <div>
              <span className="muted">项目作用域</span>
              <div>{page.projectScoped ? '受当前项目上下文约束' : '全局 / 按后端项目范围过滤'}</div>
            </div>
            <div>
              <span className="muted">依赖后续阶段</span>
              <div>{page.dependencies.length ? page.dependencies.join(' / ') : '无后续依赖'}</div>
            </div>
          </div>
          {planned ? (
            <div style={{ marginTop: 16 }}>
              <Button disabled icon={<ClockCircleOutlined />}>
                尚未接入后端 API · 当前不可操作
              </Button>
              <div className="muted" style={{ marginTop: 8, fontSize: 12 }}>
                该按钮为禁用状态，不绑定任何请求处理器，不会触发真实操作。
              </div>
            </div>
          ) : null}
        </PanelCard>

        <PanelCard title="空状态说明">
          <Typography.Paragraph style={{ marginBottom: 8 }}>{page.emptyState}</Typography.Paragraph>
          <PageStateHint>
            数据来源：
            {page.dataSources.map((source) => (
              <div key={source.name}>
                <Tag>{source.kind}</Tag>
                {source.name}
                {source.endpoint ? <span className="mono"> · {source.endpoint}</span> : null}
              </div>
            ))}
          </PageStateHint>
          {module ? (
            <div style={{ marginTop: 12 }}>
              <Link to={module.route}>返回 {module.label} 总览</Link>
            </div>
          ) : null}
        </PanelCard>
      </div>

      <div className="two-col">
        <PanelCard
          title={planned ? '规划功能范围' : '已注册能力说明'}
          hint={<Tag>{page.featureStatus}</Tag>}
        >
          {page.plannedFeatures?.length ? (
            <ul className="p2-list">
              {page.plannedFeatures.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : (
            <PageStateHint>该页面暂无额外规划条目。</PageStateHint>
          )}
          {planned ? (
            <div className="muted" style={{ marginTop: 12, fontSize: 12 }}>
              以上能力在对应阶段后端 API 与权限模型落地前均不可用，不会产生任何真实业务结果。
            </div>
          ) : null}
        </PanelCard>

        <PanelCard title="字段与信息结构" hint={<Tag>P2 信息架构</Tag>}>
          {page.entityFields?.length ? (
            <div className="field-chip-list">
              {page.entityFields.map((field) => (
                <span className="field-chip" key={field}>
                  {field}
                </span>
              ))}
            </div>
          ) : (
            <PageStateHint>未定义结构化字段；以真实页面与既有后端数据为准。</PageStateHint>
          )}
        </PanelCard>
      </div>

      <PanelCard
        title="后端依赖与 API 缺口"
        hint={<Tag color={page.backendApis.length ? 'green' : 'gold'}>{page.backendApis.length ? '已接入真实 API' : '尚未接入'}</Tag>}
      >
        {page.backendApis.length > 0 ? (
          <ul className="p2-list mono-list">
            {page.backendApis.map((api) => (
              <li key={api}>
                <Tag color="green">已接入</Tag>
                <span className="mono">{api}</span>
              </li>
            ))}
          </ul>
        ) : null}
        {page.plannedApis.length > 0 ? (
          <ul className="p2-list mono-list">
            {page.plannedApis.map((api) => (
              <li key={api}>
                <Tag color="gold">规划</Tag>
                <span className="mono">{api}</span>
              </li>
            ))}
          </ul>
        ) : null}
        {page.backendApis.length === 0 && page.plannedApis.length === 0 ? (
          <PageStateHint>该页面不依赖后端 API，仅展示统一配置或兼容入口。</PageStateHint>
        ) : null}
        {page.dependencies.length > 0 ? (
          <div className="muted" style={{ marginTop: 10 }}>
            后续实现阶段：{page.dependencies.join('、')}；P2 不提前实现，也不进入后续阶段。
          </div>
        ) : null}
      </PanelCard>
    </div>
  )
}