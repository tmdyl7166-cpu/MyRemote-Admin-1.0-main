# 文档目录索引

本目录存放 MyRemote-Admin-1.0 的全部项目文档。仓库根目录只保留入口 `README.md` 与代码、配置目录。

> 归档说明（2026-12-24）：以下文档原散落在仓库根目录，本次按类别归入 `docs/` 子目录，**文件名保持不变**。归档前的原件备份：`D:\D\docs-root-backup-20261224.zip`。

## 目录结构

```text
docs/
├── README.md               本文档（索引）
├── frontend/               前端信息架构（唯一正式说明）
├── api/                    API 架构 / 目录 / 页面映射 / 数据模型 / 时序 / 差距 / 验收（01–07）
├── status/                 当前状态、验收、审计、差距（"现在到哪了"；含 `status/evidence/` 机器可读证据）
├── planning/               路线、能力定义、部署核心（"接下来做什么"）
├── architecture/           架构、数据库、项目描述（"系统是什么"）
├── reports/phases/         历史阶段报告（只读存档）
└── acceptance/             验收截图
```

## frontend/ — 前端信息架构

| 文档 | 用途 | 维护要求 |
|---|---|---|
| `FRONTEND_INFORMATION_ARCHITECTURE.md` | **前端页面层级 / 导航归属 / 页面状态 / 预览边界唯一权威文档**：五个工作区 + 观察方、四身份视图、12 类信息、测试载体中心、蓝方 8 区域、靶场分组、公共组件、目录与 FRONT-01–10 阶段 | 页面层级或归属变化时更新；禁止再新建第二份"最终前端规划" |

> 归档说明（2026-12-25）：原仓库根目录的 `项目前端界面描述完整说明`、`红方实时内容呈现系统md`、`项目最终效果全说明.md` 已收敛到上述文档，原件移入 `_archive/frontend-legacy-20261225/`（只读）。仓库根目录现在只保留 `README.md`。

## api/ — 接口文档体系

