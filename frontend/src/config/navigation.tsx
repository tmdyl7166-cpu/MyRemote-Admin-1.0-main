import type { ReactNode } from 'react'
import {
  AimOutlined,
  ApiOutlined,
  CloudSyncOutlined,
  AppstoreAddOutlined,
  AppstoreOutlined,
  AuditOutlined,
  BellOutlined,
  BugOutlined,
  BranchesOutlined,
  CloudServerOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  DeploymentUnitOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  EyeOutlined,
  FileDoneOutlined,
  FileSearchOutlined,
  FolderOpenOutlined,
  FundProjectionScreenOutlined,
  GlobalOutlined,
  LinkOutlined,
  LockOutlined,
  MobileOutlined,
  PictureOutlined,
  ProjectOutlined,
  RadarChartOutlined,
  RiseOutlined,
  SafetyCertificateOutlined,
  SettingOutlined,
  SwapOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  ToolOutlined,
  UnorderedListOutlined,
  WalletOutlined,
  WarningOutlined,
} from '@ant-design/icons'

/**
 * 导航信息架构（唯一来源）
 *
 * 五个业务工作区（同一后台、统一身份、统一项目、统一任务、统一工具、统一证据）：
 *   01 开发与运维控制中心 / 02 红方测试工作区 / 03 蓝方工作区 / 04 工具调用中心 / 05 远程靶场
 *
 * 观察方是**跨工作区只读视角**，不是第六个业务工作区，也不挂在远程靶场下面：
 * 它读的是红方、蓝方、靶场共同产生的记录，不产出自己的业务数据。
 *
 * 工作区内再分二级分组（subgroup），避免十几个页面平铺在左侧菜单。
 */
export type NavGroupKey = 'control' | 'redteam' | 'blueteam' | 'tools' | 'range' | 'observer'

export interface NavSubGroup {
  key: string
  code: string
  labelZh: string
  labelEn: string
  summary: string
}

export interface NavItem {
  key: string
  path: string
  labelEn: string
  labelZh: string
  icon: ReactNode
  group: NavGroupKey
  /** 所属二级分组 */
  sub: string
  description: string
  /** 该页面目前只有界面结构与字段预览，没有真实业务数据 */
  preview?: boolean
}

export interface NavGroup {
  key: NavGroupKey
  code: string
  labelZh: string
  labelEn: string
  summary: string
  /** 是否计入「五个业务工作区」 */
  isWorkspace: boolean
  subgroups: NavSubGroup[]
}

const sub = (key: string, code: string, labelZh: string, labelEn: string, summary: string): NavSubGroup => ({
  key,
  code,
  labelZh,
  labelEn,
  summary,
})

export const CONTROL_GROUP: NavGroup = {
  key: 'control',
  code: '01',
  labelZh: '开发与运维控制中心',
  labelEn: 'Control Center',
  summary: '超级管理员统一控制、配置与管理：项目、权限、授权、任务、证据、审计与系统运维',
  isWorkspace: true,
  subgroups: [
    sub('overview', 'A', '全局总览', 'Overview', '系统总览、项目总览、红蓝业务总览、任务与事件'),
    sub('resources', 'B', '项目与资源管理', 'Projects & Resources', '项目、测试环境、资源归属'),
    sub('identity', 'C', '用户与权限管理', 'Identity & Permission', '用户账号、固定身份、角色权限、项目访问范围'),
    sub('authorization', 'D', '授权与策略管理', 'Authorization & Policy', '审批、项目/目标/数据类别授权、执行与留存策略'),
    sub('tasks', 'E', '任务与事件管理', 'Tasks & Events', '全局任务、执行状态、失败记录、设备与系统事件'),
    sub('audit', 'F', '审计与成果管理', 'Audit & Deliverables', '统一证据、测试报告、全局审计、API 调用记录'),
    sub('devops', 'G', '系统开发与运维', 'Development & Ops', '开发管理中心、平台结构、统一 API 表、系统配置与运行诊断'),
  ],
}

