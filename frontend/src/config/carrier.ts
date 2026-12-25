import type { ConsentItem } from '../components/ConsentPreview'
import type { FieldMatrixColumn } from '../components/FieldMatrix'

/**
 * 测试载体生成中心：**界面结构常量**，不含任何构建逻辑。
 *
 * 这些常量只回答「载体长什么样、有哪些字段、状态怎么分」，
 * 不生成文件、不发布链接、不写数据库。所有页面必须显式标注"仅界面预览"。
 */

export interface CarrierTypeSpec {
  key: 'html' | 'android' | 'ios' | 'windows'
  label: string
  platform: string
  extensions: string[]
  /** 是否本轮可预览 */
  previewReady: boolean
  buildStatus: string
  buildStatusLabel: string
  fields: FieldMatrixColumn[]
  note: string
}

export const CARRIER_TYPES: CarrierTypeSpec[] = [
  {
    key: 'html',
    label: 'HTML 测试链接',
    platform: 'Browser',
    extensions: ['HTML'],
    previewReady: true,
    buildStatus: 'PREVIEW',
    buildStatusLabel: '可预览页面效果',
    fields: [
      { key: 'public_url', label: '公共访问地址', type: 'string', note: '发布后测试机打开的地址（当前未发布）' },
      { key: 'page_template', label: '页面模板', type: 'enum', note: '授权说明页 / 信息展示页 / 确认页' },
      { key: 'consent_items', label: '授权内容', type: 'json', note: '本次申请查看的信息类别与具体字段' },
      { key: 'expires_at', label: '有效期', type: 'datetime', note: '到期自动失效，需重新生成' },
      { key: 'revoke_note', label: '撤销说明', type: 'string', note: '测试机侧如何撤销与联系管理员' },
    ],
    note: 'HTML 是最先需要做出效果预览的入口：页面与授权弹窗都能看，但链接本身尚未发布。',
  },
  {
    key: 'android',
    label: 'Android 测试包',
    platform: 'Android',
    extensions: ['APK', 'AAB'],
    previewReady: false,
    buildStatus: 'NOT_BUILT',
    buildStatusLabel: '未构建',
    fields: [
      { key: 'package_name', label: '包名', type: 'string' },
      { key: 'version_name', label: '版本名称', type: 'string' },
      { key: 'signature_info', label: '签名摘要', type: 'json', note: '只展示证书指纹，不导出私钥' },
      { key: 'declared_permissions', label: '权限声明', type: 'json' },
      { key: 'file_hash', label: 'SHA-256', type: 'string', note: '构建产物完整性' },
    ],
    note: '没有 Android 构建链路：仓库里没有任何 APK/AAB 产物，页面只展示未来字段。',
  },
  {
    key: 'ios',
    label: 'iOS 测试包',
    platform: 'iOS',
    extensions: ['IPA'],
    previewReady: false,
    buildStatus: 'NOT_BUILT',
    buildStatusLabel: '未构建',
    fields: [
      { key: 'bundle_id', label: 'Bundle ID', type: 'string' },
      { key: 'version', label: '版本', type: 'string' },
      { key: 'signature_info', label: '签名证书', type: 'json', note: '需要自有证书与描述文件' },
      { key: 'entitlements', label: 'Entitlements', type: 'json' },
      { key: 'file_hash', label: 'SHA-256', type: 'string' },
    ],
    note: 'iOS 需要签名证书与描述文件，当前没有 IPA 构建与分发链路。',
  },
  {
    key: 'windows',
    label: 'Windows 测试程序',
    platform: 'Windows',
    extensions: ['EXE', 'MSI', 'MSIX'],
    previewReady: false,
    buildStatus: 'NOT_BUILT',
    buildStatusLabel: '未构建',
    fields: [
      { key: 'product_name', label: '产品名称', type: 'string' },
      { key: 'file_version', label: '文件版本', type: 'string' },
      { key: 'architecture', label: '架构', type: 'enum', note: 'x86 / x64 / arm64' },
      { key: 'signature_info', label: '数字签名', type: 'json' },
      { key: 'file_hash', label: 'SHA-256', type: 'string' },
    ],
    note: 'clients/windows/agent.py 只是设备代理源码，不是可分发的安装包。',
  },
]

