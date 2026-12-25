# DOC 缺失功能清单（TASK-DOC-001）

口径：`backend/api/v1/developer_center.py::NOT_IMPLEMENTED` 共 19 项。本文只剖析其中**项目业务侧的 9 项**（TASK-AUTH-002 报告曾按 8 项计，差异原因见 `DOC_CURRENT_IMPLEMENTATION_AUDIT.md` §4）。其余 10 项（`providers`、`tools`、`workflows`、`monitoring`、`security_center`、`network_services`、`system_config`、`automation_tests`、`runtime_diagnostics`、`deploy_management`）属平台级 roadmap，不在本任务改造范围，仅在 §3 说明与本文条目的关系。

每项统一回答六问：应该实现什么 / 有无数据模型 / 有无前端页面 / 缺的服务逻辑 / 是否必须持久化 / 优先级。

---

## F-01 外部项目登记（`external_projects`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 把"不在本仓库里的项目"（UDA-Manager 等）登记进 DOC，作为可授权、可观测的对象 |
| API | ❌ 无 |
| 数据模型 | ❌ 无。现有 `test_campaigns` 只能表达"本平台内的项目"，无 `repo_url`/`kind`/`external_id` |
| 前端页面 | ❌ 无 |
| 缺的服务 | 登记服务、连通性探测、与 `project_memberships` 的映射 |
| 是否必须持久化 | **是**（否则重启即丢，且无法审计） |
| 优先级 | P3。与 PI-001 合并做：`project_profiles.source_kind ∈ {local_repo, remote_git, external_system, browser_extension}` 即可覆盖，不必单开一张"外部项目表" |

## F-02 项目源码分析（`source_analysis`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 给定源码根目录/仓库，识别语言构成、依赖清单、入口文件、模块调用关系、构建方式、运行要求 |
| API | ❌ 无。`/analysis/runs` 是**目标方案分析**（输入是 IP/URL，产出是侦察步骤），不是源码分析 |
| 数据模型 | ❌ 无。`analysis_runs` 的 `input_type` 是 `ip/domain/url/...`，与源码无关 |
| 前端页面 | ❌ 无（`TargetAnalysisPage` 名字接近但语义不同） |
| 缺的服务 | 语言探测、依赖解析（package.json / requirements.txt / go.mod / pom.xml / Cargo.toml / *.csproj / build.gradle / Podfile）、入口识别、模块图生成 |
| 是否必须持久化 | **是**（扫描结果要给后续任务与报告复用） |
| 优先级 | **P0**（PI-001 主体） |

## F-03 项目情报（`project_intelligence`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 把"项目档案 + 源码扫描 + 依赖 + 风险"汇总为可查询的项目情报视图，支持按技术栈/风险维度检索 |
| API | ❌ 无 |
| 数据模型 | ❌ 无（可由 F-02 的结果视图派生，不一定要独立表） |
| 前端页面 | ❌ 无 |
| 缺的服务 | 聚合查询 + 检索 |
| 是否必须持久化 | **否**——优先做成 F-02 结果的**视图/物化查询**，避免为检索再造一份数据 |
| 优先级 | P1（在 F-02 落地之后） |

## F-04 LLM 调用记录（`llm_call_records`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 每次模型调用落一条：provider、model、prompt tokens、completion tokens、耗时、状态、错误、关联 project/task |
| API | ❌ 无 |
| 数据模型 | ❌ 无。现有 `api_calls` 记录的是 HTTP 端点调用（method/path/status/latency），无 token/模型维度 |
| 前端页面 | ❌ 无（`DeveloperCenterPage` 的"调用记录"页签只展示 `api_calls`） |
| 缺的服务 | Provider 客户端封装、调用埋点、成本估算 |
| 是否必须持久化 | **是**（成本与审计刚需） |
| 优先级 | **P1**（与 F-06 同批） |

## F-05 工具健康检查（`tools` 平台侧）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 对已注册工具定期/手动探测可用性（二进制是否存在、端点是否可达、版本是否匹配），保留检查历史 |
| API | 🟡 部分：`/capabilities` 与 `/attack-tools` 提供**只读探测字典**，无"工具健康检查"接口 |
| 数据模型 | ❌ 无 `tool_health_checks` 表 |
| 前端页面 | 🟡 `ToolRegistryPage.tsx` 展示工具列表，无健康状态列 |
| 缺的服务 | 探测执行器 + 结果落库 + 失败告警 |
| 是否必须持久化 | **是**（要历史趋势） |
| 优先级 | P2。可复用 `test_tasks` 跑探测、结果写 `evidence_records`，代价更小 |

## F-06 llama.cpp / OpenAI 兼容模型服务接入

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 配置一个 OpenAI 兼容端点（`base_url` + `api_key` + `model`），做连通性/健康检查、推理调用、超时与错误处理、按项目授权调用、记录调用审计 |
| API | ❌ 无。全仓无 `openai`/`llama`/`ollama` 客户端代码 |
| 数据模型 | ❌ 无 provider/config 表 |
| 前端页面 | 🟡 `SettingsPage.tsx` 有 `disabled` 的"本地模型服务（llama.cpp）"占位；`DashboardPage.tsx` 显示"llama.cpp/OpenHands/Gemini CLI 均未配置" |
| 缺的服务 | 见下 §1 详细设计要点 |
| 是否必须持久化 | **是**（配置 + 调用记录） |
| 优先级 | **P1** |

### §1 llama.cpp 接入的真实约束（核查结论）

