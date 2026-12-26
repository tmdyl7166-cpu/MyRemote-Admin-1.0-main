# 夜灵 AI 全球攻防 实施路线（v4.4 · 管理员控制型平台 · S1–S21 + 攻方能力 A1–A11）

> 版本：v4.6（2026-12-25，第十三批次：开发管理中心 P1 第二轮/八批次对齐——`0021` 增量补列、受控重扫与请求匹配索引、`actor_type`/`route_class`/`source_ip`、模块统计，150 方法级 / 126 唯一路径，真机验收 30 checks PASS）。
> 版本：v4.5（2026-12-25，第十一批次：开发管理中心 P1 落地——`0020` 三表、启动快照注册、请求观测、管理审计、5 条只读接口、`/developer-center` 页面）。
> 版本：v4.3（2026-12-24，第九批次：红方设备测试中心 + 平台限制中心 + 普通用户 + 两条侦察探针）。
> 第九批次变更（0018 + 0019）：`0018_redteam_lab` 建 `lab_devices` / `lab_consents` / `lab_tasks` / `lab_events` / `platform_limits` 与 `users.permissions`；`/redteam` 15 条路由 + `/redteam` 页面（同意优先：设备登记 → 逐项授予 photo/contact/file → 下发合成样本任务 → 设备代理领取回传 → 证据 sha256），Windows 真实代理 `clients/windows/agent.py` 真机两轮 DONE；超级管理员限制中心 `GET/PATCH /admin/limits`、`POST /admin/limits/reset`、`GET /admin/permissions` 与 operator 模块权限（`redteam`/`crawler`/`analysis`/`content_match`）；真机普通用户 `yeling-user`；`0019` 追加 `web.cookie_attributes`、`web.redirect_behavior` 两条只读探针（available 10 / planned 7）；`/access-control` 页。矩阵 **59 项 / 47.6%**（31 达成 / 8 部分 / 20 未开始，0 告警；设备中心与限制中心为平台级，记基线段）。
> 版本：v4.2（2026-12-24，第八批次：多账号 + 展示名 + 开发者广告位）。
> 第八批次变更（0017）：`users.display_name` 与 `GET/POST /admin/users`、`PATCH /admin/users/{username}`（仅超级管理员）；真机建超级管理员「夜灵」（`yeling`）与只读「只读访客」（`yeling-view`），只读账号写与账号接口一律 403；登录页与侧栏底部统一渲染开发者广告位（口号「夜深孤人罪，灵归万重楼」+ 三类业务 + `t.me/lygg666`），侧栏菜单独立滚动、广告位固定底部；矩阵 **59 项 / 47.6%**（31 达成 / 8 部分 / 20 未开始，0 告警）。
> 版本：v4.1（2026-12-24，第七批次：爬虫采集独立目录 + 采集任务页 + 真机验收）。
> 第七批次变更（0016）：`backend/services/crawler/` 四层目录（policy / fetch / extract / engine）承载同源 BFS 真实抓取与 robots 逐条判定；`crawl_runs` 表与 `/crawler/*` 6 个接口；前端新增 `/crawler` 页与导航「爬虫采集」，执行页只展示自然语言功能与可获取结果 + 四段解读；robots 网络不可达改为保守禁止、历史表列宽挤压已修。矩阵 **59 项 / 47.6%**（31 达成 / 8 部分 / 20 未开始）。
> 版本：v4.0（2026-12-24，第六批次：攻方出口与证书 + 图片/名称匹配 + 结果自然语言解读）。
> 第六批次变更（0015）：`egress_profiles`（代理 / 代理池 IP API / 客户端证书 / 入口 IP 查询 + 真实连通测试，代理模式强制登记"IP 固定校验豁免"）、`content_jobs` + `content_matches`（上传图相似度或输入名称 → 指定域名/地区 → 真实抓取比对 → 命中留痕）、`services/interpret.py` 把 `analysis_runs` 与内容任务的结果翻译成"拿到了什么 / 能做什么 / 做不到什么 / 下一步"；前端新增 `/egress`、`/content-match` 两页。矩阵 **58 项 / 47.1%**（30 达成 / 8 部分 / 20 未开始）。
> 版本：v4.0（2026-12-24，第五批次：攻方工具台账 + 只读侦察探针 + 手动输入→方案→执行）。
> 第五批次变更（0014）：`attack_tools` 32 条台账与本机真实探测、5 条只读探针（DNS/TLS/安全头/策略文件/端口面）、`analysis_runs` 手动输入→方案分析→执行→结果留痕，前端新增 `/target-analysis` 并把能力中心改为自然语言列 + 「工具台账」页签。矩阵 **55 项 / 45.3%**（27 达成 / 8 部分 / 20 未开始）。
> 版本：v4.0（2026-12-24，第四批次：攻方能力统一接口 + 工具接入中心）。
> v4.0 变更：并入管理员提出的**攻方能力体系 A1–A11**（统一能力接口 → 环境连接识别 → 工具接入 → 网络域名 → 数据采集 → 恶意软件行为模拟 → 移动 → 公开威胁库 → 攻击链编排 → 防御联动证据 → 全系统验收），并按"先统一接口、后加工具"的顺序重排；A1 与 A3 第一层已落地。
> v3.0 变更：产品定位改为"管理员完全控制 + 观察用户只读"的单管理员平台；**取消安装部署阶段**（不出通用 EXE、不做多租户 SaaS、不做面向第三方的部署向导）；路线重排为 S1–S20。
> 依据：`CURRENT_PROJECT_STATE.md`、`FULL_REPOSITORY_AUDIT.md`、`DATABASE_SCHEMA.md`、`DEVELOPMENT_GAP_ANALYSIS.md`、`DEV_INFRA_AUDIT.md`、`FEATURE_ACCEPTANCE_MATRIX.md`。

**边界（贯穿全路线）**：只建设可观察、可验证、使用合成数据的攻方模拟与防御验证；不实现对第三方设备的隐蔽入侵、静默感染、窃取真实照片/联系人/银行资料/身份验证器、绕过风控的未授权采集、隐蔽持久控制。

---

## 0. 五条不可动摇的原则

1. **开发期 AI 不属于产品**：Windows 本地编程 AI 只是开发工具；Phase/阶段 S20 之后才允许产品内部 AI（S20 前的任何 AI 分析能力都不得提前）。
2. **Phase 0 开发监控与产品完全分离**：`development-monitor/` 是开发期工具，不进 `backend/`、`frontend/`、产品数据库与交付产物。
3. **秘密与业务数据分离**：管理员可管全部业务数据；密码 / 私钥 / Token 只以"引用"形式登记（凭据管理器目标名、环境变量名、文件路径），任何接口不接收、不回显秘密，观察用户看不到引用原文。
4. **安全测试只发生在明确授权的隔离环境**：隔离靶场、模拟事件、合成数据、防御验证；不开发真实凭据窃取、隐蔽持久化、规避防御的能力。连接测试只允许环境内已登记目标，不做任意扫描。
5. **完成 = 十条标准同时成立**：页面 + 接口 + 存储 + 业务逻辑 + 工具调用 + 日志与异常 + 自动测试 + 测试报告 + 人工验收 + 文档同步。AI 只能提交完成申请，人工验收由人写入。

---

## 1. 编号核对

### 1.1 仓库既有阶段文件（实测，冻结不改写）

`PHASE_1_READINESS_REPORT.md`、`PHASE_1_UI_IMPLEMENTATION_REPORT.md`、`PHASE_1_2_CORE_EXECUTION_VERIFICATION_REPORT.md`、`PHASE_1_2_1_*`、`PHASE_1_2_2_*`、`PHASE_1_2_3_*`、`PHASE_1_3_FRONTEND_BACKEND_INTEGRATION_REPORT.md`、`PHASE_2_BACKEND_VERIFICATION_REPORT.md`、`PHASE_2_FRONTEND_INTEGRATION_REPORT.md`。

这些是**历史验收报告**，保持原样，不重开、不改写、不复用编号。

### 1.2 v2.0（Phase 0–2.4）→ v3.0（S1–S20）对照

