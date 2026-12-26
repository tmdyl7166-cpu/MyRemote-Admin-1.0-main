import type { FeatureStatus } from './status.ts'
import { findModuleById, secondaryNavItems, type NavItemData } from './navigationData.ts'

/**
 * P2 页面能力注册表（唯一页面能力定义来源）
 *
 * 每个受保护路由（含隐藏兼容页、动态详情页、迁移后的旧专业研究页面）都必须登记：
 * - 页面 ID / 路由 / 所属模块
 * - 业务说明 / 真实功能状态 / 数据来源 / 所需权限
 * - 后端 API / 依赖后续阶段 / 是否允许操作 / 空状态说明
 *
 * 路由表由本注册表自动生成，防止“路由存在但未登记”或“菜单指向不存在路由”。
 * 状态严格使用任务书 2.2 枚举：REAL_IMPLEMENTED / PARTIAL / INTERFACE_ONLY / PLANNED / DISABLED / BLOCKED。
 * 未实现模块只描述规划与后端依赖，禁止伪造数据或可用操作。
 */

export type DataSourceKind = 'api' | 'planned_api' | 'config' | 'none'

export interface DataSourceRef {
  name: string
  kind: DataSourceKind
  endpoint?: string
}

export interface PageCapability {
  id: string
  route: string
  moduleId: string
  moduleLabel: string
  title: string
  businessDescription: string
  featureStatus: FeatureStatus
  dataSources: DataSourceRef[]
  permission: string
  adminOnly: boolean
  backendApis: string[]
  plannedApis: string[]
  dependencies: string[]
  allowOperations: boolean
  emptyState: string
  component: string
  navItemId?: string
  legacyRoutes: string[]
  projectScoped: boolean
  navVisible: boolean
  plannedFeatures?: string[]
  entityFields?: string[]
  notes?: string
  publicPage?: boolean
}

interface DetailSpec {
  component?: string
  backendApis?: string[]
  plannedApis?: string[]
  dataSources?: DataSourceRef[]
  dependencies?: string[]
  allowOperations?: boolean
  emptyState?: string
  plannedFeatures?: string[]
  entityFields?: string[]
  notes?: string
  projectScoped?: boolean
  adminOnly?: boolean
  permission?: string
  legacyRoutes?: string[]
}

const API_SOURCE = (endpoints: string[]): DataSourceRef[] => [
  { name: '真实后端 API', kind: 'api', endpoint: endpoints.join('; ') },
]
const CONFIG_SOURCE: DataSourceRef[] = [
  { name: '统一导航与页面能力注册表（本地配置）', kind: 'config' },
]
const PLANNED_SOURCE = (apis: string[]): DataSourceRef[] => [
  { name: '规划后端 API（尚未接入）', kind: 'planned_api', endpoint: apis.join('; ') },
]

function real(
  component: string,
  backendApis: string[],
  options: Omit<DetailSpec, 'component' | 'backendApis' | 'dataSources'> = {},
): DetailSpec {
  return {
    component,
    backendApis,
    dataSources: API_SOURCE(backendApis),
    allowOperations: options.allowOperations ?? true,
    dependencies: options.dependencies ?? [],
    emptyState: options.emptyState ?? '后端返回空数据时展示空状态；不生成演示记录或虚假统计。',
    projectScoped: options.projectScoped ?? false,
    ...options,
  }
}

function configPage(component: string, options: Omit<DetailSpec, 'component' | 'dataSources'> = {}): DetailSpec {
  return {
    component,
    dataSources: CONFIG_SOURCE,
    backendApis: [],
    allowOperations: false,
    emptyState: '该页面为信息架构入口，数据来源于统一页面配置。',
    ...options,
  }
}

function planned(
  phase: string,
  plannedApis: string[],
  plannedFeatures: string[],
  options: Omit<DetailSpec, 'plannedApis' | 'plannedFeatures' | 'dependencies'> = {},
): DetailSpec {
  return {
    component: options.component ?? 'PlannedModulePage',
    backendApis: [],
    plannedApis,
    dataSources: PLANNED_SOURCE(plannedApis),
    allowOperations: false,
    dependencies: [phase],
    emptyState: '尚未接入后端 API：当前仅展示页面结构、真实实现状态、规划能力与后端依赖，不提供可用操作。',
    plannedFeatures,
    ...options,
  }
}

// 规划模块的统一后端依赖、字段模型与能力清单（P3 / P4 / P5 / P6 / P11）
const PLANNED_MODULE_META: Record<
  string,
  {
    phase: string
    plannedApis: string[]
    entityFields: string[]
    plannedFeatures: string[]
    notes: string
  }
> = {
  models: {
    phase: 'P3',
    plannedApis: [
      'GET /api/v1/models',
      'POST /api/v1/models/scan',
      'GET /api/v1/models/{id}',
      'GET /api/v1/models/{id}/files',
      'POST /api/v1/models/{id}/load',
      'POST /api/v1/models/{id}/unload',
    ],
    entityFields: ['模型名称', '模型类型', '模型架构', '文件位置', '文件大小', '量化类型', '模型来源', '运行状态', '推理设备', '显存或内存占用', '支持的输入输出能力'],
    plannedFeatures: [
      '模型库：GGUF / Safetensors / ONNX 模型登记与检索',
      '模型文件与版本：哈希、大小、量化类型与来源追溯',
      '模型实例与运行状态：加载/卸载状态与推理设备（P3 后续阶段实现，P2 不实现推理引擎）',
      '模型能力信息与资源占用：输入输出模态、上下文长度、显存/内存占用',
      '模型测试记录：与能力评估中心联动的推理测试结果',
    ],
    notes: 'P2 不实现实际模型加载与推理引擎；当前页面仅建立信息结构与明确的后端依赖，不展示虚构模型数据。',
  },
  providers: {
    phase: 'P4',
    plannedApis: [
      'GET /api/v1/providers',
      'POST /api/v1/providers',
      'POST /api/v1/providers/{id}/health',
      'POST /api/v1/providers/{id}/test',
      'GET /api/v1/providers/{id}/calls',
      'POST /api/v1/providers/{id}/bind-models',
    ],
    entityFields: ['Provider 名称', '类型（llama.cpp / Ollama / vLLM / OpenAI 兼容）', '部署位置（本地/远程）', '端点地址', '凭据脱敏状态', '绑定模型', '健康状态', '最近检查时间'],
    plannedFeatures: [
      '本地 Provider：llama.cpp、Ollama、vLLM 等推理服务接入',
      '远程 Provider：OpenAI 兼容接口与其他兼容推理服务',
      'Provider 配置与模型绑定；凭据只显示脱敏状态，不暴露完整密钥',
      '服务健康检查、调用记录与连接测试（P4 实现，本阶段不实现 Provider 调用引擎）',
    ],
    notes: '安全要求：密钥只允许显示脱敏状态，不得在页面、日志、错误信息或调试输出中暴露完整密钥。P2 不提供可用连接测试操作。',
  },
  agents: {
    phase: 'P5',
    plannedApis: [
      'GET /api/v1/agents',
      'POST /api/v1/agents',
      'GET /api/v1/agents/{id}',
      'PUT /api/v1/agents/{id}',
      'POST /api/v1/agents/{id}/versions',
      'GET /api/v1/agents/{id}/executions',
    ],
    entityFields: ['Agent 名称', '绑定模型 / Provider', '系统指令', '工具绑定（Tool Registry）', '知识库绑定', '能力约束', '执行策略', '版本', '执行状态'],
    plannedFeatures: [
      'Agent 是由模型、系统指令、工具、知识库、能力约束与执行策略组成的可配置执行主体',
      'Agent 总览 / 列表 / 创建 / 配置 / 模型绑定 / 工具绑定 / 知识库绑定 / 能力配置 / 执行记录 / 版本',
      '复用现有 Tool Registry、能力目录与项目权限，不建立第二套工具或权限体系',
    ],
    notes: 'P2 不实现 Agent Orchestrator；没有后端支持的创建、发布、执行按钮均为禁用或不存在，不伪装为可用功能。',
  },
  knowledge: {
    phase: 'P6',
    plannedApis: [
      'GET /api/v1/knowledge-bases',
      'POST /api/v1/knowledge-bases',
      'POST /api/v1/knowledge-bases/{id}/documents',
      'POST /api/v1/knowledge-bases/{id}/index',
      'POST /api/v1/knowledge-bases/{id}/retrieve',
    ],
    entityFields: ['知识库名称', '文档数量', '支持格式', '解析状态', '分块数量', '索引状态', '更新时间', '引用与溯源'],
    plannedFeatures: [
      '知识库与文档管理：PDF / DOCX / Markdown / TXT / 代码仓库 / 项目文档 / 研究资料 / 结构化数据',
      '文档版本、文件导入、内容解析、分块管理与索引状态',
      '检索测试、引用与溯源（P6 实现；P2 不实现向量数据库、Embedding 与 RAG 检索引擎）',
    ],
    notes: 'P2 仅完成入口和页面架构；不实现向量数据库、Embedding 与 RAG 检索引擎，不展示虚构知识库。',
  },
  evaluations: {
    phase: 'P11',
    plannedApis: [
      'GET /api/v1/evaluations',
      'POST /api/v1/evaluations',
      'GET /api/v1/evaluations/{id}',
      'GET /api/v1/evaluations/{id}/results',
      'GET /api/v1/evaluations/benchmarks',
    ],
    entityFields: ['评估对象类型（模型 / Agent / 工具 / 工作流）', '评估维度', '评估数据集', '基准测试', '正确率 / 完成率', '响应时间', '资源占用', '稳定性', '可复现性', '趋势'],
    plannedFeatures: [
      '评估总览、模型评估、Agent 评估、工具评估、工作流评估',
      '基准测试、测试集、评估结果与质量趋势',
      '未来评估维度：正确性、完整性、响应时间、资源占用、稳定性、工具调用准确率、任务完成率、输出质量、可复现性',
    ],
    notes: 'P2 只建立页面和导航架构，不建设完整评估执行引擎，不显示虚构评估分数或趋势。',
  },
}

