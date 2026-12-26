# 前端信息架构（现状兼容说明 · 目标见 LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE）

- 文档编号：`ARCH-FE-FRONTEND-IA-LEGACY`
- 版本：2.0（2026-12-26，`TASK-LOCAL-AI-P1-001` P1-03 修订）
- **产品定位（已统一）**：**Local AI Development & Research Platform / 本地 AI 开发与专业研究平台**（控制台 `LOCAL AI CONTROL CENTER`）。旧“MyRemote-Admin 安全测试与攻防管理系统”定位及红蓝主导导航不再是产品主定位；旧红蓝/靶场等功能保留为**专业研究能力包**（P2 导航归位、P9 整理，不删除）。
- **权威关系（避免两份 IA 冲突）**：
  - **目标信息架构（To-Be，P2 实施依据）**：`docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md`（11 个一级导航、二级页面、依赖 API、领域、数据来源、权限、状态、计划阶段及旧→新映射）。**新开发/重构只以该文档为目标。**
  - **本文档（As-Is，现状归档）**：记录 P1 时点前端代码曾运行的旧“五工作区 + 观察方” IA、旧专业页面细节与预览边界；**2026-12-26 P2 已完成重构，本文档自 P2 起仅作旧 IA 历史归档，不再代表当前运行界面。**
- 代码实测基线（2026-12-26，P0 证据 `docs/status/evidence/local_ai_p0_frontend_inventory.json`）：**68 条路由 / 61 个页面 / 62 个导航项（12 个 preview）/ 200 条 `apiRequest` 全部匹配后端**。P1 **不修改**任何前端代码/路由/导航/页面，以下均为现状（不是 P1 已交付的新界面）。
- **P2 实施后现状（2026-12-26，当前生效）**：`TASK-LOCAL-AI-P2-001` 已落地 **12 个一级导航 / 121 个二级导航 / 170 条页面能力 / 64 条旧路由重定向 + 1 条原位保留（覆盖 P0 全部 65 个旧受保护路由）**；旧 61 个页面文件全部保留，专业研究旧模块归入 `09 专业研究能力` 的 9 个研究分类。当前 IA 口径见 `docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` §7、`docs/status/LOCAL_AI_P2_ROUTE_INVENTORY.md`、`docs/status/LOCAL_AI_P2_PAGE_INVENTORY.md`、`docs/status/LOCAL_AI_P2_MIGRATION_REPORT.md` 与 `docs/status/evidence/local_ai_p2_frontend_audit.json`；下文旧“08 专业研究能力”等 P1 11 导航编号仅为历史归档。

---

## 1. 现状：五个工作区 + 观察方（P2 前仍在运行）

| 编号 | 现状工作区 | 路由前缀 | 现状定位 | 目标归属（P2 按目标 IA 归位） | 状态 |
|---|---|---|---|---|---|
| 01 | 开发与运维控制中心 | `/control/*`、`/dashboard`、`/projects`、`/tasks`、`/evidence`、`/reports`、`/developer-center`、`/platform` 等 | 平台/项目管理/工具/证据/审计/观测 | 拆分至 01 总览、09 执行与实验环境、11 系统管理中心；授权与策略/攻防模式归 08 专业研究能力 | `REAL_IMPLEMENTED` / `PARTIAL`（设置页无后端调用，`SettingsPage` 仅占位） |
| 02 | 红方测试工作区 | `/redteam/*`、`/app-factory/*` | 红队测试任务、信息获取、测试载体、活动记录 | 08 专业研究能力（不删除旧路由） | `PARTIAL`（多项真实 + 预览/未构建项） |
| 03 | 蓝方工作区 | `/blueteam/*`、`/defense-intelligence` | 资产/日志/监控/告警/事件/规则/响应/验证 8 区域 | 08 专业研究能力 | `PREVIEW`（0 蓝方业务表/0 专用写接口；全部窗口层） |
| 04 | 工具调用中心 | `/tools`、`/capabilities`、`/egress` | 工具目录、能力目录、出口与证书 | 05 工具与能力中心（工具/能力）+ 08 专业研究能力（出口与证书） | 工具/能力页 `REAL_IMPLEMENTED`/`PARTIAL`；出口归 08 |
| 05 | 远程靶场 | `/range/*` | 目标/检查/授权/配置/任务/成果/证据/报告/执行节点 | 08 专业研究能力 | `PARTIAL`（部分为窗口/未实现执行节点） |
| — | 观察方（只读视角） | `/observer` | 跨工作区只读五页签；后端只读中间件强制 | 保持只读视角（目标 IA 列于 08 辅助只读） | `REAL_IMPLEMENTED` |

