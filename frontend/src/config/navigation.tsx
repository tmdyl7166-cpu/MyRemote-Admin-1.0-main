import type { ReactNode } from 'react'
import {
  AimOutlined,
  ApiOutlined,
  AppstoreAddOutlined,
  AppstoreOutlined,
  AuditOutlined,
  BugOutlined,
  CloudServerOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  DeploymentUnitOutlined,
  DisconnectOutlined,
  ExperimentOutlined,
  FileDoneOutlined,
  FolderOpenOutlined,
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
  ThunderboltOutlined,
  ToolOutlined,
  UnorderedListOutlined,
  WalletOutlined,
} from '@ant-design/icons'

/**
 * 五个业务工作区（同一后台、统一身份、统一项目、统一任务与证据管理）：
 * 01 开发与运维控制中心 / 02 红方测试工作台 / 03 蓝方防御工作台 / 04 工具调用中心 / 05 远程靶场
 */
export type NavGroupKey = 'control' | 'redteam' | 'blueteam' | 'tools' | 'range'

export interface NavItem {
  key: string
  path: string
  labelEn: string
  labelZh: string
  icon: ReactNode
  group: NavGroupKey
  description: string
}

export interface NavGroup {
  key: NavGroupKey
  code: string
  labelZh: string
  labelEn: string
  summary: string
}

export const NAV_GROUPS: NavGroup[] = [
  {
    key: 'control',
    code: '01',
    labelZh: '开发与运维控制中心',
    labelEn: 'Control Center',
    summary: '用户与权限、项目与任务、授权与审批、系统配置、审计与证据、全局运行状态',
  },
  {
    key: 'redteam',
    code: '02',
    labelZh: '红方测试工作台',
    labelEn: 'Red Team Workspace',
    summary: '测试任务、测试能力、攻方手段（含爬虫采集）、工具使用、测试结果',
  },
  {
    key: 'blueteam',
    code: '03',
    labelZh: '蓝方防御工作台',
    labelEn: 'Blue Team Workspace',
    summary: '防御资产、日志与告警、安全事件、防御验证与红蓝对照',
  },
  {
    key: 'tools',
    code: '04',
    labelZh: '工具调用中心',
    labelEn: 'Tool Gateway',
    summary: '工具目录、能力目录、调用与授权、执行记录（公共能力中心，不重复建设）',
  },
  {
    key: 'range',
    code: '05',
    labelZh: '远程靶场',
    labelEn: 'Remote Range',
    summary: '靶场目标、连接检查、授权范围、测试配置、执行监控、成果、留存与报告',
  },
]