const PAGE_DETAILS: Record<string, DetailSpec> = {
  // 01 AI 系统总览
  'ai-overview-platform': real(
    'AiOverviewPage',
    [
      'GET /api/v1/health',
      'GET /api/v1/projects',
      'GET /api/v1/tools',
      'GET /api/v1/capabilities',
      'GET /api/v1/workflows',
      'GET /api/v1/tasks',
      'GET /api/v1/task-queue/summary',
      'GET /api/v1/workers',
      'GET /api/v1/events',
    ],
    {
      allowOperations: false,
      dependencies: ['P3', 'P4', 'P5', 'P6', 'P10'],
      projectScoped: true,
      notes: '本地模型 / Provider / Agent / 知识库 / 系统资源监测接口尚未接入，页面必须显示“尚未接入”，不得使用随机或演示数字。',
    },
  ),
  'ai-overview-runtime': real(
    'AiOverviewPage',
    ['GET /api/v1/health', 'GET /api/v1/admin/system', 'GET /api/v1/admin/dashboard'],
    { allowOperations: false, dependencies: ['P10'], notes: '管理聚合接口仅管理员可用；非管理员接口 403 时页面显示真实无权限/错误状态。' },
  ),
  'ai-overview-workers': real('AiOverviewPage', ['GET /api/v1/task-queue/summary', 'GET /api/v1/workers'], {
    allowOperations: false,
    dependencies: ['P10'],
  }),
  'ai-overview-executions': real(
    'AiOverviewPage',
    ['GET /api/v1/tasks', 'GET /api/v1/events', 'GET /api/v1/workflows/runs'],
    { allowOperations: false, dependencies: ['P8', 'P10'], projectScoped: true },
  ),
  'ai-overview-resources': planned(
    'P10',
    ['GET /api/v1/observability/resources'],
    ['宿主机 CPU / 内存 / 磁盘状态', 'GPU / 显存占用', '执行节点资源使用率', '指标采集时间与告警阈值'],
    {
      entityFields: ['资源类型', '设备', '已用', '总量', '采集时间', '状态'],
      notes: '系统资源指标后端接口尚未接入；当前页面只显示“尚未接入”，不编造资源占用数字。',
    },
  ),
  'ai-overview-issues': real('AiOverviewPage', ['GET /api/v1/tasks', 'GET /api/v1/workflows/runs', 'GET /api/v1/executions/events'], {
    allowOperations: false,
    dependencies: ['P10'],
    projectScoped: true,
  }),

  // 02 本地模型中心（P3-A 真实 API 接入；Windows 阶段未执行真实推理，统一标记 PARTIAL / RUNTIME_NOT_TESTED）
  'provider-center': real('ProviderCenterPage', ['GET /api/v1/providers', 'POST /api/v1/providers/configurations', 'POST /api/v1/model-router/chat/completions'], {
    allowOperations: true,
    dependencies: ['P4'],
    notes: 'P4 Provider center and model router (real backend).',
  }),
  'models-overview': real('ModelsOverviewPage', ['GET /api/v1/models/overview'], {
    allowOperations: false,
    dependencies: ['P3'],
    notes: '聚合真实模型统计、运行时检测、存储状态与最近测试记录；Windows 阶段真实推理验证状态保持 RUNTIME_NOT_TESTED，不伪造运行中模型或资源数字。',
  }),
  'models-library': real(
    'ModelsLibraryPage',
    ['GET /api/v1/models', 'POST /api/v1/models', 'GET /api/v1/models/{}', 'PATCH /api/v1/models/{}', 'DELETE /api/v1/models/{}'],
    {
      projectScoped: true,
      notes: '真实 GGUF 模型登记/列表/详情/注销；只登记受控存储目录中已有文件，不自动下载权重，注销不删除磁盘文件。管理操作受 model.manage 权限强制校验。',
    },
  ),
  'models-files': real('ModelsFilesPage', ['POST /api/v1/models/scan', 'POST /api/v1/models'], {
    projectScoped: true,
    notes: '扫描受控存储目录并登记 GGUF 文件；不接收客户端路径、不返回服务器绝对路径，不提供大文件上传；首次扫描可能在仓库外创建空存储目录。',
  }),
  'models-versions': real('ModelsVersionsPage', ['GET /api/v1/models/versions'], {
    allowOperations: false,
    projectScoped: true,
    notes: '展示已登记模型版本、文件校验与能力声明/核验状态；声明能力不自动等于已核验。',
  }),
  'models-instances': real(
    'ModelsInstancesPage',
    [
      'GET /api/v1/models',
      'GET /api/v1/models/instances',
      'POST /api/v1/models/{}/instances',
      'GET /api/v1/models/instances/{}/status',
      'POST /api/v1/models/instances/{}/health-check',
      'POST /api/v1/models/instances/{}/load',
      'POST /api/v1/models/instances/{}/stop',
    ],
    {
      projectScoped: true,
      notes: '真实模型实例创建/加载/健康核实/实时状态/停止；加载调用正式 llama.cpp 适配器，缺失可执行文件时如实失败（503/409），不伪造 READY。',
    },
  ),
  'models-runtime': real('ModelsRuntimePage', ['GET /api/v1/models/runtime/status', 'GET /api/v1/models/runtime/capabilities'], {
    allowOperations: false,
    notes: '只读展示 llama.cpp 运行时检测结果、运行参数白名单与存储状态；未配置/不可用时如实显示 NOT_CONFIGURED / UNAVAILABLE，不显示绝对路径。',
  }),
  'models-capabilities': real('ModelsCapabilitiesPage', ['GET /api/v1/models/capabilities'], {
    allowOperations: false,
    projectScoped: true,
    notes: '声明能力（verified=false）与真实测试核验能力（verified=true + verification_ref）分开呈现，不根据文件名推断能力。',
  }),
  'models-test-runs': real(
    'ModelsTestRunsPage',
    ['GET /api/v1/models/test-runs', 'GET /api/v1/models/instances', 'POST /api/v1/models/{}/test-runs'],
    {
      projectScoped: true,
      notes: '仅在 READY 实例上发起真实 chat_completion 测试；记录延迟、token 统计、错误与回复预览，不持久化 prompt；无可用运行时/实例时如实失败或提示。',
    },
  ),
  'models-resources': real(
    'ModelsResourcesPage',
    ['GET /api/v1/models/instances', 'GET /api/v1/models/runtime/status', 'GET /api/v1/models/instances/{}/status'],
    {
      allowOperations: false,
      projectScoped: true,
      notes: '聚合真实进程资源指标（内存 RSS、CPU 时间）；GPU 不可用/未采集时如实显示，不使用虚构 CPU/内存/显存数字。',
    },
  ),

  // 05 DAG 工作流中心（复用既有 RangeWorkflowsPage 真实能力）
  'workflows-overview': real(
    'RangeWorkflowsPage',
    ['GET /api/v1/workflows', 'GET /api/v1/workflows/runs', 'GET /api/v1/workflows/node-types', 'GET /api/v1/executions/budgets', 'GET /api/v1/executions/processes'],
    { projectScoped: true, notes: 'P2 复用现有 Workflow Engine 与页面，不重写引擎。' },
  ),
  'workflows-list': real('RangeWorkflowsPage', ['GET /api/v1/workflows', 'GET /api/v1/workflows/{}'], {
    projectScoped: true,
    notes: '复用现有工作流定义列表真实页面。',
  }),
  'workflows-designer': real('RangeWorkflowsPage', ['GET /api/v1/workflows', 'POST /api/v1/workflows', 'PUT /api/v1/workflows/{}', 'POST /api/v1/workflows/{}/publish'], {
    projectScoped: true,
    notes: '现有 JSON 图编辑、校验、版本冻结与发布；P2 不重写 Workflow Engine。',
  }),
  'workflows-node-config': real('WorkflowNodeCatalogPage', ['GET /api/v1/workflows/node-types'], {
    allowOperations: false,
    notes: '当前后端支持的节点类型为 start / tool / approval / end；Agent / Condition / Parallel 等为未来扩展预留，不得宣称后端已支持执行。',
  }),
  'workflows-runs': real('RangeWorkflowsPage', ['GET /api/v1/workflows/runs', 'GET /api/v1/workflows/runs/{}'], {
    projectScoped: true,
    notes: '复用现有工作流运行历史真实页面。',
  }),
  'workflows-runtime': real('RangeWorkflowsPage', ['GET /api/v1/workflows/runs', 'POST /api/v1/workflows/runs/{}/approvals/{}'], {
    projectScoped: true,
    notes: '复用现有工作流运行状态与审批真实页面。',
  }),
  'workflows-failures': real('RangeWorkflowsPage', ['GET /api/v1/workflows/runs', 'GET /api/v1/workflows/runs/{}'], {
    projectScoped: true,
    notes: '复用现有工作流运行记录中的失败/超时信息。',
  }),
  'workflows-versions': real('RangeWorkflowsPage', ['GET /api/v1/workflows/{}', 'POST /api/v1/workflows/{}/versions', 'POST /api/v1/workflows/{}/versions/{}/freeze'], {
    projectScoped: true,
    notes: '复用现有工作流版本冻结与发布真实页面。',
  }),

  // 06 工具与能力中心
  'capabilities-overview': real(
    'CapabilitiesOverviewPage',
    ['GET /api/v1/tools', 'GET /api/v1/capabilities', 'GET /api/v1/capabilities/inventory', 'GET /api/v1/tools/imports', 'GET /api/v1/tools/runners'],
    { allowOperations: false, projectScoped: true, notes: '工具总览基于现有 Tool Registry 与能力目录真实 API 聚合，不伪造 AI 能力组合或验证结果。' },
  ),
  'capabilities-registry': real('ToolRegistryPage', ['GET /api/v1/tools', 'GET /api/v1/tools/runners', 'GET /api/v1/tools/{}', 'PUT /api/v1/tools/{}'], {
    projectScoped: true,
  }),
  'capabilities-categories': real('ToolRegistryPage', ['GET /api/v1/tools', 'GET /api/v1/tools/runners'], {
    projectScoped: true,
    allowOperations: false,
    notes: '工具分类信息由现有工具注册表承载（复用真实页面与分类字段）。',
  }),
  'capabilities-versions': planned('P7', ['GET /api/v1/tools/{id}/versions', 'POST /api/v1/tools/{id}/versions'], [
    '工具版本登记与变更历史',
    '多版本兼容性与回滚（当前仅工具注册表已有 version 字段）',
  ], { entityFields: ['工具', '版本', '变更说明', '发布时间', '兼容性', '状态'] }),
  'capabilities-dependencies': planned('P7', ['GET /api/v1/tools/{id}/dependencies'], [
    '工具运行依赖声明（运行时、系统库、外部工具）',
    '依赖检查与缺失提示',
  ], { entityFields: ['工具', '依赖类型', '依赖名称', '版本约束', '检查状态'] }),
  'capabilities-lifecycle': real('ToolLifecyclePage', ['GET /api/v1/tools/lifecycle', 'GET /api/v1/tools/runs', 'GET /api/v1/tools/health-checks', 'GET /api/v1/tools/state-machine', 'POST /api/v1/tools/{}/runs'], {
    projectScoped: true,
    notes: '复用现有工具生命周期与适配器真实能力，不新建第二套工具系统。',
  }),
  'capabilities-runs': real('ToolLifecyclePage', ['GET /api/v1/tools/runs', 'GET /api/v1/tools/runs/{}', 'GET /api/v1/tools/lifecycle'], {
    projectScoped: true,
    allowOperations: false,
    notes: '工具执行记录由现有工具生命周期页承载。',
  }),
  'capabilities-catalog': real(
    'CapabilityCenterPage',
    ['GET /api/v1/attack-tools', 'GET /api/v1/capabilities', 'GET /api/v1/capabilities/inventory', 'GET /api/v1/tools/imports', 'GET /api/v1/environments', 'POST /api/v1/capabilities/{}/invoke'],
    { projectScoped: true, notes: '现有攻方能力中心真实页面从旧 /capabilities 迁移到 /capabilities/catalog；所有原有真实功能保持可用。' },
  ),
  'capabilities-compositions': planned('P7', ['GET /api/v1/capabilities/compositions', 'POST /api/v1/capabilities/compositions'], [
    '能力组合：由模型、工具、Agent、知识与工作流组成的可复用功能组合',
    '组合依赖与能力边界配置',
  ], { entityFields: ['能力组合', '组成项', '依赖模型/工具/Agent', '适用项目', '状态'] }),
  'capabilities-binding-dependencies': planned('P7', ['GET /api/v1/capabilities/{id}/dependencies'], [
    '能力依赖图：模型、工具、Agent、知识库、工作流',
    '依赖冲突与缺失分析',
  ], { entityFields: ['能力', '依赖对象', '依赖类型', '状态'] }),
  'capabilities-validation': planned('P7', ['POST /api/v1/capabilities/{id}/validate'], [
    '统一能力验证与准入检查',
    '验证记录与结果留痕',
  ], { entityFields: ['能力', '验证类型', '结果', '验证时间', '证据'] }),

  // 08 AI 开发工作台
  'ai-workbench-home': real('AiWorkbenchHomePage', ['GET /api/v1/projects'], {
    allowOperations: false,
    projectScoped: true,
    dependencies: ['P5', 'P6', 'P7'],
    notes: '整合当前项目上下文、仓库分析入口与现有真实平台能力链接；模型对话/代码生成等规划入口明确标记 PLANNED，不伪装可用。',
  }),
  'ai-workbench-repository-analysis': real('RepositoryAnalysisPage', ['GET /api/v1/projects', 'GET /api/v1/projects/{}'], {
    allowOperations: false,
    projectScoped: true,
    dependencies: ['P7'],
    notes: '列出真实项目并提供进入现有静态源码画像（ProjectProfilePage）的入口。',
  }),
  'ai-workbench-conversations': planned('P7', ['GET /api/v1/workbench/conversations', 'POST /api/v1/workbench/tasks'], [
    '选择模型 / Provider / Agent 创建开发任务',
    '对话与任务进度跟踪',
  ]),
  'ai-workbench-code-analysis': planned('P7', ['POST /api/v1/workbench/code-analysis'], [
    'AI 代码分析与问题定位',
    '现有静态项目画像见「仓库分析」',
  ], {}),
  'ai-workbench-code-generation': planned('P7', ['POST /api/v1/workbench/code-generation'], [
    '代码生成与补丁建议',
    '生成结果审核与采纳',
  ]),
  'ai-workbench-code-editing': planned('P7', ['POST /api/v1/workbench/code-editing'], [
    '受控代码修改',
    '修改审核与回滚',
  ]),
  'ai-workbench-files': planned('P7', ['GET /api/v1/workbench/files'], [
    '项目文件浏览与导入',
    '文件变更追踪',
  ]),
  'ai-workbench-task-plan': planned('P7', ['POST /api/v1/workbench/task-plans'], [
    '开发任务拆解与步骤规划',
    '执行步骤与工具调用计划',
  ]),
  'ai-workbench-agent-collaboration': planned('P5 / P7', ['GET /api/v1/workbench/agent-runs'], [
    '多 Agent 协作与分工',
    '执行过程与结果审核',
  ]),
  'ai-workbench-comparison': planned('P7 / P11', ['POST /api/v1/workbench/compare'], [
    '多模型 / 多方案结果对比',
    '评估指标与最终产物对比',
  ]),
  'ai-workbench-history': planned('P7', ['GET /api/v1/workbench/tasks'], [
    'AI 开发任务历史',
    '任务产物与审核记录',
  ], { notes: 'P2 不伪造任务历史；当前可访问执行任务（/execution/tasks）与 Developer Center 真实记录。' }),

  // 09 专业研究能力 · 分类入口（既有真实页面通过分类页与新旧路由可达）
  'research-overview': configPage('ResearchCenterPage', {
    dependencies: ['P7'],
    notes: '专业研究是平台的一组领域能力包；所有已有专业研究页面与后端 API 保持不变。',
  }),
  'research-red-blue': configPage('ResearchCategoryPage', { notes: '分类入口：红蓝对抗研究，聚合现有真实页面链接与迁移状态。' }),
  'research-network-security': configPage('ResearchCategoryPage', { notes: '分类入口：网络安全研究，聚合现有页面链接与迁移状态。' }),
  'research-vulnerability': configPage('ResearchCategoryPage', { notes: '分类入口：漏洞分析与修复验证。' }),
  'research-reverse-engineering': configPage('ResearchCategoryPage', { notes: '分类入口：逆向工程研究（规划）。' }),
  'research-automation-testing': configPage('ResearchCategoryPage', { notes: '分类入口：自动化测试。' }),
  'research-data-analysis': configPage('ResearchCategoryPage', { notes: '分类入口：数据分析（规划）。' }),
  'research-financial-risk': configPage('ResearchCategoryPage', { notes: '分类入口：金融风控研究。' }),
  'research-network-system': configPage('ResearchCategoryPage', { notes: '分类入口：网络与系统分析（含既有靶场能力）。' }),
  'research-custom-projects': configPage('ResearchCategoryPage', { notes: '分类入口：自定义研究项目（规划）。' }),

  // 10 执行与实验环境
  'execution-overview': real(
    'ExecutionOverviewPage',
    ['GET /api/v1/tasks', 'GET /api/v1/task-queue/summary', 'GET /api/v1/workers', 'GET /api/v1/execution-nodes', 'GET /api/v1/evidence', 'GET /api/v1/reports'],
    { allowOperations: false, projectScoped: true, notes: '聚合既有任务、队列、Worker、执行节点、证据与报告；不建立第二套调度。' },
  ),
  'execution-tasks': real('TasksPage', ['GET /api/v1/tasks', 'POST /api/v1/tasks', 'PUT /api/v1/tasks/{}', 'POST /api/v1/tasks/{}/approve', 'POST /api/v1/tasks/{}/execute'], {
    projectScoped: true,
  }),
  'execution-queue': real('TaskQueuePage', ['GET /api/v1/task-queue/summary', 'GET /api/v1/task-queue/jobs', 'POST /api/v1/task-queue/jobs/{}/cancel', 'POST /api/v1/task-queue/jobs/{}/retry'], {
    projectScoped: true,
  }),
  'execution-workers': real('TaskQueuePage', ['GET /api/v1/workers', 'GET /api/v1/workers/{}', 'POST /api/v1/workers', 'POST /api/v1/workers/{}/status'], {
    projectScoped: true,
    notes: 'Worker 管理复用现有任务队列与 Worker 页面真实能力。',
  }),
  'execution-nodes': real('RangeNodesPage', ['GET /api/v1/execution-nodes', 'POST /api/v1/execution-nodes', 'POST /api/v1/execution-nodes/{}/status'], {
  }),
  'execution-environments': real('EnvironmentsPage', ['GET /api/v1/environments', 'POST /api/v1/environments', 'POST /api/v1/environments/{}/check'], {
    projectScoped: true,
  }),
  'execution-sandbox': planned('P10', ['GET /api/v1/sandboxes', 'POST /api/v1/sandboxes'], [
    '隔离沙箱生命周期',
    '沙箱网络与文件系统策略',
    '沙箱运行状态与销毁',
  ], {
    entityFields: ['沙箱 ID', '执行环境', '隔离类型', '状态', '绑定任务', '创建时间'],
    notes: '隔离执行受现有配置与策略约束；P2 不伪造沙箱运行状态。',
  }),
  'execution-budgets': real('ExecutionControlPage', ['GET /api/v1/executions/budgets', 'GET /api/v1/executions/processes'], {
    allowOperations: false,
    projectScoped: true,
    notes: '只读展示现有 Execution Control 预算台账与受监督进程；不重复建立调度/取消系统。',
  }),
  'execution-logs': real('ExecutionControlPage', ['GET /api/v1/executions/events', 'GET /api/v1/executions/cancel-requests'], {
    allowOperations: false,
    projectScoped: true,
  }),
  'execution-results': real('ExecutionResultsPage', ['GET /api/v1/evidence', 'GET /api/v1/reports'], {
    allowOperations: false,
    projectScoped: true,
    notes: '证据与报告的真实计数与入口聚合；不复制业务数据。',
  }),
  'execution-evidence': real('EvidenceCenterPage', ['GET /api/v1/evidence', 'GET /api/v1/evidence/{}', 'GET /api/v1/evidence/{}/verify'], {
    projectScoped: true,
  }),
  'execution-reports': real('ReportsPage', ['GET /api/v1/reports', 'GET /api/v1/reports/{}', 'POST /api/v1/tasks/{}/reports'], {
    projectScoped: true,
  }),
  'execution-retry': real('TaskQueuePage', ['GET /api/v1/task-queue/jobs', 'POST /api/v1/task-queue/jobs/{}/retry'], {
    projectScoped: true,
    notes: '失败重试复用现有任务队列页面真实能力。',
  }),
  'execution-approvals': real('PolicyPage', ['GET /api/v1/tasks', 'GET /api/v1/tasks/{}/approvals', 'POST /api/v1/tasks/{}/approve', 'POST /api/v1/tasks/{}/reject'], {
    projectScoped: true,
    notes: '执行审批复用现有策略与审批真实页面。',
  }),

  // 12 系统管理中心
  'system-overview': real('SystemCenterPage', ['GET /api/v1/admin/dashboard', 'GET /api/v1/admin/system', 'GET /api/v1/admin/users', 'GET /api/v1/admin/roles', 'GET /api/v1/developer-center/overview'], {
    allowOperations: false,
    dependencies: ['P12'],
  }),
  'system-users': real('AccessControlPage', ['GET /api/v1/admin/users', 'POST /api/v1/admin/users', 'PATCH /api/v1/admin/users/{}', 'GET /api/v1/admin/roles', 'GET /api/v1/admin/permissions', 'GET /api/v1/admin/limits'], {
    notes: '复用现有 AccessControlPage 的真实用户/角色/权限/限制能力。',
  }),
  'system-roles': real('AccessControlPage', ['GET /api/v1/admin/roles', 'GET /api/v1/admin/permissions'], {
    notes: '角色管理复用现有 AccessControlPage 真实角色矩阵。',
  }),
  'system-permissions': real('AccessControlPage', ['GET /api/v1/admin/permissions', 'GET /api/v1/admin/limits', 'PATCH /api/v1/admin/limits', 'POST /api/v1/admin/limits/reset'], {
    notes: '权限管理复用现有 AccessControlPage 真实权限目录与限制中心。',
  }),
  'system-project-members': real('ProjectMembersPage', ['GET /api/v1/admin/members', 'POST /api/v1/admin/members', 'PATCH /api/v1/admin/members/{}', 'DELETE /api/v1/admin/members/{}', 'GET /api/v1/admin/roles'], {
    projectScoped: true,
  }),
  'system-projects': real('ProjectsPage', ['GET /api/v1/projects', 'POST /api/v1/projects', 'GET /api/v1/projects/{}', 'PUT /api/v1/projects/{}', 'DELETE /api/v1/projects/{}'], {
    projectScoped: true,
  }),
  'system-credentials': real('CredentialsPage', ['GET /api/v1/credentials', 'GET /api/v1/credentials/{}/availability'], {
    allowOperations: false,
    projectScoped: true,
    notes: '只读脱敏接入现有凭据引用 API：不返回/不显示秘密内容，仅显示引用掩码与可用性；创建/轮换操作 UI 留待后续阶段。',
  }),
  'system-settings': real('SettingsPage', ['GET /api/v1/health'], {
    allowOperations: false,
    notes: '现有系统设置页包含真实后端连接检查；系统配置持久化后端尚未实现，不提供假保存。',
  }),
  'system-audit': real('DeveloperCenterPage', ['GET /api/v1/developer-center/overview', 'GET /api/v1/developer-center/calls', 'GET /api/v1/developer-center/audit', 'GET /api/v1/developer-center/endpoints'], {
    notes: '审计日志复用现有 Developer Center 的真实调用与审计观测。',
  }),
  'system-security-policy': real('PolicyPage', ['GET /api/v1/platform/approval-policy', 'POST /api/v1/platform/approval-policy/preview', 'GET /api/v1/tasks', 'GET /api/v1/tasks/{}/approvals'], {
    projectScoped: true,
  }),
  'system-health': real('SystemHealthPage', ['GET /api/v1/health', 'GET /api/v1/admin/system'], {
    allowOperations: false,
  }),
  'system-developer-center': real('DeveloperCenterPage', ['GET /api/v1/developer-center/overview', 'GET /api/v1/developer-center/endpoints', 'GET /api/v1/developer-center/modules', 'GET /api/v1/developer-center/calls', 'GET /api/v1/developer-center/audit', 'POST /api/v1/developer-center/endpoints/scan'], {
  }),
  'system-platform': real('PlatformHubPage', ['GET /api/v1/platform/catalog', 'GET /api/v1/platform/api-matrix'], { allowOperations: false }),
  'system-api-matrix': real('PlatformApiMatrixPage', ['GET /api/v1/platform/catalog', 'GET /api/v1/platform/api-matrix'], { allowOperations: false }),
  'system-maintenance': planned('P12', ['GET /api/v1/maintenance/status', 'POST /api/v1/maintenance/backups'], [
    '备份与恢复演练',
    '迁移状态与维护窗口',
    '平台维护操作审计',
  ], { entityFields: ['任务名称', '类型', '状态', '开始时间', '结果', '操作人'] }),
}