**当前四种身份**（现状，与 `backend/platform/catalog.py` 声明一致，`frontend/src/config/identities.ts` 映射；P1 未改）：

| 身份 | 当前默认首页 | 当前可见工作区 | 写权限 |
|---|---|---|---|
| 超级管理员 `superadmin` | `/control/overview` | 全部 + 观察方 | 是 |
| 红方 `redteam` | `/redteam/overview` | 02 / 04 / 05 | 是（按权限/项目） |
| 蓝方 `blueteam` | `/blueteam` | 03 / 04 / 05 | 是（按权限/项目；蓝方页面仍为 preview） |
| 观察方 `observer` | `/observer` | 全部 + 观察方 | 否（后端 `observer_read_only_guard` 强制只读） |

> 身份视图只是界面展示；真正权限边界由后端 `AuthzContext`/观察方只读中间件控制（前端隐藏菜单不构成安全边界）。目标 IA 的 6 主体/4 作用域/8 类 AI 资源权限见 `LOCAL_AI_PERMISSION_MATRIX.md`。

---

## 2. 现状导航结构（P1 未改；P2 按目标 IA 重构）

`frontend/src/config/navigation.tsx` 是现状唯一导航配置；分组 key 带 `sub:` 前缀。旧五区共 62 项（12 preview），旧页面全部保留（P1 不删）。

### 2.1 01 开发与运维控制中心（现状）

- 二级分组与页面：A 全局总览（控制中心总览 `/control/overview`、系统总览 `/dashboard`）；B 项目与资源（项目管理、测试环境）；C 用户与权限（账号与权限）；D 授权与策略（授权与策略、攻防模式）；E 任务与事件（全局任务）；F 审计与成果（统一证据中心、测试报告）；G 系统开发与运维（开发管理中心、平台结构总览、统一 API 表、系统设置）。
- `/platform`（平台有哪些模块）与 `/developer-center`（接口/调用/模块实际状态）不是重复页面。
- 注意：`SettingsPage` 当前无后端调用（本地模型占位 disabled），P2 不得继续把它当“系统设置可用”；`SettingsPage` 状态应为 `PLANNED`/占位，待 P3/P4 接入真实配置或如实标注。

### 2.2 02 红方测试工作区（现状）

- A 总览：红方总览 `/redteam/overview`。
- B 情报与信息获取：信息获取能力、跨平台软件档案 `/redteam/software-library`（3 平台均“未构建”）。
- C 对象与设备：目标分析、设备测试中心 `/redteam`（同意优先：设备登记 → 逐项授权 photo/contact/file → 合成样本任务 → Windows 代理领取回传 → 证据 sha256 落库；不提供远程命令执行/文件投递/屏幕采集，不采真实照片/联系人）。
- D 活动与手段：攻防场景、网页采集 `/crawler`、图片相似与名称匹配 `/content-match`、链接安全模拟、漏洞分析 `/vulnerability-analysis`（仅界面无后端）、优化建议、区块链分析 `/blockchain`（仅界面无后端）。
- E 测试载体中心：载体生成中心 `/app-factory`、HTML 载体预览、载体记录、测试会话（4 页 `PREVIEW`）。
- F 活动与成果：红方活动台账。
- 红方不重新管理工具与能力，只从 04 已登记工具/能力中选择（现状原则，P2 后继续遵守统一工具/能力中心）。

### 2.3 03 蓝方工作区（现状 8 区域，全部 `PREVIEW` 窗口）

