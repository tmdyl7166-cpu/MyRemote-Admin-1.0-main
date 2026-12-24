# FEATURE_ACCEPTANCE_MATRIX

> 本文件是 **Live Development Monitor 唯一的完成度数据源**。
> 监控页面显示的总体完成度、九大子系统百分比、项目差距分析全部由本表计算；
> 不使用代码文件数、页面数或 Git 提交数当作完成率。

## 1. 状态定义（列取值只能是以下 6 个之一）

| 状态 | 含义 |
| --- | --- |
| `NOT_IMPLEMENTED` | 没有对应代码，或只有空目录 / 占位组件 |
| `IN_PROGRESS` | 有代码在写，但不构成可用能力（含 `ModuleStatusPage` 占位页） |
| `IMPLEMENTED` | 代码已完成，**尚未**被自动化测试覆盖 |
| `TESTED` | 有自动化测试真实执行并通过（证据：测试文件 + 运行输出） |
| `VERIFIED` | 已按最终落地声明做过端到端验收（含人工或 E2E 证据） |
| `BLOCKED` | 因外部条件无法推进（例如本机无 `.git`、无 CI 凭据） |

列含义：`前端` = 可交互页面是否真实接后端；`后端` = API/服务逻辑是否存在；
`数据库` = ORM 表 / Alembic 迁移是否真实存在且可迁移；`测试` = 自动化测试覆盖；
`验收` = 是否达到最终落地声明要求。

## 2. 计分规则（与 `server/services/progress.py` 完全一致）

- 验收 = `VERIFIED` → **1.0**
- 验收 = `BLOCKED` → **0.0**
- 测试 ∈ {TESTED, VERIFIED} 且 后端 ∈ {IMPLEMENTED, TESTED, VERIFIED} → **0.8**
- 后端 = `TESTED` → **0.8**
- 后端 = `IMPLEMENTED` → **0.6**
- 后端或前端 = `IN_PROGRESS` → **0.35**
- 仅前端已实现、后端未实现 → **0.15**（只算页面，不算能力）
- 其余 → **0.0**
- 子系统百分比 = 该子系统功能得分算术平均；总体百分比 = 全部功能得分算术平均。
- `数据库` 列只做展示，不作为计分门槛（部分功能不需要持久化）。

## 3. 功能清单