const MODULE_OVERRIDE: Record<string, DetailSpec> = {
  models: {},
  providers: {},
  agents: {},
  knowledge: {},
  evaluations: {},
}

function buildNavCapability(item: NavItemData): PageCapability {
  const moduleId = item.parent ?? item.id
  const module = findModuleById(moduleId)
  const detail = PAGE_DETAILS[item.id] ?? MODULE_OVERRIDE[moduleId] ?? {}
  const plannedMeta = PLANNED_MODULE_META[moduleId]
  const isFallbackPlanned =
    detail.component === undefined &&
    plannedMeta !== undefined &&
    !['REAL_IMPLEMENTED', 'PARTIAL'].includes(item.feature_status)

  const backendApis = detail.backendApis ?? []
  const plannedApis =
    detail.plannedApis ?? (isFallbackPlanned || item.feature_status === 'PLANNED' || item.feature_status === 'INTERFACE_ONLY' ? plannedMeta?.plannedApis ?? [] : [])
  const dataSources =
    detail.dataSources ??
    (backendApis.length > 0
      ? API_SOURCE(backendApis)
      : plannedApis.length > 0
        ? PLANNED_SOURCE(plannedApis)
        : PLANNED_SOURCE([]))

  const component =
    detail.component ??
    (isFallbackPlanned || item.feature_status === 'PLANNED' || item.feature_status === 'INTERFACE_ONLY'
      ? 'PlannedModulePage'
      : 'PlannedModulePage')

  return {
    id: item.id,
    route: item.route,
    moduleId,
    moduleLabel: module?.label ?? moduleId,
    title: item.label,
    businessDescription: item.description,
    featureStatus: item.feature_status,
    dataSources,
    permission: detail.permission ?? item.permission,
    adminOnly: detail.adminOnly ?? item.permission === 'admin',
    backendApis,
    plannedApis,
    dependencies: detail.dependencies ?? (isFallbackPlanned && plannedMeta ? [plannedMeta.phase] : []),
    allowOperations: detail.allowOperations ?? false,
    emptyState: detail.emptyState ?? '尚未接入后端 API：当前仅展示页面结构、规划能力与依赖说明。',
    component,
    navItemId: item.id,
    legacyRoutes: detail.legacyRoutes ?? (Array.isArray(item.legacy_route) ? item.legacy_route : item.legacy_route ? [item.legacy_route] : []),
    projectScoped: detail.projectScoped ?? false,
    navVisible: true,
    plannedFeatures: detail.plannedFeatures ?? (isFallbackPlanned ? plannedMeta?.plannedFeatures : undefined),
    entityFields: detail.entityFields ?? (isFallbackPlanned ? plannedMeta?.entityFields : undefined),
    notes: detail.notes ?? (isFallbackPlanned ? plannedMeta?.notes : undefined),
  }
}

