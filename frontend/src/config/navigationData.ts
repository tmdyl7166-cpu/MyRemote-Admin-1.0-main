import type { FeatureStatus } from './status.ts'

/**
 * P2 统一导航配置（唯一菜单定义来源）
 *
 * 菜单、二级导航、面包屑、页面标题、全局搜索均从本文件与 pageCapabilities.ts 派生。
 * 不允许在布局或页面中再维护第二套菜单结构。
 *
 * 字段命名与任务书 5.2 对齐：id / label / icon / route / parent / order / permission /
 * feature_status / children / legacy_route / description。
 * icon 在图层面由 navigation.tsx 的 ICON_MAP 根据 iconKey 生成，数据层保持纯 TS 便于机器审计。
 */

export type NavPermission = 'authenticated' | 'admin'

export interface NavItemData {
  id: string
  code?: string
  label: string
  labelEn: string
  iconKey?: string
  route: string
  parent: string | null
  order: number
  permission: NavPermission
  feature_status: FeatureStatus
  children?: NavItemData[]
  legacy_route?: string | string[]
  description: string
}

function child(
  parent: string,
  id: string,
  label: string,
  labelEn: string,
  route: string,
  order: number,
  feature_status: FeatureStatus,
  description: string,
  options: { permission?: NavPermission; legacy_route?: string | string[] } = {},
): NavItemData {
  return {
    id,
    label,
    labelEn,
    route,
    parent,
    order,
    permission: options.permission ?? 'authenticated',
    feature_status,
    children: [],
    legacy_route: options.legacy_route,
    description,
  }
}