| v3.0 | 名称 | 旧编号 |
|---|---|---|
| S1 | 最新仓库审计 | Phase 0 审计部分 |
| S2 | 数据库与基础问题修复 | Phase 1.4 编码/迁移部分 |
| S3 | 任务队列与 Worker | Phase 1.4 后台执行 |
| S4 | 任务步骤与实时事件 | Phase 1.4 步骤/状态机 |
| S5 | 执行节点与调度 | Phase 1.5（执行节点） |
| S6 | 场景、计划与编排 | Phase 1.5 + 1.6 |
| S7 | 发现项、证据与报告 | Phase 1.5（发现项/报告） |
| S8 | 工具注册与健康检查 | Phase 1.6 |
| S9 | 管理员控制台全面增强 | 新增（原分散在各页） |
| S10 | 环境连接中心 | 新增（Phase 1.7 环境部分） |
| S11 | 攻方能力接入中心 | 新增（Phase 1.8 应用工厂的"工具接入"部分） |
| S12 | 实时监控与配置向导 | 新增（Phase 0 监控是开发期，这里才是产品内） |
| S13 | Web/API/身份测试能力 | Phase 1.7 |
| S14 | Windows/Linux/网络测试能力 | Phase 1.7 |
| S15 | 文件、移动端与链接模拟 | Phase 1.8 |
| S16 | 区块链与钱包安全 | Phase 2.0 |
| S17 | UDA 防御情报集成 | Phase 1.9 |
| S18 | 统计分析与历史回归 | Phase 2.1 |
| S19 | 全系统联动验收 | Phase 2.2 |
| S20 | 持续运行、备份与恢复（**不是打包安装**） | 替代旧 Phase 2.4 |

旧"Phase 2.3 产品内部 AI"改为 **S20 之后的可选扩展**，编号保留说明但不进入主线。

---

## 2. 阶段总表

| 阶段 | 目标 | 主要交付物 | 当前状态 |
|---|---|---|---|
| **S1** | 明确真实基线 | 六份审计/差距文档 + 本路线 | **已完成**（2026-12-24） |
| **S2** | 迁移与基础缺陷可运行 | GBK 编码修复；`0001–0010` 迁移；`test_database.db` 可升级到 head | **已完成**（head `0010_capability_registry`，库中 22 张表） |
| **S3** | 后台执行可靠 | 线程池执行、`/execute-async`（202）、并发 409、启动收敛僵尸任务 | **已完成核心项**，缺"可配置 worker 数 / 队列持久化" |
| **S4** | 任务步骤与实时事件 | `task_steps`、每步 `step_started/step_finished`、`GET /tasks/{ref}/steps` | **已完成** |
| **S5** | 执行节点与调度 | 执行节点登记表、节点能力、任务-节点绑定、在线心跳 | 未开始 |
| **S6** | 场景、计划与编排 | 场景版本、步骤依赖、计划确认、执行预算统一 | 未开始（A9 攻击链编排归此阶段扩展） |
| **S7** | 发现项、证据与报告 | 发现项模型/API、报告生成与导出、证据-发现项-步骤关联 | 未开始 |
| **S8** | 工具标准化 | 工具健康检查、参数 JSON Schema、工具版本、工具详情页 | 部分（A3 已补健康检查与统一 `runnable` 判定） |
| **S9** | 管理员统一控制 | 管理首页真实聚合、全局控制栏、管理员/观察者权限落地 | **进行中**（后端 `role` + 写操作 403 + `/admin/dashboard`；首页与顶栏界面完成；全局控制栏与其余 16 页入口收敛未做） |
| **S10** | 动态环境连接（A2） | 凭据引用中心、环境凭据绑定、TCP 连接测试、环境识别与能力采集、连接历史 | **第一层已落地**（凭据引用 + TCP 可达性）；缺 SSH/Agent 连接器、系统识别、能力采集 |
| **S11** | 攻方能力接入中心（A1/A3） | 统一能力目录与调用结果、工具上传识别、兼容性检查、管理员审批、注册进工具表 | **第一层已落地**（11 条能力目录 + 3 条真实可执行；导入/识别/健康检查/审批/注册）；缺脚本隔离试跑与外部服务登记 |
| **S12** | 产品内实时监控 | 任务追踪调用链、工具接入向导、事件流页面（与开发监控分离） | 未开始 |
| **S13** | 网络与 Web 测试能力（A4） | Web/API/身份 Runner 统一编排；IP/端口/服务/DNS/子域名/技术栈识别 | 部分（3 个 Runner；`web.http_baseline` 已可按能力调用；扫描类仍 `planned`） |
| **S14** | Windows/Linux/网络测试能力 | 网络暴露面、弱配置、访问控制与隔离验证 | 未开始 |
| **S15** | 数据采集与移动端（A5/A6/A7） | 授权爬虫与数据分类（A5）；恶意软件行为模拟（A6）；Android/iOS 专项（A7） | 未开始 |
| **S16** | 区块链与钱包 | 13 个裸 SQL 纳管、ORM、API、钱包 Runner、合成测试链 | 未开始 |
| **S17** | 公开威胁库与防御联动（A8/A10） | 威胁模板库（静态分析/行为模拟/隔离验证三类标注）、防御事件关联、漏洞生命周期 | 未开始（A8 的 `vuln.public_threat_template` 仅登记为 `planned`） |
| **S18** | 统计分析与历史回归 | 多轮对比、趋势、回归基线 | 未开始 |
| **S19** | 全系统联动验收（A11） | 环境→工具→能力→任务→证据→报告全链路真实验收（含异常恢复） | 部分（本轮已验收能力调用与工具接入两条链路） |
| **S20** | 持续运行、备份与恢复（**不是打包安装**） | 进程守护、备份恢复、升级流程、运行监控 | 未开始 |

旧"Phase 2.3 产品内部 AI"改为 **S20 之后的可选扩展**，编号保留说明但不进入主线。

### 2.1 攻方能力体系 A1–A11 → 阶段映射

| A 序号 | 管理员要求的能力 | 落在 | 状态 |
|---|---|---|---|
| A1 | 攻方能力统一接口（注册/调用/状态/结果格式） | S11 | **第一层已落地**（`capability_catalog` + 统一结果 + `POST /capabilities/{key}/invoke`） |
| A2 | 环境连接与识别 | S10 | 第一层（凭据引用 + TCP 可达性）；系统/依赖/能力识别未做 |
| A3 | 工具接入中心（上传→识别→配置→审核→注册→健康检查） | S11 | **第一层已落地**（JSON 导入、静态分析、`adapter_ok` 检查、审批注册） |
| A4 | 网络与域名测试 | S13/S14 | 部分（`web.http_baseline` 真实可用；端口/DNS/子域名为 `planned`） |
| A5 | 数据采集中心 | S15 | 未开始（`data.authorized_crawler` 为 `planned`） |
| A6 | 恶意软件行为模拟 | S15 | 未开始（`malware.behavior_sim` 为 `planned`，仅合成数据） |
| A7 | 移动设备测试 | S15 | 未开始（Android/iOS 两条 `planned`） |
| A8 | 公开威胁模拟库 | S17 | 未开始（`vuln.public_threat_template` 为 `planned`；DarkSword / CVE-2026-86950 仅登记待核实） |
| A9 | 攻击链编排 | S6 | 未开始（`chain.orchestration` 为 `planned`） |
| A10 | 防御联动与证据 | S7/S17 | 未开始 |
| A11 | 全系统集成验收 | S19 | 部分（两条真实链路已过） |

**"planned 不得冒充实装"的机制**：`planned` 条目在调用时固定返回 `status=not_implemented`，不产生 findings / evidence；`available` 条目若找不到对应 runner，会在 `/capabilities/inventory` 的 `misconfigured_available_capabilities` 里被点名（有专测覆盖）。

---

## 3. 本轮已落地（2026-12-24 第二批次，全部有实测）

| 项 | 实现 | 证据 |
|---|---|---|
| 凭据引用中心 | 新表 `credentials` + 迁移 `0008_credentials`；`POST/GET /credentials`、`/rotate`、`/disable`、`/enable`、`/availability` | 8 条专项测试通过；开发库 `migrate verify` → `0008_credentials`，表数 20 |
| 密钥不得入库 | 创建模型 `extra="forbid"`，`password/private_key/token/secret` 直接 422；服务层只存引用、只判断"环境变量是否设置/文件是否存在" | 测试逐一验证 4 个禁用字段均 422 |
| 校验错误不回显 | `main.py` 新增 `RequestValidationError` 处理，丢弃 `input`/`ctx`（默认行为会把误传的密钥原样回显在 422 里，等于泄密渠道） | 测试断言响应体不含提交的秘密字符串 |
| 环境凭据绑定 | `POST/DELETE /environments/{id}/credential`，绑定或解绑都会把环境重置为 `pending_check`、`isolation_verified=false` | 测试断言绑定后验证状态被重置 |
| 真实连接测试 | `POST /environments/{id}/connect-test`：真实 `socket.create_connection`，记录耗时/错误到 `environment_checks`；只允许环境内已登记主机 | 开放端口 passed、关闭端口 failed 且带错误、未登记主机 422 |
| 连接测试诚实标注 | 响应固定 `mode=tcp_reachability`、`credential_used=false` | 明确"能连上"不等于"认证通过"，不做假认证结论 |
| 监控测试采集修复 | `agent/run_tests.py` 改为套件预设（backend→仓库根+backend venv，frontend→npm test:ci，monitor→自身） | 原先把监控自身 47 passed 谎报为 backend；修正后上报 144 passed，cwd/command 正确 |

