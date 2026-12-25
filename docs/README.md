# 文档目录索引

本目录存放 MyRemote-Admin-1.0 的全部项目文档。仓库根目录只保留入口 `README.md` 与代码、配置目录。

> 归档说明（2026-12-24）：以下文档原散落在仓库根目录，本次按类别归入 `docs/` 子目录，**文件名保持不变**。归档前的原件备份：`D:\D\docs-root-backup-20261224.zip`。

## 目录结构

```text
docs/
├── README.md               本文档（索引）
├── status/                 当前状态、验收、审计、差距（"现在到哪了"）
├── planning/               路线、能力定义、部署核心（"接下来做什么"）
├── architecture/           架构、数据库、项目描述（"系统是什么"）
├── reports/phases/         历史阶段报告（只读存档）
└── acceptance/             验收截图
```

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

## 阅读顺序建议

1. 新接手：`../README.md` → `status/CURRENT_PROJECT_STATE.md` → `planning/NEXT_DEVELOPMENT_ROADMAP.md`
2. 判完成度：`status/FEATURE_ACCEPTANCE_MATRIX.md`（唯一数据源）+ `status/DEVELOPMENT_GAP_ANALYSIS.md` + `status/FINAL_DECLARATION_COMPLIANCE.md`（对最终声明的逐条判定）
3. 改数据结构：`architecture/DATABASE_SCHEMA.md` §4 迁移手册与 §5 变更纪律
4. 查历史：`reports/phases/`，注意其结论可能已过期