/** 载体记录详情字段（未来 GET /carriers/{ref} 的响应结构） */
export const CARRIER_RECORD_COLUMNS: FieldMatrixColumn[] = [
  { key: 'carrier_ref', label: '载体编号', type: 'string', note: '唯一编号，供任务/证据/报告引用' },
  { key: 'task_id', label: '测试任务', type: 'string', note: '关联的统一任务编号' },
  { key: 'carrier_type', label: '载体类型', type: 'enum', note: 'HTML / APK / IPA / Windows' },
  { key: 'platform', label: '所属平台', type: 'enum', note: 'Browser / Android / iOS / Windows' },
  { key: 'file_name', label: '文件名称', type: 'string', note: '预计或实际文件名' },
  { key: 'file_version', label: '文件版本', type: 'string' },
  { key: 'file_hash', label: '文件哈希', type: 'string', note: 'SHA-256，完整性验证' },
  { key: 'public_url', label: '公共链接', type: 'string', note: '只有发布后才会有值' },
  { key: 'created_by', label: '创建者', type: 'string', note: '责任人' },
  { key: 'created_at', label: '创建时间', type: 'datetime' },
  { key: 'expires_at', label: '有效时间', type: 'datetime' },
  { key: 'capabilities', label: '能力清单', type: 'json', note: '关联的红方能力 key' },
  { key: 'authorization_scope', label: '授权清单', type: 'json', note: '本次测试的授权范围（项目 + 目标 + 数据类别）' },
  { key: 'session_state', label: '测试状态', type: 'enum', note: '独立于载体状态与链接状态' },
]

/** 载体四组状态：文件、链接、授权、测试会话各自独立，不合并成一个"状态" */
export const CARRIER_STATUS_GROUPS = [
  {
    key: 'carrier',
    label: '载体',
    states: ['未生成', '预览', '待构建', '已构建', '已失效'],
    note: '文件本身是否存在；预览态不等于构建完成',
  },
  {
    key: 'link',
    label: '链接',
    states: ['未发布', '待访问', '已访问', '已过期', '已撤销'],
    note: '公共访问地址的生命周期，和文件状态无关',
  },
  {
    key: 'consent',
    label: '授权',
    states: ['未确认', '已确认', '部分授权', '被拒绝', '已撤销'],
    note: '一次确认只代表范围确认，不代表系统权限已开放',
  },
  {
    key: 'session',
    label: '测试会话',
    states: ['未开始', '进行中', '已完成', '失败', '已终止'],
    note: '真正执行测试的过程状态，数据来自回传而不是页面打开时间',
  },
]

/** 测试会话监控字段 */
export const SESSION_COLUMNS: FieldMatrixColumn[] = [
  { key: 'test_ref', label: '测试编号', type: 'string', note: '红蓝双方共用的统一编号' },
  { key: 'carrier_ref', label: '载体编号', type: 'string' },
  { key: 'device_ref', label: '测试设备', type: 'string', note: '登记设备的平台编号' },
  { key: 'os_family', label: '操作系统', type: 'enum' },
  { key: 'client', label: '浏览器 / 应用', type: 'string' },
  { key: 'visited_at', label: '访问时间', type: 'datetime', note: '来自回传，不用页面打开时间代替' },
  { key: 'consent_confirmed_at', label: '授权确认时间', type: 'datetime' },
  { key: 'system_permission_state', label: '系统权限状态', type: 'enum', note: '待处理 / 已授予 / 被拒绝' },
  { key: 'started_at', label: '测试开始时间', type: 'datetime' },
  { key: 'finished_at', label: '测试结束时间', type: 'datetime' },
  { key: 'result_summary', label: '实际返回结果', type: 'text', note: '缺数据写「未回传」' },
  { key: 'red_activity_ref', label: '红方活动编号', type: 'string' },
  { key: 'blue_event_ref', label: '蓝方事件编号', type: 'string', note: '蓝方未接入时为 null' },
]