**新增/修改文件**：`backend/db/models.py`（Credentials + `credential_ref`）、`backend/alembic/versions/0008_credentials.py`、`backend/services/credentials.py`、`backend/api/v1/credentials.py`、`backend/api/v1/environments.py`（绑定 + connect-test）、`backend/main.py`（路由 + 校验错误脱敏 + `/api/v1/status`）、`backend/tests/test_credentials.py`、`backend/tests/test_migrations.py`。

### 3.1 第三批次（同日，角色模型 + 控制台聚合）

| 项 | 实现 | 证据 |
|---|---|---|
| 角色模型 | `users.role`（admin / observer）+ 迁移 `0009_user_role`，历史 `is_superuser=1` 回填 admin | `migrate verify` → `0009_user_role`；库中 `role` 列存在 |
| 观察者只读（全局） | `main.py` 中间件：非管理员的一切写方法（POST/PUT/PATCH/DELETE）在进入业务前 403，仅放行登录与改密 | 测试：观察者建项目/建凭据/建环境全部 403，读接口 200，登录 200 |
| 管理员判定 | `is_admin_user()`：`is_superuser` 或 `role=admin`；`/auth/me`、登录响应新增 `role` | 测试断言 viewer.role=admin / observer |
| 控制台聚合（真实数据） | `GET /admin/dashboard`：项目/环境（按状态+隔离验证）/目标/检查/工具/凭据/任务（统一状态）/证据哈希/最近事件；发现项、报告、防御情报显式 `implemented=false` | 测试：建 1 项目 1 环境 1 目标后计数随之变化；`data_sources` 列出 9 张来源表 |
| 系统概况 | `GET /admin/system`：用户总数、管理员数、观察者数 | 测试通过 |

**新增/修改文件**：`backend/alembic/versions/0009_user_role.py`、`backend/api/v1/admin.py`、`backend/api/v1/auth.py`（role 字段）、`backend/core/security.py`（`is_admin_user` / `get_current_admin_user`）、`backend/main.py`（中间件 + 路由）、`backend/tests/test_admin_permissions.py`。

### 3.2 第三批次收尾（清掉两条"数字不可信"的根因）

| 问题 | 真相 | 修法 | 证据 |
|---|---|---|---|
| `--suite all` 上报后端 156 passed / 1 failed | 唯一失败是 `test_oversized_response_is_not_fully_read` 的墙钟断言（`< 0.5s`），同一逻辑在负载下实测 1.6s→9s 抖动 | 删掉秒数断言，改为"异常类型必须是 `RunnerLimitExceeded`（若真去读 10MB 响应体会先撞 3s 超时抛 `httpx.ReadTimeout`）+ 连接已关闭 + 文案含'响应大小'" | `pytest backend\tests\test_phase_1_2_3_budget.py -q` → 20 passed / 20.56s |
| 前端上报 4 passed（实际 15） | `parse_output("frontend")` 没命中 vitest 分支，落到 pytest 解析器，把 `Test Files 4 passed` 里的 4 当用例数 | `test_collector.py` 增加 `frontend` / `js` 前缀映射到 Vitest 解析器，并补回归用例 | `tests\test_test_collector.py` 9 passed；新用例断言 `parse_output("frontend", …)["passed"] == 15` |

### 3.3 第三批次界面（S9 界面部分，已真实验收）

| 项 | 实现 | 证据 |
|---|---|---|
| 首页消费控制台聚合 | `DashboardPage` 顶部新增"管理员控制台 · 真实聚合"面板：项目/环境/目标/隔离已验证/检查记录/工具/凭据/任务（待审批）/证据 + 环境与任务状态分布 + 数据来源表 + 生成时间 | 浏览器实测：项目 1 / 环境 1 / 工具 3 / 环境 `pending_check × 1` / 9 张来源表；创建项目前后计数 0→1 |
| 响应结构校验 | `parseAdminDashboard()`：缺字段或非对象时报"结构不符"，不把 `undefined` 渲染成 0 | 单测：mock 返回 `[]` 时不崩溃；页面显示"控制台聚合数据加载失败"并可重试 |
| 角色体验层 | `isAdminUser()` 读 `users.role`；顶栏 `管理员` / `观察者只读` 标签；观察者隐藏"新建测试项目"、显示"观察者只读：无创建/执行权限"；`AdminLayout` 观察者横幅 | 浏览器实测：dev-observer 登录后无新建按钮、文案与只读说明正确；dev-admin 正常 |
| 测试 | `pages.test.tsx` +2 条（真实聚合渲染、观察者无入口） | 前端 **17 passed**；`npm run build` 通过（53.28s） |

**新增/修改前端文件**：`services/admin.ts`、`pages/DashboardPage.tsx`、`layouts/AdminLayout.tsx`、`contexts/AuthContext.tsx`、`types/api.ts`（`role` + 聚合类型）、`src/test/pages.test.tsx`。

**本地验收账号**：开发库新增 `dev-admin`（role=admin）与 `dev-observer`（role=observer），仅用于本机验收；密码不入库、不写入文档，需要时按同一脚本重置。

**验收截图**：`docs/acceptance/admin-console-20261224.png`（管理员控制台面板 + 真实计数）、`docs/acceptance/observer-readonly-20261224.png`（观察者只读横幅、无新建入口）。

### 3.4 第四批次（同日，A1 统一能力接口 + A3 工具接入第一层）

| 项 | 实现 | 证据 |
|---|---|---|
| 能力目录 | 新表 `capability_catalog` + 迁移 `0010_capability_registry`，种子 11 条：3 条 `available` 映射真实 runner（`web.http_baseline`→`web_security_runner`、`identity.authz_matrix`→`authz_runner`、`data.integrity_probe`→`data_integrity_runner`），8 条 `planned` 无 runner（端口面/资产枚举/授权爬虫/Android/iOS/恶意行为/公开威胁/攻击链） | 迁移后 `capability_catalog` 11 行；`test_migrations.py` 断言 available 集合与 planned 无 runner |
| 统一调用契约 | `unified_result()` 固定 `status/summary/findings/evidence/metrics/constraints/error/finished_at`；状态取值 `executed / blocked / not_implemented / error / dry_run` | 21 条专项测试逐一断言 |
| 真实可执行能力 | `POST /capabilities/web.http_baseline/invoke`：管理员限定、目标必须已在环境登记、复用 `HttpBudget`（最多 2 次请求、5s 超时、IP 固定校验），返回状态码 + 前 200 字符证据 | 真实调用本机 8020 静态服务 → `executed`，状态码 200，`requests_sent=1`，`elapsed_ms=422` |
| 未实现不冒充 | `planned` 能力调用返回 200 + `status=not_implemented`，`findings/evidence` 为空 | 实测 `network.port_surface` → `not_implemented` |
| 任务绑定能力不直调 | `identity.authz_matrix` / `data.integrity_probe` 直调返回 `blocked`，`constraints.required_path` 指向 `/api/v1/tasks/.../execute` | 测试断言 |
| 网络故障不 500 | 超时/连接拒绝/ DNS 失败统一收敛为 `status=error` + `error` 字段（本轮真实冒烟抓到的 500 缺陷已修） | `test_network_failure_returns_error_result_not_500`：`ConnectError` → `error` 结果 |
| 工具导入（JSON） | `POST /tools/imports`（201）：`content_base64` 或本机 `source_path` 只读读取，上限 256 KiB；按 sha256 幂等；二进制只登记哈希不解析；文件落到 `var/tool_imports/<id>/`，**只存不执行** | 实测导入 91 B Python 脚本 → `IMP-3E2B490D36`，`dependencies=["requests"]`，`capability_tags=["network","web"]` |
| 工具静态识别 | 语言/入口/依赖/风险特征（`subprocess`、`Invoke-Expression`、`os.system` 等）/行数/哈希/能力标签 | 测试断言 `subprocess` 与 `Invoke-Expression` 被标注 |
| 兼容性健康检查 | `POST /tools/imports/{id}/health-check`：只校验注册表中是否存在该 runner + 读取 `HttpBudget.system_response_cap()`，结论 `adapter_ok / no_runner / not_adaptable / adapter_problem`，并明确"不代表脚本已获准执行" | 实测 `web_security_runner` → `adapter_ok`（`response_cap_bytes=65536`）；未知 runner → `no_runner` |
| 管理员审批注册 | `POST /tools/imports/{id}/review`：`approve` 必须已有 `adapter_ok`，否则 422；通过后写入/更新 `test_tools`，带风险特征则 `risk_level=high`；`reject` 只改状态不注册 | 实测审批 → `approved`，注册到 `TOOL-WEB-001`；未过检查审批 → 422 |
| 观察者边界 | 观察者可读 `/capabilities`、`/tools/imports`，调用与导入一律 403 | 实测 dev-observer：GET 200 / invoke 403 / import 403 |
| 路由注册顺序 | `/tools/imports` 必须在 `/tools/{tool_ref}` 之前 include，否则被路径参数抢先匹配 | `app.openapi()["paths"]` 65 条，`/tools/imports` 与 `/tools/imports/{import_id}` 均在列 |
| 前端能力中心 | 新增 `/capabilities` 页：能力目录（available/planned/缺执行器三态）、调用抽屉（环境选择 + 目标 + dry run + 统一结果展示）、工具接入页签（粘贴导入 → 依赖/风险 → 适配检查 → 通过/驳回）；观察者全部写按钮禁用 | 浏览器（dev-admin 真实登录）：盘点 3/8/11、8 分类、1 条导入；真实调用 `web.http_baseline` → `executed`（HTTP 200、`requests_sent=1`、250ms）；导入记录显示 `IMP-3E2B490D36 / 已注册 / 适配通过 / 依赖 requests` |