- llama.cpp 的 `llama-server` 提供 **OpenAI 兼容** `/v1/chat/completions`、`/v1/models`、`/v1/embeddings`。因此实现应绑定"OpenAI 兼容协议"，而**不是**绑定 llama.cpp 品牌；同一套客户端要能指向 llama.cpp、vLLM、Ollama、商业 API。
- 现状硬事实：仓库内**零**模型客户端代码，`grep -l "llama\|openai\|ollama"` 在 `backend/` 只命中 `developer_center.py` 的注释。所以这不是"接线"，是"从零实现"。
- 必须做成可降级：模型不可用时，DOC 的审计/情报能力必须仍能工作（纯静态分析路径），不得因模型离线而阻塞。
- 权限边界（用户明确要求）：AI **只能**产出建议与文本，**不得**绕过 `AuthzContext` 直接改生产配置或触发部署。实现上，模型能力只以"返回建议 JSON"的形式存在，落库/配置变更必须走现有管理员接口并再次鉴权。

## F-07 构建任务（`build_jobs`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 按项目技术栈执行构建命令（npm build / pytest / go build / gradle assemble），记录命令、退出码、日志、产物 |
| API | ❌ 无 |
| 数据模型 | ❌ 无 |
| 前端页面 | ❌ 无 |
| 缺的服务 | 命令白名单 + 子进程执行 + 日志流 + 超时/取消 |
| 是否必须持久化 | **是** |
| 优先级 | P2。应先做"只读命令探测"（`git status`、`npm --version`），再放开构建 |

## F-08 测试调度（`test_jobs`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 在 DOC 内触发并跟踪仓库自测（后端 pytest / 前端 vitest / 监控自测），产出通过率与失败清单 |
| API | ❌ 无 |
| 数据模型 | ❌ 无 |
| 前端页面 | ❌ 无 |
| 缺的服务 | 测试进程管理、结果解析（junit xml / 文本）、历史趋势 |
| 是否必须持久化 | **是** |
| 优先级 | P2。当前这些测试是**人工在终端跑**，结论只存在于报告里，这是 DOC 作为"统一入口"的明显缺口 |

## F-09 部署管理（`deploy_management` / `deploy_jobs`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 部署配置（目标主机/容器/端口）、发布记录、版本号、回滚状态 |
| API | ❌ 无。仅有 `python -m backend.db.migrate verify/upgrade` 与 `scripts/audit/probe_*` |
| 数据模型 | ❌ 无 |
| 前端页面 | ❌ 无 |
| 缺的服务 | 部署执行器、健康校验、回滚 |
| 是否必须持久化 | **是** |
| 优先级 | P3。且**必须先有真实部署目标**，否则做了也是空壳（本机无生产库、无远程主机凭据） |

## F-10 运行日志（`runtime_logs`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 采集后端/监控进程的 stdout/stderr、容器日志，按项目+时间检索 |
| API | 🟡 `GET /developer-center/project/logs` 返回的是**业务事件**（`task_events` 等计数与条目），不是进程日志 |
| 数据模型 | ❌ 无 `runtime_logs` 表 |
| 前端页面 | 🟡 `BlueTeamLogsPage.tsx` 展示业务日志 |
| 缺的服务 | 日志采集通道（文件 tail / docker logs）、轮转、索引 |
| 是否必须持久化 | **是**，但要注意体量——建议先落"按需 tail + 时间窗"，不做全量入库 |
| 优先级 | P2 |

## F-11 错误日志 / 异常聚合（`error_logs`）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 捕获未处理异常、聚合相同堆栈、按项目标记、产生告警条目 |
| API | ❌ 无（FastAPI 异常处理器只返回 500/4xx，不落库） |
| 数据模型 | ❌ 无 |
| 前端页面 | ❌ 无 |
| 缺的服务 | 全局异常中间件 + 指纹聚合 + 告警通道 |
| 是否必须持久化 | **是** |
| 优先级 | P1（成本低、收益高：一个中间件 + 一张表就能消除"线上报错没人知道"的盲区） |

## F-12 定时/事件触发调度（`automation_tests` 的底座）

| 项 | 内容 |
| --- | --- |
| 应该实现什么 | 按 cron 或事件触发任务（每日体检、依赖更新检测、定期扫描） |
| API | ❌ 无 |
| 数据模型 | ❌ 无 `schedules` 表 |
| 前端页面 | ❌ 无 |
| 缺的服务 | 调度器（全仓无 `apscheduler`/cron 实现） |
| 是否必须持久化 | **是**（否则重启丢任务） |
| 优先级 | P3。手动触发已能覆盖当前使用强度 |

## §3 与平台级 10 项的关系

`providers`（F-06 的上层）、`tools`（F-05 的上层）、`monitoring`（实时事件流，依赖 F-10）、`deploy_management`（F-09）、`automation_tests`（F-12）、`runtime_diagnostics`（依赖 F-10/F-11）、`security_center`、`network_services`、`system_config`、`workflows` 属于平台 roadmap，本文只把其中与"项目业务闭环"直接相关者拆出为 F-01…F-12。**不建议**为了"让开发中心每项都有表"而新增无消费方的表——本文已按"是否必须持久化"逐项标注，`F-03 项目情报` 明确判为"不必独立建表"。

## §4 优先级汇总

| 优先级 | 条目 | 理由 |
| --- | --- | --- |
| P0 | F-02 源码分析 | PI-001 主体，没有它项目档案是空的 |
| P1 | F-03 项目情报（视图）、F-04 LLM 调用记录、F-06 模型接入、F-11 错误日志 | 成本可控、直接消除盲区 |
| P2 | F-05 工具健康、F-07 构建、F-08 测试调度、F-10 运行日志 | 需要执行器与日志通道，工作量中等 |
| P3 | F-01 外部项目、F-09 部署、F-12 调度 | 依赖外部前提（真实部署目标、使用强度） |