export const REDTEAM_GROUP: NavGroup = {
  key: 'redteam',
  code: '02',
  labelZh: '红方测试工作区',
  labelEn: 'Red Team Workspace',
  summary: '测试任务、信息获取、测试载体、测试手段与活动记录（工具与能力从 04 调用，不重复管理）',
  isWorkspace: true,
  subgroups: [
    sub('overview', 'A', '红方工作台总览', 'Overview', '当前项目/目标/活动、可用能力与工具、最近结果'),
    sub('information', 'B', '情报与信息获取中心', 'Information Acquisition', '12 类信息能力、跨平台软件档案、信息结果与分类详情'),
    sub('targets', 'C', '测试对象与设备', 'Targets & Devices', '目标分析、目标档案、设备测试中心与设备状态'),
    sub('activities', 'D', '测试活动与手段', 'Activities & Techniques', '攻防场景、网页采集、图片/名称匹配、链接模拟、漏洞与软件分析'),
    sub('carriers', 'E', '测试载体中心', 'Test Carriers', '载体创建向导、HTML 载体预览、载体记录与测试会话'),
    sub('outcomes', 'F', '红方活动与成果', 'Activity & Outcomes', '活动台账、执行进度、结果审核、留存、证据与报告'),
  ],
}

export const BLUETEAM_GROUP: NavGroup = {
  key: 'blueteam',
  code: '03',
  labelZh: '蓝方工作区',
  labelEn: 'Blue Team Workspace',
  summary: '防御资产、数据源、实时监控、告警、事件、检测规则、响应处置与防御验证（数据必须由防御侧自己产生）',
  isWorkspace: true,
  subgroups: [
    sub('overview', 'A', '蓝方总览', 'Overview', '资产、数据源、日志、告警、事件与响应状态'),
    sub('assets', 'B', '防御资产', 'Defense Assets', '测试机、Web 服务、网站、域名、IP 与虚拟机'),
    sub('sources', 'C', '数据源管理', 'Data Sources', 'Web/WAF/应用/系统/防火墙日志接入状态'),
    sub('monitor', 'D', '实时监控', 'Live Monitoring', '设备在线、目标运行、事件与权限变化'),
    sub('alerts', 'E', '告警中心', 'Alerts', '告警编号、来源设备、规则、等级与处理状态'),
    sub('incidents', 'F', '安全事件', 'Incidents', '事件资料、涉及设备、时间线与处置结果'),
    sub('rules', 'G', '检测规则', 'Detection Rules', '规则定义、触发条件、日志类型与命中结果'),
    sub('response', 'H', '响应处置', 'Response', '处置任务、动作、执行状态与处置证据'),
    sub('verification', 'I', '防御验证', 'Defense Verification', '红蓝效果对照、防御验证报告与情报'),
  ],
}

export const TOOLS_GROUP: NavGroup = {
  key: 'tools',
  code: '04',
  labelZh: '工具调用中心',
  labelEn: 'Tool Gateway',
  summary: '统一工具目录、能力目录、调用与授权、出口与证书（红蓝共用，不建第二套）',
  isWorkspace: true,
  subgroups: [
    sub('registry', 'A', '工具目录', 'Tool Registry', '工具登记、权限要求、风险等级与使用记录'),
    sub('capabilities', 'B', '能力目录', 'Capability Catalog', '能力契约、工具导入、适配检查与调用'),
    sub('egress', 'C', '出口与证书', 'Egress & Certificates', '代理、出口 IP、自签 CA 与双向 TLS'),
    sub('lifecycle', 'D', '能力生命周期', 'Tool Lifecycle', '登记 → 安装 → 适配 → 兼容 → 授权 → 执行 六阶段真实状态'),
  ],
}