/** 会话时间线阶段（页面与后端回传对齐用） */
export const SESSION_STAGES = [
  { key: 'visit', label: '测试机访问载体', reached: false, note: '没有真实载体被发布，也没有访问记录', target: 'carrier_visits（未建）' },
  { key: 'consent', label: '授权范围确认', reached: false, note: '没有确认记录；确认与系统权限是两件事', target: 'carrier_consents（未建）' },
  { key: 'permission', label: '系统权限授予', reached: false, note: '平台原生权限由设备侧决定，未回传', target: 'device_permissions（未建）' },
  { key: 'session', label: '测试会话执行', reached: false, note: '执行节点与任务调度未实现', target: 'test_sessions（未建）' },
  { key: 'result', label: '结果与证据回传', reached: false, note: '没有回传通道，结果位为空', target: 'info_capability_records（0 行）' },
]

/**
 * HTML 载体授权页的示例条目。
 * 注意：状态是**结构示例**，用于说明六种授权状态如何区分展示，不是任何真实测试结果。
 */
export const CONSENT_PREVIEW_ITEMS: ConsentItem[] = [
  { code: 'I01', label: '图片与媒体', subtype: '页面公开图片、缩略图', state: 'SELECTED', requested: true },
  { code: 'I02', label: '联系人信息', subtype: '合成联系人样本（不读取真实通讯录）', state: 'NOT_SELECTED', requested: false },
  { code: 'I03', label: '账号与身份', subtype: '授权测试账号', state: 'NOT_SELECTED', requested: false },
  { code: 'I04', label: '密钥与凭据', subtype: '只识别配置字段名与掩码', state: 'NOT_SELECTED', requested: false },
  { code: 'I05', label: '文件与文档', subtype: '授权目录内公开文件清单', state: 'SELECTED', requested: true },
  { code: 'I06', label: '设备信息', subtype: '型号、系统、运行状态', state: 'SYSTEM_PENDING', requested: true },
  { code: 'I07', label: '网络信息', subtype: '已登记目标的 DNS / TLS', state: 'USER_CONFIRMED', requested: true },
  { code: 'I08', label: '网站信息', subtype: '页面标题、公开资源、响应头', state: 'TEST_READY', requested: true },
  { code: 'I09', label: '应用信息', subtype: '版本、组件、签名摘要', state: 'SELECTED', requested: true },
  { code: 'I10', label: '安全信息', subtype: 'HTTPS / 响应头 / Cookie 配置', state: 'USER_CONFIRMED', requested: true },
  { code: 'I11', label: '系统与运行', subtype: '公开版本与错误码摘要', state: 'SYSTEM_PENDING', requested: true },
  { code: 'I12', label: '业务资料', subtype: '项目授权范围内的公开资料', state: 'NOT_SELECTED', requested: false },
]

/** 载体向导第 5 步预览字段（全部是结构，不含真实文件） */
export const CARRIER_PREVIEW_FIELDS = [
  { key: 'test_ref', label: '测试编号', value: '（创建载体时由后端生成）' },
  { key: 'carrier_type', label: '载体类型', value: 'HTML 公共链接' },
  { key: 'file_name', label: '预计文件名', value: 'carrier-<test_ref>.html' },
  { key: 'file_format', label: '文件格式', value: 'text/html' },
  { key: 'target_platform', label: '目标平台', value: 'Browser' },
  { key: 'authorization_scope', label: '授权清单', value: '（第 3 步勾选结果）' },
  { key: 'capabilities', label: '相关能力', value: '（第 4 步匹配结果）' },
  { key: 'expires_at', label: '有效期字段', value: '（创建时设置）' },
  { key: 'public_url', label: '预计访问地址', value: 'http://test-carrier.local/c/<test_ref>' },
  { key: 'file_version', label: '文件版本', value: 'v0.1-preview' },
  { key: 'file_hash', label: 'SHA-256', value: '（构建后计算，当前为空）' },
]

/** 载体中心缺口清单：页面顶部必须显示 */
export const CARRIER_GAPS = [
  '没有载体表（carriers / carrier_visits / carrier_consents / test_sessions 均未建）',
  '没有构建服务：不产出 APK / IPA / EXE，也没有产物存储目录',
  '没有链接发布流程：公共地址、过期与撤销都只是字段',
  '没有回传通道：测试会话与系统权限状态拿不到真实值',
]
