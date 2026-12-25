import type { FieldMatrixColumn } from '../components/FieldMatrix'

/**
 * 蓝方八个业务区域的**界面窗口定义**。
 *
 * 重要：这些页面现在没有任何蓝方业务表（defense_* 一张都没有），
 * 所以页面上不允许出现任何数字、告警、事件、日志样例。
 * 这里的常量只描述「将来这一页有哪些字段、哪些区块、缺什么」。
 */

export interface BlueTeamAreaSpec {
  key: 'assets' | 'sources' | 'monitor' | 'alerts' | 'incidents' | 'rules' | 'response' | 'verification'
  code: string
  title: string
  subtitle: string
  /** 这个区域回答什么问题 */
  question: string
  /** 未来统计卡（现在统一显示「—」） */
  stats: { title: string; foot: string }[]
  fields: FieldMatrixColumn[]
  /** 未来页面区块 */
  sections: { title: string; desc: string }[]
  /** 数据必须从哪来 */
  dataSource: string
  gaps: string[]
}

export const BLUETEAM_AREAS: BlueTeamAreaSpec[] = [
  {
    key: 'assets',
    code: 'B',
    title: '防御资产',
    subtitle: '蓝方自己的资产台账：网站、服务器、测试机、域名与 IP。资产存在不等于数据源已接入。',
    question: '我们要保护的东西有哪些、在哪、由谁负责？',
    stats: [
      { title: '防御资产', foot: 'defense_assets（未建）' },
      { title: '在线目标', foot: '需要采集心跳' },
      { title: '未归类资产', foot: '需要资产归属规则' },
      { title: '资产变更（7 天）', foot: '需要变更记录' },
    ],
    fields: [
      { key: 'asset_ref', label: '资产编号', type: 'string', note: '唯一编号，供日志与告警引用' },
      { key: 'asset_type', label: '资产类型', type: 'enum', note: 'Windows / Android / iOS / Linux / Web / 域名 / IP / 虚拟机' },
      { key: 'name', label: '资产名称', type: 'string' },
      { key: 'address', label: '地址', type: 'string', note: '域名 / IP / 站点地址' },
      { key: 'project_id', label: '所属项目', type: 'string', note: '关联统一项目' },
      { key: 'owner', label: '负责人', type: 'string' },
      { key: 'risk_level', label: '风险等级', type: 'enum' },
      { key: 'online_state', label: '在线状态', type: 'enum', note: '在线 / 离线 / 未知' },
      { key: 'last_seen_at', label: '最近出现时间', type: 'datetime' },
    ],
    sections: [
      { title: '按类型分组', desc: 'Windows / Android / iOS / Linux 测试机、Web 服务、网站、域名、IP、远程虚拟机' },
      { title: '资产详情', desc: '资产身份、所属项目、负责团队、最近在线、关联日志源与告警数' },
      { title: '资产变更', desc: '新增 / 下线 / 地址变更，需要变更记录表' },
    ],
    dataSource: '防御侧资产台账（人工登记 + 探活），不能从 redteam 结果反推',
    gaps: ['defense_assets 表未建', '没有资产探活与在线判定', '没有资产与项目、日志源的关联字段'],
  },
  {
    key: 'sources',
    code: 'C',
    title: '数据源管理',
    subtitle: 'Web 访问日志、WAF 日志、应用日志、系统事件、防火墙日志的接入状态。没有接入就是没有数据。',
    question: '防御侧能看到哪些日志、从哪来、通没通？',
    stats: [
      { title: '声明数据源', foot: 'defense_sources（未建）' },
      { title: '已接入', foot: '需要采集通道' },
      { title: '最近日志时间', foot: '无通道则为空' },
      { title: '解析失败', foot: '需要采集器' },
    ],
    fields: [
      { key: 'source_ref', label: '数据源编号', type: 'string' },
      { key: 'source_type', label: '日志类型', type: 'enum', note: 'Web / WAF / 应用 / Windows 事件 / Android / iOS / 防火墙 / 网络设备' },
      { key: 'asset_ref', label: '来源资产', type: 'string' },
      { key: 'collect_mode', label: '采集方式', type: 'enum', note: '文件 / API / Agent 推送' },
      { key: 'status', label: '接入状态', type: 'enum', note: '未接入 / 已接入 / 部分 / 错误' },
      { key: 'last_event_at', label: '最近事件时间', type: 'datetime' },
      { key: 'events_24h', label: '24 小时事件数', type: 'number' },
      { key: 'parse_error', label: '解析错误', type: 'string' },
    ],
    sections: [
      { title: '接入矩阵', desc: '日志类型 × 资产 × 接入状态，一眼看出哪个目标还没有日志' },
      { title: '采集要求', desc: '每种日志需要什么字段（时间、源 IP、路径、状态码、规则 ID）' },
      { title: '连通性自检', desc: '最近一次拉取时间、失败原因' },
    ],
    dataSource: '目标环境自己产生的日志文件 / 接口，由蓝方采集组件拉取',
    gaps: ['defense_sources 表未建', '没有任何采集组件与回传通道', '靶场目标 defense_log_status 全部 NOT_CONNECTED'],
  },
  {
    key: 'monitor',
    code: 'D',
    title: '实时监控',
    subtitle: '设备在线、目标运行、当前事件与权限变化。实时的前提是有数据源，现在没有。',
    question: '此刻防御侧看到了什么动静？',
    stats: [
      { title: '在线设备', foot: '需要心跳表' },
      { title: '当前事件', foot: '需要事件表' },
      { title: '权限变化', foot: '需要设备侧回传' },
      { title: '最近日志延迟', foot: '需要采集时间戳' },
    ],
    fields: [
      { key: 'observed_at', label: '观测时间', type: 'datetime' },
      { key: 'asset_ref', label: '资产', type: 'string' },
      { key: 'signal_type', label: '信号类型', type: 'enum', note: '在线 / 离线 / 权限变化 / 文件活动 / 网络事件' },
      { key: 'summary', label: '摘要', type: 'string' },
      { key: 'severity', label: '级别', type: 'enum' },
      { key: 'related_event', label: '关联事件', type: 'string' },
    ],
    sections: [
      { title: '设备与目标状态', desc: '在线/离线/心跳超时，按资产分组' },
      { title: '事件流', desc: '按时间倒序，支持按资产与级别过滤' },
      { title: '权限与文件活动', desc: '需要设备代理回传，且必须是本人同意的测试设备' },
    ],
    dataSource: '采集通道 + 设备回传；当前两者都不存在',
    gaps: ['没有日志通道', '没有设备侧权限与文件活动回传', '没有实时推送（WebSocket/SSE）到蓝方页面'],
  },
  {
    key: 'alerts',
    code: 'E',
    title: '告警中心',
    subtitle: '规则命中产生的告警：谁在什么时候触发了哪条规则。没有规则引擎就没有告警。',
    question: '哪些行为需要人来看一眼？',
    stats: [
      { title: '未处理告警', foot: 'defense_alerts（未建）' },
      { title: '高危告警', foot: '需要规则分级' },
      { title: '平均确认时长', foot: '需要处理记录' },
      { title: '误报率', foot: '需要人工标注' },
    ],
    fields: [
      { key: 'alert_ref', label: '告警编号', type: 'string' },
      { key: 'source_asset', label: '来源设备', type: 'string' },
      { key: 'alert_type', label: '告警类型', type: 'string' },
      { key: 'rule_ref', label: '规则编号', type: 'string', note: '关联检测规则' },
      { key: 'risk_level', label: '风险等级', type: 'enum' },
      { key: 'occurred_at', label: '发生时间', type: 'datetime' },
      { key: 'status', label: '当前状态', type: 'enum', note: '新建 / 已确认 / 已抑制 / 已关闭 / 误报' },
      { key: 'owner', label: '处理负责人', type: 'string' },
      { key: 'test_ref', label: '关联测试编号', type: 'string', note: '红蓝关联靠这个字段' },
    ],
    sections: [
      { title: '告警列表', desc: '按级别、状态、来源资产、时间过滤' },
      { title: '告警详情', desc: '触发规则、原始日志片段、关联事件与测试编号' },
      { title: '确认与抑制', desc: '确认 / 误报 / 抑制，全部写审计' },
    ],
    dataSource: '规则引擎对日志的匹配结果；当前没有规则引擎',
    gaps: ['defense_alerts 表未建', '没有规则引擎', '没有日志输入，无法产生任何告警'],
  },
  {
    key: 'incidents',
    code: 'F',
    title: '安全事件',
    subtitle: '多个告警关联成事件后的调查与处置。事件不是告警的别名。',
    question: '发生了什么、影响到哪、怎么处理？',
    stats: [
      { title: '进行中事件', foot: 'defense_incidents（未建）' },
      { title: '已关闭事件', foot: '需要处置记录' },
      { title: '涉及资产', foot: '需要事件资产关联' },
      { title: '平均处置时长', foot: '需要时间线' },
    ],
    fields: [
      { key: 'incident_ref', label: '事件编号', type: 'string' },
      { key: 'title', label: '事件标题', type: 'string' },
      { key: 'severity', label: '严重级别', type: 'enum' },
      { key: 'assets', label: '涉及设备', type: 'json' },
      { key: 'project_id', label: '涉及项目', type: 'string' },
      { key: 'test_refs', label: '关联测试', type: 'json', note: '统一测试编号' },
      { key: 'timeline', label: '时间线', type: 'json' },
      { key: 'source_alerts', label: '来源告警', type: 'json' },
      { key: 'risk_assessment', label: '风险评估', type: 'text' },
      { key: 'resolution', label: '处置结果', type: 'text' },
      { key: 'status', label: '状态', type: 'enum', note: '调查中 / 已遏制 / 已恢复 / 已关闭' },
    ],
    sections: [
      { title: '事件列表', desc: '按严重级别与状态分组' },
      { title: '事件详情', desc: '基本信息、涉及设备与项目、时间线、来源告警' },
      { title: '调查与结论', desc: '风险评估、处置动作、验证结果' },
    ],
    dataSource: '告警关联 + 人工调查；当前没有告警，也没有事件表',
    gaps: ['defense_incidents 表未建', '没有告警关联逻辑', '没有事件与测试编号的关联字段'],
  },
  {
    key: 'rules',
    code: 'G',
    title: '检测规则',
    subtitle: '规则定义、触发条件、日志类型与命中结果。规则存在 ≠ 规则生效。',
    question: '我们靠哪些规则识别可疑行为？',
    stats: [
      { title: '规则总数', foot: 'defense_rules（未建）' },
      { title: '已启用', foot: '需要启停状态' },
      { title: '命中次数', foot: '需要日志输入' },
      { title: '最近命中', foot: '需要告警记录' },
    ],
    fields: [
      { key: 'rule_ref', label: '规则编号', type: 'string' },
      { key: 'name', label: '规则名称', type: 'string' },
      { key: 'scope', label: '检测范围', type: 'string' },
      { key: 'condition', label: '触发条件', type: 'text' },
      { key: 'log_types', label: '关联日志类型', type: 'json' },
      { key: 'version', label: '规则版本', type: 'string' },
      { key: 'enabled', label: '启用状态', type: 'boolean' },
      { key: 'hits', label: '命中结果', type: 'number', note: '命中数来自真实匹配' },
    ],
    sections: [
      { title: '规则清单', desc: '按日志类型与启用状态分组' },
      { title: '规则详情', desc: '触发条件、字段映射、误报说明' },
      { title: '命中记录', desc: '每次命中对应一条告警，可追溯到原始日志' },
    ],
    dataSource: '规则定义（人工维护）+ 日志匹配；当前两者都没有',
    gaps: ['defense_rules 表未建', '没有规则引擎与匹配服务', '没有日志可用于验证规则是否有效'],
  },
  {
    key: 'response',
    code: 'H',
    title: '响应处置',
    subtitle: '处置任务、响应动作、执行状态与证据。拦截动作必须留痕，不能"已处理"一句话带过。',
    question: '采取了什么动作、生效了吗、有证据吗？',
    stats: [
      { title: '处置任务', foot: 'defense_responses（未建）' },
      { title: '执行成功', foot: '需要执行回执' },
      { title: '回滚次数', foot: '需要动作记录' },
      { title: '待验证', foot: '需要验证结论' },
    ],
    fields: [
      { key: 'response_ref', label: '处置编号', type: 'string' },
      { key: 'incident_ref', label: '关联事件', type: 'string' },
      { key: 'action', label: '响应动作', type: 'enum', note: '阻断 / 限速 / 封禁 / 隔离 / 加固' },
      { key: 'target', label: '作用对象', type: 'string' },
      { key: 'status', label: '执行状态', type: 'enum', note: '待执行 / 执行中 / 成功 / 失败 / 已回滚' },
      { key: 'started_at', label: '开始时间', type: 'datetime' },
      { key: 'finished_at', label: '结束时间', type: 'datetime' },
      { key: 'evidence_ref', label: '处置证据', type: 'string' },
      { key: 'verified', label: '验证结果', type: 'enum' },
    ],
    sections: [
      { title: '处置任务', desc: '按事件与状态分组' },
      { title: '动作执行', desc: '动作、对象、时间、回执与失败原因' },
      { title: '处置证据', desc: '证据编号与哈希，进入统一证据中心' },
    ],
    dataSource: '处置执行回执 + 证据；当前没有响应表与执行器',
    gaps: ['defense_responses 表未建', '没有任何自动/手动响应执行器', '没有处置证据采集'],
  },
  {
    key: 'verification',
    code: 'I',
    title: '防御验证报告',
    subtitle: '同一测试编号下，防御侧到底有没有检测到、有没有误报漏报。缺一侧数据就只能是不可判定。',
    question: '这次防御到底有没有起作用？',
    stats: [
      { title: '可比对测试', foot: '需要红蓝两侧记录' },
      { title: '已检测', foot: '需要蓝方告警' },
      { title: '未检测', foot: '需要蓝方日志' },
      { title: '不可判定', foot: '缺一侧数据即为不可判定' },
    ],
    fields: [
      { key: 'test_ref', label: '测试编号', type: 'string' },
      { key: 'red_activity_ref', label: '红方活动编号', type: 'string' },
      { key: 'blue_alert_refs', label: '蓝方告警编号', type: 'json' },
      { key: 'conclusion', label: '结论', type: 'enum', note: '已检测 / 未检测 / 不可判定' },
      { key: 'false_positive', label: '是否误报', type: 'boolean' },
      { key: 'missed', label: '是否漏报', type: 'boolean' },
      { key: 'report_ref', label: '验证报告', type: 'string' },
    ],
    sections: [
      { title: '对照表', desc: '红方活动 × 蓝方告警 × 结论' },
      { title: '验证报告', desc: '每次测试一份，独立生成不覆盖' },
      { title: '缺口说明', desc: '明确写出哪一侧没有数据，为什么不能下结论' },
    ],
    dataSource: '红方活动台账（真实）+ 蓝方告警（未建）',
    gaps: ['蓝方告警与日志不存在，当前所有测试都只能是「不可判定」', '没有防御验证报告生成器', '没有误报/漏报标注记录'],
  },
]

export const BLUETEAM_AREA_BY_KEY = BLUETEAM_AREAS.reduce(
  (acc, area) => ({ ...acc, [area.key]: area }),
  {} as Record<BlueTeamAreaSpec['key'], BlueTeamAreaSpec>,
)
