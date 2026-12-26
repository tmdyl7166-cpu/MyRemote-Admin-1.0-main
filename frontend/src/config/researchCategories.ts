import type { FeatureStatus } from './status.ts'

/**
 * 专业研究能力领域分类（P2 信息架构）
 * 每个分类都是平台的研究领域能力包入口；既有专业研究页面保持原组件与后端 API，
 * 通过 canonical 新路由 + 旧路由重定向归位到 /research 下。
 */
export interface ResearchCategory {
  key: string
  label: string
  labelEn: string
  route: string
  description: string
  featureStatus: FeatureStatus
  phase: string
  futureCapabilities: string[]
}

export const RESEARCH_CATEGORIES: ResearchCategory[] = [
  {
    key: 'red-blue',
    label: '红蓝对抗研究',
    labelEn: 'Red/Blue Research',
    route: '/research/red-blue',
    description: '保留红方设备、活动台账、情报能力、软件库、蓝方工作台、观察方、运营模式与载体中心等既有研究与演练能力。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['研究项目与能力包编排', '统一研究证据视图', 'AI 辅助复盘（后续阶段）'],
  },
  {
    key: 'network-security',
    label: '网络安全研究',
    labelEn: 'Network Security Research',
    route: '/research/network-security',
    description: '攻击模拟场景、出口配置、内容匹配、防御情报与链路模拟等网络安全研究入口。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['统一研究任务编排', '防御情报真实数据源接入', '链路模拟后端能力'],
  },
  {
    key: 'vulnerability',
    label: '漏洞分析与修复验证',
    labelEn: 'Vulnerability Analysis & Remediation',
    route: '/research/vulnerability',
    description: '漏洞发现、状态流转、事件记录与修复验证；漏洞分析页面保留既有占位并明确标注尚未接入后端。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['AI 辅助漏洞分析', '修复补丁验证', '修复复测闭环'],
  },
  {
    key: 'reverse-engineering',
    label: '逆向工程研究',
    labelEn: 'Reverse Engineering',
    route: '/research/reverse-engineering',
    description: '逆向工程研究领域入口；当前无已接入后端的研究页面，仅建立分类与规划说明。',
    featureStatus: 'INTERFACE_ONLY',
    phase: 'P7+',
    futureCapabilities: ['样本与二进制分析工作台', '逆向工具能力接入（复用 Tool Registry）', '研究证据与报告归档'],
  },
  {
    key: 'automation-testing',
    label: '自动化测试',
    labelEn: 'Automation Testing',
    route: '/research/automation-testing',
    description: '测试优化中心与测试应用工场等既有自动化测试研究入口，复用现有任务/工具/执行体系。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['测试用例自动生成与回归', '测试应用工场后端接入', '与能力评估中心联动'],
  },
  {
    key: 'data-analysis',
    label: '数据分析',
    labelEn: 'Data Analysis',
    route: '/research/data-analysis',
    description: '数据分析研究入口；统一分析能力待后续阶段接入，当前可复用既有证据/报告/目标分析真实页面。',
    featureStatus: 'INTERFACE_ONLY',
    phase: 'P7+',
    futureCapabilities: ['统一分析数据集与查询', '分析结果可视化与复现', '与知识库/评估中心联动'],
  },
  {
    key: 'financial-risk',
    label: '金融风控研究',
    labelEn: 'Financial Risk Research',
    route: '/research/financial-risk',
    description: '金融风控研究分类，包含既有的区块链钱包安全界面入口（尚未接入后端 API）。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['钱包/链上风险数据源接入', '金融风控规则与评估', '研究证据留痕'],
  },
  {
    key: 'network-system',
    label: '网络与系统分析',
    labelEn: 'Network & System Analysis',
    route: '/research/network-system',
    description: '远程靶场目标、检查、授权、测试配置、任务、结果、证据、报告，以及目标分析与资产采集等既有真实能力。',
    featureStatus: 'PARTIAL',
    phase: 'P7',
    futureCapabilities: ['统一网络与系统分析工作区', '跨靶场结果聚合', 'AI 辅助分析（后续阶段）'],
  },
  {
    key: 'custom-projects',
    label: '自定义研究项目',
    labelEn: 'Custom Research Projects',
    route: '/research/custom-projects',
    description: '自定义研究项目与能力包扩展入口；复用现有项目管理与能力目录，不建立第二套项目权限。',
    featureStatus: 'INTERFACE_ONLY',
    phase: 'P7+',
    futureCapabilities: ['自定义研究项目模板', '研究能力包组合', '项目级研究证据与评估'],
  },
]

export function findResearchCategory(pathname: string): ResearchCategory | undefined {
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname
  return RESEARCH_CATEGORIES.find((category) => normalized === category.route || normalized.startsWith(`${category.route}/`))
}