const NAV_CAPABILITIES: PageCapability[] = secondaryNavItems().map(buildNavCapability)

interface ExtraPageInput {
  id: string
  route: string
  moduleId: string
  title: string
  description: string
  component: string
  featureStatus: FeatureStatus
  backendApis?: string[]
  plannedApis?: string[]
  legacyRoutes?: string[]
  permission?: string
  adminOnly?: boolean
  projectScoped?: boolean
  allowOperations?: boolean
  dependencies?: string[]
  emptyState?: string
  notes?: string
  publicPage?: boolean
  plannedFeatures?: string[]
  entityFields?: string[]
}

function extraPage(input: ExtraPageInput): PageCapability {
  const module = findModuleById(input.moduleId)
  const backendApis = input.backendApis ?? []
  const plannedApis = input.plannedApis ?? []
  const isPlaceholder = input.featureStatus === 'INTERFACE_ONLY' || input.featureStatus === 'PLANNED'
  return {
    id: input.id,
    route: input.route,
    moduleId: input.moduleId,
    moduleLabel: module?.label ?? (input.moduleId === 'auth' ? '登录认证' : input.moduleId),
    title: input.title,
    businessDescription: input.description,
    featureStatus: input.featureStatus,
    dataSources:
      backendApis.length > 0
        ? API_SOURCE(backendApis)
        : plannedApis.length > 0
          ? PLANNED_SOURCE(plannedApis)
          : [{ name: isPlaceholder ? '尚未接入后端 API（仅界面/预览）' : '统一页面配置', kind: isPlaceholder ? 'none' : 'config' }],
    permission: input.permission ?? 'authenticated',
    adminOnly: input.adminOnly ?? false,
    backendApis,
    plannedApis,
    dependencies: input.dependencies ?? (isPlaceholder ? ['P7'] : []),
    allowOperations: input.allowOperations ?? (!isPlaceholder && backendApis.length > 0),
    emptyState: input.emptyState ?? (isPlaceholder ? '该页面尚无真实后端数据，仅保留既有页面/入口；不展示虚构业务记录。' : '后端返回空数据时展示空状态。'),
    component: input.component,
    navItemId: undefined,
    legacyRoutes: input.legacyRoutes ?? [],
    projectScoped: input.projectScoped ?? false,
    navVisible: false,
    plannedFeatures: input.plannedFeatures,
    entityFields: input.entityFields,
    notes: input.notes,
    publicPage: input.publicPage ?? false,
  }
}