**新增/修改文件**：`backend/db/models.py`（`CapabilityCatalog`、`ToolImports`）、`backend/alembic/versions/0010_capability_registry.py`、`backend/services/capabilities.py`、`backend/services/tool_intake.py`、`backend/api/v1/capabilities.py`、`backend/api/v1/tool_intake.py`、`backend/main.py`、`backend/tests/test_capability_registry.py`（21 条）、`backend/tests/test_migrations.py`（head → `0010`）。

**测试基线**：`pytest backend\tests -q` → **178 passed / 131.24s**（上批 157 + 本批 21，含网络故障收敛与导入落盘隔离）；前端 `npm run test:ci` → **19 passed / 4 files**；`npm run build` 通过（35.81s）。

**接口字段口径备注**：导入列表/详情返回的主键字段名是 `import_id`，路由参数写作 `{import_ref}`（同一值），前端取值与后续命名收敛需按 `import_id` 对齐。

### 3.9 第九批次（2026-12-24，设备测试中心 + 限制中心 + 普通用户 + 探针扩充）

| 项 | 实现 | 证据 |
|---|---|---|
| 设备登记与令牌 | `lab_devices` + `POST /redteam/devices`：`device_ref=LD-` + 8 hex，`device_token_hash` 只存 sha256，明文一次性返回；`X-Device-Token` 认证，令牌不能当用户 JWT 用 | 真机 `LD-C0600CBA`；用设备令牌调 `POST /projects` → 403 |
| 心跳与在线判定 | `POST /redteam/devices/{ref}/heartbeat` 更新 `last_heartbeat`、置 ONLINE、写 `lab_events`；在线判定 TTL 90s，无心跳为 PENDING 非在线 | 代理 `--once` 后页面显示「29 秒前心跳 / 在线」；离线时下发任务被拒 `device_offline` |
| 逐项授权与撤销 | `POST /redteam/devices/{ref}/consents`（grant/revoke，写 `lab_consents` + 事件 + 历史）、`POST .../consents/revoke-all` | 授予 photo → 任务可下发；授予 contact 后再下发成功；撤销后完成前复查会置 `REJECTED` |
| 任务闸门 | `execution/queue.py` 四道闸门：kind 合法 → 设备在线（受 `redteam.require_online` 限制）→ 范围已授予 → 单设备排队上限（受 `redteam.max_queued_tasks_per_device`） | 离线/未授权/超排队分别返回 409/422 且写事件 |
| 合成样本模块 | `modules/photo_audit.py`、`contact_audit.py`、`file_audit.py` 只生成 `synthetic=true` 的确定性条目（带 watermark/disclaimer），`complete` 接口强制校验，否则 422 | `LT-EEB76811` photo DONE、`LT-910CE133` contact DONE，`evidence.sha256` 前缀 `1aa7d08673457832` |
| 下载中心 | 扫 `clients/<os>/dist/` 退到 `clients/<os>/`；Windows 有真实 `agent.py`，iOS/Android 无产物时如实 `available=false` + `build_hint` | `/redteam` 页 iOS/Android 显示「未构建」+ 构建命令列 |
| 限制中心 | `platform_limits` 5 个 key + `GET/PATCH /admin/limits`、`POST /admin/limits/reset`、`GET /admin/permissions`，全部 `_require_superuser`；类型/负数校验失败 422 | 页面 5 组限制真实渲染；重置=删行回默认 |
| 模块权限 | `users.permissions` JSON + `role=operator`；中间件 operator 仅可写 `OPERATOR_WRITE_PREFIXES` 白名单；`MAINTENANCE_ALLOWED_WRITE_PATHS` 保留限制接口以免维护模式无法关闭 | `yeling-user` 可登记设备；`yeling-view` 打开 `/access-control` 显示无权限 |
| 武器库增强 | `0019` 追加 `web.cookie_attributes`（解析 `set-cookie` 的 Secure/HttpOnly/SameSite）与 `web.redirect_behavior`（不跟随跳转，读 status/Location/HSTS，判明文跳明文）；`plan_analysis` web 分支同步加两步 | `capability_catalog` 17 行 = 10 available（3 Runner + 7 探针）+ 7 planned；`test_capability_registry.py` 断言改为 10/7 并通过 |

**新增/修改文件**：`backend/db/models.py`（5 张表 + `users.permissions`）、`backend/alembic/versions/0018_redteam_lab.py`、`0019_recon_cookie_redirect.py`、`backend/services/platform_limits.py`、`backend/redteam/**`（13 个模块）、`backend/api/v1/redteam.py`、`backend/api/v1/admin.py`、`backend/api/v1/auth.py`、`backend/main.py`、`backend/services/recon_probes.py`、`backend/services/plan_analysis.py`、`backend/tests/test_redteam_lab.py`、`clients/windows/agent.py`、`frontend/src/pages/RedteamDevicesPage.tsx`、`AccessControlPage.tsx`、`services/redteam.ts`、`test/redteam.test.tsx`。

**测试基线**：后端全量 **280 passed / 0 failed / 263.51s**；前端 `npx vitest run --pool=threads --maxWorkers=2` → **41 passed / 6 files**；`tsc --noEmit` exit 0；`npm run build` 27.25s。**未构建**：iOS/Android 客户端真实产物、「部署修正方案」语义待用户确认。

### 3.10 第十批次（2026-12-25，云端公网入口 + 开发管理中心 P0）

| 项 | 实现 | 证据 |
|---|---|---|
| 云端运行时判定 | `backend/core/config.py`：`CLOUD_RUNTIME_FLAG_KEYS`（CODESPACES/CLOUD_RUNTIME/DEV_CONTAINER… 布尔）+ `CLOUD_RUNTIME_NAME_KEYS`（CODESPACE_NAME/GITPOD_WORKSPACE_ID… 非空即真），拆开判定避免 `CODESPACE_NAME=abc` 被当假 | 单测 `test_cloud_entry.py` 覆盖两段；实测 `CODESPACES=true` 生效 |
| 监听地址自适应 | `resolved_host()`：显式 `HOST` > 云端 `0.0.0.0` > 本机 `127.0.0.1`；`PORT` 可覆盖；`__main__` 打印实际监听地址 | 实测云端 `0.0.0.0:8000`、本机 `127.0.0.1:8011` |
| 预览域名 CORS | `CORS_ORIGIN_REGEX` + `origin_allowed()`，只放 `https` 的 app.github.dev / githubpreview.dev / gitpod.io / trycloudflare / ngrok-free / devtunnels.ms / vercel.app；置空即关闭 | 预览域名回显 ACAO；`evil.example.com` 不返回 |
| 前端公网可达 | `vite.config.ts`：`host=0.0.0.0`、`strictPort`、`allowedHosts` 放开、云端 HMR `wss:443`、`BACKEND_URL` 可覆盖代理目标 | 带 `Host: demo-5173.app.github.dev` 首屏 200、无 `Blocked request`、含 `#root` |
| 一键启动 | `scripts/start_cloud.sh`（后端 → 轮询 `/api/v1/health` → 前端，退出清理）；`.devcontainer/setup.sh`（幂等装依赖 + 迁移） | 脚本实跑；devcontainer 配 5173 public / 8000 private |
| 开发管理中心 P0 | 只读审计 + 设计，不写功能代码 | `docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md` |

### 3.10b 第十一批次（2026-12-25，开发管理中心 P1：数据底座 + 只读入口）

