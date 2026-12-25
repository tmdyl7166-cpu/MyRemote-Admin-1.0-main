# MyRemote-Admin 前端信息架构（唯一正式说明）

> 本文是前端页面层级、导航归属、页面状态与"预览边界"的**唯一权威文档**。
> 仓库根目录原有的三份设计稿（`项目前端界面描述完整说明`、`红方实时内容呈现系统md`、`项目最终效果全说明.md`）已按本文件收敛并归档到 `docs/_archive/frontend-legacy-20261225/`，不再作为实现依据。
> 配套文档：接口见 `docs/api/`（7 份），状态见 `docs/status/CURRENT_PROJECT_STATE.md`，进度见 `docs/status/FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md`。

## 1. 产品定位

**MyRemote-Admin 安全测试与攻防管理系统**：统一身份 · 统一项目 · 统一权限 · 统一任务 · 统一工具 · 统一证据。

- 不是远程靶场管理系统，也不是单独的红方采集软件。
- 唯一管理入口是既有的 **Developer & Operations Control Center**（`/developer-center`、`/platform`），不新建第二个后台。
- 工具目录只有一套（04），信息分类只有一套（12 类 I01–I12），任务/证据/报告/审计共用同一套数据。

## 2. 五个工作区 + 观察方

| 编号 | 工作区 | 路由前缀 | 定位 |
| --- | --- | --- | --- |
| 01 | 开发与运维控制中心 | `/control/*`、`/dashboard`、`/projects`、`/tasks`、`/evidence`、`/reports`、`/developer-center`、`/platform` | 超级管理员统一控制、配置与管理 |
| 02 | 红方测试工作区 | `/redteam/*`、`/app-factory/*` | 测试任务、信息获取、测试载体与活动记录 |
| 03 | 蓝方工作区 | `/blueteam/*`、`/defense-intelligence` | 资产、日志、告警、事件、规则、响应、验证 |
| 04 | 工具调用中心 | `/tools`、`/capabilities`、`/egress` | 工具目录、能力目录、调用记录 |
| 05 | 远程靶场 | `/range/*` | 虚拟机、测试网站、IP、域名、环境与目标 |
| — | 观察方（只读视角） | `/observer` | 跨工作区只读观察；**不是第六个工作区**，也不挂在 05 下 |

四种身份（与 `backend/platform/catalog.py` 声明一致，`frontend/src/config/identities.ts` 映射）：

| 身份 | 默认首页 | 可见工作区 | 写权限 |
| --- | --- | --- | --- |
| 超级管理员 `superadmin` | `/control/overview` | 全部 + 观察方 | 是 |
| 红方 `redteam` | `/redteam/overview` | 02 / 04 / 05 | 是 |
| 蓝方 `blueteam` | `/blueteam` | 03 / 04 / 05 | 是 |
| 观察方 `observer` | `/observer` | 全部 + 观察方 | 否（后端中间件强制只读） |

> 身份视图只是**界面先给谁看**；真正的权限在后端 `observer_read_only_guard`。前端隐藏菜单不构成安全边界。

## 3. 导航结构（三级）

`frontend/src/config/navigation.tsx` 是唯一导航源：工作区（一级）→ 业务流程分组（二级）→ 页面（三级）。分组 key 带 `sub:` 前缀用于展开状态，避免与页面 key 冲突。

### 01 开发与运维控制中心

| 二级 | 页面 |
| --- | --- |
| A 全局总览 | 控制中心总览 `/control/overview`、系统总览 `/dashboard` |
| B 项目与资源 | 项目管理、测试环境 |
| C 用户与权限 | 账号与权限 |
| D 授权与策略 | 授权与策略、攻防模式 |
| E 任务与事件 | 全局任务 |
| F 审计与成果 | 统一证据中心、测试报告 |
| G 系统开发与运维 | 开发管理中心、平台结构总览、统一 API 表、系统设置 |

`/platform`（平台有哪些模块）与 `/developer-center`（接口/调用/模块实际状态）**不是重复页面**。

### 02 红方测试工作区

| 二级 | 页面 |
| --- | --- |
| A 总览 | 红方总览 `/redteam/overview` |
| B 情报与信息获取 | 信息获取能力、跨平台软件档案 `/redteam/software-library` |
| C 对象与设备 | 目标分析、设备测试中心 |
| D 活动与手段 | 攻防场景、网页采集、图片相似与名称匹配、链接安全模拟、漏洞分析、优化建议、区块链分析 |
| E 测试载体中心 | 载体生成中心 `/app-factory`、HTML 载体预览、载体记录、测试会话 |
| F 活动与成果 | 红方活动台账 |

红方**不重新管理工具与能力**，只从 04 中已登记的能力/工具里选择。