export const NAV_ITEMS: NavItem[] = [
  // ── 01 开发与运维控制中心 ────────────────────────────────
  {
    key: 'dashboard',
    path: '/dashboard',
    labelEn: 'Dashboard',
    labelZh: '项目总览',
    icon: <DashboardOutlined />,
    group: 'control',
    description: '当前测试项目、任务、防御情况与系统运行状态总览',
  },
  {
    key: 'projects',
    path: '/projects',
    labelEn: 'Projects',
    labelZh: '项目管理',
    icon: <ProjectOutlined />,
    group: 'control',
    description: '创建和管理安全测试项目、授权范围与关联资源（靶场目标挂在项目下）',
  },
  {
    key: 'tasks',
    path: '/tasks',
    labelEn: 'Tasks',
    labelZh: '任务管理',
    icon: <UnorderedListOutlined />,
    group: 'control',
    description: '测试任务生命周期、审批、执行状态与统一事件记录',
  },
  {
    key: 'policy',
    path: '/policy',
    labelEn: 'Policy & Approvals',
    labelZh: '策略与审批',
    icon: <SafetyCertificateOutlined />,
    group: 'control',
    description: 'Policy Engine 规则、角色权限矩阵与高风险审批队列',
  },
  {
    key: 'access-control',
    path: '/access-control',
    labelEn: 'Limits & Permissions',
    labelZh: '限制与权限',
    icon: <LockOutlined />,
    group: 'control',
    description: '超级管理员设置/解除平台限制，并给普通测试用户按模块分配写权限',
  },
  {
    key: 'environments',
    path: '/environments',
    labelEn: 'Environments',
    labelZh: '测试环境',
    icon: <CloudServerOutlined />,
    group: 'control',
    description: '隔离测试网络、容器、虚拟机与测试设备组管理',
  },
  {
    key: 'evidence',
    path: '/evidence',
    labelEn: 'Evidence Center',
    labelZh: '审计与证据',
    icon: <FolderOpenOutlined />,
    group: 'control',
    description: '原始证据、SHA-256 哈希、完整性验证与独立存储审计',
  },
  {
    key: 'reports',
    path: '/reports',
    labelEn: 'Reports',
    labelZh: '测试报告',
    icon: <FileDoneOutlined />,
    group: 'control',
    description: '生成、预览和管理安全测试评估报告',
  },
  {
    key: 'operation-modes',
    path: '/operation-modes',
    labelEn: 'Operation Modes',
    labelZh: '攻防模式',
    icon: <ExperimentOutlined />,
    group: 'control',
    description: '超级管理员独占的 L1/L2/L3 三级执行策略与切换审计',
  },
  {
    key: 'settings',
    path: '/settings',
    labelEn: 'System Settings',
    labelZh: '系统设置',
    icon: <SettingOutlined />,
    group: 'control',
    description: '基础设置、后端 API 连接、可选 AI 引擎与证据存储配置',
  },
  {
    key: 'platform',
    path: '/platform',
    labelEn: 'Platform Structure',
    labelZh: '平台结构总览',
    icon: <AppstoreOutlined />,
    group: 'control',
    description: '五个工作区的模块清单：每个模块现在能不能用、缺什么、数据怎么产生、页面怎么用',
  },
  {
    key: 'platform-api-matrix',
    path: '/platform/api-matrix',
    labelEn: 'Unified API Matrix',
    labelZh: '统一 API 表',
    icon: <ApiOutlined />,
    group: 'control',
    description: '目录声明过的每条接口：方法 + 路径 + 是否真的注册在运行中的后端',
  },
  {
    key: 'developer-center',
    path: '/developer-center',
    labelEn: 'Developer Center',
    labelZh: '开发管理中心',
    icon: <DeploymentUnitOutlined />,
    group: 'control',
    description: 'API 端点快照、真实调用观测、管理操作审计与控制中心架构',
  },

  // ── 02 红方测试工作台 ───────────────────────────────────
  {
    key: 'redteam-info-capability',
    path: '/redteam/info-capabilities',
    labelEn: 'Info Acquisition',
    labelZh: '信息获取能力',
    icon: <DatabaseOutlined />,
    group: 'redteam',
    description: '12 类信息的识别/采集/提取/整理能力目录：统一结果结构、九态状态、逐类授权依据与留存口径（只展示能力与结构，不部署、不运行、不真实收集）',
  },
  {
    key: 'redteam-ledger',
    path: '/redteam/activity-ledger',
    labelEn: 'Red Activity Ledger',
    labelZh: '红方活动台账',
    icon: <AuditOutlined />,
    group: 'redteam',
    description: '每条测试活动的全链路：手段类别、设备、设备影响、六态状态、产出数据、留存缓存、授权依据，以及自动批准预演',
  },
  {
    key: 'attack-simulation',
    path: '/attack-simulation',
    labelEn: 'Attack Simulation',
    labelZh: '攻击模拟中心',
    icon: <ThunderboltOutlined />,
    group: 'redteam',
    description: '在授权测试环境中组织和管理安全测试场景与模拟任务',
  },
  {
    key: 'target-analysis',
    path: '/target-analysis',
    labelEn: 'Target Analysis & Run',
    labelZh: '目标分析与执行',
    icon: <AimOutlined />,
    group: 'redteam',
    description: '输入域名、网址、IP、网段或地区，先得到自然语言方案，再执行可执行步骤并取回真实结果',
  },
  {
    key: 'crawler',
    path: '/crawler',
    labelEn: 'Web Collection (Crawler)',
    labelZh: '网页采集（爬虫手段）',
    icon: <GlobalOutlined />,
    group: 'redteam',
    description: '红方采集手段：从已登记入口真实抓页面、抽图片与链接，给出 robots 判定与跳过原因',
  },
  {
    key: 'content-match',
    path: '/content-match',
    labelEn: 'Image & Name Match',
    labelZh: '图片相似 / 名称匹配',
    icon: <PictureOutlined />,
    group: 'redteam',
    description: '上传一张图或输入一个名称，在指定范围内真实抓取并按相似度或关键词比对',
  },
  {
    key: 'link-simulation',
    path: '/link-simulation',
    labelEn: 'Link Simulation',
    labelZh: '链接安全模拟',
    icon: <LinkOutlined />,
    group: 'redteam',
    description: '授权测试链接、测试域名、测试页面与访问行为验证',
  },
  {
    key: 'app-factory',
    path: '/app-factory',
    labelEn: 'Test Application Factory',
    labelZh: '测试应用工厂',
    icon: <AppstoreAddOutlined />,
    group: 'redteam',
    description: '创建、构建、版本管理用于安全验证的测试应用程序',
  },
  {
    key: 'vulnerability',
    path: '/vulnerability',
    labelEn: 'Vulnerability Analysis',
    labelZh: '漏洞分析中心',
    icon: <BugOutlined />,
    group: 'redteam',
    description: '漏洞发现、分类、验证、复测与修复建议管理',
  },
  {
    key: 'redteam',
    path: '/redteam',
    labelEn: 'Consent-first Device Lab',
    labelZh: '设备测试中心',
    icon: <MobileOutlined />,
    group: 'redteam',
    description: '登记自己的测试设备，按项授予测试范围，下发只使用合成样本的任务并核对证据哈希（不是远控）',
  },
  {
    key: 'optimization',
    path: '/optimization',
    labelEn: 'Optimization Center',
    labelZh: '测试优化中心',
    icon: <RiseOutlined />,
    group: 'redteam',
    description: '覆盖率分析、场景优化建议、回归测试与版本效果对比',
  },
  {
    key: 'blockchain',
    path: '/blockchain',
    labelEn: 'Blockchain & Wallet',
    labelZh: '区块链与钱包安全',
    icon: <WalletOutlined />,
    group: 'redteam',
    description: '基于隔离测试链和专用测试钱包的授权机制安全验证',
  },

  // ── 03 蓝方防御工作台 ───────────────────────────────────
  {
    key: 'blueteam',
    path: '/blueteam',
    labelEn: 'Blue Team Overview',
    labelZh: '蓝方总览',
    icon: <RadarChartOutlined />,
    group: 'blueteam',
    description: '蓝方模块清单与真实落地状态：哪些表存在、哪些接口注册，缺什么',
  },
  {
    key: 'blueteam-logs',
    path: '/blueteam/logs',
    labelEn: 'Defense Log Intake',
    labelZh: '防御日志接入',
    icon: <DisconnectOutlined />,
    group: 'blueteam',
    description: 'Web 访问日志 / 应用日志 / WAF 日志 / 系统事件的接入状态与采集要求',
  },
  {
    key: 'blueteam-correlation',
    path: '/blueteam/correlation',
    labelEn: 'Red vs Blue Correlation',
    labelZh: '红蓝效果对照',
    icon: <SwapOutlined />,
    group: 'blueteam',
    description: '同一次测试的红方记录与蓝方记录对照：已检测 / 未检测 / 不可判定',
  },
  {
    key: 'defense-intelligence',
    path: '/defense-intelligence',
    labelEn: 'Defense Intelligence',
    labelZh: '防御情报中心',
    icon: <RadarChartOutlined />,
    group: 'blueteam',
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
    description: '统一登记测试工具、权限要求、风险等级与使用记录（红蓝共用，不建第二套）',
  },
  {
    key: 'capabilities',
    path: '/capabilities',
    labelEn: 'Capability Catalog',
    labelZh: '能力目录与调用',
    icon: <DeploymentUnitOutlined />,
    group: 'tools',
    description: '统一能力目录与调用契约、工具导入识别、适配检查与管理员审批注册',
  },
  {
    key: 'egress',
    path: '/egress',
    labelEn: 'Egress & Certificates',
    labelZh: '出口与证书',
    icon: <ApiOutlined />,
    group: 'tools',
    description: '配置攻击方出口：代理、代理池 IP 接口、出口 IP 查询与自签 CA / 双向 TLS 证书',
  },

  // ── 05 远程靶场 ────────────────────────────────────────
  {
    key: 'range',
    path: '/range',
    labelEn: 'Range Overview',
    labelZh: '靶场总览',
    icon: <CloudServerOutlined />,
    group: 'range',
    description: '靶场目标总数、当前切换目标、最近连通检查、防御日志接入与已知缺口',
  },
  {
    key: 'range-targets',
    path: '/range/targets',
    labelEn: 'Range Targets',
    labelZh: '靶场目标管理',
    icon: <UnorderedListOutlined />,
    group: 'range',
    description: '目标清单：类型、地址、连通状态、授权范围、日志接入与切换',
  },
  {
    key: 'range-target-new',
    path: '/range/targets/new',
    labelEn: 'New Target',
    labelZh: '新增远程目标',
    icon: <AppstoreAddOutlined />,
    group: 'range',
    description: '先登记目标身份，再登记授权范围；地址改动会复位连通状态',
  },
  {
    key: 'range-checks',
    path: '/range/checks',
    labelEn: 'Connectivity Checks',
    labelZh: '目标连接检查',
    icon: <ThunderboltOutlined />,
    group: 'range',
    description: 'DNS → TCP → TLS → HTTP 的真实检查结果；连通不等于已授权',
  },
  {
    key: 'range-authorization',
    path: '/range/authorization',
    labelEn: 'Target Scope',
    labelZh: '授权范围管理',
    icon: <SafetyCertificateOutlined />,
    group: 'range',
    description: '每个目标的授权范围档案与现场判定（范围内自动批准 / 超范围转人工）',
  },
  {
    key: 'range-test-config',
    path: '/range/test-config',
    labelEn: 'Test Configuration',
    labelZh: '远程测试配置',
    icon: <SettingOutlined />,
    group: 'range',
    description: '一次测试要说清的东西：项目、目标、类型、范围、工具、能力、执行环境、结果保存',
  },
  {
    key: 'range-tasks',
    path: '/range/tasks',
    labelEn: 'Tasks & Execution',
    labelZh: '任务与执行监控',
    icon: <UnorderedListOutlined />,
    group: 'range',
    description: '任务状态口径、目标当前状态与现有任务系统的真实任务清单',
  },
  {
    key: 'range-results',
    path: '/range/results',
    labelEn: 'Red Results',
    labelZh: '红方测试成果',
    icon: <AimOutlined />,
    group: 'range',
    description: '五分类成果：实际获取 / 识别结果 / 推测结果 / 未发现 / 执行失败',
  },
  {
    key: 'range-evidence',
    path: '/range/evidence',
    labelEn: 'Evidence & Retention',
    labelZh: '证据与缓存留存',
    icon: <FolderOpenOutlined />,
    group: 'range',
    description: '留下了什么、留在哪张表、能不能复核；没留下的写没留下',
  },
  {
    key: 'range-reports',
    path: '/range/reports',
    labelEn: 'Standalone Report',
    labelZh: '独立测试报告',
    icon: <FileDoneOutlined />,
    group: 'range',
    description: '一个目标一份独立报告，不覆盖历史；缺的项列在未覆盖项里',
  },
  {
    key: 'range-nodes',
    path: '/range/nodes',
    labelEn: 'Execution Nodes',
    labelZh: '执行节点管理',
    icon: <ApiOutlined />,
    group: 'range',
    description: '独立执行节点的登记、版本、在线、能力、资源、任务与日志（机制未实现，页面如实说明）',
  },
  {
    key: 'observer',
    path: '/observer',
    labelEn: 'Observer',
    labelZh: '观察方工作台',
    icon: <AuditOutlined />,
    group: 'range',
    description: '自然语言呈现项目、靶场目标、红蓝活动、实际结果、留存与报告（后端真实生成）',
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
