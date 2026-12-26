import { Link, useLocation } from 'react-router-dom'
import { Alert, Space, Tag } from 'antd'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { findPageCapability, PAGE_CAPABILITIES } from '../config/pageCapabilities'
import { findResearchCategory } from '../config/researchCategories'

export default function ResearchCategoryPage() {
  const location = useLocation()
  const category = findResearchCategory(location.pathname)
  const page = findPageCapability(location.pathname)

  if (!category) {
    return (
      <div className="page-wrap">
        <Alert
          type="error"
          showIcon
          message="未找到专业研究分类"
          description="请从专业研究总览选择有效的研究领域入口。"
        />
        <div style={{ marginTop: 12 }}>
          <Link to="/research">返回专业研究总览</Link>
        </div>
      </div>
    )
  }

  const pages = PAGE_CAPABILITIES.filter(
    (item) => item.route.startsWith(`${category.route}/`) && item.moduleId === 'research',
  )
  const placeholderOnly = category.featureStatus === 'INTERFACE_ONLY'

  return (
    <div className="page-wrap research-category-page" data-category={category.key}>
      <PageHeader
        title={category.label}
        subtitle={`专业研究能力 · ${category.description}`}
        extra={
          <Space wrap>
            <FeatureStatusTag status={category.featureStatus} />
            {page ? <FeatureStatusTag status={page.featureStatus} compact /> : null}
            <Link to="/research">返回研究总览</Link>
          </Space>
        }
      />

      <Alert
        type={placeholderOnly ? 'warning' : 'info'}
        showIcon
        style={{ marginBottom: 16 }}
        message={
          placeholderOnly
            ? '该研究领域当前仅建立分类入口（INTERFACE_ONLY）'
            : '该研究领域包含既有真实页面与界面入口，状态逐页明确标注'
        }
        description={
          placeholderOnly
            ? `当前不存在已接入后端的专业研究页面；规划于 ${category.phase}。以下仅展示规划能力，不提供可用执行操作，也不展示虚构研究数据。`
            : '以下页面均为 P0 基线中已有专业研究页面，保留原组件与后端 API，已通过新路由归位且旧链接重定向兼容。点击进入真实页面；权限、项目授权与审批策略保持生效。'
        }
      />

      {pages.length > 0 ? (
        <div className="research-page-grid">
          {pages.map((item) => (
            <Link
              key={item.id}
              to={item.route}
              className="research-page-card"
              data-page-id={item.id}
              data-feature-status={item.featureStatus}
            >
              <div className="research-page-card-head">
                <b>{item.title}</b>
                <FeatureStatusTag status={item.featureStatus} compact />
              </div>
              <p>{item.businessDescription}</p>
              <div className="research-page-card-foot">
                <span className="mono">{item.route}</span>
                {item.legacyRoutes.length > 0 ? (
                  <span className="muted">旧路由：{item.legacyRoutes.join(' , ')}</span>
                ) : (
                  <span className="muted">新增归属入口</span>
                )}
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <div className="two-col">
          <PanelCard title="规划能力范围" hint={<Tag>{category.phase}</Tag>}>
            <ul className="p2-list">
              {category.futureCapabilities.map((cap) => (
                <li key={cap}>{cap}</li>
              ))}
            </ul>
            <div className="muted" style={{ marginTop: 12 }}>
              当前阶段仅建立领域入口与导航，不实现对应后端能力。
            </div>
          </PanelCard>
          <PanelCard title="可复用的现有平台能力" hint={<Tag>不另建平行系统</Tag>}>
            <ul className="p2-list">
              <li><Link to="/capabilities/registry">工具注册表</Link>：复用现有工具与适配器</li>
              <li><Link to="/capabilities/lifecycle">工具生命周期</Link>：执行、健康检查与留痕</li>
              <li><Link to="/system/projects">项目管理</Link>：研究项目沿用现有项目与成员权限</li>
              <li><Link to="/execution/overview">执行与实验环境</Link>：任务、队列、证据与报告</li>
            </ul>
          </PanelCard>
        </div>
      )}

      {pages.length > 0 ? (
        <PanelCard title="领域边界与权限说明" hint={<Tag>P2 迁移</Tag>}>
          <ul className="p2-list">
            <li>页面组件与后端 API 未被重写或删除；迁移仅调整前端路由归属与布局展示。</li>
            <li>旧路由通过显式重定向继续访问，并保留查询参数与当前项目上下文。</li>
            <li>后端仍执行现有认证、RBAC、项目作用域与审批策略，前端不新增/不绕过权限。</li>
          </ul>
        </PanelCard>
      ) : null}
    </div>
  )
}