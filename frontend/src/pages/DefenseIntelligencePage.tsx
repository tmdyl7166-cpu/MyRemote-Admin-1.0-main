import ModuleStatusPage from '../components/ModuleStatusPage'

export default function DefenseIntelligencePage() {
  return (
    <ModuleStatusPage
      title="Defense Intelligence · 防御情报中心"
      subtitle="通过只读 API 获取防御产品、防御能力与防御响应信息（尚未接入 UDA-Manager）"
      plannedFeatures={[
        '通过认证只读 API 对接独立项目 UDA-Manager，获取防御产品、版本与防御能力',
        '同步检测事件、拦截事件、风险告警与设备异常（按时间线展示）',
        '将攻方任务执行与防御响应关联，明确区分 DETECTED（已检测）与 BLOCKED（已拦截）',
        '防御产品版本差异对比与能力变化记录',
      ]}
      apiGaps={[
        '后端防御事件模型与只读同步服务（UDA-Manager 只读 API 客户端）',
        'GET /api/v1/defense/products：防御产品与版本列表',
        'GET /api/v1/defense/responses：防御响应记录（检测 / 拦截 / 告警）',
        'GET /api/v1/defense/linkage?task_id=：攻方任务与防御事件关联查询',
        'UDA-Manager 侧只读认证与接口约定（不得直接写入其数据库）',
      ]}
      note="UDA-Manager 为独立项目，尚未提供只读对接。当前页面不展示任何防御产品、检测或拦截记录。"
    />
  )
}