export const RANGE_GROUP: NavGroup = {
  key: 'range',
  code: '05',
  labelZh: '远程靶场',
  labelEn: 'Remote Range',
  summary: '测试虚拟机、设备型号、测试网站、IP、域名、环境与目标管理（与全局任务/证据/报告共享同一套数据）',
  isWorkspace: true,
  subgroups: [
    sub('overview', 'A', '靶场总览', 'Overview', '当前目标、靶场设备、环境状态与已知缺口'),
    sub('targets', 'B', '目标管理', 'Targets', '网站、域名、IP、服务器、虚拟机与目标详情'),
    sub('checks', 'C', '连接与授权', 'Connectivity & Scope', 'DNS/TCP/TLS/HTTP 检查与授权范围判定'),
    sub('execution', 'D', '测试配置与执行', 'Configuration & Execution', '测试配置、任务与执行监控、执行节点'),
    sub('outcomes', 'E', '成果与证据', 'Results & Evidence', '红方测试成果、证据与缓存留存'),
    sub('reports', 'F', '独立报告', 'Standalone Reports', '每一次测试对应一份独立报告，不覆盖历史'),
  ],
}

/** 观察方：跨工作区只读视角，单独成组，不计入五个业务工作区 */
export const OBSERVER_GROUP: NavGroup = {
  key: 'observer',
  code: '观察',
  labelZh: '观察方',
  labelEn: 'Observer',
  summary: '跨红方、蓝方、靶场与整个测试过程的只读视角；不产出业务数据，也不是第六个业务工作区',
  isWorkspace: false,
  subgroups: [sub('view', 'A', '全局观察', 'Global View', '项目、红方、信息获取、蓝方、关联、设备、授权、证据与报告')],
}

/** 五个业务工作区（顺序即编号顺序） */
export const NAV_GROUPS: NavGroup[] = [CONTROL_GROUP, REDTEAM_GROUP, BLUETEAM_GROUP, TOOLS_GROUP, RANGE_GROUP]

/** 侧边栏渲染顺序：五个工作区 + 观察视角 */
export const NAV_SECTIONS: NavGroup[] = [...NAV_GROUPS, OBSERVER_GROUP]

