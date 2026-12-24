import ModuleStatusPage from '../components/ModuleStatusPage'

export default function OptimizationCenterPage() {
  return (
    <ModuleStatusPage
      title="Optimization Center · 测试优化中心"
      subtitle="覆盖率分析、场景优化建议、回归测试与版本效果对比（尚未接入后端）"
      plannedFeatures={[
        '基于真实历史任务与执行结果的覆盖率 / 场景缺口分析',
        '优化建议与优先级排序（仅在存在真实执行结果后建立）',
        '回归测试对比与版本效果统计',
      ]}
      apiGaps={[
        '历史执行结果统计分析服务与 API',
        'GET /api/v1/optimization/coverage：覆盖缺口分析',
        'GET /api/v1/optimization/suggestions：优化建议',
        'GET /api/v1/optimization/regressions：回归对比数据',
        '统计口径定义（仅基于真实任务、执行记录与证据）',
      ]}
      note="后端尚无覆盖率分析、回归对比或优化建议模型/API，也不存在真实执行结果统计基础。当前页面不展示演示覆盖率或优化建议。"
    />
  )
}