export const PRIMARY_NAV_DATA: NavItemData[] = [
  {
    id: 'ai-overview',
    code: '01',
    label: 'AI 系统总览',
    labelEn: 'AI System Overview',
    iconKey: 'overview',
    route: '/ai-overview',
    parent: null,
    order: 1,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/control/overview'],
    description: '平台整体运行状态、真实资源计数、Worker、最近执行与待处理事项的统一入口。',
    children: [
      child('ai-overview', 'ai-overview-platform', '平台总览', 'Platform Overview', '/ai-overview', 1, 'PARTIAL', '平台整体运行概况与关键指标真实数据。'),
      child('ai-overview', 'ai-overview-runtime', '运行状态', 'Runtime Status', '/ai-overview/runtime', 2, 'PARTIAL', '后端健康、数据库、系统概览与各中心真实计数。'),
      child('ai-overview', 'ai-overview-workers', 'Worker 状态', 'Workers', '/ai-overview/workers', 3, 'PARTIAL', '任务队列汇总与 Worker 在线状态（真实接口）。'),
      child('ai-overview', 'ai-overview-executions', '最近执行', 'Recent Executions', '/ai-overview/executions', 4, 'PARTIAL', '最近任务、执行事件与工作流运行记录。'),
      child('ai-overview', 'ai-overview-resources', '资源状态', 'System Resources', '/ai-overview/resources', 5, 'INTERFACE_ONLY', '宿主机 CPU/内存/显存/磁盘监测指标，后端指标接口尚未接入。'),
      child('ai-overview', 'ai-overview-issues', '异常与待办', 'Issues & Pending', '/ai-overview/issues', 6, 'PARTIAL', '待审批任务、失败任务与最近错误等真实待办。'),
    ],
  },
  {
    id: 'models',
    code: '02',
    label: '本地模型中心',
    labelEn: 'Local Models',
    iconKey: 'models',
    route: '/models',
    parent: null,
    order: 2,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    description: '统一管理本地模型文件、版本、实例、运行状态、能力信息与资源占用。',
    children: [
      child('models', 'models-overview', '模型总览', 'Models Overview', '/models', 1, 'PARTIAL', '本地模型中心真实统计、运行时与存储状态聚合；运行验证状态如实标记 RUNTIME_NOT_TESTED。'),
      child('models', 'models-library', '模型库', 'Model Library', '/models/library', 2, 'PARTIAL', '已登记 GGUF 本地模型列表、详情、登记与注销（真实 /api/v1/models API；不自动下载模型）。'),
      child('models', 'models-files', '模型文件管理', 'Model Files', '/models/files', 3, 'PARTIAL', '扫描受控存储目录、校验 GGUF 文件并登记（不接收任意路径、不返回绝对路径）。'),
      child('models', 'models-versions', '模型版本管理', 'Model Versions', '/models/versions', 4, 'PARTIAL', '已登记模型版本、文件校验状态、量化/架构与能力声明/核验记录（真实 /models/versions）。'),
      child('models', 'models-instances', '模型实例', 'Model Instances', '/models/instances', 5, 'PARTIAL', '模型实例创建、加载、健康核实、实时状态查询与停止；进程与状态由后端真实管理。'),
      child('models', 'models-runtime', '模型运行状态', 'Model Runtime', '/models/runtime', 6, 'PARTIAL', '正式 llama.cpp 适配器检测结果与能力范围；未安装 llama-server 时如实显示 NOT_CONFIGURED / UNAVAILABLE。'),
      child('models', 'models-capabilities', '模型能力信息', 'Model Capabilities', '/models/capabilities', 7, 'PARTIAL', '模型版本声明的能力与真实推理核验结果分离展示（verified=false 仅代表声明）。'),
      child('models', 'models-test-runs', '模型测试记录', 'Model Test Runs', '/models/test-runs', 8, 'PARTIAL', '在 READY 实例上发起真实 chat_completion 测试并查看延迟、token 统计、错误与测试记录。'),
      child('models', 'models-resources', '模型资源占用', 'Model Resources', '/models/resources', 9, 'PARTIAL', '模型实例真实进程的内存 RSS、CPU 时间、GPU 采集状态与错误说明；不显示虚构资源数字。'),
      child('models', 'provider-center', 'Provider 中心', 'Provider Center', '/models/provider-center', 10, 'PARTIAL', 'P4 Provider 配置、健康检查与模型路由（真实 /api/v1/providers 与 /api/v1/model-router）。'),
    ],
  },
  {
    id: 'providers',
    code: '03',
    label: 'Provider 服务中心',
    labelEn: 'Provider Services',
    iconKey: 'providers',
    route: '/providers',
    parent: null,
    order: 3,
    permission: 'authenticated',
    feature_status: 'INTERFACE_ONLY',
    description: '统一管理 llama.cpp、Ollama、vLLM、OpenAI 兼容接口等本地与远程推理服务。',
    children: [
      child('providers', 'providers-overview', 'Provider 总览', 'Providers Overview', '/providers', 1, 'INTERFACE_ONLY', 'Provider 服务中心入口与运行状态说明；Provider 调用引擎尚未实现。'),
      child('providers', 'providers-local', '本地 Provider', 'Local Providers', '/providers/local', 2, 'PLANNED', '本地 llama.cpp / Ollama / vLLM 等推理服务接入（P4 规划）。'),
      child('providers', 'providers-remote', '远程 Provider', 'Remote Providers', '/providers/remote', 3, 'PLANNED', '远程 OpenAI 兼容接口与其他推理服务接入（P4 规划）。'),
      child('providers', 'providers-configuration', 'Provider 配置', 'Provider Configuration', '/providers/configuration', 4, 'PLANNED', 'Provider 端点与参数配置；凭据仅引用脱敏状态（P4 规划）。'),
      child('providers', 'providers-model-bindings', '模型绑定', 'Model Bindings', '/providers/model-bindings', 5, 'PLANNED', 'Provider 与本地模型实例的绑定关系（P4 规划）。'),
      child('providers', 'providers-health', '服务健康检查', 'Health Checks', '/providers/health', 6, 'PLANNED', 'Provider 健康检查与可用性状态（P4 规划）。'),
      child('providers', 'providers-calls', '调用记录', 'Call Records', '/providers/calls', 7, 'PLANNED', '模型服务调用留痕与耗时统计（P4 / P10 规划）。'),
      child('providers', 'providers-connection-test', '连接测试', 'Connection Test', '/providers/connection-test', 8, 'PLANNED', 'Provider 连接测试，当前阶段不提供可用测试操作（P4 规划）。'),
    ],
  },
  {
    id: 'agents',
    code: '04',
    label: 'Agent 智能体中心',
    labelEn: 'Agent Center',
    iconKey: 'agents',
    route: '/agents',
    parent: null,
    order: 4,
    permission: 'authenticated',
    feature_status: 'INTERFACE_ONLY',
    description: '管理由模型、系统指令、工具、知识库、能力约束与执行策略组成的可配置执行主体。',
    children: [
      child('agents', 'agents-overview', 'Agent 总览', 'Agents Overview', '/agents', 1, 'INTERFACE_ONLY', 'Agent 智能体模型说明、组成结构与规划状态；Agent Orchestrator 尚未实现。'),
      child('agents', 'agents-list', 'Agent 列表', 'Agent List', '/agents/list', 2, 'PLANNED', 'Agent 定义列表与运行摘要（P5 规划）。'),
      child('agents', 'agents-create', 'Agent 创建', 'Create Agent', '/agents/create', 3, 'PLANNED', '创建 Agent 配置；P2 不提供可用的创建提交操作（P5 规划）。'),
      child('agents', 'agents-configuration', 'Agent 配置', 'Agent Configuration', '/agents/configuration', 4, 'PLANNED', '系统指令、执行策略与能力约束配置（P5 规划）。'),
      child('agents', 'agents-model-bindings', '模型绑定', 'Model Bindings', '/agents/model-bindings', 5, 'PLANNED', 'Agent 与模型/Provider 的绑定（P5 规划）。'),
      child('agents', 'agents-tool-bindings', '工具绑定', 'Tool Bindings', '/agents/tool-bindings', 6, 'PLANNED', '复用 Tool Registry 的工具绑定（P5 规划）。'),
      child('agents', 'agents-knowledge-bindings', '知识库绑定', 'Knowledge Bindings', '/agents/knowledge-bindings', 7, 'PLANNED', 'Agent 与知识库的绑定（P5 / P6 规划）。'),
      child('agents', 'agents-capabilities', '能力配置', 'Capability Config', '/agents/capabilities', 8, 'PLANNED', 'Agent 可用能力与边界配置（P5 / P7 规划）。'),
      child('agents', 'agents-executions', '执行记录', 'Execution History', '/agents/executions', 9, 'PLANNED', 'Agent 执行记录与轨迹（P5 / P10 规划）。'),
      child('agents', 'agents-versions', 'Agent 版本', 'Agent Versions', '/agents/versions', 10, 'PLANNED', 'Agent 配置版本与发布历史（P5 规划）。'),
    ],
  },
  {
    id: 'workflows',
    code: '05',
    label: 'DAG 工作流中心',
    labelEn: 'DAG Workflows',
    iconKey: 'workflows',
    route: '/workflows',
    parent: null,
    order: 5,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/range/workflows'],
    description: '整合现有工作流引擎与编排页面，管理 DAG 定义、版本、运行与审批；当前后端支持 start/tool/approval/end。',
    children: [
      child('workflows', 'workflows-overview', '工作流总览', 'Workflow Overview', '/workflows', 1, 'PARTIAL', '现有工作流编排页（定义、运行、预算、审批与节点运行）整合入口。', { legacy_route: ['/range/workflows'] }),
      child('workflows', 'workflows-list', '工作流列表', 'Workflow List', '/workflows/list', 2, 'PARTIAL', '工作流定义列表（复用现有真实页面）。'),
      child('workflows', 'workflows-designer', '工作流设计器', 'Workflow Designer', '/workflows/designer', 3, 'PARTIAL', '现有 JSON 图编辑、校验与版本发布能力（未重写 Workflow Engine）。'),
      child('workflows', 'workflows-node-config', '节点配置', 'Node Types', '/workflows/node-config', 4, 'PARTIAL', '展示后端真实支持的节点类型与未来规划节点类型清单。'),
      child('workflows', 'workflows-runs', '执行历史', 'Workflow Runs', '/workflows/runs', 5, 'PARTIAL', '工作流运行历史（复用现有真实页面）。'),
      child('workflows', 'workflows-runtime', '运行状态', 'Runtime Status', '/workflows/runtime', 6, 'PARTIAL', '当前运行/等待审批/失败等工作流状态（复用现有真实页面）。'),
      child('workflows', 'workflows-failures', '失败记录', 'Failure Records', '/workflows/failures', 7, 'PARTIAL', '失败运行、节点错误与失败策略记录（复用现有真实页面）。'),
      child('workflows', 'workflows-versions', '工作流版本', 'Workflow Versions', '/workflows/versions', 8, 'PARTIAL', '工作流草稿/冻结版本记录（复用现有真实页面）。'),
    ],
  },
  {
    id: 'capabilities',
    code: '06',
    label: '工具与能力中心',
    labelEn: 'Tools & Capabilities',
    iconKey: 'capabilities',
    route: '/capabilities',
    parent: null,
    order: 6,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/capabilities', '/tools', '/tools/lifecycle'],
    description: '复用现有 Tool Registry、工具生命周期与适配器；工具是可调用执行单元，能力是由模型、工具、Agent、知识与工作流组成的可复用组合。',
    children: [
      child('capabilities', 'capabilities-overview', '工具总览', 'Capabilities Overview', '/capabilities', 1, 'PARTIAL', '基于真实 /tools 与 /capabilities 接口的工具与能力总览。', { legacy_route: ['/capabilities'] }),
      child('capabilities', 'capabilities-registry', '工具注册表', 'Tool Registry', '/capabilities/registry', 2, 'REAL_IMPLEMENTED', '现有 Tool Registry 真实页面。', { legacy_route: ['/tools'] }),
      child('capabilities', 'capabilities-categories', '工具分类', 'Tool Categories', '/capabilities/categories', 3, 'REAL_IMPLEMENTED', '按分类查看工具（复用现有工具注册表真实页面）。'),
      child('capabilities', 'capabilities-versions', '工具版本', 'Tool Versions', '/capabilities/versions', 4, 'PLANNED', '独立工具版本管理（P7 规划；当前注册表仅展示已有 version 字段）。'),
      child('capabilities', 'capabilities-dependencies', '工具依赖', 'Tool Dependencies', '/capabilities/dependencies', 5, 'PLANNED', '工具依赖声明与解析（P7 规划）。'),
      child('capabilities', 'capabilities-lifecycle', '工具生命周期', 'Tool Lifecycle', '/capabilities/lifecycle', 6, 'REAL_IMPLEMENTED', '现有工具生命周期、导入审核与执行记录真实页面。', { legacy_route: ['/tools/lifecycle'] }),
      child('capabilities', 'capabilities-runs', '工具执行记录', 'Tool Runs', '/capabilities/runs', 7, 'REAL_IMPLEMENTED', '工具执行记录（复用现有工具生命周期页真实数据）。'),
      child('capabilities', 'capabilities-catalog', '能力目录', 'Capability Catalog', '/capabilities/catalog', 8, 'REAL_IMPLEMENTED', '现有攻方能力中心真实页面（能力目录、工具台账与工具接入）。'),
      child('capabilities', 'capabilities-compositions', '能力组合', 'Capability Composition', '/capabilities/compositions', 9, 'PLANNED', '面向 AI 的统一能力组合定义与编排（P7 规划）。'),
      child('capabilities', 'capabilities-binding-dependencies', '能力依赖', 'Capability Dependencies', '/capabilities/binding-dependencies', 10, 'PLANNED', '能力对模型、工具、Agent、知识库与工作流的依赖图（P7 规划）。'),
      child('capabilities', 'capabilities-validation', '能力验证', 'Capability Validation', '/capabilities/validation', 11, 'PLANNED', '统一能力验证与准入（P7 规划）。'),
    ],
  },
  {
    id: 'knowledge',
    code: '07',
    label: '知识库中心',
    labelEn: 'Knowledge Center',
    iconKey: 'knowledge',
    route: '/knowledge',
    parent: null,
    order: 7,
    permission: 'authenticated',
    feature_status: 'INTERFACE_ONLY',
    description: '知识库、文档、分块、索引与检索溯源入口；P2 不实现向量数据库、Embedding 与 RAG 引擎。',
    children: [
      child('knowledge', 'knowledge-overview', '知识库总览', 'Knowledge Overview', '/knowledge', 1, 'INTERFACE_ONLY', '知识库中心入口与未来支持格式说明；后端知识库 API 尚未接入。'),
      child('knowledge', 'knowledge-bases', '知识库列表', 'Knowledge Bases', '/knowledge/bases', 2, 'PLANNED', '知识库列表与元数据管理（P6 规划）。'),
      child('knowledge', 'knowledge-documents', '文档管理', 'Documents', '/knowledge/documents', 3, 'PLANNED', '文档上传、状态与删除管理（P6 规划）。'),
      child('knowledge', 'knowledge-versions', '文档版本', 'Document Versions', '/knowledge/versions', 4, 'PLANNED', '文档版本与变更记录（P6 规划）。'),
      child('knowledge', 'knowledge-import', '文件导入', 'Import Files', '/knowledge/import', 5, 'PLANNED', 'PDF / DOCX / Markdown / TXT / 代码仓库 / 结构化数据导入（P6 规划）。'),
      child('knowledge', 'knowledge-parsing', '内容解析', 'Parsing', '/knowledge/parsing', 6, 'PLANNED', '文档解析流水线与失败记录（P6 规划）。'),
      child('knowledge', 'knowledge-chunks', '分块管理', 'Chunks', '/knowledge/chunks', 7, 'PLANNED', '文本分块查看与调整（P6 规划）。'),
      child('knowledge', 'knowledge-indexes', '索引状态', 'Index Status', '/knowledge/indexes', 8, 'PLANNED', '索引构建状态与统计（P6 规划）。'),
      child('knowledge', 'knowledge-retrieval', '检索测试', 'Retrieval Test', '/knowledge/retrieval', 9, 'PLANNED', '检索测试与命中结果（P6 规划）。'),
      child('knowledge', 'knowledge-citations', '引用与溯源', 'Citations', '/knowledge/citations', 10, 'PLANNED', '回答引用与知识溯源（P6 规划）。'),
    ],
  },
  {
    id: 'ai-workbench',
    code: '08',
    label: 'AI 开发工作台',
    labelEn: 'AI Workbench',
    iconKey: 'workbench',
    route: '/ai-workbench',
    parent: null,
    order: 8,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/projects/:id'],
    description: '平台日常开发工作入口，整合现有项目源码扫描与 Developer Center 等真实能力，规划统一模型/Agent 任务工作流。',
    children: [
      child('ai-workbench', 'ai-workbench-home', '工作台首页', 'Workbench Home', '/ai-workbench', 1, 'PARTIAL', '当前项目上下文、已整合真实能力入口与规划能力说明。'),
      child('ai-workbench', 'ai-workbench-conversations', '对话与任务', 'Conversations & Tasks', '/ai-workbench/conversations', 2, 'PLANNED', '统一模型对话与开发任务（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-code-analysis', '代码分析', 'Code Analysis', '/ai-workbench/code-analysis', 3, 'PLANNED', 'AI 代码分析；现有静态项目画像见仓库分析（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-code-generation', '代码生成', 'Code Generation', '/ai-workbench/code-generation', 4, 'PLANNED', '代码生成与补丁建议（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-code-editing', '代码修改', 'Code Editing', '/ai-workbench/code-editing', 5, 'PLANNED', '受控代码修改与审核（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-repository-analysis', '仓库分析', 'Repository Analysis', '/ai-workbench/repository-analysis', 6, 'PARTIAL', '项目列表与现有静态仓库画像入口（真实 /projects 接口）。'),
      child('ai-workbench', 'ai-workbench-files', '文件管理', 'File Manager', '/ai-workbench/files', 7, 'PLANNED', '项目文件浏览与导入（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-task-plan', '任务计划', 'Task Planning', '/ai-workbench/task-plan', 8, 'PLANNED', '开发任务拆解与步骤计划（P7 规划）。'),
      child('ai-workbench', 'ai-workbench-agent-collaboration', 'Agent 协作', 'Agent Collaboration', '/ai-workbench/agent-collaboration', 9, 'PLANNED', '多 Agent 协作执行（P5 / P7 规划）。'),
      child('ai-workbench', 'ai-workbench-comparison', '结果对比', 'Result Comparison', '/ai-workbench/comparison', 10, 'PLANNED', '多模型/多方案结果对比（P7 / P11 规划）。'),
      child('ai-workbench', 'ai-workbench-history', '任务历史', 'Task History', '/ai-workbench/history', 11, 'PLANNED', 'AI 开发任务历史（P7 规划；当前可查看执行任务与 Developer Center）。'),
    ],
  },
  {
    id: 'research',
    code: '09',
    label: '专业研究能力',
    labelEn: 'Professional Research',
    iconKey: 'research',
    route: '/research',
    parent: null,
    order: 9,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/redteam/overview', '/blueteam', '/range', '/attack-simulation', '/observer'],
    description: '将已有红蓝对抗、网络安全、漏洞、自动化测试、金融风控等专业业务归位为研究领域能力包，保留全部旧页面与权限策略。',
    children: [
      child('research', 'research-overview', '专业研究总览', 'Research Overview', '/research', 1, 'PARTIAL', '专业研究能力总览与研究领域分类入口。'),
      child('research', 'research-red-blue', '红蓝对抗研究', 'Red/Blue Research', '/research/red-blue', 2, 'PARTIAL', '红方、蓝方、观察方、运营模式与载体中心等既有研究与演练能力。'),
      child('research', 'research-network-security', '网络安全研究', 'Network Security', '/research/network-security', 3, 'PARTIAL', '攻击场景、出口/内容匹配与防御情报等既有网络安全研究能力。'),
      child('research', 'research-vulnerability', '漏洞分析与修复验证', 'Vulnerability Research', '/research/vulnerability', 4, 'PARTIAL', '漏洞分析、发现与修复验证能力（分析页尚未接入后端，发现页真实）。'),
      child('research', 'research-reverse-engineering', '逆向工程研究', 'Reverse Engineering', '/research/reverse-engineering', 5, 'INTERFACE_ONLY', '逆向工程研究入口；专业逆向分析工具能力待后续阶段接入。'),
      child('research', 'research-automation-testing', '自动化测试', 'Automation Testing', '/research/automation-testing', 6, 'PARTIAL', '测试优化与测试应用工场等既有测试研究入口。'),
      child('research', 'research-data-analysis', '数据分析', 'Data Analysis', '/research/data-analysis', 7, 'INTERFACE_ONLY', '数据分析研究入口；统一分析能力待 P7+ 接入。'),
      child('research', 'research-financial-risk', '金融风控研究', 'Financial Risk', '/research/financial-risk', 8, 'PARTIAL', '金融风控研究能力（含既有区块链钱包安全页面入口）。'),
      child('research', 'research-network-system', '网络与系统分析', 'Network & System Analysis', '/research/network-system', 9, 'PARTIAL', '靶场目标、授权检查、测试配置、任务结果与分析等既有能力。'),
      child('research', 'research-custom-projects', '自定义研究项目', 'Custom Research', '/research/custom-projects', 10, 'INTERFACE_ONLY', '自定义研究项目与能力包扩展入口（后续阶段规划）。'),
    ],
  },
  {
    id: 'execution',
    code: '10',
    label: '执行与实验环境',
    labelEn: 'Execution & Labs',
    iconKey: 'execution',
    route: '/execution',
    parent: null,
    order: 10,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/tasks', '/environments', '/range/queue', '/range/nodes', '/evidence', '/reports', '/policy'],
    description: '整合现有 Task Queue、Worker、Execution Control、执行节点、审批、Evidence 与 Reports，不建立第二套调度系统。',
    children: [
      child('execution', 'execution-overview', '执行总览', 'Execution Overview', '/execution', 1, 'PARTIAL', '任务、队列、Worker、执行节点、证据与报告的真实聚合入口。'),
      child('execution', 'execution-tasks', '任务管理', 'Tasks', '/execution/tasks', 2, 'REAL_IMPLEMENTED', '现有测试任务管理真实页面。', { legacy_route: ['/tasks'] }),
      child('execution', 'execution-queue', '任务队列', 'Task Queue', '/execution/queue', 3, 'REAL_IMPLEMENTED', '现有持久化任务队列与 Worker 真实页面。', { legacy_route: ['/range/queue'] }),
      child('execution', 'execution-workers', 'Worker 管理', 'Workers', '/execution/workers', 4, 'REAL_IMPLEMENTED', 'Worker 注册、状态与执行数据（复用现有任务队列与 Worker 页面）。'),
      child('execution', 'execution-nodes', '执行节点', 'Execution Nodes', '/execution/nodes', 5, 'REAL_IMPLEMENTED', '现有执行节点管理真实页面。', { legacy_route: ['/range/nodes'] }),
      child('execution', 'execution-environments', '执行环境', 'Environments', '/execution/environments', 6, 'REAL_IMPLEMENTED', '现有测试环境与隔离状态管理真实页面。', { legacy_route: ['/environments'] }),
      child('execution', 'execution-sandbox', '沙箱管理', 'Sandbox', '/execution/sandbox', 7, 'PLANNED', '独立沙箱隔离编排能力（P10 规划；当前不伪造沙箱执行状态）。'),
      child('execution', 'execution-budgets', '资源预算', 'Budgets', '/execution/budgets', 8, 'REAL_IMPLEMENTED', '现有 Execution Control 预算台账与执行进程真实数据。'),
      child('execution', 'execution-logs', '执行日志', 'Execution Logs', '/execution/logs', 9, 'REAL_IMPLEMENTED', '执行事件与取消请求留痕（真实 /executions/events）。'),
      child('execution', 'execution-results', '结果管理', 'Results', '/execution/results', 10, 'PARTIAL', '证据与报告的真实计数及入口聚合。'),
      child('execution', 'execution-evidence', '证据中心', 'Evidence', '/execution/evidence', 11, 'REAL_IMPLEMENTED', '现有证据中心真实页面。', { legacy_route: ['/evidence'] }),
      child('execution', 'execution-reports', '报告中心', 'Reports', '/execution/reports', 12, 'REAL_IMPLEMENTED', '现有报告中心真实页面。', { legacy_route: ['/reports'] }),
      child('execution', 'execution-retry', '失败重试', 'Retry', '/execution/retry', 13, 'REAL_IMPLEMENTED', '失败任务/队列重试（复用现有任务队列页面真实重试能力）。'),
      child('execution', 'execution-approvals', '执行审批', 'Approvals', '/execution/approvals', 14, 'REAL_IMPLEMENTED', '现有策略与审批真实页面（复用 PolicyPage）。'),
    ],
  },
  {
    id: 'evaluations',
    code: '11',
    label: '能力评估中心',
    labelEn: 'Evaluations',
    iconKey: 'evaluations',
    route: '/evaluations',
    parent: null,
    order: 11,
    permission: 'authenticated',
    feature_status: 'INTERFACE_ONLY',
    description: '模型、Agent、工具、工作流与基准评估入口；P2 仅建立页面与导航结构，不建设评估执行引擎。',
    children: [
      child('evaluations', 'evaluations-overview', '评估总览', 'Evaluations Overview', '/evaluations', 1, 'INTERFACE_ONLY', '评估维度与评估中心入口说明；评估执行引擎尚待后续阶段实现。'),
      child('evaluations', 'evaluations-models', '模型评估', 'Model Evaluation', '/evaluations/models', 2, 'PLANNED', '模型正确性、响应时间与资源占用评估（P3 / P11 规划）。'),
      child('evaluations', 'evaluations-agents', 'Agent 评估', 'Agent Evaluation', '/evaluations/agents', 3, 'PLANNED', 'Agent 任务完成率与工具调用准确率评估（P5 / P11 规划）。'),
      child('evaluations', 'evaluations-tools', '工具评估', 'Tool Evaluation', '/evaluations/tools', 4, 'PLANNED', '工具质量、稳定性与准确性评估（P7 / P11 规划）。'),
      child('evaluations', 'evaluations-workflows', '工作流评估', 'Workflow Evaluation', '/evaluations/workflows', 5, 'PLANNED', '工作流完整性与可复现性评估（P8 / P11 规划）。'),
      child('evaluations', 'evaluations-benchmarks', '基准测试', 'Benchmarks', '/evaluations/benchmarks', 6, 'PLANNED', '基准测试集与运行对比（P11 规划）。'),
      child('evaluations', 'evaluations-datasets', '测试集', 'Datasets', '/evaluations/datasets', 7, 'PLANNED', '评估测试集管理（P11 规划）。'),
      child('evaluations', 'evaluations-results', '评估结果', 'Evaluation Results', '/evaluations/results', 8, 'PLANNED', '评估结果明细（P11 规划）。'),
      child('evaluations', 'evaluations-trends', '质量趋势', 'Quality Trends', '/evaluations/trends', 9, 'PLANNED', '质量与稳定性趋势（P11 规划）。'),
    ],
  },
  {
    id: 'system',
    code: '12',
    label: '系统管理中心',
    labelEn: 'System Center',
    iconKey: 'system',
    route: '/system',
    parent: null,
    order: 12,
    permission: 'authenticated',
    feature_status: 'PARTIAL',
    legacy_route: ['/access-control', '/projects', '/settings', '/developer-center', '/platform', '/policy'],
    description: '整合用户、角色、权限、项目、Provider 凭据、系统设置、审计、安全策略、系统健康、Developer Center 与平台维护；管理员专属页面继续执行 Admin 权限检查。',
    children: [
      child('system', 'system-overview', '系统总览', 'System Overview', '/system', 1, 'PARTIAL', '用户/角色/项目/系统健康与最近操作总览（管理员专属）。', { permission: 'admin' }),
      child('system', 'system-users', '用户管理', 'Users', '/system/users', 2, 'REAL_IMPLEMENTED', '现有用户与权限分配管理真实页面（管理员专属）。', { permission: 'admin', legacy_route: ['/access-control'] }),
      child('system', 'system-roles', '角色管理', 'Roles', '/system/roles', 3, 'REAL_IMPLEMENTED', '现有角色矩阵真实页面（复用 AccessControlPage，管理员专属）。', { permission: 'admin' }),
      child('system', 'system-permissions', '权限管理', 'Permissions', '/system/permissions', 4, 'REAL_IMPLEMENTED', '现有权限目录与限制真实页面（复用 AccessControlPage，管理员专属）。', { permission: 'admin' }),
      child('system', 'system-project-members', '项目成员与角色', 'Project Members', '/system/project-members', 5, 'REAL_IMPLEMENTED', '现有项目成员与项目角色管理真实页面（管理员专属）。', { permission: 'admin', legacy_route: ['/access-control/members'] }),
      child('system', 'system-projects', '项目管理', 'Projects', '/system/projects', 6, 'REAL_IMPLEMENTED', '现有项目管理真实页面。', { legacy_route: ['/projects'] }),
      child('system', 'system-credentials', 'Provider 凭据管理', 'Provider Credentials', '/system/credentials', 7, 'PARTIAL', '现有凭据引用 API 的只读脱敏接入（不显示/不返回秘密；创建轮换 UI 待后续阶段，管理员专属）。', { permission: 'admin' }),
      child('system', 'system-settings', '系统设置', 'System Settings', '/system/settings', 8, 'PARTIAL', '现有系统设置与健康检查页面（配置持久化后端尚未实现）。', { legacy_route: ['/settings'] }),
      child('system', 'system-audit', '审计日志', 'Audit Logs', '/system/audit', 9, 'REAL_IMPLEMENTED', '现有开发管理中心审计与调用观测页面（管理员专属）。', { permission: 'admin' }),
      child('system', 'system-security-policy', '安全策略', 'Security Policy', '/system/security-policy', 10, 'REAL_IMPLEMENTED', '现有策略、审批策略与预览真实页面。', { legacy_route: ['/policy'] }),
      child('system', 'system-health', '系统健康', 'System Health', '/system/health', 11, 'REAL_IMPLEMENTED', '后端健康、数据库与系统计数（真实 /admin/system，管理员专属）。', { permission: 'admin' }),
      child('system', 'system-developer-center', 'Developer Center', 'Developer Center', '/system/developer-center', 12, 'REAL_IMPLEMENTED', '现有 Developer Center 真实页面（接口观测、调用与审计，管理员专属）。', { permission: 'admin', legacy_route: ['/developer-center'] }),
      child('system', 'system-platform', '平台结构', 'Platform Hub', '/system/platform', 13, 'REAL_IMPLEMENTED', '现有平台结构总览真实页面。', { legacy_route: ['/platform'] }),
      child('system', 'system-api-matrix', 'API 矩阵', 'API Matrix', '/system/api-matrix', 14, 'REAL_IMPLEMENTED', '现有平台 API 矩阵真实页面。', { legacy_route: ['/platform/api-matrix'] }),
      child('system', 'system-maintenance', '平台维护', 'Maintenance', '/system/maintenance', 15, 'PLANNED', '备份恢复、迁移与维护任务入口（P12 规划；管理员专属）。', { permission: 'admin' }),
    ],
  },
]

export const PRIMARY_NAV: NavItemData[] = PRIMARY_NAV_DATA

/** 展平所有二级导航项（不含一级模块本身） */
export function secondaryNavItems(): NavItemData[] {
  return PRIMARY_NAV_DATA.flatMap((module) => module.children ?? [])
}

/** 展平一级 + 二级导航项 */
export function flattenNavItems(): NavItemData[] {
  return PRIMARY_NAV_DATA.flatMap((module) => [module, ...(module.children ?? [])])
}

export function findModuleById(id: string): NavItemData | undefined {
  return PRIMARY_NAV_DATA.find((item) => item.id === id)
}

export function secondaryItemsOfModule(moduleId: string): NavItemData[] {
  return findModuleById(moduleId)?.children ?? []
}

export function allNavRoutes(): string[] {
  return flattenNavItems().map((item) => item.route)
}

/** 兼容旧测试/工具曾使用的名称：统一导航项（二级 + 一级模块） */
export const NAV_ITEMS: NavItemData[] = flattenNavItems()