export const NAV_ITEMS: NavItem[] = [
  // ── 01 开发与运维控制中心 ────────────────────────────────
  {
    key: 'control-overview',
    path: '/control/overview',
    labelEn: 'Global Overview',
    labelZh: '全局总览',
    icon: <FundProjectionScreenOutlined />,
    group: 'control',
    sub: 'overview',
    description: '跨工作区业务总览：项目、任务、目标、证据与信息能力的真实计数',
  },
  {
    key: 'dashboard',
    path: '/dashboard',
    labelEn: 'Project Dashboard',
    labelZh: '项目总览',
    icon: <DashboardOutlined />,
    group: 'control',
    sub: 'overview',
    description: '当前测试项目、任务、防御情况与系统运行状态总览',
  },
  {
    key: 'projects',
    path: '/projects',
    labelEn: 'Projects',
    labelZh: '项目管理',
    icon: <ProjectOutlined />,
    group: 'control',
    sub: 'resources',
    description: '创建和管理安全测试项目、授权范围与关联资源（靶场目标挂在项目下）',
  },
  {
    key: 'environments',
    path: '/environments',
    labelEn: 'Environments',
    labelZh: '测试环境',
    icon: <CloudServerOutlined />,
    group: 'control',
    sub: 'resources',
    description: '隔离测试网络、容器、虚拟机与测试设备组管理',
  },
  {
    key: 'access-control',
    path: '/access-control',
    labelEn: 'Limits & Permissions',
    labelZh: '限制与权限',
    icon: <LockOutlined />,
    group: 'control',
    sub: 'identity',
    description: '超级管理员设置/解除平台限制，并给普通测试用户按模块分配写权限',
  },
  {
    key: 'access-control-members',
    path: '/access-control/members',
    labelEn: 'Project Members',
    labelZh: '项目成员与角色',
    icon: <TeamOutlined />,
    group: 'control',
    sub: 'identity',
    description: '按项目分配四身份角色（红方/蓝方/观察方），停用后立即失去项目访问权',
  },
  {
    key: 'policy',
    path: '/policy',
    labelEn: 'Policy & Approvals',
    labelZh: '策略与审批',
    icon: <SafetyCertificateOutlined />,
    group: 'control',
    sub: 'authorization',
    description: 'Policy Engine 规则、角色权限矩阵与高风险审批队列',
  },
  {
    key: 'operation-modes',
    path: '/operation-modes',
    labelEn: 'Operation Modes',
    labelZh: '攻防模式',
    icon: <ExperimentOutlined />,
    group: 'control',
    sub: 'authorization',
    description: '超级管理员独占的 L1/L2/L3 三级执行策略与切换审计',
  },
  {
    key: 'tasks',
    path: '/tasks',
    labelEn: 'Tasks',
    labelZh: '全局任务',
    icon: <UnorderedListOutlined />,
    group: 'control',
    sub: 'tasks',
    description: '所有项目的统一任务管理：生命周期、审批、执行状态与事件记录',
  },
  {
    key: 'evidence',
    path: '/evidence',
    labelEn: 'Evidence Center',
    labelZh: '统一证据中心',
    icon: <FolderOpenOutlined />,
    group: 'control',
    sub: 'audit',
    description: '整个项目的原始证据、SHA-256 哈希、完整性验证与独立存储审计',
  },
  {
    key: 'reports',
    path: '/reports',
    labelEn: 'Reports',
    labelZh: '测试报告',
    icon: <FileDoneOutlined />,
    group: 'control',
    sub: 'audit',
    description: '统一报告入口：生成、预览和管理安全测试评估报告',
  },
  {
    key: 'developer-center',
    path: '/developer-center',
    labelEn: 'Developer Center',
    labelZh: '开发管理中心',
    icon: <DeploymentUnitOutlined />,
    group: 'control',
    sub: 'devops',
    description: 'API 端点快照、真实调用观测、管理操作审计与控制中心架构',
  },
  {
    key: 'platform',
    path: '/platform',
    labelEn: 'Platform Structure',
    labelZh: '平台结构总览',
    icon: <AppstoreOutlined />,
    group: 'control',
    sub: 'devops',
    description: '整个系统有哪些业务模块：每个模块能不能用、缺什么、数据怎么产生',
  },
  {
    key: 'platform-api-matrix',
    path: '/platform/api-matrix',
    labelEn: 'Unified API Matrix',
    labelZh: '统一 API 表',
    icon: <ApiOutlined />,
    group: 'control',
    sub: 'devops',
    description: '目录声明过的每条接口：方法 + 路径 + 是否真的注册在运行中的后端',
  },
  {
    key: 'settings',
    path: '/settings',
    labelEn: 'System Settings',
    labelZh: '系统设置',
    icon: <SettingOutlined />,
    group: 'control',
    sub: 'devops',
    description: '基础设置、后端 API 连接、可选 AI 引擎与证据存储配置',
  },

  // ── 02 红方测试工作区 ───────────────────────────────────
  {
    key: 'redteam-overview',
    path: '/redteam/overview',
    labelEn: 'Red Team Overview',
    labelZh: '红方总览',
    icon: <ThunderboltOutlined />,
    group: 'redteam',
    sub: 'overview',
    description: '当前项目与目标、活动数量、可用能力与工具、最近执行结果与待处理事项',
  },
  {
    key: 'redteam-info-capability',
    path: '/redteam/info-capabilities',
    labelEn: 'Info Acquisition',
    labelZh: '信息获取能力',
    icon: <DatabaseOutlined />,
    group: 'redteam',
    sub: 'information',
    description: '12 类信息的识别/采集/提取/整理能力目录：统一结果结构、九态状态、逐类授权依据与留存口径（只展示能力与结构，不部署、不运行、不真实收集）',
  },
  {
    key: 'redteam-software-library',
    path: '/redteam/software-library',
    labelEn: 'Software Library',
    labelZh: '跨平台软件档案',
    icon: <AppstoreAddOutlined />,
    group: 'redteam',
    sub: 'information',
    description: 'APK/AAB、IPA、EXE/DLL/MSI/MSIX 共用一套软件档案：包名、版本、签名、权限、组件、依赖与静态分析摘要',
    preview: true,
  },
  {
    key: 'target-analysis',
    path: '/target-analysis',
    labelEn: 'Target Analysis & Run',
    labelZh: '目标分析与执行',
    icon: <AimOutlined />,
    group: 'redteam',
    sub: 'targets',
    description: '输入域名、网址、IP、网段或地区，先得到自然语言方案，再执行可执行步骤并取回真实结果',
  },
  {
    key: 'redteam',
    path: '/redteam',
    labelEn: 'Consent-first Device Lab',
    labelZh: '设备测试中心',
    icon: <MobileOutlined />,
    group: 'redteam',
    sub: 'targets',
    description: '登记自己的测试设备，按项授予测试范围，下发只使用合成样本的任务并核对证据哈希（不是远控）',
  },
  {
    key: 'attack-simulation',
    path: '/attack-simulation',
    labelEn: 'Attack Simulation',
    labelZh: '攻防测试场景',
    icon: <ExperimentOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '在授权测试环境中组织和管理安全测试场景与模拟任务',
  },
  {
    key: 'crawler',
    path: '/crawler',
    labelEn: 'Web Collection (Crawler)',
    labelZh: '网页采集（爬虫手段）',
    icon: <GlobalOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '红方采集手段：从已登记入口真实抓页面、抽图片与链接，给出 robots 判定与跳过原因',
  },
  {
    key: 'content-match',
    path: '/content-match',
    labelEn: 'Image & Name Match',
    labelZh: '图片相似 / 名称匹配',
    icon: <PictureOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '上传一张图或输入一个名称，在指定范围内真实抓取并按相似度或关键词比对',
  },
  {
    key: 'link-simulation',
    path: '/link-simulation',
    labelEn: 'Link Simulation',
    labelZh: '链接安全模拟',
    icon: <LinkOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '授权测试链接、测试域名、测试页面与访问行为验证',
  },
  {
    key: 'vulnerability',
    path: '/vulnerability',
    labelEn: 'Vulnerability Analysis',
    labelZh: '漏洞分析中心',
    icon: <BugOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '漏洞发现、分类、验证、复测与修复建议管理',
  },
  {
    key: 'optimization',
    path: '/optimization',
    labelEn: 'Optimization Center',
    labelZh: '测试优化中心',
    icon: <RiseOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '覆盖率分析、场景优化建议、回归测试与版本效果对比',
  },
  {
    key: 'blockchain',
    path: '/blockchain',
    labelEn: 'Blockchain & Wallet',
    labelZh: '区块链与钱包安全',
    icon: <WalletOutlined />,
    group: 'redteam',
    sub: 'activities',
    description: '基于隔离测试链和专用测试钱包的授权机制安全验证',
  },
  {
    key: 'app-factory',
    path: '/app-factory',
    labelEn: 'Test Carrier Center',
    labelZh: '测试载体生成中心',
    icon: <AppstoreAddOutlined />,
    group: 'redteam',
    sub: 'carriers',
    description: 'HTML 测试链接与 Android/iOS/Windows 载体的创建向导、授权内容配置与红方能力匹配（仅界面预览，不生成真实文件与链接）',
    preview: true,
  },
  {
    key: 'carrier-html-preview',
    path: '/app-factory/preview/html',
    labelEn: 'HTML Carrier Preview',
    labelZh: 'HTML 载体预览',
    icon: <FileSearchOutlined />,
    group: 'redteam',
    sub: 'carriers',
    description: '测试机打开 HTML 链接后看到的页面与授权弹窗效果预览：授权结果逐项区分，一次确认不等于系统权限已开放',
    preview: true,
  },
  {
    key: 'carrier-records',
    path: '/app-factory/records',
    labelEn: 'Carrier Records',
    labelZh: '载体记录',
    icon: <FileDoneOutlined />,
    group: 'redteam',
    sub: 'carriers',
    description: '每个载体的独立档案：载体/链接/授权/测试会话四组状态分开记录（当前 0 条）',
    preview: true,
  },
  {
    key: 'carrier-sessions',
    path: '/app-factory/sessions',
    labelEn: 'Test Sessions',
    labelZh: '测试会话监控',
    icon: <AuditOutlined />,
    group: 'redteam',
    sub: 'carriers',
    description: '测试编号、载体、设备、访问与授权时间、系统权限状态与回传结果（当前 0 条，缺数据写未回传）',
    preview: true,
  },
  {
    key: 'redteam-ledger',
    path: '/redteam/activity-ledger',
    labelEn: 'Red Activity Ledger',
    labelZh: '红方活动台账',
    icon: <AuditOutlined />,
    group: 'redteam',
    sub: 'outcomes',
    description: '每条测试活动的全链路：手段类别、设备、设备影响、六态状态、产出数据、留存缓存、授权依据，以及自动批准预演',
  },
  {
    key: 'findings',
    path: '/findings',
    labelEn: 'Findings',
    labelZh: '统一发现项',
    icon: <BugOutlined />,
    group: 'redteam',
    sub: 'outcomes',
    description: '真实执行结果落库产生的发现项：指纹去重、复现计数、严重级只升不降、状态闭环与证据引用',
  },

  // ── 03 蓝方工作区 ───────────────────────────────────────
  {
    key: 'blueteam',
    path: '/blueteam',
    labelEn: 'Blue Team Overview',
    labelZh: '蓝方总览',
    icon: <RadarChartOutlined />,
    group: 'blueteam',
    sub: 'overview',
    description: '蓝方模块清单与真实落地状态：哪些表存在、哪些接口注册，缺什么',
  },
  {
    key: 'blueteam-assets',
    path: '/blueteam/assets',
    labelEn: 'Defense Assets',
    labelZh: '防御资产',
    icon: <CloudServerOutlined />,
    group: 'blueteam',
    sub: 'assets',
    description: '防御侧资产窗口：测试机、Web 服务、网站、域名、IP 与虚拟机（业务表未建立，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-sources',
    path: '/blueteam/logs',
    labelEn: 'Data Sources',
    labelZh: '数据源与日志',
    icon: <DisconnectOutlined />,
    group: 'blueteam',
    sub: 'sources',
    description: 'Web 访问日志 / WAF 日志 / 应用日志 / 系统事件 / 防火墙日志的接入状态与采集要求',
  },
  {
    key: 'blueteam-monitor',
    path: '/blueteam/monitor',
    labelEn: 'Live Monitoring',
    labelZh: '实时监控',
    icon: <FundProjectionScreenOutlined />,
    group: 'blueteam',
    sub: 'monitor',
    description: '设备在线、目标运行、当前事件与权限变化（无日志通道，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-alerts',
    path: '/blueteam/alerts',
    labelEn: 'Alert Center',
    labelZh: '告警中心',
    icon: <WarningOutlined />,
    group: 'blueteam',
    sub: 'alerts',
    description: '告警编号、来源设备、告警类型、规则编号、风险等级与处理状态（无告警表，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-incidents',
    path: '/blueteam/incidents',
    labelEn: 'Security Incidents',
    labelZh: '安全事件',
    icon: <BellOutlined />,
    group: 'blueteam',
    sub: 'incidents',
    description: '事件资料、涉及设备与项目、时间线、风险评估与处置结果（无事件表，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-rules',
    path: '/blueteam/rules',
    labelEn: 'Detection Rules',
    labelZh: '检测规则',
    icon: <SafetyCertificateOutlined />,
    group: 'blueteam',
    sub: 'rules',
    description: '规则名称、检测范围、触发条件、日志类型、版本与命中结果（无规则引擎，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-response',
    path: '/blueteam/response',
    labelEn: 'Response Actions',
    labelZh: '响应处置',
    icon: <SwapOutlined />,
    group: 'blueteam',
    sub: 'response',
    description: '处置任务、关联事件、响应动作、执行状态与处置证据（无响应表，仅结构预览）',
    preview: true,
  },
  {
    key: 'blueteam-verification',
    path: '/blueteam/verification',
    labelEn: 'Defense Verification',
    labelZh: '防御验证报告',
    icon: <FileDoneOutlined />,
    group: 'blueteam',
    sub: 'verification',
    description: '同一测试编号下防御侧是否检测到、是否误报漏报；缺一侧数据时结论只能是不可判定',
    preview: true,
  },
  {
    key: 'blueteam-correlation',
    path: '/blueteam/correlation',
    labelEn: 'Red vs Blue Correlation',
    labelZh: '红蓝效果对照',
    icon: <SwapOutlined />,
    group: 'blueteam',
    sub: 'verification',
    description: '同一次测试的红方记录与蓝方记录对照：已检测 / 未检测 / 不可判定',
  },
  {
    key: 'defense-intelligence',
    path: '/defense-intelligence',
    labelEn: 'Defense Intelligence',
    labelZh: '防御情报中心',
    icon: <RadarChartOutlined />,
    group: 'blueteam',
    sub: 'verification',
    description: '通过只读 API 获取防御产品、防御能力与防御响应信息',
  },

  // ── 04 工具调用中心 ─────────────────────────────────────
  {
    key: 'tools',
    path: '/tools',
    labelEn: 'Tool Registry',
    labelZh: '工具目录',
    icon: <ToolOutlined />,
    group: 'tools',
    sub: 'registry',
    description: '统一登记测试工具、权限要求、风险等级与使用记录（红蓝共用，不建第二套）',
  },
  {
    key: 'capabilities',
    path: '/capabilities',
    labelEn: 'Capability Catalog',
    labelZh: '能力目录与调用',
    icon: <DeploymentUnitOutlined />,
    group: 'tools',
    sub: 'capabilities',
    description: '统一能力目录与调用契约、工具导入识别、适配检查与管理员审批注册',
  },
  {
    key: 'egress',
    path: '/egress',
    labelEn: 'Egress & Certificates',
    labelZh: '出口与证书',
    icon: <ApiOutlined />,
    group: 'tools',
    sub: 'egress',
    description: '配置攻击方出口：代理、代理池 IP 接口、出口 IP 查询与自签 CA / 双向 TLS 证书',
  },
  {
    key: 'tool-lifecycle',
    path: '/tools/lifecycle',
    labelEn: 'Tool Lifecycle',
    labelZh: '能力生命周期',
    icon: <SafetyCertificateOutlined />,
    group: 'tools',
    sub: 'lifecycle',
    description: '工具六阶段真实状态：登记、安装检测、适配检测、环境兼容、授权检查、真实执行（数据来自 /api/v1/tools/lifecycle）',
  },

  // ── 05 远程靶场 ────────────────────────────────────────
  {
    key: 'range',
    path: '/range',
    labelEn: 'Range Overview',
    labelZh: '靶场总览',
    icon: <CloudServerOutlined />,
    group: 'range',
    sub: 'overview',
    description: '靶场目标总数、当前切换目标、最近连通检查、防御日志接入与已知缺口',
  },
  {
    key: 'range-targets',
    path: '/range/targets',
    labelEn: 'Range Targets',
    labelZh: '目标管理',
    icon: <UnorderedListOutlined />,
    group: 'range',
    sub: 'targets',
    description: '目标清单：类型、地址、连通状态、授权范围、日志接入与切换',
  },
  {
    key: 'range-target-new',
    path: '/range/targets/new',
    labelEn: 'New Target',
    labelZh: '新增远程目标',
    icon: <AppstoreAddOutlined />,
    group: 'range',
    sub: 'targets',
    description: '先登记目标身份，再登记授权范围；地址改动会复位连通状态',
  },
  {
    key: 'range-checks',
    path: '/range/checks',
    labelEn: 'Connectivity Checks',
    labelZh: '目标连接检查',
    icon: <ThunderboltOutlined />,
    group: 'range',
    sub: 'checks',
    description: 'DNS → TCP → TLS → HTTP 的真实检查结果；连通不等于已授权',
  },
  {
    key: 'range-authorization',
    path: '/range/authorization',
    labelEn: 'Target Scope',
    labelZh: '授权范围管理',
    icon: <SafetyCertificateOutlined />,
    group: 'range',
    sub: 'checks',
    description: '每个目标的授权范围档案与现场判定（范围内自动批准 / 超范围转人工）',
  },
  {
    key: 'range-test-config',
    path: '/range/test-config',
    labelEn: 'Test Configuration',
    labelZh: '远程测试配置',
    icon: <SettingOutlined />,
    group: 'range',
    sub: 'execution',
    description: '一次测试要说清的东西：项目、目标、类型、范围、工具、能力、执行环境、结果保存',
  },
  {
    key: 'range-tasks',
    path: '/range/tasks',
    labelEn: 'Tasks & Execution',
    labelZh: '任务与执行监控',
    icon: <UnorderedListOutlined />,
    group: 'range',
    sub: 'execution',
    description: '按远程目标筛选的任务视图与执行监控；全局任务仍在 01 全局任务页',
  },
  {
    key: 'range-nodes',
    path: '/range/nodes',
    labelEn: 'Execution Nodes',
    labelZh: '执行节点管理',
    icon: <ApiOutlined />,
    group: 'range',
    sub: 'execution',
    description: '执行节点真实台账：注册、令牌认证、心跳、在线/离线计算、停用/排空、令牌轮换与历史（数据来自 /api/v1/execution-nodes）',
  },
  {
    key: 'range-queue',
    path: '/range/queue',
    labelEn: 'Task Queue & Workers',
    labelZh: '任务队列与 Worker',
    icon: <CloudSyncOutlined />,
    group: 'range',
    sub: 'execution',
    description: '持久化任务队列与 Worker 真实台账：入队、领取、租约续期、取消与重试、Worker 注册/心跳/停用/令牌轮换（数据来自 /api/v1/task-queue 与 /api/v1/workers）',
  },
  {
    key: 'range-workflows',
    path: '/range/workflows',
    labelEn: 'Workflow Engine',
    labelZh: '工作流编排',
    icon: <BranchesOutlined />,
    group: 'range',
    sub: 'execution',
    description: '把工具调用按依赖串成流程：图校验、版本冻结与发布、真实运行、节点明细与人工审批（数据来自 /api/v1/workflows）',
  },
  {
    key: 'range-results',
    path: '/range/results',
    labelEn: 'Red Results',
    labelZh: '红方测试成果',
    icon: <AimOutlined />,
    group: 'range',
    sub: 'outcomes',
    description: '五分类成果：实际获取 / 识别结果 / 推测结果 / 未发现 / 执行失败',
  },
  {
    key: 'range-evidence',
    path: '/range/evidence',
    labelEn: 'Evidence & Retention',
    labelZh: '证据与缓存留存',
    icon: <FolderOpenOutlined />,
    group: 'range',
    sub: 'outcomes',
    description: '按靶场目标筛选的证据与留存；全局证据仍在 01 统一证据中心',
  },
  {
    key: 'range-reports',
    path: '/range/reports',
    labelEn: 'Standalone Report',
    labelZh: '独立测试报告',
    icon: <FileDoneOutlined />,
    group: 'range',
    sub: 'reports',
    description: '一个目标一份独立报告，不覆盖历史；缺的项列在未覆盖项里',
  },

  // ── 观察方（跨工作区只读视角） ──────────────────────────
  {
    key: 'observer',
    path: '/observer',
    labelEn: 'Observer',
    labelZh: '观察方工作台',
    icon: <EyeOutlined />,
    group: 'observer',
    sub: 'view',
    description: '项目、红方、信息获取、蓝方、关联、设备、授权、证据与报告的统一只读视角；缺数据明确写不可判定',
  },
]

export function findNavByPath(pathname: string): NavItem | undefined {
  const exact = NAV_ITEMS.find((item) => pathname === item.path)
  if (exact) return exact
  // 前缀匹配时优先最长的路径，避免 /range/targets 被 /range 抢先匹配
  return [...NAV_ITEMS]
    .sort((a, b) => b.path.length - a.path.length)
    .find((item) => pathname.startsWith(`${item.path}/`))
}

export function navItemsOfGroup(group: NavGroupKey): NavItem[] {
  return NAV_ITEMS.filter((item) => item.group === group)
}

export function navItemsOfSub(group: NavGroupKey, subKey: string): NavItem[] {
  return NAV_ITEMS.filter((item) => item.group === group && item.sub === subKey)
}

export function findGroupByKey(key: string): NavGroup | undefined {
  return NAV_SECTIONS.find((group) => group.key === key)
}

/** 该页面所属的二级分组（用于面包屑与工作区头） */
export function findSubGroup(item: NavItem): NavSubGroup | undefined {
  const group = findGroupByKey(item.group)
  return group?.subgroups.find((s) => s.key === item.sub)
}
