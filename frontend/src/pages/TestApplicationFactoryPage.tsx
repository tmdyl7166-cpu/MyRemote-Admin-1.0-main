import ModuleStatusPage from '../components/ModuleStatusPage'

export default function TestApplicationFactoryPage() {
  return (
    <ModuleStatusPage
      title="Test Application Factory · 测试应用工厂"
      subtitle="创建、构建、版本管理用于安全验证的测试应用程序（尚未接入后端）"
      plannedFeatures={[
        '测试应用模板管理（Web / 本地测试程序）',
        '应用构建任务与版本管理',
        '构建产物存储与下载记录',
        'Android / iOS / Windows 测试程序库（后续阶段）',
      ]}
      apiGaps={[
        '测试应用模板、版本与构建任务后端模型与迁移',
        'GET/POST /api/v1/app-factory/templates：应用模板管理',
        'POST /api/v1/app-factory/builds：构建任务与状态查询',
        'GET /api/v1/app-factory/artifacts：构建产物与下载',
        '构建沙箱与产物存储路径配置',
      ]}
      note="后端尚无应用模板、构建与产物管理接口。当前页面不展示演示应用或模板，不提供构建操作的假成功反馈。"
    />
  )
}
