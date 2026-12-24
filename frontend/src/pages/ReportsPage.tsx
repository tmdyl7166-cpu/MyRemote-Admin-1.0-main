import ModuleStatusPage from '../components/ModuleStatusPage'

export default function ReportsPage() {
  return (
    <ModuleStatusPage
      title="Reports · 测试报告"
      subtitle="生成、预览和管理安全测试评估报告（尚未接入后端报告服务）"
      plannedFeatures={[
        '按测试项目生成防御能力评估、漏洞分析、任务执行摘要等报告',
        '报告章节：测试范围与授权、任务执行情况、防御响应分析（区分 DETECTED 与 BLOCKED）、证据索引与哈希校验结果、漏洞与修复建议、结论与未覆盖范围',
        '报告预览、导出与归档查询',
      ]}
      apiGaps={[
        'GET/POST /api/v1/reports：报告列表、生成与详情',
        'POST /api/v1/reports/{id}/export：报告导出（PDF / JSON）',
        '报告与任务、证据、漏洞记录的关联模型与持久化',
      ]}
      note="后端尚无报告模型与生成/导出 API。当前页面不展示任何演示报告，不提供创建报告的假写入入口。"
    />
  )
}