| 项 | 实现 | 证据 |
|---|---|---|
| 迁移 | `0020_developer_center_core` + `0021_developer_center_alignment`（增量加列回填，24 / 18 / 15 列）：`api_endpoints` / `api_calls` / `audit_log` + 索引；`down_revision` 链 `0019` → `0020` → `0021` | 真库 `upgrade` + `verify`（前备份 `test_database.db.bak-20261225100657`）；副本库 0020→0021→重复 upgrade→downgrade 回 0020→再 upgrade |
| 端点注册 | `registry/api_registry.py`：`walk_routes` 前缀累加（FastAPI 0.168.4 `_IncludedRouter` 兼容）、`normalize_path`、`infer_auth`（depends + AST）、权限等级/认证类型映射、幂等 upsert、`removed` 标记、`build_request_index`/`match_request`、`rescan` | 150 方法级 / 126 唯一路径 / 150 identity；`openapi()` 交叉核对 126 路径 / 150 操作；连续 3 次重启 `inserted=0 removed=0 active=150` |
| 请求观测 | `monitoring/call_log.py` 异步队列 + 批量落库 + `classify_path`/`actor_type_of`/端点关联；`main.py` `observability_middleware` 提前注入 `correlation_id` 并回显 `X-Request-ID` | 真机 `X-Request-ID` 回显一致；`api_calls` 有 200/401/409 真实记录并带 `route_class`/`actor_type`/`endpoint_identity` |
| 管理审计 | `security/audit.py`（独立会话、`sanitize` 按整名/后缀/前缀判定、4KB 上限、失败计数、`request=` 自动补 `correlation_id`/`source_ip`）；5 类接入点 + 扫描自审计 | `audit_log` 有 `limits.update`/`tool.update` 等记录（带 `source_ip=127.0.0.1`），敏感字段 `[REDACTED]` 且不误伤 `authorization_requirement` |
| 只读接口 | `/api/v1/developer-center` 7 条（overview / endpoints / endpoints/{identity} / modules / endpoints/scan(POST) / calls / audit） | `get_current_admin_user`；扫描带进程内锁与自审计；`NOT_IMPLEMENTED` 11 项显式返回 |
| 前端 | `/developer-center`：4 统计卡 + 5 Tab（总览/接口/模块统计/调用/审计）+ 手动扫描 Popconfirm + 筛选 + 详情 Drawer + 403/非 admin 分支；导航「治理与系统 → 开发管理中心」 | 46 passed / tsc 0 / build 27.64s；截图见 `docs/acceptance/developer-center-p1-*.png` |
| 口径 | Provider 未碰；部署零写操作；UDA-Manager 只登记 | 与 §3.11 的 P5 边界一致 |

### 3.11 新阶段 S21：开发与运维控制中心（P0/P1 已完成）

| 子阶段 | 内容 | 验收 | 状态 |
|---|---|---|---|
| P0 | 全仓只读审计（路由/服务/表/台账/监控/UDA/缺口） | 数字可复核、重复风险清单确认 | **已完成**（仅文档） |
| P1 | `0020` 迁移：`api_endpoints` / `api_calls` / `audit_log` + 只读接口 + 页面；`0021` 增量补列与回填 | 迁移 upgrade/verify 通过；页面数据全部来自数据库 | **已完成**（150 方法级 / 126 唯一路径 / 150 identity，真机验收 PASS 30 checks） |
| P2 | 启动快照 + 路由差异 + 接口清单页 | 全量入库；新增/移除可识别；与 openapi 条数相等 | **已完成**（P1-B/C；`refresh` 返回 inserted/updated/removed；126 唯一路径 = `openapi()` 126；启动建请求匹配索引，`POST /endpoints/scan` 可手动重扫；连续 3 次重启 `inserted=0 removed=0`） |
| P3 | 工具配置/权限/运行态/调用测试（挂 `attack_tools`，不新建目录） | 32 条状态与 `detect` 一致；`not_installed` 不可启用 | 未开始 |
| P4 | 调用网关 + 调试器 + `api_calls` + 实时监控（代理 dev-monitor，不新建 WS） | 真实状态码/耗时；每次调用有记录；回显无秘密 | **部分**：`api_calls`、请求观测（`route_class`/`actor_type`/端点关联）与审计 `correlation_id` 已落地；调用网关、调试器、WS 实时监控未做 |
| P5 | Provider / 模型 / 主备切换（Key 走 `credentials` 引用） | 连接测试可区分；Key 明文不出响应与日志 | 未开始（口径：第一阶段只 OpenAI 兼容 + 本机 LLM.CC，不开放任意 REST） |
| P6 | 工作流编排（顺序/条件/重试/人工审批） | 一条真实流程跑通并留步骤 | 未开始 |
| P7 | `findings` / `defense_events` 闭环 | 测试产出 → 防御待办 → 复测回填 | **部分**：`findings`（0028）已落库并可去重/流转/隔离，红方页可读可处置，执行器自动写；**防御事件关联（DETECTED/NOT_DETECTED/UNKNOWN）与 Phase 5 蓝方 9 类业务表仍未开始** |
| P8 | 启动协调器（体检→起服务→桌面才开浏览器） | Windows 一次到登录页；容器只打印地址 | 未开始 |
| P9 | 部署管理（仅 migration verify/upgrade + 健康检查 + 白名单重启 + 日志/状态/备份检查） | 无 `.env` 编辑、无任意 Shell/进程/文件入口 | 未开始（口径已在 §3.10b 与实现文档 §14 固定） |
| P10 | 全量验收与矩阵同步 | 后端/前端/构建/迁移全绿，矩阵有证据行 | 本轮已同步（295 passed / 46 passed / build 27.64s / head 0021 / 矩阵 59 项 47.6% 0 告警 / 真机 30 checks PASS） |

### 3.12 总任务书批次（2026-12-25，Phase 0–3 已开工；本节是唯一进度口径）

| 批次 | 内容 | 验收证据 | 状态 |
|---|---|---|---|
| Phase 0 | 全仓基线冻结 | `scripts/audit/phase0_facts.py` 真实采集（API 157 paths / 58 页面 / 真实库 0027 / 工具全 NOT_FOUND / UDA 占位接口清单）；`docs/status/FULL_REPOSITORY_AUDIT.md` §0 | **已完成**（只读审计，不改代码） |
| Phase 1 · 统一发现项 | `0028` `findings` + `finding_events` + 2 权限码；执行器接线；`/findings` 4 端点；`/findings` 页 | 副本库探针 17/17、真实 HTTP 27/27、后端 459、前端 97 | **TESTED** |
| Phase 2 · 健康检查历史 | `0029` `tool_health_checks`；`services/tool_health.py`；`/tools/health-checks` GET+POST；生命周期页健康面板 | 专项 7、真实 HTTP 25/25、后端 466、前端 99 | **TESTED** |
| Phase 2 · 剩余 | 工具全量清点与状态模型（15 态机）、安装/版本/适配器/兼容检测统一编排、工具审批、第一批真实工具接入执行链（nmap/ZAP 需安装许可） | 未开始 | **NOT_IMPLEMENTED** |
| Phase 3 · 执行节点（TASK-NODE-001） | `0030` `execution_nodes` + `execution_node_events` + `node.read`/`node.manage`；`services/execution_nodes.py`（令牌 sha256、120 秒心跳阈值、状态计算、停用/排空、轮换）；`/execution-nodes` 7 端点；`/range/nodes` 整页重写 | 专项 12、真实 HTTP 46/46（含跨项目隔离）、后端 478、前端 104、build 28.21s | **TESTED** |
| Phase 3 · 持久化队列与 Worker（TASK-QUEUE-001） | `0031` `task_queue` + `workers` + `worker_events`（不新增权限码）；`services/task_queue.py`（CAS 领取、租约续期、过期重排+30s 退避、死信、两种取消语义、重试保留 attempt）；`services/worker_runtime.py`（本地 Worker + 启动收敛不再丢排队任务）；`/task-queue` 5 端点 + `/workers` 8 端点；`/range/queue` 新页面 | 专项 13、真实 HTTP 47/47（含真实领取→执行→写回与跨项目隔离）、后端 491、前端 107、build 29.08s、真实库升级 0031 | **TESTED** |
| Phase 3 · 多节点能力派发与执行代次（TASK-QUEUE-002） | `0032` `task_queue.generation/requirements` + `workers` 8 个能力列（不新增权限码）；`services/task_queue.py`（能力归一与匹配、CAS 领取 + `generation+1`、start/finish 代次栅栏、取消收敛、重排断开旧执行者）；`services/worker_runtime.py`（本机能力自检 + **控制面进程级 `QueueSweeper`**）；4 条 Worker 协议端点（`capabilities`/`claim`/`start`/`finish`）；外部部署包 `worker-agent/`（纯标准库 + Dockerfile） | 专项 16、真实 HTTP 35/35（**真实拉起 worker-agent 子进程领取并跑完 SUCCEEDED**、旧代次双 409 原因为代次、租约过期重排后 `QUEUED` 且 `worker=None`）、后端 507、前端 6（队列页）、tsc/ build 通过、真实库升级 0032、OpenAPI 217/183 | **TESTED** |
| Phase 3 · 工具 15 态状态机与真实接入（TASK-TOOL-001 第二批） | `0033` `attack_tools` 16 列 + `tool_state_events` + `tool_execution_runs`（不新增权限码）；`services/tool_state.py`（15 态、单一可执行态 READY、系统动作、rejected 账本）；`services/tool_run.py`（前置校验 → QUEUED + 2 线程池 → 证据写盘双 SHA-256 → 契约校验 → 终态、BLOCKED 先降级台账）；4 个内置真实适配器 `http_probe`/`dns_probe`/`tls_probe`/`host_audit`；`tool_health._sync_state_machine()` 真实探测驱动状态；6 条端点；前端 `/tools/lifecycle` 状态机区 + 执行面板 + 执行记录 | 专项 17、真实 HTTP **39/39**（真实 HTTP 服务 200 / 正文 SHA-256 一致 / 安全头缺失 4 项 / 证据哈希一致 / integrity failed=0 / dns localhost→127.0.0.1 / host_audit windows / nmap 未装 409 / 禁用→恢复→READY / 跨项目 404·403）、后端 524 passed、前端 7+6、全量 vitest 19 files / 117 tests passed / 988.70s、build 28.12s、真实库升级 0033、OpenAPI 223/188 | **TESTED** |
| Phase 3 · 工作流引擎（TASK-WORKFLOW-001） | `0034` 6 张表（definitions / versions / runs / node_runs / approvals / events，不新增权限码）；`services/workflow_engine.py`（图校验含 Kahn 查环与工具登记校验、`content_hash` 规范化、版本冻结/发布、拓扑推进、三种失败策略、终态计算、审批挂起与恢复、幂等唯一约束）；`tool` 节点**复用**统一执行引擎（`tool_run.enqueue_run` + `wait_for_run`，不新建执行器）；11 条端点；前端 `/range/workflows`（定义/版本/运行/节点/审批/事件）；`docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md` | 专项 12、真实 HTTP **34/34**（真实工具节点 SUCCEEDED 且 tool_run 记录 platform=windows / 幂等仅 1 行 / block 与 skip_downstream 与 continue 三策略 / 审批驳回后下游 SKIPPED 与重复决定 409 / 他项目 404、观察方写 403 读 200）、前端 `workflowEngine` 7、前端全量 20 files / 124 tests passed / 935.08s、后端全量 **536 passed**、tsc 0、build 24.77s、真实库升级 0034、OpenAPI 236/199、生成器 routes=236·tables=64·pages=50 | **TESTED** |
| Phase 3 · 剩余（一） | `/range/nodes` 独立节点中心页（节点 × 工具版本 × 执行历史聚合）、`Round Robin`/`Preferred Node`/`Manual Assignment` 派发策略、按项目的 Worker/节点隔离、PostgreSQL 真库迁移与索引实测 | 未开始（能力匹配与代次底座已具备） | **NOT_IMPLEMENTED** |
| Phase 3 · 剩余（二） | 执行中断硬取消（进程级终止 + 进程组清理 + 取消确认）、启动/执行/回传超时、三级模式参数真正驱动队列预算与资源限制（TASK-EXECUTION-004） | 未开始（代次栅栏只保证写入互斥，不能停旧进程；工作流的超时目前只是等待超时） | **NOT_IMPLEMENTED** |
| Phase 3 · 剩余（三） | 工作流能力补强：条件分支/并行扇出、跨运行结果对比、运行级硬取消与预算 | 未开始（当前图模型只按拓扑序串行推进） | **NOT_IMPLEMENTED** |