| 文档 | 用途 | 维护方式 |
|---|---|---|
| `api/01_API_ARCHITECTURE.md` | 分层、模块前缀、认证与权限闸门、观测体系 | 手写 |
| `api/02_API_INTERFACE_CATALOG.md` | 168 个已注册操作 / 142 路径完整目录 | **脚本生成，禁止手改** |
| `api/03_PAGE_API_MAPPING.md` | 页面 ↔ 接口映射与一致性核对 | **脚本生成，禁止手改** |
| `api/04_DATA_MODEL_AND_FIELD_DICTIONARY.md` | 44 张表、核心对象、状态枚举、12 类信息字段 | 迁移时更新 |
| `api/05_BUSINESS_FLOWS_AND_SEQUENCES.md` | 项目/任务/设备/载体/红蓝关联的时序 | 流程变更时更新 |
| `api/06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | 状态分级、预留接口登记、已知缺陷 GAP-01～06 | 每批次更新 |
| `api/07_API_ACCEPTANCE_AND_INTEGRATION.md` | 可复跑验收命令、权限矩阵、联调顺序 | 验收口径变更时更新 |
| `api/api_inventory_snapshot.json` | 生成 02/03 的原始快照 | 脚本覆盖 |

## status/ — 状态与验收

| 文档 | 用途 | 维护要求 |
|---|---|---|
| `CURRENT_PROJECT_STATE.md` | 当前状态唯一事实来源：可运行性、已实现能力、路由/表/测试基线、阻塞项 | 每批次更新 |
| `FINAL_DECLARATION_COMPLIANCE.md` | **项目分析 vs 最终落地声明对照**：九条定位逐条判定、A1–A11 状态、端到端十步实测、风险与解锁顺序 | 阶段验收或定位变化时更新 |
| `FEATURE_ACCEPTANCE_MATRIX.md` | 功能验收矩阵，完成度唯一数据源（监控与差距分析都依赖它） | 每批次更新；`development-monitor` 直接解析此文件 |
| `DEVELOPMENT_GAP_ANALYSIS.md` | 目标 vs 实际差距分析，含十条完成标准复核 | 每批次追加 |
| `DEVELOPER_CENTER_IMPLEMENTATION.md` | **开发与运维功能控制中心唯一实施进度文档**：P0 全仓审计（143 端点/119 路径/38 表/27 页面/68 调用）、12 中心架构基线、新增表提案、调用网关契约、P0–P12 阶段状态与验收口径 | 每个阶段都在此追加/更新，禁止另起进度文档 |
| `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` | **四身份平台结构 / 控制中心内部架构 / 红方活动台账 / 预先授权自动批准 / 远程靶场（RANGE-01～03）/ 红方信息获取能力**唯一进度文档：59 模块目录、七维台账口径、六态、R1–R7 策略、靶场目标与连通检查口径、12 类信息能力与九态口径、真机数字与未做项 | 本轮相关能力只在此追加 |
| `DEV_INFRA_AUDIT.md` | 开发基础设施审计、工具与监控能力清单、测试基线 | 基线变化时更新 |
| `FULL_REPOSITORY_AUDIT.md` | 全仓库审计快照：目录、代码规模、路由、数据层、缺陷清单 | 大版本或结构大变时更新 |
| `LOCAL_AI_P0_REPOSITORY_AUDIT.md` | **LOCAL_AI P0 全仓只读审计**（任务 `TASK-LOCAL-AI-P0-001`）：后端 244 操作/206 路径、前端 68 路由/61 页面/200 调用、DB 迁移链 0001→0035 与 69 表 vs 67 ORM、真实 HTTP 探测、仓库卫生/凭据风险、只读保证与已知限制 | 只读审计基线；P1 起以新证据更新，不沿用旧数字 |
| `LOCAL_AI_P0_MODULE_INVENTORY.md` | **LOCAL_AI P0 能力盘点（41 项）**：每项按 REAL_IMPLEMENTED / INTERFACE_ONLY / PARTIAL / MOCK / UNUSED / BROKEN / NOT_EXIST 分类并附代码/接口/表/测试证据 | 每阶段能力变化时更新并重跑校验 |
| `LOCAL_AI_P0_MIGRATION_MATRIX.md` | **LOCAL_AI P0 新旧模块映射（36 项）**：KEEP/EXTEND/MIGRATE/MERGE/RETIRE/ISOLATE 六类 + 5 项 NEW 新建能力，含目标平台区域、阶段与受影响文件/表 | 模块迁移或退役决策变化时更新 |
| `LOCAL_AI_P0_GAP_LIST.md` | **LOCAL_AI P0 缺口清单（20 项）**：P0 6 / P1 10 / P2 4，按 P1–P12 阶段映射，含证据、影响与建议 | 每个阶段闭合缺口时更新状态 |
| `LOCAL_AI_P0_ACCEPTANCE.md` | **LOCAL_AI P0 验收报告**：验收标准逐条核对、交付物清单、证据清单、复跑命令、状态分级与待确认事项 | P0 验收基线；确认后才进入 P1 |
| `status/evidence/local_ai_p0_*.json` | P0 机器可读证据（10 个）：后端/前端/数据库/卫生/代码规模/HTTP 探测/能力盘点/迁移矩阵/缺口/汇总；由 `scripts/audit/local_ai_p0_*.py` 可重复生成 | 脚本覆盖，不手改 |
| `MILESTONE_PROGRESS.md` | 里程碑跟踪 | 里程碑变化时更新 |
| `VERSION_HISTORY.md` | 版本迭代历史 | 发版时追加 |
| `FINAL_STATE_DOCUMENT.md` | 早期最终状态声明（历史依据） | 只读 |

## planning/ — 路线与定义

| 文档 | 用途 |
|---|---|
| `NEXT_DEVELOPMENT_ROADMAP.md` | **唯一执行基线**：阶段划分、A1–A11 攻方能力映射、批次记录、风险与下一批任务 |
| `攻方最终落地能力说明.md` | 攻方能力体系的产品级定义（能力清单、边界） |
| `项目部署核心.md` | 平台定位、核心功能、扩展性说明 |
| `AI_RED_TEAM_DEPLOYMENT_PLAN.md` | 部署与发布计划（环境、依赖、启动步骤） |
| `ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md` | **攻防模式与工具链设计定稿**：L1/L2/L3 参数差异、切换与执行闸门、防御事件契约、五组工具与安装验证顺序、真机盘点 | 只增不改（变更写新章节） |

## architecture/ — 架构与数据

| 文档 | 用途 |
|---|---|
| `PROJECT_ARCHITECTURE.md` | 系统架构、模块交互、数据流、技术栈 |
| `DATABASE_SCHEMA.md` | 实际表结构与列、迁移手册、变更纪律、结构与代码不一致项 |
| `PROJECT_DESCRIPTION.md` | 项目功能与非功能需求描述 |

## reports/phases/ — 历史阶段报告

`PHASE_1_*` 至 `PHASE_2_*` 共 9 份，记录各阶段实施与测试过程。**属存档，不作为当前状态依据**；其中的数字（如路由数、测试通过数）已被 `status/` 下文档取代。

## acceptance/ — 验收截图

| 文件 | 内容 |
|---|---|
| `admin-console-20261224.png` | 管理员控制台聚合面板（dev-admin 真实登录） |
| `observer-readonly-20261224.png` | 观察者只读界面（dev-observer 真实登录） |
| `reports-center-20261224.png` | 报告中心列表 + 报告详情完整性自检 |
| `environment-recognition-20261224.png` | 环境识别抽屉（依赖 3/3、目标可达、能力可执行性） |
| `operation-modes-20261224.png` | 攻防模式控制台（L1/L2 可切、L3 blockers、切换历史） |
| `capability-center-tools-20261224.png` | 攻方能力中心「工具台账」页签（32 条工具 + 本机真实安装状态） |
| `target-analysis-20261224.png` | 目标分析与执行页「第二步：系统给出的方案」（能做什么 / 能拿到什么 / 现在能跑吗） |
| `target-analysis-run-20261224.png` | 同一页面「第三步：执行结果」`RUN-8692F70617`（3/3 步、结果指纹、逐步证据） |
| `egress-profiles-20261224.png` | 攻击方出口与证书页（当前出口 127.0.0.1 / 代理 8899 测试通过 / 配置列表 2 条 / 豁免记录说明） |
| `content-match-keyword-20261224.png` | 图片相似 / 名称匹配页：名称「ACME」在本机 8031 真实抓取 2 页命中 4 处 + 第四步自然语言解读（`CJ-1F4016518F`） |
| `content-match-image-20261224.png` | 同一页面图片模式结果 `CJ-93318F4CAB`：3 图比对、`base.png` 100.00% / `near.png` 92.59%，含来源 URL 与解读 |
| `crawler-run-20261224.png` | 爬虫采集页四步实测：`CR-0901DE7221` 抓 3 页 / 3 图 / 4 链接 / 「ACME」命中 7 处，robots 拦下 `/private`，下方为自然语言解读与历史采集（含 1 条如实 ERROR） |
| `login-brand-promo-20261224.png` | 登录页左侧品牌区底部开发者广告位（口号「夜深孤人罪，灵归万重楼」+ 三类业务 + `t.me/lygg666`） |
| `superadmin-yeling-20261224.png` | 超级管理员「夜灵」（账号 `yeling`）真实登录后的控制台：顶栏展示名、侧栏底部广告位 |
| `readonly-account-20261224.png` | 只读账号「只读访客」（账号 `yeling-view`）登录后：只读横幅、无新建入口、管理员接口 403 |
| `redteam-devices-20261224.png` | 红方设备测试中心 `/redteam`：真机设备 `LD-C0600CBA` 心跳在线、photo/contact 两范围、客户端下载（iOS/Android 如实标注未构建）、事件流 13 条 |
| `access-control-20261224.png` | 访问控制页 `/access-control`：5 组平台限制（只读维护 / 要求在线 / 排队上限 / 爬虫页数 / 密码长度）+ 账号表（含普通测试用户） |
| `operator-account-20261224.png` | 普通用户 `yeling-user`（operator + `permissions=["redteam"]`）登录后可见设备登记与台账 |
| `readonly-no-permission-20261224.png` | 只读账号打开 `/access-control`：显示「当前账号没有权限」，与 operator 形成能力对比 |
| `control-overview-20261225.png` | 01 开发与运维控制中心总览（登录后默认落地页 `/control/overview`） |
| `redteam-overview-20261225.png` | 02 红方工作台总览 |
| `redteam-info-directory-20261225.png` | 信息获取能力总览：12 类 / **77 字段位** / 九态表 |
| `info-capability-application-20261225.png` | I09 应用信息详情：10 字段位 + 三平台档案（Android/iOS/Windows 均「未构建」） |
| `redteam-software-library-20261225.png` | 跨平台软件档案页（APK/AAB、IPA、EXE/DLL/MSI/MSIX 共用一套档案） |
| `carrier-center-wizard-20261225.png` | 测试载体生成中心五步向导（第 1 步，项目/靶场为真实数据，靶场目标 UNREACHABLE） |
| `carrier-html-preview-20261225.png` | HTML 载体预览：12 类授权项 + 六态授权口径 + 逐项授权结果 |
| `carrier-records-20261225.png` | 载体记录：14 字段 / 四组状态（不合并成单一状态） |
| `carrier-sessions-20261225.png` | 测试会话监控五环节（无数据一律「未回传」） |
| `blueteam-alerts-20261225.png` | 03 蓝方告警中心窗口（统计位「—」，业务表未建） |
| `blueteam-verification-20261225.png` | 蓝方防御验证报告（接入真实台账总数，结论「不可判定」） |
| `observer-five-tabs-20261225.png` | 观察方工作台五页签总览（跨工作区只读） |
| `observer-blue-tab-20261225.png` | 观察方「蓝方」页签：无任何可观察数据 + 不可判定 |
| `observer-correlation-tab-20261225.png` | 观察方「红蓝关联」页签：缺蓝方数据时结论一律不可判定 |

## 阅读顺序建议

1. 新接手：`../README.md` → `status/CURRENT_PROJECT_STATE.md` → `planning/NEXT_DEVELOPMENT_ROADMAP.md`
2. 判完成度：`status/FEATURE_ACCEPTANCE_MATRIX.md`（唯一数据源）+ `status/DEVELOPMENT_GAP_ANALYSIS.md` + `status/FINAL_DECLARATION_COMPLIANCE.md`（对最终声明的逐条判定）
3. 改数据结构：`architecture/DATABASE_SCHEMA.md` §4 迁移手册与 §5 变更纪律
4. 查历史：`reports/phases/`，注意其结论可能已过期