### 03 蓝方工作区（8 区域，全部窗口）

总览 `/blueteam` · 防御资产 `/blueteam/assets` · 数据源与日志 `/blueteam/logs` · 实时监控 `/blueteam/monitor` · 告警中心 `/blueteam/alerts` · 安全事件 `/blueteam/incidents` · 检测规则 `/blueteam/rules` · 响应处置 `/blueteam/response` · 防御验证 `/blueteam/verification` · 红蓝对照 `/blueteam/correlation`。

> `/blueteam/logs` 是已有的**真实日志接入状态页**，因此"数据源"区域复用它，不另建 `/blueteam/sources`。

### 04 工具调用中心

工具目录 `/tools` · 能力中心 `/capabilities` · 出口与证书 `/egress`。

### 05 远程靶场

总览 · 目标管理（列表/新增/详情）· 连接检查 · 授权范围 · 测试配置 · 执行监控 · 测试成果 · 证据与缓存 · 独立报告 · 执行节点。

与全局页面共享数据，只做筛选视图：`/tasks` vs `/range/tasks`、`/evidence` vs `/range/evidence`、`/reports` vs `/range/reports`。

### 观察方

`/observer` 五个页签：全局总览（自然语言摘要 + 计数）、红方与信息获取、蓝方（空态 + 不可判定）、红蓝关联、证据与报告。

## 4. 页面状态口径（每个页面必须自证）

| 状态 | 含义 | 页面表现 |
| --- | --- | --- |
| 已接入真实数据 | 有表、有接口、有真实记录 | 展示真实数字，标 `Real · /api/v1/...` |
| 部分实现 | 目录/结构在，数据源缺一段 | 展示已有部分，缺口写在 `PreviewOnlyBanner` |
| 仅界面预览 | 没有后端对象 | 顶部 `PreviewOnlyBanner` + 导航「仅界面预览」角标 + 统计位显示 `—` |
| 未开发 | 只有规划 | 明确写"未实现"，不给可点击的"执行" |

统一组件（`frontend/src/components/`）：`PageHeader`、`PanelCard`、`StatCard`、`StatusTag`、`DataSourceTag`、`InterpretationPanel`、`KvGrid`、`RangeBits`，本轮新增 `PreviewOnlyBanner`、`FieldMatrix`、`InfoCategoryTree`、`ArtifactCard`、`ConsentPreview`、`SessionTimeline`。禁止页面各写一套。

## 5. 红方信息获取中心（12 类，I01–I12）

结构：信息类别目录（左树）+ 类别详情（右区）+ 平台档案（I09）+ 结果位（当前 0 条）。

| 编号 | 类别 | 详情页要展示的字段 |
| --- | --- | --- |
| I01 | 图片与媒体 | 文件名称/格式/尺寸/大小/哈希/缩略图引用/媒体元数据/来源 |
| I02 | 联系人 | 姓名/电话/邮箱/组织/关系/是否合成样本/脱敏状态/授权依据 |
| I03 | 账号与身份 | 用户名/账号标识/类型/状态/所属应用/所属环境/来源/验证状态 |
| I04 | 密钥与凭据 | 凭据类型/字段名/脱敏值/暴露位置/风险/证据编号/审核状态（**永不展示明文**） |
| I05 | 文件与文档 | 文件名/扩展名/大小/类型/哈希/来源/分析状态/风险 |
| I06 | 设备信息 | 型号/系统/设备编号/硬件摘要/运行状态 |
| I07 | 网络信息 | IP/域名/DNS/端口/TLS/服务 |
| I08 | 网站信息 | 地址/标题/公开资源/技术框架/公开接口 |
| I09 | 应用与软件 | 应用名/版本/包名/签名/权限/组件/依赖/静态分析 + 三平台档案 |
| I10 | 安全信息 | 安全配置/风险项/验证状态/证据 |
| I11 | 系统与运行 | 版本/运行服务/日志摘要/错误信息 |
| I12 | 业务资料 | 项目资料/组织信息/公开业务数据/授权测试样本 |

九态口径（能力 4 + 结果 5）见 `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md` 第 2.1 节；字段位合计由接口实时返回（当前 77），文档不写死。

**高敏规则**：I01/I02/I03/I04 只允许 `SAMPLE`（合成样本）或 `REDACTED`（脱敏），凭据类只记字段名与掩码。

### 跨平台软件文件库（I09 子区域）

Android（APK/AAB）、iOS（IPA）、Windows（EXE/DLL/MSI/MSIX）共用一套档案卡片与详情字段（基础信息/文件结构/签名/权限与组件/依赖/静态分析/风险/分析历史/证据关联），**不建三套模块**。当前三平台均为「未构建」，下载按钮禁用。