---

## 4. 三种开发错误的规避（本轮新增第四种）

| 错误 | 本路线的硬约束 |
|---|---|
| 先扩工具、后补执行引擎 | S2→S3→S4 先行；S5 之前不新增 Runner；S13 的 Runner 必须接统一引擎 |
| 先做 AI 分析、后做发现项与报告 | S7 的发现项与证据先于 S18 的任何统计分析；AI 属 S20 之后 |
| 把页面占位当模块完成 | 7 个 `ModuleStatusPage` 一律计 `IN_PROGRESS`；矩阵与监控差距页同步反映；S9 只能用真实聚合数据 |
| **把"能连上"当成"认证通过"**（本项目新增） | 连接测试只报 TCP 可达性；认证验证必须由 S10 的 SSH/Agent 连接器在明确授权下完成，并单独标注 |

---

## 5. 下一阶段可执行任务（按优先级）

### 5.0 接下来两步（按管理员指定顺序：先统一接口与接入，再扩能力）

**第 1 步：A2 环境连接与识别（S10 第二层）** —— 打开"能力可作用在哪些环境"的前置条件
1. `environment_connections` 表 + `POST /environments/{id}/connect`：按环境能力选择连接方式（本地进程 / SSH 密钥引用 / Agent 心跳 / API Token 引用），**只做认证与信息采集，不执行任意命令**。
2. 系统识别落库：OS、版本、架构、补丁级别、已装依赖、可用 Runner；写入 `environment_capabilities` 并在 `/environments/{id}` 返回。
3. 兼容性检查：把 A3 的 `adapter_ok` 扩展为"该 runner 在此环境可用吗"（依赖/端口/权限），结果供创建任务时过滤。
4. 测试：SSH 不可用环境必须 `failed` 且带真实错误；未授权环境禁止连接；识别结果字段缺失时不编造默认值。

**第 2 步：A4 第一批真实扫描能力（S13）** —— 每个能力都必须走 A1 的统一契约
1. `network.port_surface`：仅对环境中已登记主机与 `network_cidr` 内地址做 TCP connect 探测（默认 20 个常用端口、并发 8、单次 3s），产出 open/closed/filtered 与耗时证据。
2. `web.asset_enum`：DNS 记录（A/AAAA/CNAME/TXT）+ TLS 证书有效期 + 常见路径存在性（HEAD，限量 20 条）。
3. `web.tech_fingerprint`：响应头/HTML 特征识别（不猜版本，识别不到就标 `unknown`）。
4. 三条能力从 `planned` 改 `available` 的条件：真实 runner + 单测 + 对本地服务的真实调用证据，三者齐备才改；否则保持 `planned`。

**第 3 步：A9 攻击链编排（S6 扩展）** —— 把能力串成计划
1. 计划 = 有序步骤列表，每步绑定 `capability_key` + 参数 + 前置条件（如"上一步 status=executed"）。
2. 复用 S4 的 `task_steps` 与事件流，每步写 `step_started/step_finished`；支持单步重跑与计划版本对比。
3. 只有 `available` 能力可入链，`planned` 入链直接 422。

### 5.1 S5 执行节点与调度（与 A2 并行可做）
1. `execution_nodes` 表：节点编号、类型（local/remote_agent）、主机、状态、并发上限、最近心跳、能力标签。
2. 任务-节点绑定：`test_tasks.execution_node_id`，调度时校验节点在线与并发预算，超限排队而非直接执行。
3. `POST /execution-nodes`（管理员）、`/heartbeat`、`GET /execution-nodes`、节点离线时任务置 QUEUED 并记录事件。
4. 测试：两节点并发上限、离线节点拒派、心跳超时降级。

### 5.2 S9 管理员控制台（首页界面已完成，接下来是通用控制栏）
1. ~~`GET /admin/dashboard` 真实聚合~~ **已完成**（见 §3.1）。
2. ~~前端管理首页改为消费 `/admin/dashboard`：展示数据来源与 `generated_at`，未实现模块显示"尚未实现"而不是 0~~ **已完成**（见 §3.3）。
3. 全局控制栏组件（新建/编辑/停用/测试连接/执行/停止/重试/日志/历史），各页面复用同一组件 —— **未开始**。
4. ~~按 `role` 隐藏管理入口~~ **首页与顶栏已完成**；其余 16 页的写按钮仍需逐页收敛到同一 `useCanWrite()` 判断。

### 5.3 S10 剩余（连接器）
1. SSH 连接器（paramiko 或系统 `ssh`，只做认证 + 系统信息采集，不执行任意命令）。
2. `environment_capabilities`：OS / 版本 / 架构 / 已装依赖 / 可用工具，落库并展示。
3. 连接历史：`environment_connections` 表 + 页面。

### 5.4 收尾项（可插入）
- P14-1 执行输出凭据脱敏（`authz_runner` 明文凭据）。
- P14-2 前端任务页接入 `/steps` 与 `/execute-async`。
- ~~P14-3 flaky 用例改为字节数断言~~ **已完成**（改的是行为断言，见 §3.2；不做秒数阈值）。
- A3 剩余：上传脚本的**隔离试跑**（只读容器/子进程白名单 + 超时 + 网络禁用 + 产物回收），以及外部攻方服务的 API 地址/认证登记（仍只存引用）。
- 前端缺口：能力中心页（目录 + 状态 + 调用）、工具导入页（上传/分析结果/健康检查/审批），目前仅后端接口。

---

## 6. 风险与阻塞