| ID | 子系统 | 功能名称 | 前端 | 后端 | 数据库 | 测试 | 验收 | 证据/备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AS-01 | Attack Simulation | 项目 / 环境 / 目标资产登记与隔离校验 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `backend/api/v1/projects.py`、`environments.py`；`test_environment_isolation.py`、`test_environment_scope.py` |
| AS-02 | Attack Simulation | 场景库与场景可用性校验（8 条种子场景） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `api/v1/scenarios.py`；种子场景 NET/APP/DEF 目前借用 `web_security_runner`，属借用而非专用能力 |
| AS-03 | Attack Simulation | 任务创建 / 人工审批 / 状态机流转 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `api/v1/tasks.py`、`test_task_workflow_api.py`；状态机缺 QUEUED/RUNNING/PARTIAL/UNKNOWN |
| AS-04 | Attack Simulation | 策略引擎执行前检查（16 项） | IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `services/policy_engine.py`、`test_policy_engine.py`；检查清单见 PROGRESS_GAP_ASSESSMENT §3 |
| AS-05 | Attack Simulation | Web 安全探测 Runner（单次 GET + 8 项响应头） | NOT_IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `services/runners/web_security.py`、`test_web_security_runner.py`；结果只写入任务详情，无独立页面 |
| AS-06 | Attack Simulation | 认证授权探测 Runner（登录 / 受保护路径 / 错误凭据，≤6 请求） | NOT_IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `services/runners/authz.py`、`test_authz_runner.py`；存在明文账号写入执行输出的 P1 问题（见差距文档 §6） |
| AS-07 | Attack Simulation | 数据完整性 Runner（上传 / 下载 / SHA-256，≤4 请求） | NOT_IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `services/runners/data_integrity.py`、`test_data_integrity_runner.py` |
| AS-08 | Attack Simulation | 多步骤攻击链编排（task_steps 步骤模型） | NOT_IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0007_task_steps`；执行器按「策略校验 / 执行前纵深校验 / Runner 执行 / 证据归档」逐步落库，`step_started`+`step_finished` 成对写事件流；真实任务 `TASK-0D17D035` 落 4 步（首步 53ms，`log_ref=policy_evaluation_id=POL-4BB9E323DA81`）。多能力 DAG 仍属 A9，未做 |
| AS-09 | Attack Simulation | 异步任务执行与并发调度 | NOT_IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `execution_runner` 4 worker 线程池 + `reconcile_stale_executions` 启动收敛；`/execute-async` → 202（重复提交 409）；实测 `TASK-0D17D035` `ATTEMPTED → EXECUTED`。执行节点注册与跨机调度（S5）未做 |
| AS-10 | Attack Simulation | 攻击结果归一化输出模型 | NOT_IMPLEMENTED | IMPLEMENTED | IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | 结果存于 `task_executions.output` JSON，无统一 schema、无字段校验测试 |
| AS-11 | Attack Simulation | 执行预算与人工审批闸门 | IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `test_phase_1_2_3_budget.py`、`api/v1/tasks.py` 审批接口 |
| AS-12 | Attack Simulation | 攻方能力统一目录与调用契约（`capability_catalog` + `POST /capabilities/{key}/invoke`） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 11 条能力（3 条 `available` 绑真实 runner、8 条 `planned`）；统一结果 `executed/blocked/not_implemented/error/dry_run`；真实调用本机 8020 → `executed`（HTTP 200、1 次请求、422ms）；`planned` 返回 `not_implemented`；网络故障收敛 `error`。前端 `/capabilities` 页已接入（浏览器实测 `executed`，HTTP 200 / 1 次请求 / 250ms） |
| AS-13 | Attack Simulation | 能力执行前的授权/隔离/目标登记校验 | NOT_IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | 未授权环境 `blocked`；目标未登记 422；任务绑定能力（authz/data）直调 `blocked` 并指向 `/tasks/{ref}/execute` |
| AS-14 | Attack Simulation | 环境连接与识别（A2 被动指纹 + 依赖状态 + 能力可执行性） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0011_environment_recognition`（`recognition`/`recognized_at`）；`POST /environments/{id}/recognize`（仅管理员，停用环境 409）只读 HTTP 响应头/标题 + TCP banner(≤256B)，不发送载荷、不读凭据；实测 `ENV-D003D8BE` → `Server: SimpleHTTP/0.6 Python/3.12.10`、依赖 3/3 就绪、可执行能力 2 项（`web.http_baseline`、`identity.authz_matrix`）、8 条 planned 明确不可执行；识别不改写 `status`/`isolation_verified`；7 条专项测试；前端环境页「识别」按钮 + 结果抽屉（截图 `docs/acceptance/environment-recognition-20261224.png`） |
| AS-15 | Attack Simulation | 三级攻防模式控制器（L1/L2/L3 + 实验室 + 策略版本冻结 + 执行前闸门） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0013_operation_modes`（`laboratories` / `mode_policy_versions` / `operation_mode_configs` / `operation_mode_history` + `test_tasks` 三列）；`GET /operation-modes`、`POST /operation-modes/switch`（仅超级管理员）、`GET /operation-modes/history`、`POST /laboratories`、`POST /laboratories/{ref}/restore-test`；真机：`LAB-594B794B` 切 L2 → `MPV-7782D8A8`，L3 被 5 项检查拒绝，`restore-test` 409；`TASK-EC61438D` 冻结 L2 后降级 → 提交 403（`mode_policy_current=false`）；7 条专项测试 + 前端 22 passed；截图 `docs/acceptance/operation-modes-20261224.png`。**未实现**：模式参数尚未驱动执行器并发/证据频率、无 L3 靶场、无防御关联 |
| AS-16 | Attack Simulation | 攻方工具台账（32 条工具 / 五分组）+ 本机真实安装探测 + 能力自然语言化 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0014_attack_tools_and_plans`：`attack_tools` 表 15 列 + 32 条工具种子（offense/defense/lab/reverse/base 五组），`capability_catalog` 增 `plain_purpose`/`plain_results`/`requires_tools`/`plan_hint`/`probe_key` 并回填 15 条自然语言文案；`GET /attack-tools`、`GET /attack-tools/summary`、`POST /attack-tools/detect`（仅管理员）用 `shutil.which` + 版本命令（5s 超时）真实探测，容器镜像走 `docker image inspect`；真机实测 32 checked → installed 仅 `git`/`nodejs`/`python`（3/32），`juice_shop`/`webgoat` 无镜像恒 not_installed；前端 `/capabilities` 主表改「能做什么 / 能拿到什么 / 现在能用吗」+「工具台账」页签（分组筛选、重新探测、安全边界列）；与 AS-17 共用 `test_attack_tools_and_plans.py` 17 条专项测试 + 前端 27 passed；截图 `docs/acceptance/capability-center-tools-20261224.png` |
| AS-17 | Attack Simulation | 手动输入（域名/网址/IP/网段/地区）→ 方案分析 → 执行 → 结果留痕 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0014` 建 `analysis_runs`（16 列）；`backend/services/plan_analysis.py`（五类输入识别 + 规范化 + 方案构建 + 环境/目标双闸门 + 逐步执行 + 结果 sha256 指纹）、`backend/services/recon_probes.py`（5 条只读探针：DNS、TLS 证书、安全响应头、robots/security.txt、16 端口 TCP）；`GET /analysis/inputs`、`POST /analysis/plans`、`POST /analysis/runs`（仅管理员）、`GET /analysis/runs`、`GET /analysis/runs/{ref}`；真机 `RUN-8692F70617`（`http://127.0.0.1:8020/`）EXECUTED 3/3：HTTP 200、安全响应头命中 0/6 缺 6 项、策略文件 0/2（404），指纹 `051020558ae5d8c6…`；浏览器 dev-admin 在 `/target-analysis` 页内完成输入→方案→执行→结果渲染（截图 `docs/acceptance/target-analysis-20261224.png`、`target-analysis-run-20261224.png`）；9 条 AS-17 相关专项测试（含畸形主机名 422 回归、region 全阻断、观察者 403）。**未实现**：地区级检索需外部测绘数据源（未接入，只给方案与合规提示）；网段级需 Nmap（本机未装） |
| AS-18 | Attack Simulation | 攻击方出口与证书配置（代理 / 代理池 IP API / 客户端证书 / 入口 IP 查询 / 连通测试） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0015_egress_and_content_match` 建 `egress_profiles`（19 列）；`backend/services/egress.py`：四类配置（`http_proxy`/`socks_proxy`/`ip_lookup`/`client_cert`），凭据只存环境变量名（`auth_ref`，运行时解析，接口回 `auth_configured` 布尔）、证书只存 CA/证书/私钥**文件路径**，`endpoint` 返回前 `sanitize_endpoint()` 剥掉 userinfo；代理类必须 `waiver_acknowledged=true` 才能创建/启用（否则 422），因为走代理时 `HttpBudget` 的对端 IP 固定校验在物理上无法成立——结果里固定写 `pinning_waived=true` + `waiver_note`，如实标注「校验被豁免」而非假装仍在校验；接口 `GET/POST /egress/profiles`、`PATCH/DELETE /egress/profiles/{ref}`、`POST /egress/profiles/{ref}/activate|deactivate|test`、`GET /egress/exit-ip`；真机验收：代理 `http://127.0.0.1:8899` → `EGR-D4DE3642BA` 测试通过（经代理取回真实响应），入口 IP 查询 `http://127.0.0.1:8031/ip.json` → `EGR-CCC9E4456A`，`GET /egress/exit-ip` 返回 `127.0.0.1`；浏览器 dev-admin 在 `/egress` 实测（截图 `docs/acceptance/egress-profiles-20261224.png`）。**边界**：不做代理池自动轮换调度（`ip_lookup` 只做真实查询+记录），证书仅支持文件路径，不支持平台内上传私钥 |
| AS-19 | Attack Simulation | 图片相似 / 名称匹配（上传图或输入名称 → 指定域名/地区 → 真实抓取比对 → 命中留痕） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0015` 建 `content_jobs`（20 列）+ `content_matches`（11 列）；`backend/services/content_match.py`：图片模式用 Pillow **纯本地**感知哈希 dHash64（权重 0.6）+ 16×16 灰度平均差（权重 0.4）算相似度，参考图只解析一次，库里只存 sha256 与感知哈希；名称模式比对页面正文与图片 alt/说明；上限 3 页 / 24 图 / 单页 512 KiB / 单图 2 MiB；双闸门＝环境须 `authorized` + `isolated/strict` + `isolation_verified`，范围主机须在该环境 `environment_targets` 登记；`region` 单独使用（无域名范围）时置 `BLOCKED` + `error=region_provider_missing`，不给编造结果；接口 `GET /content/modes`、`POST /content/preview`、`GET/POST /content/jobs`、`GET /content/jobs/{ref}`、`GET /content/jobs/{ref}/interpretation`；真机：`CJ-93318F4CAB`（图片、阈值 0.9）在 2 页比对 3 图、命中 2 张（`base.png`=100.00%、`near.png`=92.59%，`diff.png` 未命中），指纹 `2773853bc80505f2`；`CJ-7CE7F52CB4` 与浏览器内 `CJ-1F4016518F`（名称「ACME」）各命中 4 处；浏览器 dev-admin 在 `/content-match` 页内完成执行并渲染命中明细（截图 `docs/acceptance/content-match-keyword-20261224.png`、`content-match-image-20261224.png`）。**边界**：地区级检索需外部测绘/图片搜索数据源，未接入前只做阻断与说明 |
| AS-20 | Attack Simulation | 结果自然语言解读（这轮拿到了什么 / 能拿它做什么 / 现在做不到什么 / 下一步） | IMPLEMENTED | TESTED | NOT_IMPLEMENTED | TESTED | TESTED | `backend/services/interpret.py`：`interpret_run` 读 `http_security_headers`/`tls_certificate`/`dns_profile`/`policy_files`/`port_surface` 真实证据生成四段话，`interpret_content_job` 按任务模式生成；接口 `GET /analysis/runs/{run_ref}/interpretation`、`GET /content/jobs/{ref}/interpretation`；前端 `components/InterpretationPanel.tsx` 在 `/target-analysis` 与 `/content-match` 两处渲染，字段缺失时降级为「还没有可解读的结果」；真机：`CJ-93318F4CAB` 解读出「最高相似度 100.00%，来源 …/img/base.png」，并经代理运行时自动补一句「无法校验对端 IP（已记录豁免）」；`CJ-1F4016518F` 解读出 4 处命中可作版权/品牌冒用取证线索。**边界**：解读是规则模板 + 真实证据拼接，不含 LLM 自由生成，因此不会编造结论；解读结果不落库（每次按证据重算） |
| AS-21 | Attack Simulation | 爬虫采集（已登记入口 → 同源 BFS 真实抓取 → 页面/图片/链接/名称命中 → 自然语言解读） | IMPLEMENTED | TESTED | NOT_IMPLEMENTED | TESTED | TESTED | 独立目录 `backend/services/crawler/`（`policy.py` 统一 UA 与 robots 判定、`fetch.py` 走出口链路抓取、`extract.py` 标准库 HTML 解析、`engine.py` 同源 BFS 与落库）；迁移 `0016_crawler_runs` 建 `crawl_runs`（22 列，库共 33 张表）；常量硬钳制 10 页 / 深度 3 / 单页 512 KiB / 200 图 / 200 sitemap URL；robots 用标准库 `urllib.robotparser` 真解析，403/429/5xx/**网络不可达（status=0 或 None）**一律 `disallow_all` 保守禁止，404 才 `allow_all`；不跟随重定向、不执行 JS、不登录、不提交表单、跨源只记 `skipped`、不存正文与图片二进制；接口 `GET /crawler/guide`、`POST /crawler/preview`、`GET/POST /crawler/runs`、`GET /crawler/runs/{ref}`、`GET /crawler/runs/{ref}/interpretation`（openapi 路径 101 条）；解读复用 `interpret_crawl_run` 生成四段话。真机：`CR-0901DE7221` EXECUTED 3 页 / 3 图 / 4 链接 / 关键词「ACME」命中 7 处，`robots.mode=parsed` 且 `/private/internal.html` 被 robots 拦下记入 `skipped`，`results_hash` 前缀 `ab57770a06d2dbdf`；失败用例 `CR-46C44CF38B` 因出口代理 8899 已停如实记 ERROR（0 页 / 1 失败）而非伪造成功；浏览器 dev-admin 在 `/crawler` 完成「先看方案 → 开始采集 → 结果 → 解读」并截图 `docs/acceptance/crawler-run-20261224.png`。**边界**：地区不参与抓取（无外部测绘数据源），同步执行无队列，不支持登录态与 JS 渲染 |
| DI-03 | Defense Intelligence | 告警 / 日志采集接入 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无 Syslog/EDR/WAF 采集适配层 |
| DI-04 | Defense Intelligence | 防御效果评估与绕过判定 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无评估模型 |
| DI-05 | Defense Intelligence | 防御情报页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `DefenseIntelligencePage.tsx` 为 `ModuleStatusPage` 占位 |
| DI-06 | Defense Intelligence | 攻防对抗复盘报告 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无复盘数据模型 |
| LS-01 | Link Simulation | 钓鱼 / 社工链接模板库 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无模板表与模板渲染 |
| LS-02 | Link Simulation | 授权环境内的链接投递与点击追踪 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无投递通道、无追踪端点 |
| LS-03 | Link Simulation | 链接仿真页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `LinkSimulationPage.tsx` 为占位页 |
| LS-04 | Link Simulation | 邮件 / 短信通道沙箱 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无 SMTP/SMS 沙箱适配 |
| AF-01 | Test Application Factory | 测试应用模板生成（脚手架） | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无模板目录、无生成器 |
| AF-02 | Test Application Factory | 目标应用一键部署（容器化） | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无 Dockerfile 生成与编排 |
| AF-03 | Test Application Factory | 生成应用元数据登记到目标库 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无登记接口 |
| AF-04 | Test Application Factory | 应用工厂页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `TestApplicationFactoryPage.tsx` 为占位页 |
| VA-01 | Vulnerability Analysis | 漏洞知识库与匹配规则 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无 CVE/规则库表结构 |
| VA-02 | Vulnerability Analysis | 扫描结果解析与去重 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无扫描器接入、无解析器 |
| VA-03 | Vulnerability Analysis | 漏洞复现验证编排 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无 PoC 执行框架 |
| VA-04 | Vulnerability Analysis | 风险评级与修复建议 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无评分模型 |
| VA-05 | Vulnerability Analysis | 漏洞分析页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `VulnerabilityAnalysisPage.tsx` 为占位页 |
| TR-01 | Tool Registry | 工具登记与「工具—场景」白名单校验 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `api/v1/tools.py`、`services/policy_engine.py`（工具登记/场景允许工具两项检查） |
| TR-02 | Tool Registry | 工具环境要求校验（`environment_requirements`） | IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `test_policy_engine.py::tool_environment_requirements` |
| TR-03 | Tool Registry | Runner 注册表与能力发现 | IMPLEMENTED | TESTED | NOT_IMPLEMENTED | TESTED | TESTED | `services/runners/__init__.py` 注册 3 个 Runner；无持久化能力清单 |
| TR-04 | Tool Registry | 工具注册管理页面 | IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `ToolRegistryPage.tsx` + `test_phase_1_3_api_integration.py` |
| TR-05 | Tool Registry | 第三方工具沙箱隔离执行 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 导入文件只落盘不执行（`var/tool_imports/<id>/`）；隔离试跑列入路线 §5.4，未做前不得声称"已试跑" |
| TR-06 | Tool Registry | 工具导入与静态识别（语言/入口/依赖/风险/哈希） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `POST /tools/imports`：JSON base64 或本机 `source_path` 只读读取，256 KiB 上限，sha256 幂等；实测 91 B Python → `IMP-3E2B490D36`，`dependencies=["requests"]`、`capability_tags=["network","web"]` |
| TR-07 | Tool Registry | 兼容性健康检查与管理员审批注册 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `health-check` 结论 `adapter_ok/no_runner/not_adaptable/adapter_problem`（实测 `response_cap_bytes=65536`）；`approve` 无 `adapter_ok` → 422；通过后注册进 `test_tools`（实测 `TOOL-WEB-001`），含风险特征则 `risk_level=high` |
| EC-01 | Evidence Center | 执行证据采集与哈希 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `services/evidence_service.py`、`test_evidence_service.py` |
| EC-02 | Evidence Center | 证据与任务 / 隔离环境关联（0006 迁移） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | `alembic` `0006_isolation_evidence_link`；`/health` 返回该 revision |
| EC-03 | Evidence Center | 证据链完整性校验 | NOT_IMPLEMENTED | IMPLEMENTED | IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | 有 SHA-256 存储，但无链式校验接口与篡改检测测试 |
| EC-04 | Evidence Center | 证据导出与报告生成 | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 报告中心（第 10 步）已落地：`reports` 表 + `POST /tasks/{ref}/reports` + Markdown/HTML 导出；报告内容全部取自真实执行记录与证据哈希，详见 EC-06 |
| EC-05 | Evidence Center | 证据中心页面 | IMPLEMENTED | TESTED | IMPLEMENTED | TESTED | TESTED | `EvidenceCenterPage.tsx` |
| EC-06 | Evidence Center | 测试报告中心（第 10 步：生成 / 详情 / 历史 / 导出） | IMPLEMENTED | TESTED | TESTED | TESTED | TESTED | 迁移 `0012_reports`（`reports` 表 + 5 索引）；`POST /tasks/{task_ref}/reports`（仅管理员，非 EXECUTED→409）、`GET /reports`（按项目/任务筛选，非管理员仅见自己项目或自己生成的报告）、`GET /reports/{ref}`、`GET /reports/{ref}/download?format=markdown|html`；报告内 `integrity` 自检 6 项（任务 EXECUTED / 执行记录 / 执行归属 / 步骤完成 / 证据哈希 / 证据归属）；实测 `TASK-0D17D035` → `RPT-19FA11904A`（4 步 / 2 证据 / `content_hash=06d88005…`），Markdown 3060 B、HTML 5182 B；6 条专项测试 + 前端 20 passed；截图 `docs/acceptance/reports-center-20261224.png` |
| OC-01 | Optimization Center | 优化建议生成 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无规则/模型 |
| OC-02 | Optimization Center | 历史执行指标统计 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无聚合表与统计接口 |
| OC-03 | Optimization Center | 优化中心页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `OptimizationCenterPage.tsx` 为占位页 |
| BC-01 | Blockchain & Wallet Security | 钱包账户 / 链 / 合约数据模型 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | `migrations/001–005` 为未纳入 Alembic 的裸 SQL，运行库中不存在；无 ORM 模型 |
| BC-02 | Blockchain & Wallet Security | Permit / Permit2 签名风险分析 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 仅有 SQL 片段，无解析器与 API |
| BC-03 | Blockchain & Wallet Security | TRON 权限与剪贴板劫持检测 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 同上，且 `SCN-WALLET-001.allowed_tools` 为空数组，无法执行 |
| BC-04 | Blockchain & Wallet Security | 签名审计与消息完整性 | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | 无审计服务 |
| BC-05 | Blockchain & Wallet Security | 区块链安全页面 | IN_PROGRESS | NOT_IMPLEMENTED | NOT_IMPLEMENTED | NOT_IMPLEMENTED | IN_PROGRESS | `BlockchainWalletPage.tsx` 为占位页 |

## 4. 平台基线（不计入九大子系统百分比，单独在差距文档追踪）

| 项 | 状态 | 证据 |
| --- | --- | --- |
| 后端基线与 JWT 鉴权 | TESTED | 真实仓库 `pytest backend\tests -q` → **274 passed / 0 failed / 258.29s**（2026-12-24 设备中心批次后全量实测；在 268 条之上新增 `test_redteam_lab.py` 6 条，并把 `test_capability_registry.py` 的硬编码断言改为 10 条可用 / 7 个探针） |
| 前端构建与单测 | TESTED | `npx vitest run --pool=threads --maxWorkers=2` → **41 passed / 6 files**（新增 `redteam.test.tsx` 5 条：设备列表渲染、范围授予调用、任务下发、无权限提示、事件流空态）；`npx tsc --noEmit` exit 0；`npm run build` 通过（29.48s）。**口径说明**：默认 `npm run test:ci`（forks 池）在本机高负载下会 `Failed to start forks worker`，属机器限制，故用 threads 池实测 |
| 数据库迁移 | TESTED | head = `0017_user_display_name`（迁移前自动备份 `test_database.db.bak-20261224174217`）；`migrate upgrade` + `verify` 实测通过（库中 33 张表，新增 `crawl_runs`）；`attack_tools` 32 行、`capability_catalog` 15 行（8 available = 3 执行器 + 5 只读探针）、`analysis_runs` 13 行、`egress_profiles` 2 行、`content_jobs` 3 行、`content_matches` 10 行、`crawl_runs` 5 行（4 EXECUTED / 1 ERROR）、`reports` 1 行、`tool_imports` 1 行、`environment_targets` 3 行、`users` 4 行（新增 `display_name` 列，库仍 33 张表） |
| 执行引擎（步骤 / 异步 / 状态机） | TESTED | `task_steps` 落库 4 步（策略/预检/Runner/证据），`step_started`+`step_finished` 事件成对；`/execute-async` 202 → 收敛 EXECUTED；状态机含 QUEUED/RUNNING/PARTIAL；启动收敛僵尸任务为 UNKNOWN；墙钟型 flaky 用例已改断言并单文件复跑 20 passed |
| 凭据引用中心（后端） | TESTED | `credentials` 表 + 7 条接口；明文秘密字段一律 422；422 响应不再回显提交值（全局脱敏）；轮换/停用/可用性均有专项测试 —— **前端页面未接入，不计为完整功能** |
| 环境识别（A2） | TESTED | 真实 HTTP 指纹（`Server: SimpleHTTP/0.6 Python/3.12.10`、标题 `Directory listing for /`）+ 依赖状态 + 11 条能力逐条可执行性判定；7 条专项测试（可达/不可达/观察者 403/404/停用 409/凭据缺口/无目标告警）；浏览器 dev-admin 实测识别成功并渲染结果面板 |
| 测试报告中心（第 10 步） | TESTED | `reports` 表 + 4 条接口；真实生成 `RPT-19FA11904A`（`TASK-0D17D035`，4 步 / 2 证据，`integrity.passed=true`，`content_hash` 与内容自洽）；Markdown/HTML 导出可用；观察者生成 403、越权查看 403、未执行任务 409、重复生成保留历史；前端 `/reports` 页浏览器实测列表与完整性自检（截图 `docs/acceptance/reports-center-20261224.png`） |
| 三级攻防模式控制器 | TESTED | 迁移 `0013_operation_modes`；5 条接口（切换仅超级管理员）；真机 `LAB-594B794B`：`L1→L2` 200 / `MPV-7782D8A8`、`L2→L1` 200 / `MPV-4522E97A`、`L3` 409（5 项检查失败）、`restore-test` 409（无 Docker）；`TASK-EC61438D` 冻结 L2 后降级提交 403；前端 `/operation-modes` 浏览器实测；**L3 需 Docker 靶场，本机未安装，属 BLOCKED 外部条件** |
| 攻方工具台账与真实探测（A3 第二层） | TESTED | `attack_tools` 32 条种子；`POST /attack-tools/detect` 真实 `shutil.which` + 版本命令探测，本机 installed 3/32（`git 2.56.1.windows.2` / `v22.23.2` / `Python 3.13.16`），`juice_shop`/`webgoat` 无镜像恒 not_installed；能力自然语言字段覆盖 15/15；浏览器实测「工具台账」页签分组/状态/安全边界正确（截图 `docs/acceptance/capability-center-tools-20261224.png`） |
| 目标分析与执行（方案→闸门→执行→留痕） | TESTED | 5 条接口；`RUN-8692F70617`（`http://127.0.0.1:8020/`）EXECUTED 3/3：HTTP 200 + 6 项安全响应头全缺 + robots/security.txt 均 404，`results_hash` 前缀 `051020558ae5d8c6`；畸形输入 `http://.0.0.1:8020/` → 422（原 500 已修，解析异常不再穿透）；网段输入因本机无 Nmap 只给方案；地区输入因无外部测绘数据源全阻断并写明原因；观察者 POST 403 |
| 环境连接测试（TCP） | TESTED | `POST /environments/{id}/connect-test` 真实 socket 连接：开放端口 passed 带耗时、关闭端口 failed 带错误、未登记主机 422；响应固定标注 `credential_used=false`，不做认证结论 |
| 攻击方出口与证书 | TESTED | `egress_profiles` 2 行；真代理 `http://127.0.0.1:8899` 测试 `passed`（`last_test_result` 记真实响应），`GET /egress/exit-ip` 返回 `127.0.0.1`；代理类无 `waiver_acknowledged` → 422；`endpoint` 中 userinfo 已剥除；证书路径与 `verify_tls` 只登记不使用假值；浏览器 `/egress` 实测（截图 `docs/acceptance/egress-profiles-20261224.png`） |
| 图片相似 / 名称匹配 | TESTED | `content_jobs` 3 行全部 EXECUTED；图片 `CJ-93318F4CAB` 3 图比对命中 2（`base.png` 100.00% / `near.png` 92.59%，`diff.png` 未过阈值）；名称 `CJ-7CE7F52CB4`、`CJ-1F4016518F` 各 4 处命中；只填地区 → `BLOCKED` + `region_provider_missing`；未登记主机 422；观察者 POST 403；浏览器 `/content-match` 实测执行并渲染（截图 2 张） |
| 结果自然语言解读 | TESTED | 两处解读接口按真实证据生成四段话；`CJ-93318F4CAB` 解读出最高相似度与来源 URL，并在经代理运行时补"对端 IP 不可校验（已豁免）"；`/target-analysis` 与 `/content-match` 页面均渲染（`InterpretationPanel`，空数据显示降级文案） |
| 爬虫采集（同源真实抓取） | TESTED | `crawl_runs` 5 行（4 EXECUTED / 1 ERROR）；`CR-0901DE7221` 真机 EXECUTED：3 页 `200`（`index/gallery/about`）、3 张图片、4 条链接、关键词「ACME」7 处命中、`robots.mode=parsed` 且 `/private/internal.html` 因 robots 被拦入 `skipped`、`results_hash=ab57770a06d2dbdf…`；`CR-46C44CF38B` 在出口代理 8899 已停时如实记 ERROR；robots 网络不可达（status=0）已改为 `disallow_all` 保守禁止并补 1 条回归；环境 `ENV-D003D8BE` 重新 `/check` → `passed`（9 项全过、`isolation_verified=true`）后才放开闸门；浏览器 dev-admin 在 `/crawler` 走完四步并截图（`docs/acceptance/crawler-run-20261224.png`，修复历史表列宽挤压后重截） |
| 红方设备测试中心（同意优先） | TESTED | 迁移 `0018_redteam_lab` 建 `lab_devices`/`lab_consents`/`lab_tasks`/`lab_events`；`/redteam` 15 条路由 + `/redteam` 页面；真机 `LD-C0600CBA`（windows/DESKTOP-N6KDEMN/Windows 11）登记 → 授予 photo → `clients\windows\agent.py --once` 心跳转 ONLINE → 下发 `LT-EEB76811` → 代理生成合成照片条目 DONE，`evidence.sha256` 前缀 `1aa7d08673457832`；授予 contact 后 `LT-910CE133` 同样 DONE；离线时下发被拒 `device_offline`；设备令牌调 `POST /projects` → 403；`test_redteam_lab.py` 6 条通过；截图 `docs/acceptance/redteam-devices-20261224.png`。**边界**：只接合成数据（`synthetic=true` 强制），无远程命令/文件投递/屏幕采集；iOS/Android 客户端未构建，下载中心如实显示未构建 + 构建命令 |
| 平台限制中心 + 模块权限分配 | TESTED | `services/platform_limits.py` 5 个 key（只读维护 / 要求在线 / 单设备排队上限 3 / 爬虫页数上限 10 / 密码最小长度 8），未落库即默认值、重置=删行回默认；`GET/PATCH /admin/limits`、`POST /admin/limits/reset`、`GET /admin/permissions` 4 条仅超级管理员；`users.permissions` JSON + `role=operator`，中间件 `OPERATOR_WRITE_PREFIXES` 只放 `/api/v1/redteam`；`MAINTENANCE_ALLOWED_WRITE_PATHS` 保留限制接口自身以免维护模式关不掉；`/access-control` 页浏览器实测，截图 `docs/acceptance/access-control-20261224.png` |
| 普通用户（operator）与只读对比 | TESTED | 真机 `yeling-user`（展示名「普通测试用户」/ operator / `permissions=["redteam"]`）登录 `/auth/me` 回 `role=operator` 且可登记设备（截图 `operator-account-20261224.png`）；`yeling-view`（observer）打开 `/access-control` 显示「当前账号没有权限」，写接口全 403（截图 `readonly-no-permission-20261224.png`） |
| 角色权限（管理员 / 观察者） | TESTED | 后端：`users.role` + 中间件统一拦截，观察用户所有写方法 403（登录/改密除外）。前端：顶栏显示"管理员/观察者只读"、观察者首页隐藏"新建测试项目"并显示只读说明。真实浏览器验收：dev-observer 登录后无新建按钮，文案正确 |
| 多账号与开发者广告位 | TESTED | `users` 4 行，其中 `yeling`（夜灵，superuser）与 `yeling-view`（只读访客，observer）为真机经 `POST /admin/users` 创建；夜灵 `/auth/me` → `role=admin`、`is_superuser=true`、`display_name=夜灵`；只读账号写接口全部 403；`0017_user_display_name` 已 `upgrade` + `verify`；前端 36 passed；截图 `login-brand-promo-20261224.png`、`superadmin-yeling-20261224.png`、`readonly-account-20261224.png` |
| 管理员控制台聚合 | TESTED | `GET /admin/dashboard`、`/admin/system` 全部真实表计数，未实现模块显式 `implemented=false`。前端首页已消费该接口：真实浏览器验收显示"项目 1 / 环境 1 / 工具 3 / 环境 pending_check × 1 / 数据来源 9 张表"，创建项目后计数由 0 变 1 |
| 攻方能力统一接口（A1） | TESTED | 迁移 `0010_capability_registry`（0019 追加 2 条能力行）；`/capabilities` 4 接口；`capability_catalog` 17 行 = **10 条 available**（3 Runner + 7 只读探针）+ 7 条 planned；真实冒烟三态齐备（`executed` / `not_implemented` / `error`）；观察者调用 403；21 条专项测试（断言已改为 10/7） |
| 工具接入中心第一层（A3） | TESTED | 导入 → 静态识别 → 健康检查 → 审批注册全链路真实跑通（`IMP-3E2B490D36` → `adapter_ok` → `approved` → `TOOL-WEB-001`）；未过检查审批 422；观察者导入 403；**隔离试跑与前端页面未做** |
| 开发监控（非产品） | TESTED | `development-monitor` 自测 48 passed；仅监听 `127.0.0.1:8787`；文件监听/测试采集/AI 任务/Git 采集 4 条已实测，浏览器端可视化验收未做 |
| 开发工具链 | NOT_IMPLEMENTED | `development-tools/` 不存在；环境体检、仓库扫描、质量 gate、E2E 均无脚本（见 `DEV_INFRA_AUDIT.md`） |
| CI 流水线 | BLOCKED | 仓库无 `.git/`、无 `.github/`，文档所述 GitHub Actions 运行记录在本机不可复核 |
| 版本管理（Git） | BLOCKED | 无 `.git/`；`git init` 需用户批准（见 `NEXT_DEVELOPMENT_ROADMAP.md` §2.1） |

