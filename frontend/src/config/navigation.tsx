import type { ReactNode } from 'react'
import {
  DashboardOutlined,
  ProjectOutlined,
  UnorderedListOutlined,
  CloudServerOutlined,
  ThunderboltOutlined,
  RadarChartOutlined,
  LinkOutlined,
  AppstoreAddOutlined,
  BugOutlined,
  ToolOutlined,
  DeploymentUnitOutlined,
  FolderOpenOutlined,
  RiseOutlined,
  WalletOutlined,
  SafetyCertificateOutlined,
  ExperimentOutlined,
  FileDoneOutlined,
  SettingOutlined,
} from '@ant-design/icons'

export type NavGroupKey = 'overview' | 'testing' | 'core' | 'governance'

export interface NavItem {
  key: string
  path: string
  labelEn: string
  labelZh: string
  icon: ReactNode
  group: NavGroupKey
  description: string
}

export const NAV_GROUPS: { key: NavGroupKey; labelEn: string; labelZh: string }[] = [
  { key: 'overview', labelEn: 'OVERVIEW', labelZh: '总览' },
  { key: 'testing', labelEn: 'TEST MANAGEMENT', labelZh: '测试管理' },
  { key: 'core', labelEn: 'CORE SUBSYSTEMS', labelZh: '九大核心子系统' },
  { key: 'governance', labelEn: 'GOVERNANCE & SYSTEM', labelZh: '治理与系统' },
]

export const NAV_ITEMS: NavItem[] = [
  {
    key: 'dashboard',
    path: '/dashboard',
    labelEn: 'Dashboard',
    labelZh: '项目总览',
    icon: <DashboardOutlined />,
    group: 'overview',
    description: '当前测试项目、任务、防御情况与系统运行状态总览',
  },
  {
    key: 'projects',
    path: '/projects',
    labelEn: 'Project Management',
    labelZh: '测试项目管理',
    icon: <ProjectOutlined />,
    group: 'testing',
    description: '创建和管理安全测试项目、授权范围与关联资源',
  },
  {
    key: 'tasks',
    path: '/tasks',
    labelEn: 'Task Management',
    labelZh: '测试任务管理',
    icon: <UnorderedListOutlined />,
    group: 'testing',
    description: '测试任务生命周期、审批、执行状态与统一事件记录',
  },
  {
    key: 'environments',
    path: '/environments',
    labelEn: 'Test Environments',
    labelZh: '测试环境管理',
    icon: <CloudServerOutlined />,
    group: 'testing',
    description: '隔离测试网络、容器、虚拟机与测试设备组管理',
  },
  {
    key: 'attack-simulation',
    path: '/attack-simulation',
    labelEn: 'Attack Simulation',
    labelZh: '攻击模拟中心',
    icon: <ThunderboltOutlined />,
    group: 'core',
    description: '在授权测试环境中组织和管理安全测试场景与模拟任务',
  },
  {
    key: 'defense-intelligence',
    path: '/defense-intelligence',
    labelEn: 'Defense Intelligence',
    labelZh: '防御情报中心',
    icon: <RadarChartOutlined />,
    group: 'core',
    description: '通过只读 API 获取防御产品、防御能力与防御响应信息',
  },
  {
    key: 'link-simulation',
    path: '/link-simulation',
    labelEn: 'Link Simulation',
    labelZh: '链接安全模拟',
    icon: <LinkOutlined />,
    group: 'core',
    description: '授权测试链接、测试域名、测试页面与访问行为验证',
  },
  {
    key: 'app-factory',
    path: '/app-factory',
    labelEn: 'Test Application Factory',
    labelZh: '测试应用工厂',
    icon: <AppstoreAddOutlined />,
    group: 'core',
    description: '创建、构建、版本管理用于安全验证的测试应用程序',
  },
  {
    key: 'vulnerability',
    path: '/vulnerability',
    labelEn: 'Vulnerability Analysis',
    labelZh: '漏洞分析中心',
    icon: <BugOutlined />,
    group: 'core',
    description: '漏洞发现、分类、验证、复测与修复建议管理',
  },
  {
    key: 'capabilities',
    path: '/capabilities',
    labelEn: 'Offensive Capability Center',
    labelZh: '攻方能力中心',
    icon: <DeploymentUnitOutlined />,
    group: 'core',
    description: '统一能力目录与调用契约、工具导入识别、适配检查与管理员审批注册',
  },
  {
    key: 'tools',
    path: '/tools',
    labelEn: 'Tool Registry',
    labelZh: '安全测试工具中心',
    icon: <ToolOutlined />,
    group: 'core',
    description: '统一登记测试工具、权限要求、风险等级与使用记录',
  },
  {
    key: 'evidence',
    path: '/evidence',
    labelEn: 'Evidence Center',
    labelZh: '测试证据中心',
    icon: <FolderOpenOutlined />,
    group: 'core',
    description: '原始证据、SHA-256 哈希、完整性验证与独立存储审计',
  },
  {
    key: 'optimization',
    path: '/optimization',
    labelEn: 'Optimization Center',
    labelZh: '测试优化中心',
    icon: <RiseOutlined />,
    group: 'core',
    description: '覆盖率分析、场景优化建议、回归测试与版本效果对比',
  },
  {
    key: 'blockchain',
    path: '/blockchain',
    labelEn: 'Blockchain & Wallet Security',
    labelZh: '区块链与钱包安全',
    icon: <WalletOutlined />,
    group: 'core',
    description: '基于隔离测试链和专用测试钱包的授权机制安全验证',
  },
  {
    key: 'policy',
    path: '/policy',
    labelEn: 'Policy & Permissions',
    labelZh: '策略与权限',
    icon: <SafetyCertificateOutlined />,
    group: 'governance',
    description: 'Policy Engine 规则、角色权限矩阵与高风险审批队列',
  },
  {
    key: 'operation-modes',
    path: '/operation-modes',
    labelEn: 'Operation Modes',
    labelZh: '攻防模式',
    icon: <ExperimentOutlined />,
    group: 'governance',
    description: '超级管理员独占的 L1/L2/L3 三级执行策略与切换审计',
  },
  {
    key: 'reports',
    path: '/reports',
    labelEn: 'Reports',
    labelZh: '测试报告',
    icon: <FileDoneOutlined />,
    group: 'governance',
    description: '生成、预览和管理安全测试评估报告',
  },
  {
    key: 'settings',
    path: '/settings',
    labelEn: 'System Settings',
    labelZh: '系统设置',
    icon: <SettingOutlined />,
    group: 'governance',
    description: '基础设置、后端 API 连接、可选 AI 引擎与证据存储配置',
  },
]

export function findNavByPath(pathname: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => pathname === item.path || pathname.startsWith(`${item.path}/`))
}