| 项 | 影响 | 处理 |
|---|---|---|
| Git 基线仍 BLOCKED（仓库无 `.git`） | 版本回溯、监控 Git 区块、提交记录验收 | 需用户批准 `git init -b main` + 首次提交 |
| 凭据真实读取（Windows 凭据管理器）未实现 | 目前"引用可用性"对 `windows_credential_manager` 只做登记校验 | S10 用 pywin32/ctypes 实现，并只在连接器内部使用 |
| SSH 连接器依赖 | 需引入 paramiko（或系统 ssh），涉及新依赖与版本锁定 | S10 先做依赖评估与离线可用性验证 |
| 观察者只读已由后端中间件强制（第三批次完成） | 前端按角色隐藏入口未做，属体验层 | S9 界面阶段补 |
| 13 个钱包裸 SQL | 钱包子系统不可运行 | S16 统一迁入 `0011+` |
| 工具导入只做静态识别，不执行 | 管理员会误以为"审批通过＝脚本已在平台内跑过" | 审批文案明确"注册的是适配关系，不是已试跑"；隔离试跑在 5.4 单独立项，做完才允许把 `health_check` 升级为 `executed_ok` |
| 环境识别未做，能力只能作用于"已登记目标" | 端口/域名类能力上线后仍要人工登记目标 | A2 的识别结果直接生成候选目标，由管理员确认后才可用于测试 |
| 公开威胁条目（DarkSword / CVE-2026-86950）未核实 | 若按传闻写死受影响版本，等于制造假情报 | 只登记为"待核实与建模"，进入 A8 前必须引用厂商公告/CVE 记录原文 |

---

## 7. 记录

