import ModuleStatusPage from '../components/ModuleStatusPage'

export default function LinkSimulationPage() {
  return (
    <ModuleStatusPage
      title="Link Simulation · 链接安全模拟"
      subtitle="授权测试链接、测试域名、测试页面与访问行为验证（尚未接入后端）"
      plannedFeatures={[
        '登记授权测试链接与测试域名（仅限本地 / 隔离测试环境）',
        '测试页面模板与访问日志记录',
        '域名解析、HTTPS 证书与重定向检查任务',
        '链接测试产生的原始证据归档与完整性校验',
      ]}
      apiGaps={[
        '链接 / 域名 / 测试页面 / 访问日志后端模型与迁移',
        'GET/POST /api/v1/link-simulation/links：测试链接管理',
        'GET/POST /api/v1/link-simulation/domains：测试域名管理',
        'GET/POST /api/v1/link-simulation/pages：测试页面管理',
        '链接安全测试 Runner 与证据写入链路',
      ]}
      note="后端尚无链接模拟模型、接口与 Runner。当前页面不展示演示链接、访问日志或测试页面。"
    />
  )
}