// 隐藏兼容页、动态详情页、登录页与迁移后的旧专业研究页面
const EXTRA_PAGES: PageCapability[] = [
  extraPage({
    id: 'auth-login',
    route: '/login',
    moduleId: 'auth',
    title: '登录认证',
    description: '真实后端 JWT 登录入口（POST /api/v1/auth/login），保持现有认证与权限体系。',
    component: 'LoginPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['POST /api/v1/auth/login', 'GET /api/v1/auth/me'],
    permission: 'public',
    allowOperations: true,
    publicPage: true,
    notes: '未登录访问受保护页面会重定向至 /login 并保留来源路径。',
  }),

  // 01 隐藏兼容页（保留旧真实组件）
  extraPage({
    id: 'ai-overview-project-dashboard',
    route: '/ai-overview/project-dashboard',
    moduleId: 'ai-overview',
    title: '项目运营仪表盘（兼容保留）',
    description: '旧 DashboardPage：项目、任务、证据与近期事件真实聚合，保留为 /dashboard 的兼容落点。',
    component: 'DashboardPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/admin/dashboard', 'GET /api/v1/projects', 'GET /api/v1/tasks', 'GET /api/v1/evidence', 'GET /api/v1/events'],
    legacyRoutes: ['/dashboard'],
    projectScoped: true,
  }),
  extraPage({
    id: 'ai-overview-workspace-overview',
    route: '/ai-overview/workspace-overview',
    moduleId: 'ai-overview',
    title: '旧工作区总览（兼容保留）',
    description: '旧 ControlOverviewPage：跨旧工作区真实计数聚合，保留为隐藏兼容页，不替代新的 AI 系统总览。',
    component: 'ControlOverviewPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/projects', 'GET /api/v1/tasks', 'GET /api/v1/evidence', 'GET /api/v1/range/overview', 'GET /api/v1/redteam/devices', 'GET /api/v1/redteam/info/capabilities'],
    projectScoped: true,
  }),

  // 08 动态项目仓库画像页（真实功能）
  extraPage({
    id: 'ai-workbench-repository-detail',
    route: '/ai-workbench/repositories/:id',
    moduleId: 'ai-workbench',
    title: '项目仓库画像',
    description: '现有 ProjectProfilePage：项目源码画像与静态源码扫描真实能力，由旧 /projects/:id 迁移而来。',
    component: 'ProjectProfilePage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/projects/{}', 'GET /api/v1/projects/{}/profile', 'PUT /api/v1/projects/{}/profile', 'GET /api/v1/projects/{}/source-scans', 'POST /api/v1/projects/{}/source-scans'],
    legacyRoutes: ['/projects/:id'],
    projectScoped: true,
    dependencies: ['P7'],
    notes: '保留既有静态源码画像真实能力；AI 代码解读/生成仍未实现（P7）。',
  }),

  // 09 专业研究能力 · 迁移后的旧真实页面（canonical 新路由 + 旧路由重定向）
  // 红蓝对抗研究
  extraPage({
    id: 'research-migrated-redteam-devices',
    route: '/research/red-blue/devices',
    moduleId: 'research',
    title: '红方设备与执行入口',
    description: '现有 RedteamDevicesPage 真实设备、授权与任务入口。',
    component: 'RedteamDevicesPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/redteam/devices', 'POST /api/v1/redteam/devices', 'POST /api/v1/redteam/devices/{}/consents', 'POST /api/v1/redteam/devices/{}/tasks'],
    legacyRoutes: ['/redteam'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-redteam-overview',
    route: '/research/red-blue/overview',
    moduleId: 'research',
    title: '红方运营总览',
    description: '现有 RedteamOverviewPage：红方设备、能力与靶场态势聚合。',
    component: 'RedteamOverviewPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/redteam/devices', 'GET /api/v1/redteam/activity-ledger', 'GET /api/v1/range/overview', 'GET /api/v1/attack-tools/summary'],
    legacyRoutes: ['/redteam/overview'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-redteam-ledger',
    route: '/research/red-blue/activity-ledger',
    moduleId: 'research',
    title: '红方活动台账',
    description: '现有 RedteamActivityLedgerPage 活动留痕与审批策略预览。',
    component: 'RedteamActivityLedgerPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/redteam/activity-ledger', 'GET /api/v1/platform/approval-policy'],
    legacyRoutes: ['/redteam/activity-ledger'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-redteam-info',
    route: '/research/red-blue/info-capabilities',
    moduleId: 'research',
    title: '情报能力中心',
    description: '现有 RedteamInfoCapabilityPage 情报能力目录与记录。',
    component: 'RedteamInfoCapabilityPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/redteam/info/capabilities', 'GET /api/v1/redteam/info/records'],
    legacyRoutes: ['/redteam/info-capabilities'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-redteam-info-detail',
    route: '/research/red-blue/info-capabilities/:key',
    moduleId: 'research',
    title: '情报能力详情',
    description: '现有 RedteamInfoCategoryPage 按能力 key 查看详情。',
    component: 'RedteamInfoCategoryPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/redteam/info/capabilities/{}', 'GET /api/v1/redteam/info/records'],
    legacyRoutes: ['/redteam/info-capabilities/:key'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-redteam-software',
    route: '/research/red-blue/software-library',
    moduleId: 'research',
    title: '软件与工具库',
    description: '现有 RedteamSoftwareLibraryPage 软件能力库。',
    component: 'RedteamSoftwareLibraryPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/redteam/info/capabilities', 'GET /api/v1/redteam/info/records'],
    legacyRoutes: ['/redteam/software-library'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-blueteam',
    route: '/research/red-blue/blueteam',
    moduleId: 'research',
    title: '蓝方工作台',
    description: '现有 BlueTeamPage 蓝方资产、日志与防御验证入口。',
    component: 'BlueTeamPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/range/overview', 'GET /api/v1/range/targets', 'GET /api/v1/redteam/activity-ledger', 'GET /api/v1/platform/catalog'],
    legacyRoutes: ['/blueteam'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-blueteam-logs',
    route: '/research/red-blue/blueteam/logs',
    moduleId: 'research',
    title: '蓝方日志',
    description: '现有 BlueTeamLogsPage 日志采集与查看入口。',
    component: 'BlueTeamLogsPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/range/observer-summary', 'GET /api/v1/range/overview', 'GET /api/v1/range/targets'],
    legacyRoutes: ['/blueteam/logs'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-blueteam-correlation',
    route: '/research/red-blue/blueteam/correlation',
    moduleId: 'research',
    title: '蓝方关联分析',
    description: '现有 BlueTeamCorrelationPage 事件关联与观测入口。',
    component: 'BlueTeamCorrelationPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/range/observer-summary', 'GET /api/v1/range/overview', 'GET /api/v1/redteam/activity-ledger'],
    legacyRoutes: ['/blueteam/correlation'],
    projectScoped: true,
  }),
  ...(['assets', 'monitor', 'alerts', 'incidents', 'rules', 'response', 'verification'] as const).map((area) =>
    extraPage({
      id: `research-migrated-blueteam-${area}`,
      route: `/research/red-blue/blueteam/${area}`,
      moduleId: 'research',
      title: `蓝方业务区域 · ${area}`,
      description: `现有 BlueTeamAreaPage（${area}）界面结构；后端数据接入有限，按真实状态标记为 INTERFACE_ONLY。`,
      component: 'BlueTeamAreaPage',
      featureStatus: 'INTERFACE_ONLY',
      backendApis: ['GET /api/v1/platform/approval-policy', 'GET /api/v1/redteam/activity-ledger'],
      legacyRoutes: [`/blueteam/${area}`],
      projectScoped: true,
      allowOperations: false,
      notes: '蓝方业务区域页面保留旧界面与预览结构；不将预览内容声称为真实防御数据。',
    }),
  ),
  extraPage({
    id: 'research-migrated-observer',
    route: '/research/red-blue/observer',
    moduleId: 'research',
    title: '观察方只读视图',
    description: '现有 ObserverPage 跨工作区只读观察视图，保留原有观察方只读权限边界。',
    component: 'ObserverPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/range/observer-summary', 'GET /api/v1/range/overview', 'GET /api/v1/redteam/activity-ledger', 'GET /api/v1/evidence'],
    legacyRoutes: ['/observer'],
    projectScoped: true,
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-operation-modes',
    route: '/research/red-blue/operation-modes',
    moduleId: 'research',
    title: '运营模式与实验环境',
    description: '现有 OperationModesPage：运营模式切换、历史与实验室恢复测试。',
    component: 'OperationModesPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/operation-modes', 'POST /api/v1/operation-modes/switch', 'GET /api/v1/operation-modes/history', 'GET /api/v1/environments'],
    legacyRoutes: ['/operation-modes'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-carriers',
    route: '/research/red-blue/carriers',
    moduleId: 'research',
    title: '载体中心（旧 App Factory）',
    description: '现有 CarrierCenterPage 真实能力载体与项目管理入口。',
    component: 'CarrierCenterPage',
    featureStatus: 'PARTIAL',
    backendApis: ['GET /api/v1/projects', 'GET /api/v1/attack-tools', 'GET /api/v1/capabilities', 'GET /api/v1/redteam/info/capabilities'],
    legacyRoutes: ['/app-factory'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-carrier-html-preview',
    route: '/research/red-blue/carriers/preview/html',
    moduleId: 'research',
    title: '载体 HTML 预览',
    description: '现有 CarrierHtmlPreviewPage：仅前端 HTML 预览界面，无后端数据。',
    component: 'CarrierHtmlPreviewPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/app-factory/preview/html'],
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-carrier-records',
    route: '/research/red-blue/carriers/records',
    moduleId: 'research',
    title: '载体记录（界面预览）',
    description: '现有 CarrierRecordsPage：仅界面预览，无真实后端记录。',
    component: 'CarrierRecordsPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/app-factory/records'],
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-carrier-sessions',
    route: '/research/red-blue/carriers/sessions',
    moduleId: 'research',
    title: '载体会话（界面预览）',
    description: '现有 CarrierSessionsPage：仅界面预览，无真实后端会话数据。',
    component: 'CarrierSessionsPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/app-factory/sessions'],
    allowOperations: false,
  }),

  // 网络安全研究
  extraPage({
    id: 'research-migrated-attack-simulation',
    route: '/research/network-security/attack-simulation',
    moduleId: 'research',
    title: '攻击模拟场景',
    description: '现有 AttackSimulationPage：场景库真实 CRUD 与工具关联。',
    component: 'AttackSimulationPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/scenarios', 'POST /api/v1/scenarios', 'PUT /api/v1/scenarios/{}', 'GET /api/v1/tools'],
    legacyRoutes: ['/attack-simulation'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-defense-intelligence',
    route: '/research/network-security/defense-intelligence',
    moduleId: 'research',
    title: '防御情报中心',
    description: '现有 DefenseIntelligencePage 占位页面（ModuleStatusPage），后端 API 尚未接入。',
    component: 'DefenseIntelligencePage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/defense-intelligence'],
    allowOperations: false,
    notes: '保留原页面与明确“尚未接入后端 API”提示，不展示虚构防御情报。',
  }),
  extraPage({
    id: 'research-migrated-link-simulation',
    route: '/research/network-security/link-simulation',
    moduleId: 'research',
    title: '链路模拟中心',
    description: '现有 LinkSimulationPage 占位页面（ModuleStatusPage），后端 API 尚未接入。',
    component: 'LinkSimulationPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/link-simulation'],
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-egress',
    route: '/research/network-security/egress',
    moduleId: 'research',
    title: '出口配置中心',
    description: '现有 EgressPage：出口配置、激活与出口 IP 探测真实页面。',
    component: 'EgressPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/egress/profiles', 'POST /api/v1/egress/profiles', 'POST /api/v1/egress/profiles/{}/test', 'GET /api/v1/egress/exit-ip'],
    legacyRoutes: ['/egress'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-content-match',
    route: '/research/network-security/content-match',
    moduleId: 'research',
    title: '内容匹配中心',
    description: '现有 ContentMatchPage：内容任务、模式与预览真实页面。',
    component: 'ContentMatchPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/content/jobs', 'POST /api/v1/content/jobs', 'GET /api/v1/content/modes', 'POST /api/v1/content/preview'],
    legacyRoutes: ['/content-match'],
    projectScoped: true,
  }),

  // 漏洞分析与修复验证
  extraPage({
    id: 'research-migrated-vulnerability-analysis',
    route: '/research/vulnerability/analysis',
    moduleId: 'research',
    title: '漏洞分析',
    description: '现有 VulnerabilityAnalysisPage 占位页面（ModuleStatusPage），后端 API 尚未接入。',
    component: 'VulnerabilityAnalysisPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/vulnerability'],
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-findings',
    route: '/research/vulnerability/findings',
    moduleId: 'research',
    title: '漏洞发现与修复验证',
    description: '现有 FindingsPage：发现记录、状态流转与事件真实页面。',
    component: 'FindingsPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/findings', 'GET /api/v1/findings/{}', 'PATCH /api/v1/findings/{}', 'GET /api/v1/findings/{}/events'],
    legacyRoutes: ['/findings'],
    projectScoped: true,
  }),

  // 自动化测试 / 金融风控 / 数据分析
  extraPage({
    id: 'research-migrated-optimization',
    route: '/research/automation-testing/optimization',
    moduleId: 'research',
    title: '测试优化中心',
    description: '现有 OptimizationCenterPage 占位页面，后端 API 尚未接入。',
    component: 'OptimizationCenterPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/optimization'],
    allowOperations: false,
  }),
  extraPage({
    id: 'research-migrated-test-app-factory',
    route: '/research/automation-testing/app-factory',
    moduleId: 'research',
    title: '测试应用工场',
    description: '现有未路由页面 TestApplicationFactoryPage（P0 发现无引用），保留为自动化测试领域下的界面入口，明确标记仅界面。',
    component: 'TestApplicationFactoryPage',
    featureStatus: 'INTERFACE_ONLY',
    allowOperations: false,
    notes: 'P0 标记无路由页面；P2 为其建立明确归属，不直接删除旧文件，也不将其展示为已完成功能。',
  }),
  extraPage({
    id: 'research-migrated-blockchain',
    route: '/research/financial-risk/blockchain',
    moduleId: 'research',
    title: '区块链与钱包安全',
    description: '现有 BlockchainWalletPage 占位页面，后端 API 尚未接入。',
    component: 'BlockchainWalletPage',
    featureStatus: 'INTERFACE_ONLY',
    legacyRoutes: ['/blockchain'],
    allowOperations: false,
  }),

  // 网络与系统分析（旧靶场页面）
  extraPage({
    id: 'research-migrated-target-analysis',
    route: '/research/network-system/target-analysis',
    moduleId: 'research',
    title: '目标分析中心',
    description: '现有 TargetAnalysisPage：分析输入、运行与解读真实页面。',
    component: 'TargetAnalysisPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/analysis/inputs', 'GET /api/v1/analysis/runs', 'POST /api/v1/analysis/runs', 'GET /api/v1/analysis/runs/{}/interpretation'],
    legacyRoutes: ['/target-analysis'],
    projectScoped: true,
  }),
  extraPage({
    id: 'research-migrated-crawler',
    route: '/research/network-system/crawler',
    moduleId: 'research',
    title: '资产采集中心',
    description: '现有 CrawlerPage：采集任务、运行与解读真实页面。',
    component: 'CrawlerPage',
    featureStatus: 'REAL_IMPLEMENTED',
    backendApis: ['GET /api/v1/crawler/runs', 'POST /api/v1/crawler/runs', 'GET /api/v1/crawler/guide', 'POST /api/v1/crawler/preview'],
    legacyRoutes: ['/crawler'],
    projectScoped: true,
  }),
  ...(
    [
      ['', 'range', '远程靶场总览', 'RangeOverviewPage', ['GET /api/v1/range/overview', 'GET /api/v1/range/observer-summary', 'GET /api/v1/range/targets']],
      ['/targets', 'range-targets', '靶场目标管理', 'RangeTargetsPage', ['GET /api/v1/range/targets', 'POST /api/v1/range/targets', 'PATCH /api/v1/range/targets/{}']],
      ['/targets/new', 'range-target-new', '新建靶场目标', 'RangeTargetNewPage', ['GET /api/v1/projects', 'POST /api/v1/range/targets']],
      ['/targets/:ref', 'range-target-detail', '靶场目标详情', 'RangeTargetDetailPage', ['GET /api/v1/range/targets/{}', 'POST /api/v1/range/targets/{}/check', 'POST /api/v1/range/targets/{}/authorize']],
      ['/checks', 'range-checks', '靶场检查', 'RangeChecksPage', ['GET /api/v1/range/targets/{}/checks', 'POST /api/v1/range/targets/{}/check']],
      ['/authorization', 'range-authorization', '授权与范围', 'RangeAuthorizationPage', ['GET /api/v1/range/targets', 'POST /api/v1/range/targets/{}/authorize']],
      ['/test-config', 'range-test-config', '测试配置', 'RangeTestConfigPage', ['GET /api/v1/range/targets', 'GET /api/v1/attack-tools', 'GET /api/v1/capabilities']],
      ['/tasks', 'range-tasks', '靶场任务', 'RangeTasksPage', ['GET /api/v1/tasks', 'GET /api/v1/range/overview']],
      ['/results', 'range-results', '靶场结果', 'RangeResultsPage', ['GET /api/v1/analysis/runs', 'GET /api/v1/crawler/runs', 'GET /api/v1/evidence']],
      ['/evidence', 'range-evidence', '靶场证据', 'RangeEvidencePage', ['GET /api/v1/evidence', 'GET /api/v1/range/overview']],
      ['/reports', 'range-reports', '靶场报告', 'RangeReportsPage', ['GET /api/v1/reports', 'GET /api/v1/range/overview']],
    ] as Array<[string, string, string, string, string[]]>
  ).map(([suffix, idSuffix, title, component, apis]) =>
    extraPage({
      id: `research-migrated-${idSuffix}`,
      route: `/research/network-system/range${suffix}`,
      moduleId: 'research',
      title,
      description: `现有${title}页面（${component}）迁移到专业研究 · 网络与系统分析。`,
      component,
      featureStatus: 'REAL_IMPLEMENTED',
      backendApis: apis,
      legacyRoutes: [`/range${suffix}`],
      projectScoped: true,
    }),
  ),
]