| 日期 | 阶段 | 变更 | 测试/证据 | 结论 |
|---|---|---|---|---|
| 2026-12-24 | S1 | 六份审计/差距文档落盘 | 文档编码与结构核对 | PASS |
| 2026-12-24 | S2 | GBK 编码修复 + `0007/0008` 迁移 | `migrate upgrade` → `0008_credentials`；`verify` at head | PASS |
| 2026-12-24 | S3/S4 | 后台执行 + 步骤模型 + 步骤事件 | `test_task_steps.py` 4 passed；全量 144 passed | PASS |
| 2026-12-24 | S10 | 凭据引用中心 + 环境绑定 + TCP 连接测试 | `test_credentials.py` 8 passed；开发库 20 张表 | PASS |
| 2026-12-24 | — | 校验错误脱敏（不回显提交值） | 测试断言 422 响应不含秘密字符串 | PASS |
| 2026-12-24 | S9/S2 | 角色模型（`0009_user_role`）+ 观察者全局只读 + `/admin/dashboard` 真实聚合 | `test_admin_permissions.py` 5 passed；全量 **157 passed**；`verify` at `0009_user_role` | PASS |
| 2026-12-24 | — | 清口径：flaky 墙钟断言 → 行为断言；监控 `suite=frontend` → Vitest 解析 | `--suite all` 复跑 **157 / 15 / 48**，三者 exit 0（前端首次不再误报 4） | PASS |
| 2026-12-24 | S9 | 首页消费 `/admin/dashboard` + 角色入口（顶栏/首页/布局横幅） | 浏览器实测 dev-admin 面板 项目1/环境1/工具3；dev-observer 无新建入口；前端 17 passed | PASS |
| 2026-12-24 | S11（A1） | 能力目录 `0010_capability_registry`（11 条，3 条真实可执行）+ 统一结果契约 + `/capabilities` 4 接口 | `test_capability_registry.py` 21 passed；全量 **178 passed**；`verify` at `0010_capability_registry`（22 表） | PASS |
| 2026-12-24 | S11（A3） | 工具导入（JSON/base64/本地路径，256 KiB 上限、sha256 幂等、只存不执行）+ 静态识别 + `adapter_ok` 健康检查 + 管理员审批注册 | 实测导入 `IMP-3E2B490D36` → `adapter_ok` → `approved` → `TOOL-WEB-001`；未过检查审批 422 | PASS |
| 2026-12-24 | — | 真实 API 冒烟（uvicorn 8010 + 本机静态 8020）：能力调用成功/未实现/网络故障三态 + 观察者只读 | `executed`（HTTP 200，`requests_sent=1`，422ms）/ `not_implemented` / `error`（ConnectError）；observer invoke+import 均 403 | PASS |
| 2026-12-24 | — | 冒烟暴露缺陷修复：能力调用遇网络超时直接 500 | 新增回归用例，改为统一 `error` 结果 | PASS |
| 2026-12-24 | A11（验收） | 最终落地声明对照报告 `docs/status/FINAL_DECLARATION_COMPLIANCE.md` | 任务级端到端实测：第 5 步被 `POL-4568803EA388` 拒绝（5/12 检查 False）；确认 target 必须传目标 ID；九条定位 3/3/3；A1–A11 完成 1.5/11 | PASS（结论为未达标，证据真实） |
| 2026-12-24 | — | 文档归位：根目录 24 份 Markdown 迁入 `docs/`（status/planning/architecture/reports/phases），根目录只留 `README.md` | 新增 `docs/README.md` 索引；`development-monitor` 矩阵路径改为候选链（新位置优先、旧路径兜底）；监控实测 `overall=37.0`、51 项、0 告警；监控测试 48 passed；根目录截图/备份 `D:\D\docs-root-backup-20261224.zip` | PASS |
| 2026-12-24 | — | 测试污染修复：导入落盘支持 `TOOL_INTAKE_STORAGE_DIR`，测试自动写临时目录 | `var/` 加入 `.gitignore`，清掉 6 个测试残留目录；复跑全量 178 passed / 131.24s | PASS |
| 2026-12-24 | S11（界面） | 新增 `/capabilities` 能力中心页（目录 + 调用 + 工具接入） | 浏览器 dev-admin 真实登录：3/8/11 盘点、真实 `executed`（200/1 次/250ms）、导入记录 `IMP-3E2B490D36` 已注册；前端 19 passed、build 通过 | PASS |
| 2026-12-24 | A2（识别层） | 环境识别：`environment_recognition.py` + 迁移 `0011_environment_recognition` + `POST /environments/{id}/recognize` + 环境页识别抽屉 | 真实识别 `ENV-D003D8BE`：`Server: SimpleHTTP/0.6 Python/3.12.10`、依赖 3/3、可执行能力 2 项、8 条 planned 明示不可执行；识别不改 `status`/`isolation_verified`；7 条专项测试；后端全量 **193 passed / 281.35s**；前端 19 passed、`tsc` 无输出、build 25.18s | PASS |
| 2026-12-24 | A11（复测） | P0 解锁后端到端复测 + 对照报告更新 | `TASK-0D17D035` → `EXECUTED`（4 步、1 执行 `EXE-4D5A300E26CF`、证据 `EV-8A9DF6549077`+`EV-EFFE4E8BB204`）；报告改为 1–9 步通过、第 10 步报告缺失；九条判定 3/4/2；A1–A11 完成 2.5/11 | PASS（结论仍为未达标） |
| 2026-12-24 | 第 10 步（报告中心） | `reports` 表 + 迁移 `0012_reports` + `services/reports.py` + `api/v1/reports.py`（生成/列表/详情/导出）+ 前端 `/reports` 真实页替换占位 | 真实生成 `RPT-19FA11904A`（`TASK-0D17D035`，4 步 / 2 证据 / `integrity` 6 项通过 / md 3060 B、html 5182 B）；权限：观察者生成与越权查看均 403、未执行任务 409、重复生成保留历史；后端 199 passed、前端 20 passed、build 21.72s；浏览器实测列表与详情（`docs/acceptance/reports-center-20261224.png`） | PASS |
| 2026-12-24 | 三级攻防模式（第一刀） | 迁移 `0013_operation_modes`（4 表 + `test_tasks` 3 列）+ `services/operation_modes.py`（三档冻结策略 / 11 项切换检查 / 6 项任务闸门）+ `api/v1/operation_modes.py`（5 接口，切换仅超管）+ 策略引擎 9.2 段 + 任务创建冻结模式版本 + 前端 `/operation-modes` | 后端 7 条专项测试、全量 **206 passed**；`test_migrations.py` HEAD 改 0013；真机 `LAB-594B794B`：`L1→L2` 200（`MPV-7782D8A8`）、`L3` 409（5 项检查失败）、`restore-test` 409、任务 `TASK-EC61438D` 降级后提交 403；前端 22 passed、build 21.11s；浏览器截图 `docs/acceptance/operation-modes-20261224.png` | PASS（L3 需 Docker 靶场，属 BLOCKED 外部条件） |
| 2026-12-24 | 文档同步（本轮） | 新增 `docs/planning/ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md`（设计定稿 + 五组工具清单 + 真机盘点 + 安装验证顺序）；矩阵 AS-15、基线段、当前状态、最终声明全部对齐 0013 / 27 表 / 206 / 22 / 77 路径 | 真机探测：仅 `git` 存在，`docker`/`nmap`/`zap`/`syft`/`grype`/`wazuh-agent` 全部缺失；矩阵解析 `overall=43.1`、54 项 | PASS |
| 2026-12-24 | 工具台账 + 目标分析（A3 第二层 / A4 前置） | 迁移 `0014_attack_tools_and_plans`（`attack_tools` 32 条 + `analysis_runs` + `capability_catalog` 5 列 + 4 条探针能力）；`services/attack_tools.py`（真实探测）、`services/recon_probes.py`（5 条只读探针）、`services/plan_analysis.py`（五类输入 → 方案 → 闸门 → 执行 → 结果指纹）；`api/v1/attack_tools.py`（3 接口）+ `api/v1/analysis.py`（5 接口）；前端 `/target-analysis` 新页 + `/capabilities` 自然语言化与「工具台账」页签 | 后端 **223 passed / 187.15s**（新增 17 条）；`test_migrations.py` HEAD 改 0014；真机 `RUN-8692F70617` EXECUTED 3/3（HTTP 200 / 安全头 0-6 / 策略文件 0-2，指纹 `051020558ae5d8c6…`）；工具探测 32 checked / installed 3；前端 27 passed、build 26.71s；浏览器截图 `target-analysis-20261224.png`、`target-analysis-run-20261224.png`、`capability-center-tools-20261224.png` | PASS（地区级需外部测绘数据源、网段级需 Nmap，均为如实阻断） |
| 2026-12-24 | 缺陷修复（真机暴露） | 页面内执行触发 `UnicodeError: label empty or too long` → HTTP 500 | `environment_service.resolve_host_ips` 捕获 `UnicodeError/OSError/ValueError`；`plan_analysis.normalize` 校验主机名与端口，非法输入改 422；补 2 条回归；复测畸形输入 422、正常 URL 200 | PASS |
| 2026-12-24 | 文档同步（0014 批次） | 矩阵 AS-16/AS-17、基线段；`CURRENT_PROJECT_STATE` / `FINAL_DECLARATION_COMPLIANCE` / `DATABASE_SCHEMA` / `docs/README.md` 全部对齐 0014 / 29 表 / 223 / 27 / 84 路径 | 矩阵解析 `overall=45.3`、55 项（27 达成 / 8 部分 / 20 未开始）、0 告警 | PASS |
| 2026-12-24 | 攻方出口 + 图片/名称匹配 + 自然语言解读（A4 前置 / 内容线索层） | 迁移 `0015_egress_and_content_match`（`egress_profiles` 19 列 + `content_jobs` 20 列 + `content_matches` 11 列 + 11 索引）；`services/egress.py`（四类出口、密钥只存环境变量名、代理强制豁免确认、真实连通测试、出口 IP 查询）、`services/content_match.py`（本地 dHash64 + 灰度差相似度、关键词/alt 匹配、双闸门、地区阻断、页/图/字节上限）、`services/interpret.py`（按证据生成四段自然语言）；`api/v1/egress.py`（9 接口）+ `api/v1/content_match.py`（6 接口）+ `analysis.py` 增解读接口；前端 `/egress`、`/content-match` 两页 + `InterpretationPanel` | 后端 **243 passed / 236.49 s**（新增 20 条）；`test_migrations.py` HEAD 改 0015；真机：代理 8899 `passed`（`EGR-D4DE3642BA`）、出口 IP `127.0.0.1`、图片任务 `CJ-93318F4CAB` 命中 100.00%/92.59%、名称任务 `CJ-1F4016518F` 命中 4 处、地区单填被 `BLOCKED`；前端 31 passed / 139.03 s、build 35.22 s；浏览器截图 `egress-profiles-20261224.png`、`content-match-keyword-20261224.png`、`content-match-image-20261224.png` | PASS（地区级需外部数据源、代理无池化调度、内容任务同步执行，均为如实边界） |
| 2026-12-24 | 文档同步（本轮） | 矩阵 AS-18/AS-19/AS-20 与三条基线段；`CURRENT_PROJECT_STATE` / `FINAL_DECLARATION_COMPLIANCE` / `DATABASE_SCHEMA` / `DEVELOPMENT_GAP_ANALYSIS` §12.9 / `docs/README.md` 全部对齐 0015 / 32 表 / 243 / 31 / 96 路径；清理 `services/egress.py` 未使用的 `ssl` 导入并复跑该文件 20 passed | 矩阵解析 `overall=47.1`、58 项（30 达成 / 8 部分 / 20 未开始）、0 告警；`migrate verify` at 0015；表数 32、索引 11 | PASS |
| 2026-12-24 | S1 | Git 基线 | 仓库无 `.git` | BLOCKED |
| 2026-12-24 | 爬虫采集独立目录 + 页面 + 真机验收（A5 的数据采集前置） | `backend/services/crawler/`（policy/fetch/extract/engine）；迁移 `0016_crawler_runs`（`crawl_runs` 23 列）；接口 `GET /crawler/guide`、`POST /crawler/preview`、`GET/POST /crawler/runs`、详情、解读；真机 `CR-0901DE7221` EXECUTED 3 页 / 3 图 / 4 链接 / 命中 7 处、robots 拦下 `/private`；失败样本 `CR-46C44CF38B` 如实 ERROR；后端 262 passed / 前端 33 passed；截图 `docs/acceptance/crawler-run-20261224.png` |  |  |
| 2026-12-24 | 文档同步（本轮） | 矩阵 AS-21 与「爬虫采集（同源真实抓取）」基线段；`CURRENT_PROJECT_STATE` / `FINAL_DECLARATION_COMPLIANCE` §4.7 / `DATABASE_SCHEMA` §2.9 / `DEVELOPMENT_GAP_ANALYSIS` §12.10 / `docs/README` 截图清单同步 |  |  |
| 2026-12-24 | 多账号 + 展示名 + 开发者广告位 | 迁移 `0017_user_display_name`（`users.display_name`）；接口 `GET/POST /admin/users`、`PATCH /admin/users/{username}`（仅超级管理员）；`/auth/login`、`/auth/me` 返回 `display_name`；前端 `components/BrandPromo.tsx`（登录页 + 侧栏底部，统一文案）；侧栏改菜单独立滚动、广告位固定底部 | 真机建 `yeling`（夜灵/admin/superuser）与 `yeling-view`（只读访客/observer）：夜灵 `/auth/me` 回展示名且 `/admin/users` 200；只读账号读 200、写与账号接口 403；后端 **268 passed**（`test_admin_users.py` 6）、前端 **36 passed**（`brand.test.tsx` 3）、`tsc --noEmit` exit 0；截图 3 张 | PASS |
| 2026-12-24 | 文档同步（账号批次） | 矩阵基线段新增「多账号与开发者广告位」+ 更新记录；`CURRENT_PROJECT_STATE`（268/36/103 路径/0017）；`DATABASE_SCHEMA`（head 0017、`users.display_name`、0017 实测记录）；`FINAL_DECLARATION_COMPLIANCE` §4.8；`DEVELOPMENT_GAP_ANALYSIS` §12.11；`docs/README` 3 张截图；根 `README` 账号与权限表；官方 `progress.parse_matrix()` 复算 47.6%（59 项 / 0 告警） | 数字全部来自本轮实测 | PASS |
| 2026-12-26 | Phase 3 · 工作流引擎（TASK-WORKFLOW-001） | 迁移 `0034_workflow_engine`（6 表 + 26 索引，不新增权限码）；`services/workflow_engine.py`（图校验 + Kahn 查环 + 工具登记校验、版本冻结/发布、拓扑推进、block/skip_downstream/continue 三策略、终态 SUCCEEDED/PARTIAL/FAILED、审批挂起与恢复、幂等唯一约束）；`api/v1/workflows.py` 11 端点；`tool` 节点复用 `tool_run`（不新建执行器）；前端 `/range/workflows`（`workflowEngine.ts` + 页面 + 路由/导航 + 7 条契约测试）；`docs/architecture/WORKFLOW_ENGINE_ARCHITECTURE.md` | 专项 12 passed / 21.96s；真实 HTTP 探针 **34/34**（副本库 + uvicorn 8020：真实 `host_audit` 节点 SUCCEEDED 且 `tool_run_ref` 落 `platform=windows`、幂等 1 行 + `idempotent_hit` 1 条、block 策略 run FAILED 且 end SKIPPED、审批驳回后 gate FAILED 且重复决定 409、他项目 404、观察方写 403 读 200、审计 11 条、非法图 5 类 422）；后端全量 **536 passed / 619.96s**（基线两处同步：端点 223→236、0033 往返不再写死 head）；前端契约 7 passed、`tsc` 0、全量 **20 files / 124 tests passed / 935.08s**、build 24.77s；真实库 0033→0034（备份 `test_database.db.bak-20261226113157`）；生成器 routes=236 / paths=199 / tables=64 / pages=50 / rev 0034 | 观察方断言按真实闸门口径修正（未改后端迁就测试）；**PASS**（页面此轮只有前端契约测试，真实账号浏览器走查待 `yeling` 密码） |