总览 `/blueteam` · 防御资产 `/blueteam/assets` · 数据源与日志 `/blueteam/logs` · 实时监控 `/blueteam/monitor` · 告警中心 `/blueteam/alerts` · 安全事件 `/blueteam/incidents` · 检测规则 `/blueteam/rules` · 响应处置 `/blueteam/response` · 防御验证 `/blueteam/verification` · 红蓝对照 `/blueteam/correlation`。

- 现状：0 张蓝方业务表、0 专用写接口、0 行数据；页面统计位 `—`、结论“不可判定”，顶部 `PreviewOnlyBanner`，导航角标“仅界面预览”。`/blueteam/logs` 复用已有“数据源”区域，不另建 `/blueteam/sources`。
- 纪律：没有表就写 0 条/表未建；不得出现伪造日志/告警；红方结果不能代替蓝方结论；蓝方无数据时禁止“已检测”（有测试守护）。

### 2.4 04 工具调用中心（现状）

工具目录 `/tools` · 能力中心 `/capabilities` · 出口与证书 `/egress`。工具目录/能力目录当前真实对接后端（工具台账/生命周期/执行记录、旧攻方能力目录）；出口与证书属旧专业能力（P2 后归 08）；统一能力档案（P7）在 P1 仅有设计合同。

### 2.5 05 远程靶场（现状）

总览 · 目标管理（列表/新增/详情）· 连接检查 · 授权范围 · 测试配置 · 执行监控 · 测试成果 · 证据与缓存 · 独立报告 · 执行节点。

- 四阶段检查（DNS/TCP/TLS/HTTP）→ 授权范围（`AUTO_APPROVE`/`MANUAL_REVIEW`/`NO_SCOPE`）→ 测试配置 → 成果/证据/报告/节点；部分页面/执行节点仍为窗口（`PARTIAL`）。
- 与全局页面共享数据只做筛选视图：`/tasks` vs `/range/tasks`、`/evidence` vs `/range/evidence`、`/reports` vs `/range/reports`。

### 2.6 观察方（现状）

`/observer` 五个页签：全局总览（自然语言摘要 + 计数，句子由 `/range/observer-summary` 生成，前端不写死数字）、红方与信息获取、蓝方（空态 + 不可判定）、红蓝关联、证据与报告。蓝方无数据时只允许“不可判定”，页面禁止出现“已检测”（有测试守护）。

---

## 3. 页面状态口径（现状/目标统一）

| 状态 | 含义 | 页面表现要求 |
|---|---|---|
| `REAL_IMPLEMENTED` | 有真实表/接口/后端逻辑/数据，前端真实绑定 | 展示真实数据，标 `Real · /api/v1/...`；禁止硬编码假数据 |
| `PARTIAL` | 部分真实，有明确缺口 | 展示真实已有部分；缺口明确可见 |
| `INTERFACE_ONLY` | 只有页面/目录声明，无真实后端业务对象 | 明确“仅界面/未接入”；统计位 `—`；禁用误导性执行按钮 |
| `PREVIEW` | 预览/窗口层（无数据源/无后端执行） | 顶部 `PreviewOnlyBanner` + 导航“仅界面预览”角标；不生成真实文件/链接；不伪造数据 |
| `PLANNED` | 只有规划，无页面/无接口 | 不得创建假页面/假数据；P2 占位必须标明 `PLANNED` |
| `UNAVAILABLE` | 环境不满足/未验证/被阻塞 | 明确显示不可用原因，不得用 mock 替代 |

现状组件（`frontend/src/components/`）：`PageHeader`、`PanelCard`、`StatCard`、`StatusTag`、`DataSourceTag`、`InterpretationPanel`、`KvGrid`、`RangeBits`、`PreviewOnlyBanner`、`FieldMatrix`、`InfoCategoryTree`、`ArtifactCard`、`ConsentPreview`、`SessionTimeline`；P2 继续复用统一组件，不各写一套。

---

## 4. 旧专业页面细节（现状事实，P2 归入 08 保留）

### 4.1 红方信息获取中心（12 类 I01–I12）