## 5. 变更纪律

1. 任何功能状态变化，必须同时更新本表对应行，禁止只在代码里改而不改矩阵。
2. 只有**真实执行并通过**的测试才能标 `TESTED`，禁止按"代码写完了"直接标。
3. 只有按 `攻方最终落地能力说明.md` 完成端到端验收（含证据路径）才能标 `VERIFIED`。
4. 每次更新在下方追加一行记录。

## 6. 更新记录

| 日期 | 变更 | 依据 |
| --- | --- | --- |
| 2026-12-24 | 首次建立矩阵，48 项功能，依据仓库实测盘点 | `PROGRESS_GAP_ASSESSMENT.md` v2.0、后端 140 passed、前端 15 passed、45 条 API 路径实测 |
| 2026-12-24 | 第二批次：基线更新为 152 passed / head 0008 / 20 张表；新增"凭据引用中心（后端）""环境连接测试（TCP）"两行 | 后端全量实测 152 passed；`migrate verify` at `0008_credentials`；`test_credentials.py` 8 passed |
| 2026-12-24 | 第三批次：基线 157 passed / head 0009；新增"角色权限（后端）""管理员控制台聚合（后端）"两行 | 后端全量实测 157 passed；`migrate verify` at `0009_user_role`；`test_admin_permissions.py` 5 passed |
| 2026-12-24 | 第三批次收尾：清掉两条误判源——① flaky 墙钟断言改为行为断言（不再按秒判超时）② 监控上报端把 `suite=frontend` 误交 pytest 解析器、把"Test Files 4 passed"记成 4 条通过；两处各补回归 | 修完复跑 `--suite all`：backend 157 passed / frontend **15 passed**（不再误报 4）/ monitor 48 passed，三者 exit 0 |
| 2026-12-24 | 第三批次界面：首页消费 `/admin/dashboard`；顶栏与首页按 `role` 显示"管理员/观察者只读"、观察者隐藏新建入口；前端测试 15→17 | 真实浏览器验收（dev-admin / dev-observer 各登录一次）：管理员面板显示项目 1 / 环境 1 / 工具 3 / pending_check × 1 / 9 张来源表；观察者无"新建测试项目"、显示只读说明；`npm run build` 通过 |
| 2026-12-24 | A2 批次：基线 193 passed / head 0011；AS-08、AS-09 由 NOT_IMPLEMENTED 更正为 TESTED（此前矩阵与真实 `task_steps`/`execute-async` 不一致，本轮按实测更正）；新增 AS-14「环境连接与识别」行与「环境识别（A2）」基线段 | 后端全量 193 passed（281.35s）；`test_environment_recognition.py` 7 passed；`test_migrations.py` HEAD 改 0011 并断言两列；真实 API 识别 `ENV-D003D8BE` + 浏览器识别成功；`npm run build` 通过 |
| 2026-12-24 | 第四批次：基线 178 passed / head 0010 / 22 张表；新增 AS-12、AS-13、TR-06、TR-07 四行，TR-05 明确"只落盘不执行"；基线新增"攻方能力统一接口""工具接入中心第一层"两行 | 后端全量实测 178 passed（复跑 131.24s）；`migrate verify` at `0010_capability_registry`；`test_capability_registry.py` 21 passed；真实 API 冒烟（uvicorn 8010 + 本机静态 8020）通过 |
| 2026-12-24 | 报告中心批次：基线 199 passed / head 0012 / 23 张表；EC-04 由 IN_PROGRESS 升为 TESTED；新增 EC-06「测试报告中心」行与「测试报告中心（第 10 步）」基线段 | 后端全量 199 passed（147.81s）；`test_reports.py` 6 passed；`test_migrations.py` HEAD 改 0012 并断言 `reports` 表与索引；真实 API 生成 `RPT-19FA11904A` + 下载 md/html；前端 20 passed、build 通过；浏览器 dev-admin 实测 `/reports` 列表与详情完整性自检 |
| 2026-12-24 | 三级模式批次：新增 AS-15「三级攻防模式控制器」；基线 206 passed / 22 passed / head 0013 / 27 张表；新增设计定稿 `docs/planning/ATTACK_DEFENSE_MODES_AND_TOOLCHAIN.md`（含真机工具盘点：仅 Git 已装，Docker/Nmap/ZAP/Syft/Grype/Wazuh 缺失） | 后端 206 passed（178.64s）；`test_operation_modes.py` 7 passed；`test_migrations.py` HEAD 改 0013 并断言 4 张新表与 3 个新列；真机 API 切 L2、拒 L3、拒恢复验证、降级后任务 403；前端 22 passed、build 21.11s；dev-admin 浏览器验收 `/operation-modes` |
| 2026-12-24 | 工具台账+目标分析批次：新增 AS-16「攻方工具台账与真实探测」、AS-17「手动输入→方案分析→执行→结果」两行；基线 223 passed / 27 passed / head 0014 / 29 张表；基线表新增「攻方工具台账」「目标分析与执行」两行；`docs\工具` 四份红方工具文档已作为能力与安全边界来源 | 后端 223 passed（187.15s），其中 `test_attack_tools_and_plans.py` 17 passed；`test_migrations.py` HEAD 改 0014 并断言 2 张新表与 5 个新列；`migrate verify` at 0014；真机 `RUN-8692F70617` EXECUTED 3/3、`RUN-AF6A19DFD0` 与 `RUN-5B9778725A` 同口径复现；浏览器 dev-admin 在 `/target-analysis` 与 `/capabilities#工具台账` 实测（截图 3 张）；本轮修掉畸形主机名导致的 HTTP 500（`resolve_host_ips` 捕获 `UnicodeError`/`OSError`，非法主机名改 422）并补 2 条回归 |
| 2026-12-24 | 出口 + 内容匹配批次：新增 AS-18「攻击方出口与证书」、AS-19「图片相似 / 名称匹配」、AS-20「结果自然语言解读」三行；基线段新增「攻击方出口与证书」「图片相似 / 名称匹配」「结果自然语言解读」三行；基线 243 passed / 31 passed / head 0015 / 32 张表 / 96 路径 | 后端 243 passed（236.49s），其中 `test_egress_and_content_match.py` 20 passed；`test_migrations.py` HEAD 改 0015 并断言 3 张新表；`migrate verify` at 0015；真机：代理 8899 测试通过（`EGR-D4DE3642BA`）、出口 IP `127.0.0.1`、图片任务 `CJ-93318F4CAB` 命中 100.00%/92.59%、名称任务 `CJ-1F4016518F` 命中 4 处、只填地区被 `BLOCKED`；浏览器 dev-admin 在 `/egress` 与 `/content-match` 实测并截图 3 张；矩阵解析 `overall=47.1`、58 项（30 达成 / 8 部分 / 20 未开始） |
| 2026-12-24 | 缺陷修复：`GET /api/v1/tools/runners` 真机 500（浏览器控制台暴露，`backend/api/v1/tools.py:88` 读 `RunnerMetadata.authorization_requirement`，字段不存在） | 给 `backend/services/runners/base.py::RunnerMetadata` 补 `authorization_requirement` 字段（默认文案「环境须 authorized + isolated/strict，目标须已登记并通过 DNS 固定校验」）；新增 `backend/tests/test_tool_runners_endpoint.py` 3 条（200 + 字段与注册表一致 + 未登录 401）；全量后端 **246 passed / 310.78s**；重启 uvicorn 后真机 `GET /api/v1/tools/runners` → **200**，返回 3 个 Runner 且每条都带授权要求文案 |
| 2026-12-24 | 爬虫批次：新增 AS-21「爬虫采集」行；基线段新增「爬虫采集（同源真实抓取）」行；基线 262 passed / 33 passed / head 0016 / 33 张表 / 101 路径 | 后端 262 passed（255.87s），其中 `test_crawler.py` 16 passed（含新增的 robots status=0 保守禁止回归）；`test_migrations.py` HEAD 改 0016 并断言 `crawl_runs` 22 列与 2 个索引；`migrate verify` at 0016；真机 `CR-0901DE7221` EXECUTED 3 页/3 图/4 链接/命中 7 处、`/private` 被 robots 拦截；失败样本 `CR-46C44CF38B` 如实记 ERROR；环境 `ENV-D003D8BE` 重跑 `/check` → passed；浏览器 dev-admin 在 `/crawler` 四步实测并截图；前端 33 passed / 84.62s，`tsc --noEmit` 无输出 |
| 2026-12-24 | 账号 + 广告位批次：账号能力属平台级（矩阵仅统计九大子系统），故记入基线段新增「多账号与开发者广告位」行，不新增 AS 行（与「角色权限」「管理员控制台聚合」同口径）；基线 268 passed / 36 passed / head 0017 / 33 张表 / 103 路径 | 后端 268 passed（383.75s），其中 `test_admin_users.py` 6 passed；`test_migrations.py` HEAD 改 0017 并断言 `users.display_name`；`migrate upgrade` 实测到 `0017_user_display_name`（先自动备份）；真机经 `POST /admin/users` 建 `yeling`（夜灵/superuser）与 `yeling-view`（只读访客/observer）：夜灵 `/auth/me` 回 `display_name=夜灵`、`/admin/users` 200，只读账号 `POST /projects`、`GET /admin/users`、`PATCH` 全 403；前端 `brand.test.tsx` 3 条，全量 36 passed / 153.29s，`tsc --noEmit` exit 0；浏览器 CDP 截图 3 张（登录页广告位 / 夜灵顶栏 / 只读横幅），并修掉侧栏广告位被菜单挤出可视区的问题（菜单独立滚动 + 广告位固定底部） |
| 2026-12-24 | 设备中心 + 限制中心批次：基线 274 passed / 41 passed / head 0019 / 38 张表 / 119 路径；平台基线段新增「红方设备测试中心（同意优先）」「平台限制中心 + 模块权限分配」「普通用户（operator）与只读对比」三行；「攻方能力统一接口」改为 17 行 / 10 available（3 Runner + 7 探针）；九大子系统行不变，故总体仍 47.6% | 后端全量 274 passed（258.29s），其中 `test_redteam_lab.py` 6 passed、`test_capability_registry.py` 21 passed（改 10/7）；`test_migrations.py` HEAD 改 0019 并断言 0018/0019 结构；`migrate upgrade` 实测到 `0019_recon_cookie_redirect`（迁移前自动备份 `test_database.db.bak-20261224181825` / `...182058`）；真机链路两轮（photo/contact）DONE 且证据哈希落库；前端 41 passed / 6 files（threads 池）、`tsc --noEmit` exit 0、`npm run build` 29.48s；浏览器 CDP 截图 4 张 |
