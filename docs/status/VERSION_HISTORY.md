# MyRemote-Admin-1.0 版本历史记录（VERSION_HISTORY）

本文档是项目版本历史的主要索引，记录每个开发阶段的基线、提交、验证结果与后续阶段。所有 Commit SHA 均保存完整值，不使用短 SHA。

## 版本记录规则

从 Phase 1.2.3 开始，后续每个开发阶段必须遵循以下规则：

1. 开发开始前确定 Git 基线 SHA。
2. 每个阶段必须有唯一阶段编号。
3. 每阶段必须新增或更新阶段报告。
4. 每阶段必须更新 `VERSION_HISTORY.md`。
5. 每阶段必须更新 `MILESTONE_PROGRESS.md`。
6. 每阶段必须更新 `PROGRESS_GAP_ASSESSMENT.md`。
7. 代码修改与文档修改必须一起提交。
8. 测试结果必须引用真实 GitHub Actions 运行记录。
9. 未通过验收的阶段不得标记为完成。
10. 不得覆盖历史版本记录。
11. 版本历史必须包含完整 Commit SHA，不得只保存短 SHA。

## 版本历史总表

| 版本编号 | 开发阶段 | Commit SHA（完整） | 提交日期 | 核心修改内容 | 修改文件范围 | 后端测试结果 | 前端构建结果 | GitHub Actions 链接 | 验收状态 | 后续阶段 |
|---|---|---|---|---|---|---|---|---|---|---|
| Phase 1.2.1 | 历史开发阶段 Runner 宽松配置（已废弃） | `73aa8ffe2cf06f60344315cb9ba949e4a418a7e1`（主提交；后续修正见 `505356ca0f626a1795c0bb24111cabd47c49cd1d`） | 2026-12-21 | 为开发阶段放宽 Runner、Policy Engine、Executor、环境检查限制；放松超时、请求次数、文件大小、隔离与授权校验。该宽松策略已被 Phase 1.2.2 取代。 | `backend/core/config.py`、`backend/services/environment_service.py`、`backend/services/policy_engine.py`、`backend/services/executor.py`、`backend/services/runners/base.py`、`PHASE_1_2_1_RUNNER_DEVELOPMENT_UNRESTRICTED_REPORT.md` | 历史阶段未形成当前严格验收记录（报告已标注部分测试预期需适配，且未运行 GitHub Actions 验收） | 未记录 | 无对应验收运行记录 | 已废弃：宽松配置不代表当前有效安全配置，已被 Phase 1.2.2 取代 | Phase 1.2.2 |
| Phase 1.2.2 | 后端执行核心稳定性与安全边界修复 | `b5c798a9bc255b25bb8ec3694d8e771221e40c77` | 2026-12-22 | 恢复严格 `environment_service` / `policy_engine` / `executor`；重写真实 `HttpBudget`（请求计数、真实 GET/POST/JSON/multipart、Bearer Token、超时、响应大小限制、禁止重定向与环境代理、客户端关闭）；恢复 DNS/IP 固定、实际对端 IP 校验与 HTTPS SNI/证书验证；统一 `guard → execute → cleanup` 生命周期并保留 `RunnerResult.cleanup`；Executor 恢复 Policy Engine 强制授权与 `policy_denied` 事件；移除失效的 `llama.cpp` gitlink；新增 16 项专项测试。 | 11 个文件：`.gitignore`、`backend/core/config.py`、`backend/services/environment_service.py`、`backend/services/executor.py`、`backend/services/policy_engine.py`、`backend/services/runners/authz.py`、`backend/services/runners/base.py`、`backend/services/runners/data_integrity.py`、`backend/services/runners/web_security.py`、`backend/tests/test_phase_1_2_2_hardening.py`、`llama.cpp`（gitlink 移除） | **115 passed, 0 failed**（GitHub Actions 实测） | **Build passed**（`npm ci && npm run build`） | [运行 51135228118](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51135228118) | 已通过：必需 Job（Backend tests、Frontend type-check and build）全部成功 | Phase 1.2.3 |
| Phase 1.2.3 | HTTP 执行预算完善与项目版本文档统一 | `42a243dbf47f7870b3720cc7f263943de2846388` | 2026-12-22 | 新增 `EXECUTION_MAX_RESPONSE_BYTES`（默认 65536）统一响应上限；`HttpBudget` 默认响应限制、系统硬上限钳制、流式响应读取与超限即断、上传文件总大小与流有界读取预检；三个内置 Runner 统一预算参数；Executor 证据保存失败显式降级记录并补齐执行关联字段；新增 20 项专项测试；建立版本历史、Phase 1.2.2 报告，更新里程碑、差距分析、Phase 1.2.1 过时标注与部署基线文档。 | 14 个文件：`backend/core/config.py`、`backend/services/runners/base.py`、`backend/services/runners/web_security.py`、`backend/services/runners/authz.py`、`backend/services/runners/data_integrity.py`、`backend/services/executor.py`、`backend/tests/factories.py`、`backend/tests/test_phase_1_2_3_budget.py`（新增）、`VERSION_HISTORY.md`（新增）、`PHASE_1_2_2_EXECUTION_CORE_HARDENING_REPORT.md`（新增）、`PHASE_1_2_1_RUNNER_DEVELOPMENT_UNRESTRICTED_REPORT.md`、`MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md`、`项目部署核心.md` | **135 passed, 0 failed**（GitHub Actions 实测：135 passed, 1 warning in 79.76s） | **Build passed**（`npm ci && npm run build`） | [运行 51150449017](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51150449017) | 已通过：Backend tests (pytest) 与 Frontend type-check and build 全部成功 | Phase 1.3（前端与后端真实业务集成） |

