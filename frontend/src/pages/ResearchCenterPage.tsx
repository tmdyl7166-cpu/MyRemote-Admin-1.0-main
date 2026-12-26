import { Link, useLocation } from 'react-router-dom'
import { Alert, Space, Tag } from 'antd'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { findPageCapability, PAGE_CAPABILITIES } from '../config/pageCapabilities'
import { RESEARCH_CATEGORIES } from '../config/researchCategories'

export default function ResearchCenterPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const researchPages = PAGE_CAPABILITIES.filter((item) => item.moduleId === 'research')
  const migratedPages = researchPages.filter((item) => item.id.startsWith('research-migrated-'))
  const realCount = migratedPages.filter((item) => item.featureStatus === 'REAL_IMPLEMENTED').length
  const partialCount = migratedPages.filter((item) => item.featureStatus === 'PARTIAL').length
  const interfaceCount = migratedPages.filter((item) => item.featureStatus === 'INTERFACE_ONLY').length

  return (
    <div className="page-wrap research-center-page" data-page-id={page?.id ?? 'research-overview'}>
      <PageHeader
        title="专业研究总览"
        subtitle="专业研究能力 · 平台的一组领域能力包，而不是平台本身的唯一定位"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            <Tag>9 个研究领域</Tag>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="既有专业研究模块全部保留并按研究领域归位"
        description="所有已有专业研究页面、后端 API 与权限边界保持不变；安全研究的执行能力继续受项目授权、用户权限、工具策略、审批和隔离执行环境约束。旧链接通过显式重定向继续可用。"
      />

      <div className="overview-context-bar">
        <span>
          已迁入研究领域页面：<b>{migratedPages.length}</b> 个
        </span>
        <span>
          真实实现 <b>{realCount}</b> · 部分实现 <b>{partialCount}</b> · 仅界面/预览 <b>{interfaceCount}</b>
        </span>
        <span className="muted">以上为页面能力注册表统计，不代表业务执行指标。</span>
      </div>

      <div className="research-category-grid">
        {RESEARCH_CATEGORIES.map((category) => {
          const pages = migratedPages.filter(
            (item) => item.route === category.route || item.route.startsWith(`${category.route}/`),
          )
          return (
            <Link
              key={category.key}
              to={category.route}
              className="research-category-card"
              data-category={category.key}
            >
              <div className="research-category-head">
                <b>{category.label}</b>
                <FeatureStatusTag status={category.featureStatus} compact />
              </div>
              <div className="research-category-en muted">{category.labelEn}</div>
              <p>{category.description}</p>
              <div className="research-category-foot">
                <span>{pages.length > 0 ? `已保留 ${pages.length} 个页面` : '规划领域 · 暂无迁移页面'}</span>
                <span className="muted">阶段 {category.phase}</span>
              </div>
            </Link>
          )
        })}
      </div>

      <PanelCard title="合规与权限边界" hint={<Tag>沿用现有 RBAC 与项目权限</Tag>}>
        <ul className="p2-list">
          <li>所有专业研究页面继续使用现有 JWT 认证、RBAC、AuthzContext 与项目作用域；前端菜单隐藏不替代后端授权检查。</li>
          <li>涉及安全研究的执行能力必须继续受项目授权、用户权限、工具策略、审批与隔离执行环境约束。</li>
          <li>仅界面/预览页面（如防御情报、链路模拟、漏洞分析、测试优化、区块链安全、部分蓝方区域）不展示虚构业务数据。</li>
          <li>专业研究页面通过统一工具注册表与能力目录复用能力；后续阶段通过能力中心组合工具，不各自重建工具系统。</li>
        </ul>
      </PanelCard>
    </div>
  )
}