export const PAGE_CAPABILITIES: PageCapability[] = [...NAV_CAPABILITIES, ...EXTRA_PAGES]

/** 受保护路由（由路由表自动挂载） */
export const PROTECTED_PAGE_CAPABILITIES: PageCapability[] = PAGE_CAPABILITIES.filter((page) => !page.publicPage)

/** 路由模式匹配：精确或 :param 占位符 */
export function matchRoutePattern(pattern: string, pathname: string): Record<string, string> | null {
  const normalizedPath = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  const normalizedPattern = pattern.length > 1 ? pattern.replace(/\/+$/, '') : pattern
  const patternParts = normalizedPattern.split('/').filter(Boolean)
  const pathParts = normalizedPath.split('/').filter(Boolean)
  if (patternParts.length !== pathParts.length) return null
  const params: Record<string, string> = {}
  for (let i = 0; i < patternParts.length; i += 1) {
    const p = patternParts[i]
    const value = pathParts[i]
    if (p.startsWith(':')) {
      params[p.slice(1)] = decodeURIComponent(value)
    } else if (p !== value) {
      return null
    }
  }
  return params
}

export function findPageCapability(pathname: string): PageCapability | undefined {
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  return (
    PAGE_CAPABILITIES.find((page) => page.route === normalized) ??
    PAGE_CAPABILITIES.find((page) => matchRoutePattern(page.route, normalized) !== null)
  )
}

export function capabilitiesByModule(moduleId: string): PageCapability[] {
  return PAGE_CAPABILITIES.filter((page) => page.moduleId === moduleId)
}

export function isPlannedCapability(page: PageCapability): boolean {
  return page.featureStatus === 'PLANNED' || page.featureStatus === 'INTERFACE_ONLY'
}

export function navCapabilityForPage(page: PageCapability): PageCapability | undefined {
  return page.navItemId ? PAGE_CAPABILITIES.find((p) => p.id === page.navItemId) : undefined
}