| Phase 1.3 | 前端与后端真实业务集成 | `dd80b63a423a0e9c6fdec38c95958ba6faafa24c`（功能提交；文档同步提交 `65fdc8f7369d7e5646b91f5d534008dabcb3e764`） | 2026-12-22 | 统一 API 类型与错误处理，补齐环境 `isolation_evidence` 与目标 `verified_ips`/`verified_at` 展示；Dashboard 移除演示防御数据并标注“尚未连接”；Policy Center 改为真实策略评估记录与任务审批；7 个未实现业务中心统一为“尚未接入”状态页；删除全部前端 Mock 与假写入；路由懒加载与 vendor 拆分；引入 Vitest + RTL（15 项测试）；新增 5 项后端 Phase 1.3 集成回归测试与 `pytest.ini`；升级 `vite` / `@vitejs/plugin-react` / `react-router-dom` 修复 4 项 npm 漏洞（修复后 0）；CI Actions 升级至 Node 24 运行时并新增前端测试步骤。 | 后端 `backend/tests/test_phase_1_3_api_integration.py`、`pytest.ini`；前端 `package.json`、`package-lock.json`、`vite.config.ts`、`vitest.config.ts`、`src/router/index.tsx`、`src/types/api.ts`、`src/services/*`、`src/layouts/AdminLayout.tsx`、`src/pages/*`、`src/components/ModuleStatusPage.tsx`、`src/test/*`、删除 `src/mock/*`、`src/hooks/useDemoAction.ts`、`src/types/index.ts`；`.github/workflows/ci.yml`；文档 `PHASE_1_3_FRONTEND_BACKEND_INTEGRATION_REPORT.md`、`PHASE_1_2_3_HTTP_BUDGET_AND_DOCS_REPORT.md`、`frontend/API_PAGE_MATRIX.md`、`VERSION_HISTORY.md`、`MILESTONE_PROGRESS.md`、`PROGRESS_GAP_ASSESSMENT.md`、`项目部署核心.md` | **140 passed, 0 failed**（本地实测；CI 实测通过） | **通过**（类型检查、`npm run test:ci` 15 passed、`vite build` 通过；拆分后最大块 `vendor-antd` 493.50 kB） | [运行 51175187436](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51175187436) | 已通过：Backend tests (pytest) 与 Frontend tests, type-check and build 全部成功 | Phase 1.4（完整安全测试执行闭环） |

## 本机开发批次记录（2026-12-24，无 Git 基线，SHA 不可用）

> 仓库当前**无 `.git/`**，无法提供 Commit SHA 与 Actions 链接；以下批次以"迁移版本 + 实测数字"作为唯一定位方式，测试数字全部来自本机真实执行。