结构：信息类别目录（左树）+ 类别详情（右区）+ 平台档案（I09）+ 结果位（当前 0 条）。

| 编号 | 类别 | 详情字段位 |
|---|---|---|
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

九态口径（能力 4 + 结果 5）见 `docs/api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md` 第 2.1 节；字段位合计由接口实时返回（当前 77），文档不写死。高敏规则：I01/I02/I03/I04 只允许 `SAMPLE`（合成样本）或 `REDACTED`（脱敏），凭据类只记字段名与掩码。跨平台软件文件库（I09 子区域）：Android（APK/AAB）、iOS（IPA）、Windows（EXE/DLL/MSI/MSIX）共用一套档案卡片与详情字段，当前三平台均为“未构建”，下载按钮禁用。

### 4.2 测试载体生成中心（`/app-factory`，现状 `PREVIEW`）

保留原路由不断裂；页面由占位页升级为五步向导，**不生成真实文件或链接**：1 选择测试目标（项目/靶场目标/设备/有效期，真实数据）→ 2 选择载体类型（HTML/Android/iOS/Windows，结构）→ 3 选择信息类别（复用 12 类，真实目录+能力状态）→ 4 匹配红方能力（真实目录）→ 5 生成预览（11 字段全为结构，按钮禁用）。子页面：`/app-factory/preview/html`、`/records`、`/sessions`；四组状态（载体/链接/授权/测试会话）永不合并。P1 不改变该定位。

### 4.3 蓝方 8 区域（现状 `PREVIEW`）

每个区域固定四段：统计位（全部 `—`）→ 未来字段矩阵（7–11 列）→ 页面区块（3 个）→ 数据来源与缺口；无业务表。

### 4.4 远程靶场与观察方

见 §2.5/§2.6；观察方只读由后端强制，不因前端隐藏菜单而改变。

---

## 5. 前端现状目录与实施历史（保留为 As-Is）

现状 `frontend/src/` 目录：`components/`、`config/`、`contexts/`、`layouts/`、`pages/`、`router/`、`services/`、`test/`、`types/`、`utils/`（旧文档“最终目标目录”中的 `app/`、`workspaces/`、`observer/`、`shared/` 物理迁移尚未执行；P1 不改目录）。

旧路线 FRONT 阶段（历史记录，非 P1 新成果）：FRONT-01 盘点已完成；FRONT-02 五工作区导航重构 + 观察方独立 + 四身份视图已完成；FRONT-03 信息获取中心界面层已完成；FRONT-04 测试载体中心预览已完成；FRONT-05 蓝方 8 区域窗口层已完成；FRONT-06 靶场导航分组已完成；FRONT-07 观察方全局视图已完成；FRONT-08 统一组件已完成；FRONT-09 验收与文档同步（旧阶段历史）；FRONT-10 API 文档体系初版（随接口变更维护）。

**P2 前端重构（目标 IA）原则**：按 `docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` 的 11 个一级导航与旧→新映射执行；旧路由保留/兼容重定向；不删除旧页面/旧测试；未实现项如实标 `PLANNED`/`PREVIEW`/`UNAVAILABLE`；页面状态来自真实 API；禁止硬编码假数字；不把 preview 包装成 READY。P2 前本文件与代码保持现状一致。

---

## 6. 文档关系

| 文档 | 用途 |
|---|---|
| `docs/architecture/LOCAL_AI_FRONTEND_INFORMATION_ARCHITECTURE.md` | **目标 IA（To-Be，11 导航）与旧→新映射，P2 实施依据** |
| 本文档 | 现状（As-Is）旧五工作区 + 观察方 IA、旧专业页面细节与预览边界；P2 后改为现状归档说明 |
| `docs/status/CURRENT_PROJECT_STATE.md` | 当前状态唯一事实来源 |
| `docs/architecture/LOCAL_AI_PERMISSION_MATRIX.md` | 权限与角色边界 |
| `docs/api/01–07` | 现有 API 文档体系（部分数字为旧快照，待 P2 后重生成） |

（完）