## 6. 测试载体生成中心（`/app-factory`）

保留原路由不断裂；页面由占位页升级为五步向导，**不生成真实文件或链接**。

1. 选择测试目标（项目 / 靶场目标 / 设备 / 有效期）——真实数据
2. 选择载体类型（HTML / Android / iOS / Windows）——结构
3. 选择信息类别（复用 12 类）——真实目录 + 真实能力状态
4. 匹配红方能力（能力 + 工具 + 页面结构 + 缺什么）——真实目录
5. 生成预览（11 个字段全为结构）——按钮禁用

子页面：`/app-factory/preview/html`（授权页与六态逐项状态）、`/app-factory/records`（14 字段 + 四组状态）、`/app-factory/sessions`（访问→授权→系统权限→执行→回传，缺数据写"未回传"）。

四组状态永不合并：载体 / 链接 / 授权 / 测试会话。

## 7. 蓝方工作区（8 区域）

资产、数据源、实时监控、告警、事件、规则、响应、验证。每个区域固定四段：统计位（全部 `—`）→ 未来字段矩阵（7–11 列）→ 页面区块（3 个）→ 数据来源与缺口。

纪律：没有表就写 0 条表未建；不得出现伪造日志/告警；红方结果不能代替蓝方结论。

## 8. 远程靶场

登记目标（网站/域名/IP/虚拟机）→ 四阶段检查（DNS/TCP/TLS/HTTP）→ 授权范围判定（`AUTO_APPROVE`/`MANUAL_REVIEW`/`NO_SCOPE`，只读）→ 测试配置 → 成果/证据/报告/节点。执行节点与采集仍是窗口。

## 9. 观察方

自然语言优先：句子由 `/range/observer-summary` 生成，前端不写死数字。蓝方无数据时只允许"不可判定"，页面禁止出现"已检测"（有测试守护）。

## 10. 目录组织（最终目标）

```text
frontend/src/
├── app/            App.tsx、router/、layouts/、config/
├── workspaces/     control/ redteam/ blueteam/ tools/ range/
├── observer/       观察方页面与组件
├── shared/         components/ hooks/ types/ utils/
├── services/       每个业务域一个文件，禁散写 fetch
└── contexts/       AuthContext、BackendContext
```

**迁移纪律**：先保证现有路由、导入与测试稳定，再按业务归属逐批移动；禁止一次性全量搬目录。本轮只做"逻辑归属"（导航与页面归属），物理迁移未执行。

## 11. 实施阶段

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| FRONT-01 | 现有前端盘点与保护 | 已完成（路由/页面/服务清单入 `03`） |
| FRONT-02 | 五大工作区导航重构 + 观察方独立 + 四身份视图 | 已完成 |
| FRONT-03 | 信息获取中心（12 类 + 平台档案 + 详情） | 已完成（界面层） |
| FRONT-04 | 测试载体生成中心预览 | 已完成（界面层） |
| FRONT-05 | 蓝方 8 区域页面补齐 | 已完成（窗口层，无数据） |
| FRONT-06 | 靶场分组整理 | 已完成（导航层） |
| FRONT-07 | 观察方全局视图 | 已完成 |
| FRONT-08 | 统一组件与视觉规范 | 已完成（6 个新公共组件） |
| FRONT-09 | 前端验收与文档同步 | 进行中（tsc/vitest/build + 浏览器截图 + 文档） |
| FRONT-10 | API 文档体系（01–07）+ 与 OpenAPI 同步机制 | 已完成初版，随接口变更维护 |

## 12. 前端与真实后台的边界（不可越线）

| 页面 | 现在允许做的 | 不允许写成 |
| --- | --- | --- |
| 开发管理中心、项目管理、活动台账、设备中心、信息能力 | 使用真实接口 | "业务能力已完成" |
| 载体生成 / HTML 预览 / 载体记录 / 会话监控 | 完整结构预览 | "已生成文件/链接" |
| 蓝方 8 区域 | 页面窗口 | "已有日志/告警" |
| 靶场执行节点、任务调度、采集 | 窗口与字段 | "已有执行节点" |
| 观察方 | 真实数据 + 明确缺失 | 用推测补全结论 |

## 13. 文档索引

| 文档 | 用途 |
| --- | --- |
| 本文 | 前端页面层级、归属、状态口径 |
| `docs/api/01–07` | 接口架构、目录、页面映射、数据模型、时序、差距、验收 |
| `docs/status/CURRENT_PROJECT_STATE.md` | 当前可运行性与基线数字 |
| `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` | 完成度唯一数据源 |
| `docs/status/FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` | 四身份/台账/靶场/信息能力实施进度 |
| `docs/architecture/DATABASE_SCHEMA.md` | 逐列 DDL 与迁移纪律 |