| 批次 | 迁移 | 核心内容 | 实测基线 |
|---|---|---|---|
| 开发管理中心 P1 第二轮（八批次对齐：受控扫描 + 观测/审计/模块统计补全） | `0021_developer_center_alignment`（head，`down_revision=0020_developer_center_core`；只增量加列 + 回填，不重写 0020） | `api_endpoints` 加 `auth_type`/`permission_level`/`discovery_source`/`is_active`/`metadata_json`（共 24 列）；`api_calls` 加 `actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`（18 列）；`audit_log` 加 `actor_type`/`source_ip`（15 列）；注册器新增 `AUTH_TYPE_BY_KIND`/`PERMISSION_LEVEL_BY_KIND`、请求匹配索引（`build_request_index`/`match_request`/`request_index_size`）与 `rescan()`；观测新增 `classify_path`（静态/健康检查单列）、`actor_type_of`、端点关联缓存，中间件提前注入 `correlation_id`；审计 `write_audit(request=...)` 自动补 correlation_id + 直连 `source_ip`，脱敏规则改按整名/后缀/前缀判断（修掉 `authorization_requirement` 被误脱敏）；新增 `PUT /tools/{ref}` 启停审计；Developer Center 增 `GET /modules` 与 `POST /endpoints/scan`（进程内锁 + 自审计 + 失败 500），`overview`/`endpoints`/`calls`/`audit` 扩字段与过滤；前端加"重新扫描"与模块统计 Tab；测试 `test_developer_center.py` 14 条、`test_migrations.py` 增 0021 升降级、`developerCenter.test.tsx` 5 条；验收脚本升到 v2（30 checks） | 后端 **295 passed / 300.88s**；前端 46 passed / 7 files（132.42s）、`tsc --noEmit` exit 0、`npm run build` 27.64s；head `0021`；41 张表；**150 方法级端点 / 126 唯一路径**（权限 SUPERUSER 17 / ADMIN 28 / AUTHENTICATED 94 / DEVICE_TOKEN 3 / PUBLIC 8 / UNKNOWN 0）；连续 3 次重启 `inserted=0 updated=0 removed=0 active=150`；真机验收 `p1_acceptance.py` → **PASS（30 checks）**；矩阵 47.6%（59 项，0 告警） |
| 开发管理中心 P1（数据底座 + 只读入口） | `0020_developer_center_core` | `api_endpoints`/`api_calls`/`audit_log` 三表 + 索引；启动快照注册（`walk_routes` 前缀累加兼容 FastAPI 0.168.4 `_IncludedRouter`、AST 权限推断、幂等 + 失效标记）；请求观测中间件（`X-Request-ID` 生成与回显、异步队列 200 条/0.5s 批量落库、跳过 developer-center 自身）；审计写入函数 + 4 个接入点（`limits.update`/`limits.reset`/`user.create`/`user.update`，敏感字段 `[REDACTED]`、限 4KB）；5 条只读接口（`overview`/`endpoints`/`endpoints/{identity}`/`calls`/`audit`）；前端 `/developer-center`（总览 4 卡 + 接口清单/调用记录/审计记录 Tab + 未实现 11 项显式列出）；新增测试 `test_developer_center.py`(9) 与 `developerCenter.test.tsx`(3) | 后端 **289 passed / 274.24s**；前端 44 passed / 7 files（144.76s）、`tsc --noEmit` exit 0、`npm run build` 43.75s；head `0020`；41 张表；**148 方法级端点 / 124 唯一路径**；快照幂等 `refreshed 148 / changed 0 / removed 0`；真机验收 `p1_acceptance.py` → PASS（7 checks）；矩阵 47.6%（59 项，九大子系统未变） |
| 云端公网入口 + 开发管理中心 P0 | 无新迁移（head 仍 `0019_recon_cookie_redirect`） | 云端运行时判定与监听自适应（`detect_cloud_runtime` / `resolved_host` / `PORT`）、预览域名 CORS 正则（`CORS_ORIGIN_REGEX` / `origin_allowed`）、vite `0.0.0.0:5173` + `strictPort` + `allowedHosts` + 云端 HMR + `BACKEND_URL`、`.devcontainer/`（5173 public / 8000 private）、`scripts/start_cloud.sh`、`backend/tests/test_cloud_entry.py`(6)；开发管理中心只做 P0 只读审计与设计（`docs/status/DEVELOPER_CENTER_IMPLEMENTATION.md`），**零功能实现** | 后端 **280 passed / 263.51s**；前端 41 passed / 6 files（90.07s）、`tsc --noEmit` exit 0、`npm run build` 27.25s；监控 48 passed / 8.58s；head `0019`；38 张表；119 路径；矩阵 47.6%（59 项，未变）；真机验证 `0.0.0.0:8000` / `127.0.0.1:8011` / 预览域名首屏 200 + 登录 200 / `evil.example.com` 无 ACAO |
| 设备中心 + 限制中心 | `0018_redteam_lab` → `0019_recon_cookie_redirect` | 同意优先设备测试中心（`lab_devices`/`lab_consents`/`lab_tasks`/`lab_events`、`/redteam` 15 路由、`/redteam` 页、Windows 真实代理）；平台限制中心（`platform_limits` + `/admin/limits` 3 条 + `/admin/permissions`）；`users.permissions` + `operator` 角色；`/access-control` 页；`web.cookie_attributes`、`web.redirect_behavior` 两条只读探针 | 后端 274 passed / 258.29s；前端 41 passed / 6 files（threads 池）；head `0019_recon_cookie_redirect`；38 张表；119 路径；矩阵 47.6%（59 项） |
| 多账号 + 广告位 | `0017_user_display_name` | 超级管理员「夜灵」+ 只读访客、账号三接口、登录页与侧栏开发者广告位 | 后端 268 passed；前端 36 passed；head 0017；33 张表；103 路径 |
| 爬虫采集 | `0016_crawler_runs` | 同源 BFS 真实抓取、robots 逐条判定、`/crawler` 页四步 | 后端 262 passed；前端 33 passed；head 0016 |
| 出口 + 内容匹配 + 解读 | `0015_egress_and_content_match` | `egress_profiles`、`content_jobs`/`content_matches`、`services/interpret.py`、`/egress` 与 `/content-match` 页 | 详见 `FEATURE_ACCEPTANCE_MATRIX.md` 更新记录（该批次实测数字以当时记录为准） |
| 工具台账 + 只读探针 + 手动执行 | `0014_attack_tools_and_plans` | `attack_tools` 32 条、5 条只读探针、`analysis_runs`、`/target-analysis` 页 | 详见 `FEATURE_ACCEPTANCE_MATRIX.md` 更新记录 |

- 这些批次的详细差距与证据见 `docs/status/DEVELOPMENT_GAP_ANALYSIS.md` §12.5–§12.12、`docs/status/CURRENT_PROJECT_STATE.md`、`docs/status/FEATURE_ACCEPTANCE_MATRIX.md` 更新记录。
- Phase 1.2.x / 1.3 的历史 SHA 与 Actions 记录保留在上表，不再作为当前事实来源（当时仓库尚有远程与 CI，现已无 `.git/`）。

## 说明

- Phase 1.3 功能提交为 `dd80b63a423a0e9c6fdec38c95958ba6faafa24c`（CI [运行 51175187436](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51175187436)，成功）；文档同步提交为 `65fdc8f7369d7e5646b91f5d534008dabcb3e764`（CI [运行 51176892616](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51176892616)，成功）；Phase 1.2.3 功能提交 `42a243dbf47f7870b3720cc7f263943de2846388`，随后文档同步提交 `bda3c6bb269384fdc0061a9e3982863066b32b9c`，对应 CI 分别为 `51150449017` 与 `51151033187`。
- Phase 1.3 详细记录见 `PHASE_1_3_FRONTEND_BACKEND_INTEGRATION_REPORT.md`；Phase 1.2.3 独立阶段报告见 `PHASE_1_2_3_HTTP_BUDGET_AND_DOCS_REPORT.md`。
- Phase 1.3 未完成项：Playwright 真实浏览器 E2E 未实现、未执行；真实浏览器 UI 目视验证未执行；策略规则 CRUD 等尚未提供的后端 API 标注为后续开发。
- Phase 1.2.1 为历史宽松配置阶段，其报告文件 `PHASE_1_2_1_RUNNER_DEVELOPMENT_UNRESTRICTED_REPORT.md` 顶部已增加醒目的过时说明，原始内容保留。
- Phase 1.2.2 的详细记录见 `PHASE_1_2_2_EXECUTION_CORE_HARDENING_REPORT.md`。
- 当前有效安全基线以 `main` 最新代码为准：`backend/core/config.py`、`backend/services/environment_service.py`、`backend/services/policy_engine.py`、`backend/services/executor.py` 与 `backend/services/runners/`。
