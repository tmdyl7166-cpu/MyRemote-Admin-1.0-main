# 开发与运维功能控制中心 · 实施进度（唯一执行进度文档）

> 仓库：`D:\D\MyRemote-Admin-1.0-main` · 分支 `main` · 最近提交 `b1d68370 更新`
> 本文档是本次改造**唯一的实施进度记录**（P0–P12 全部阶段都写在这里）。原 `docs/status/DEVELOPER_CENTER_AUDIT.md` 与 `docs/architecture/DEVELOPER_CENTER_DESIGN.md` 的内容已并入本文档（§3–§13），两份文件已删除，避免出现第二份"设计说明/审计报告"。
> 状态口径：`IMPLEMENTED` / `PARTIAL` / `INTERFACE_ONLY` / `CODE_ONLY` / `NOT_IMPLEMENTED` / `BLOCKED` / `FAILED`。**只有 IMPLEMENTED 算完成；测试通过不等于功能落地。**

---

## 0. 本轮范围与硬边界

- 本轮按你给的 P0→P12 顺序执行：**P0（全仓审计与真实功能盘点）与 P1（数据底座 + 只读管理入口）已完成并实测**；P2 及以后未开始。
- P1 的边界由你拍板的三条口径锁定（见 §14）：Provider 第一阶段只做 OpenAI 兼容 + 本机 LLM.CC；部署只做迁移 verify/upgrade + 受控重启；UDA-Manager 本轮只登记为外部未接入。**本轮没有扩大 P1 范围。**
- 不允许重复造注册中心 / 工具管理 / 日志系统 / 配置中心 / 任务系统；不允许假数据、空壳接口、只有按钮没有后端。
- 涉及"未经授权入侵、真实凭据窃取、隐蔽持久化、规避检测、载荷分发"的能力一律不做；`零日.zip` 与两份 md 附件全程未打开、未解包。

---

## 1. 执行前置检查（P0 采集的真实结果）

### 1.1 仓库与运行环境

| 项 | 实测值 | 取证方式 |
|---|---|---|
| 工作目录 | `D:\D\MyRemote-Admin-1.0-main` | `(Get-Location).Path` |
| 分支 | `main` | `git rev-parse --abbrev-ref HEAD` |
| 最近提交 | `b1d68370 更新` / `28b91f6c z` / `4b56b7b7 gxgx` / `7de4bc59 更新` / `b59dde69 更新` | `git log --oneline -5` |
| 未提交改动 | 7 个已跟踪文件被修改 + 2 个未跟踪文档，**全部是本人上一批次写的文档**（README、`docs/README.md`、路线、状态、差距分析、矩阵、版本历史、两份中心文档），无用户代码改动 | `git status --porcelain` |
| 一级目录 | `.devcontainer` `backend` `clients` `development-monitor` `docs` `evidence` `frontend` `migrations` `scripts` `UDA-Manager` `var` | `Get-ChildItem -Directory` |
| Python | 3.12.10（`backend\venv\Scripts\python.exe`） | `python -V` |
| Node | v22.23.2（npm 10.9） | `node -v` |

**结论**：不存在"用户未提交代码可能被覆盖"的阻断；本轮不执行任何 `git reset/checkout --` 类操作。

### 1.2 技术栈与启动方式

| 项 | 现状 |
|---|---|
| 后端 | FastAPI（`backend/main.py`）+ SQLAlchemy + SQLite（`test_database.db`）；启动前强制校验迁移版本，不自动建表 |
| 前端 | React + TypeScript + Ant Design + Vite 7；路由 `frontend/src/router/index.tsx`；HTTP 封装 `frontend/src/services/http.ts` 的 `apiRequest(path, {method})` |
| 启动 | 后端 `python -m backend.main`（云端自动 `0.0.0.0`、本机 `127.0.0.1`）；前端 `npm run dev`；云端一键 `bash scripts/start_cloud.sh`；容器初始化 `.devcontainer/setup.sh` |
| 迁移 | `python -m backend.db.migrate upgrade|verify|head`，head = `0019_recon_cookie_redirect` |
| 开发监控 | 独立子项目 `development-monitor`，`run_server.py`，仅 `127.0.0.1:8787`，**无鉴权** |
| 测试 | 后端 `pytest backend\tests`；前端 `npm run test:ci`（实际上报 `vitest run`）；**`package.json` 里没有 `lint` 脚本** |

### 1.3 账号与权限体系（不记录密码）

| 项 | 现状 |
|---|---|
| 角色 | `users.role`：`admin` / `observer` / `operator`；`users.is_superuser` 标记超级管理员 |
| 模块权限 | `users.permissions` JSON（如 `["redteam"]`），中间件按前缀白名单放行 operator 写操作 |
| 中间件 | `backend/main.py` 的 `observer_read_only_guard`：维护模式 → observer 全只读 → operator 模块白名单，三段闸门 |
| 现存账号 | `yeling`（admin+superuser，「夜灵」）、`yeling-view`（observer）、`yeling-user`（operator/redteam）、`dev-admin`、`dev-observer` |
| 缺口 | 无登录失败锁定、无统一操作审计、observer 可读全部业务数据 |

### 1.4 "命令存在性"核对（禁止假定）

| 命令 | 是否存在 | 备注 |
|---|---|---|
| `npm run build` | 存在 | `tsc --noEmit && vite build` |
| `npm run test:ci` | 存在 | `vitest run`（本机高负载下 forks 池会启动失败，实测用 `--pool=threads --maxWorkers=2`） |
| `npm run lint` / `npm run typecheck` | **不存在** | 类型检查内建在 build 里，不能假定有独立脚本 |
| 根 `package.json` | **不存在** | 只有 `frontend/package.json` |
| `python -m compileall backend` | 可用 | 纯标准库命令 |

---

## 2. 阶段总表（唯一进度来源）

| 阶段 | 内容 | 状态 | 证据 / 备注 |
|---|---|---|---|
| P0 | 全仓审计与真实功能盘点 | **IMPLEMENTED** | 本文档 §1–§12；脚本 `scripts/audit/p0_audit.py`（只读）→ `docs/status/developer-center-p0-audit.json` |
| P1 | 统一架构与注册体系（`api_endpoints` / `api_calls` / `audit_log` + 只读总览 + `/developer-center` 页面） | **IMPLEMENTED** | 迁移 `0020_developer_center_core`（真库已 upgrade+verify，副本库实测降级/升回）；启动快照注册 148 方法级 / 124 唯一路径；请求观测 + 4 个审计点；5 条只读 API；前端页面上线。证据：§15、§16、`docs/status/developer-center-p1-acceptance.json`（7 项 checks 全 true）、`docs/acceptance/developer-center-p1-*.png` |
| P2 | API 接入中心（Provider / 模型 / 调试器） | NOT_IMPLEMENTED | 按 §14 口径：第一阶段只做 OpenAI 兼容 + 本机 LLM.CC；`providers`/`provider_models` 表与适配器、凭据存储、模型管理、真实调用统一在 P2 做，P1 未做半套 |
| P3 | 工具管理中心 | NOT_IMPLEMENTED | 现有 `attack_tools` 仅有台账与真实探测 |
| P4 | 工作流中心 | NOT_IMPLEMENTED | 只有硬编码 `plan_analysis` |
| P5 | 实时监控整合（复用 development-monitor） | NOT_IMPLEMENTED | 主后端 0 个 WS；监控无鉴权 |
| P6 | 安全防御中心（findings / defense_events） | NOT_IMPLEMENTED | 现有 L1–L3、策略检查、授权范围可复用 |
| P7 | 系统配置与权限体系 | NOT_IMPLEMENTED | 仅 `platform_limits` 5 键 + `/admin/limits`、`/admin/permissions` |
| P8 | 管理员前端整合（`/developer-center`） | **PARTIAL** | P1 已上线 `/developer-center`（总览 / 接口清单 / 调用记录 / 审计记录 4 个 Tab，数据全部来自数据库）；其余 8 个中心仍是"未实现"状态显式展示，没有假按钮。完整 12 中心整合仍待 P2–P9 |
| P9 | 自动启动、诊断与部署管理 | NOT_IMPLEMENTED | 有 `migrate`、`start_cloud.sh`，无启动协调器 |
| P10 | 自动化测试中心 | NOT_IMPLEMENTED | 测试能力在 CLI 与 dev-monitor，未进管理页 |
| P11 | 安全加固与真实全量验收 | NOT_IMPLEMENTED | 见 §10 安全项 |
| P12 | 文档整合与最终交付 | NOT_IMPLEMENTED | 本文档即 P0 阶段的交付 |

---

## 3. P0 审计结论（先看这一段）

1. **规模实测**：143 个方法级端点 / **119 个唯一路径**（与 `openapi()` 的 119 条一致）/ 20 个 `backend/api/v1` 模块 + `main.py` 3 条基础端点；前端 **27 个页面路由**、**68 处 `apiRequest` 调用**；数据库 head `0019_recon_cookie_redirect`、**38 张表**；开发监控 **20 个 REST**（另有 1 个 `/ws`）；`UDA-Manager` **90 个文件、后端 0 处真实引用**。
2. **权限是"函数体内校验"，不是声明式依赖**：仅 17 条走 `Depends` 级超管、21 条 admin、3 条设备令牌；其余 94 条是"登录用户 + 函数体内再判角色"（`_require_superuser(...)` 在函数体里调用）。**这意味着 P2 的自动发现必须做 AST 扫描，否则会把超管接口误判成普通用户接口**——这条已写进 §13 的发现机制。
3. **前后端覆盖不齐**：52 个端点有前端调用方，**91 个没有**（多为子资源、管理接口、设备端接口），不能据此认定"功能未实现"，但也不能宣称"页面已覆盖全部接口"。
4. **调用级观测为零**：主后端没有请求日志表、没有计时中间件、没有 WebSocket；`task_events`/`lab_events` 只记业务动作。因此"实时监控""错误率""最近调用"当前**没有数据源**。
5. **配置与密钥**：`credentials` 只存引用（明文 422），方向正确；但没有 Provider/模型概念，也没有通用配置项表（`platform_limits` 只有 5 个固定键）。
6. **审计为零**：无 `audit_log`；改配置、启停工具、部署动作只留在 HTTP 访问日志里，无法追溯"谁改了什么"。
7. **前端 6 个占位页**（BlockchainWallet、DefenseIntelligence、LinkSimulation、OptimizationCenter、TestApplicationFactory、VulnerabilityAnalysis）仍是 `ModuleStatusPage`，不能算功能。
8. **可复用资产比预期多**：`capability_catalog`(17) + `attack_tools`(32) + `test_tools`(3) + `tool_imports`(1) 已构成"能做什么 / 有没有装 / 能不能跑 / 怎么导入"四层事实；`platform_limits` 已有读改写与 `updated_by`；`reports` + `evidence_records` 已有完整性自检。**因此 P1 只应补三张真正缺失的表**，不重造目录。

---

## 4. 后端端点清单（真实代码位置 + 静态权限推断 + DB 读写推断 + 前端调用方）

> 口径：`auth` 由 `Depends` 依赖名 + 函数体内调用（AST）联合推断，属**静态推断**，最终以 P7 的 403 实测为准；`DB` 表示函数签名是否注入 `Session`、体内是否有 `commit/add/delete/flush`。
> 汇总：超管 17 / 管理员 21 / 登录用户 94 / 设备令牌 3 / 公开 8；触库 读 83 / 写 48 / 不触库 12。

### 4.1 全量端点表

| # | 方法 | 路径 | 代码位置 | 权限 | DB | 前端调用方 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | GET | `/admin/dashboard` | `backend/api/v1/admin.py:76` | user | 读 | admin.ts | 管理员首页聚合（观察用户也可读取，只读）。 |
| 2 | GET | `/admin/limits` | `backend/api/v1/admin.py:372` | superuser | 读 | — | 限制清单：当前值、默认值、来源（db/default）、最后修改人。 |
| 3 | PATCH | `/admin/limits` | `backend/api/v1/admin.py:385` | superuser | 读 | admin.ts | 设置限制：写进去立即生效（下一次请求就按新值判定）。 |
| 4 | POST | `/admin/limits/reset` | `backend/api/v1/admin.py:400` | superuser | 读 | admin.ts | 解除全部限制：删掉所有自定义值，全部回到默认（默认值本身也会限制，见文档 |
| 5 | GET | `/admin/permissions` | `backend/api/v1/admin.py:410` | superuser | — | — | 权限目录：给"分配权限"页面用的可选项与说明。 |
| 6 | GET | `/admin/system` | `backend/api/v1/admin.py:171` | user | 读 | admin.ts | 系统概况：真实表计数 + 观察/管理员人数，供控制台顶部条使用。 |
| 7 | GET | `/admin/users` | `backend/api/v1/admin.py:275` | superuser | 读 | admin.ts | 账号清单（含显示名 / 角色 / 是否启用），供管理员核对"谁能看、谁能 |
| 8 | POST | `/admin/users` | `backend/api/v1/admin.py:290` | superuser | 写 | — | 创建账号：username 用于登录，display_name 用于界面 |
| 9 | PATCH | `/admin/users/{username}` | `backend/api/v1/admin.py:326` | superuser | 写 | admin.ts | 改显示名 / 角色 / 启停 / 重置密码；不允许把自己降级或停用（防止 |
| 10 | GET | `/analysis/inputs` | `backend/api/v1/analysis.py:50` | user | — | analysis.ts |  |
| 11 | POST | `/analysis/plans` | `backend/api/v1/analysis.py:55` | user | 读 | analysis.ts |  |
| 12 | POST | `/analysis/runs` | `backend/api/v1/analysis.py:72` | admin | 读 | — |  |
| 13 | GET | `/analysis/runs` | `backend/api/v1/analysis.py:96` | user | 读 | analysis.ts |  |
| 14 | GET | `/analysis/runs/{run_ref}` | `backend/api/v1/analysis.py:108` | user | 读 | — |  |
| 15 | GET | `/analysis/runs/{run_ref}/interpretation` | `backend/api/v1/analysis.py:124` | user | 读 | analysis.ts | 把这次执行的证据翻译成「拿到了什么 / 能用来做什么 / 还差什么」。 |
| 16 | GET | `/attack-tools` | `backend/api/v1/attack_tools.py:24` | user | 读 | — |  |
| 17 | POST | `/attack-tools/detect` | `backend/api/v1/attack_tools.py:43` | admin | 读 | — | 真实刷新：逐个 `shutil.which` + 版本命令，写回 ins |
| 18 | GET | `/attack-tools/summary` | `backend/api/v1/attack_tools.py:35` | user | 读 | — |  |
| 19 | POST | `/auth/change-password` | `backend/api/v1/auth.py:160` | user | 写 | — | 修改当前用户密码（首次登录后应立即调用） |
| 20 | POST | `/auth/login` | `backend/api/v1/auth.py:79` | public | 写 | auth.ts | 用户登录：校验用户名/密码，返回 JWT access token |
| 21 | GET | `/auth/me` | `backend/api/v1/auth.py:111` | user | — | — | 获取当前登录用户身份与角色（需要有效 Bearer token） |
| 22 | POST | `/auth/register` | `backend/api/v1/auth.py:117` | superuser | 写 | — | 注册新用户 —— 仅超级管理员可调用（避免开放注册） |
| 23 | GET | `/capabilities` | `backend/api/v1/capabilities.py:41` | user | 读 | capabilities.ts |  |
| 24 | GET | `/capabilities/inventory` | `backend/api/v1/capabilities.py:52` | user | 读 | — | 能力盘点：available / planned 分开计数，并暴露"声明 |
| 25 | GET | `/capabilities/{capability_key}` | `backend/api/v1/capabilities.py:61` | user | 读 | — |  |
| 26 | POST | `/capabilities/{capability_key}/invoke` | `backend/api/v1/capabilities.py:73` | admin | 读 | capabilities.ts | 统一调用入口。 |
| 27 | POST | `/content/jobs` | `backend/api/v1/content_match.py:150` | admin | 写 | contentMatch.ts |  |
| 28 | GET | `/content/jobs` | `backend/api/v1/content_match.py:204` | user | 读 | — |  |
| 29 | GET | `/content/jobs/{ref}` | `backend/api/v1/content_match.py:225` | user | 读 | contentMatch.ts |  |
| 30 | GET | `/content/jobs/{ref}/interpretation` | `backend/api/v1/content_match.py:254` | user | 读 | — |  |
| 31 | GET | `/content/modes` | `backend/api/v1/content_match.py:95` | user | — | contentMatch.ts |  |
| 32 | POST | `/content/preview` | `backend/api/v1/content_match.py:110` | user | 读 | — |  |
| 33 | GET | `/crawler/guide` | `backend/api/v1/crawler.py:87` | user | — | — |  |
| 34 | POST | `/crawler/preview` | `backend/api/v1/crawler.py:104` | user | 读 | — |  |
| 35 | POST | `/crawler/runs` | `backend/api/v1/crawler.py:164` | admin | 写 | crawler.ts |  |
| 36 | GET | `/crawler/runs` | `backend/api/v1/crawler.py:207` | user | 读 | — |  |
| 37 | GET | `/crawler/runs/{ref}` | `backend/api/v1/crawler.py:224` | user | 读 | crawler.ts |  |
| 38 | GET | `/crawler/runs/{ref}/interpretation` | `backend/api/v1/crawler.py:233` | user | 读 | — |  |
| 39 | GET | `/credentials` | `backend/api/v1/credentials.py:108` | user | 读 | — | 列出凭据引用（管理员看全部，其他用户只看自己的/自己项目的，且引用掩码） |
| 40 | POST | `/credentials` | `backend/api/v1/credentials.py:135` | admin | 写 | — | 登记一条凭据引用。这里只存"去哪里取秘密"，不存秘密。 |
| 41 | GET | `/credentials/{cred_ref}` | `backend/api/v1/credentials.py:178` | user | 读 | — |  |
| 42 | GET | `/credentials/{cred_ref}/availability` | `backend/api/v1/credentials.py:268` | user | 读 | — | 只回答引用是否可用（环境变量是否设置 / 文件是否存在），不读取秘密内容 |
| 43 | POST | `/credentials/{cred_ref}/disable` | `backend/api/v1/credentials.py:232` | admin | 写 | — |  |
| 44 | POST | `/credentials/{cred_ref}/enable` | `backend/api/v1/credentials.py:250` | admin | 写 | — |  |
| 45 | POST | `/credentials/{cred_ref}/rotate` | `backend/api/v1/credentials.py:194` | admin | 写 | — | 轮换引用：更新指向位置与指纹，记录 rotated_at；不接收新秘密。 |
| 46 | GET | `/egress/exit-ip` | `backend/api/v1/egress.py:221` | user | 读 | — |  |
| 47 | GET | `/egress/profiles` | `backend/api/v1/egress.py:78` | user | 读 | — |  |
| 48 | POST | `/egress/profiles` | `backend/api/v1/egress.py:93` | admin | 写 | egress.ts |  |
| 49 | PATCH | `/egress/profiles/{ref}` | `backend/api/v1/egress.py:134` | admin | 写 | — |  |
| 50 | DELETE | `/egress/profiles/{ref}` | `backend/api/v1/egress.py:208` | admin | 写 | egress.ts |  |
| 51 | POST | `/egress/profiles/{ref}/activate` | `backend/api/v1/egress.py:159` | admin | 写 | egress.ts |  |
| 52 | POST | `/egress/profiles/{ref}/deactivate` | `backend/api/v1/egress.py:182` | admin | 写 | — |  |
| 53 | POST | `/egress/profiles/{ref}/test` | `backend/api/v1/egress.py:196` | admin | 读 | — |  |
| 54 | GET | `/environments` | `backend/api/v1/environments.py:311` | user | 读 | — | 查询测试环境列表（超级管理员看全部，普通用户看自己或自己项目下的环境） |
| 55 | POST | `/environments` | `backend/api/v1/environments.py:340` | user | 写 | environments.ts | 登记测试环境（创建后状态为 pending_check，必须通过环境检查 |
| 56 | GET | `/environments/{env_id}` | `backend/api/v1/environments.py:395` | user | 读 | — |  |
| 57 | PUT | `/environments/{env_id}` | `backend/api/v1/environments.py:409` | user | 写 | — | 编辑测试环境；修改隔离级别 / 网段 / 配置后自动重置为未验证状态 |
| 58 | POST | `/environments/{env_id}/check` | `backend/api/v1/environments.py:517` | user | 写 | environments.ts | 执行真实环境检查（隔离级别 / 网段 / 授权 / 目标连通性），全部通 |
| 59 | GET | `/environments/{env_id}/checks` | `backend/api/v1/environments.py:538` | user | 读 | — |  |
| 60 | POST | `/environments/{env_id}/connect-test` | `backend/api/v1/environments.py:650` | user | 写 | — | 真实 TCP 可达性测试（不读取凭据，不做认证）。 |
| 61 | POST | `/environments/{env_id}/credential` | `backend/api/v1/environments.py:606` | admin | 写 | — | 给环境绑定凭据引用（管理员）。绑定/更换后环境重置为未验证，需重新执行环 |
| 62 | DELETE | `/environments/{env_id}/credential` | `backend/api/v1/environments.py:632` | admin | 写 | — | 解除环境凭据绑定（管理员）。环境随即重置为未验证。 |
| 63 | POST | `/environments/{env_id}/disable` | `backend/api/v1/environments.py:480` | user | 写 | environments.ts |  |
| 64 | POST | `/environments/{env_id}/enable` | `backend/api/v1/environments.py:498` | user | 写 | — | 重新启用已停用环境（仍需重新执行环境检查才能变为 active） |
| 65 | POST | `/environments/{env_id}/recognize` | `backend/api/v1/environments.py:557` | admin | 写 | environments.ts | 环境识别（A2）：被动识别系统/服务指纹、依赖状态与当前环境可用能力。 |
| 66 | POST | `/environments/{env_id}/targets` | `backend/api/v1/environments.py:752` | user | 写 | environments.ts | 登记测试目标（地址必须在环境允许的私有/回环网段内，登记后环境需重新检查 |
| 67 | PUT | `/environments/{env_id}/targets/{target_id}` | `backend/api/v1/environments.py:792` | user | 写 | environments.ts | 编辑 / 启停测试目标；任何变更都会重置环境验证状态 |
| 68 | GET | `/events` | `backend/api/v1/events.py:40` | user | 读 | — | 查询统一事件列表（按时间倒序） |
| 69 | GET | `/events/{event_ref}` | `backend/api/v1/events.py:69` | user | 读 | — | 获取单条事件详情（按 id 或 event_id） |
| 70 | GET | `/evidence` | `backend/api/v1/evidence.py:75` | user | 读 | — | 查询原始证据元数据列表（按采集时间倒序） |
| 71 | GET | `/evidence/{evidence_ref}` | `backend/api/v1/evidence.py:114` | user | 读 | — | 获取单条证据元数据 |
| 72 | GET | `/evidence/{evidence_ref}/download` | `backend/api/v1/evidence.py:145` | user | 读 | — | 下载原始证据文件字节（只读，不修改证据） |
| 73 | GET | `/evidence/{evidence_ref}/verify` | `backend/api/v1/evidence.py:125` | user | 读 | evidence.ts | 只读校验：重新计算文件 SHA-256 并与采集时哈希比对（不修改任何记 |
| 74 | GET | `/laboratories` | `backend/api/v1/operation_modes.py:132` | user | 读 | — |  |
| 75 | POST | `/laboratories` | `backend/api/v1/operation_modes.py:141` | superuser | 写 | — |  |
| 76 | POST | `/laboratories/{lab_ref}/restore-test` | `backend/api/v1/operation_modes.py:196` | superuser | 写 | operationModes.ts | 真实恢复验证：只有在登记了 docker/vm 后端且宿主机后端可用时才 |
| 77 | GET | `/operation-modes` | `backend/api/v1/operation_modes.py:57` | user | 读 | operationModes.ts |  |
| 78 | GET | `/operation-modes/history` | `backend/api/v1/operation_modes.py:102` | user | 读 | operationModes.ts |  |
| 79 | POST | `/operation-modes/switch` | `backend/api/v1/operation_modes.py:83` | superuser | 读 | — |  |
| 80 | POST | `/projects` | `backend/api/v1/projects.py:121` | superuser | 写 | projects.ts | 创建测试项目（仅超级管理员） |
| 81 | GET | `/projects` | `backend/api/v1/projects.py:152` | user | 读 | auth.test.tsx<br>http.test.ts | 查询项目列表（超级管理员看全部，普通用户看自己创建的） |
| 82 | GET | `/projects/{project_id}` | `backend/api/v1/projects.py:168` | user | 读 | — | 获取单个项目详情 |
| 83 | PUT | `/projects/{project_id}` | `backend/api/v1/projects.py:183` | user | 写 | — | 编辑项目 |
| 84 | DELETE | `/projects/{project_id}` | `backend/api/v1/projects.py:218` | superuser | 写 | projects.ts | 删除项目（仅超级管理员）；若有关联任务则转为归档 |
| 85 | GET | `/projects/{project_id}/authorization` | `backend/api/v1/projects.py:245` | user | 读 | — | 读取项目授权登记信息（未登记时返回 status=missing）。 |
| 86 | POST | `/projects/{project_id}/authorization` | `backend/api/v1/projects.py:263` | user | 写 | — | 登记项目授权信息，写入 scope.authorization（保留 s |
| 87 | POST | `/projects/{project_id}/authorization/revoke` | `backend/api/v1/projects.py:306` | user | 写 | — | 撤销项目授权：状态置 revoked 后，创建任务会被策略立即拒绝。 |
| 88 | POST | `/redteam/devices` | `backend/api/v1/redteam.py:132` | user | 读 | — |  |
| 89 | GET | `/redteam/devices` | `backend/api/v1/redteam.py:158` | user | 读 | — |  |
| 90 | GET | `/redteam/devices/{ref}` | `backend/api/v1/redteam.py:172` | user | 读 | redteam.ts |  |
| 91 | POST | `/redteam/devices/{ref}/consents` | `backend/api/v1/redteam.py:198` | user | 读 | redteam.ts |  |
| 92 | POST | `/redteam/devices/{ref}/consents/revoke-all` | `backend/api/v1/redteam.py:219` | user | 读 | — |  |
| 93 | POST | `/redteam/devices/{ref}/heartbeat` | `backend/api/v1/redteam.py:187` | device_token | 读 | — |  |
| 94 | POST | `/redteam/devices/{ref}/tasks` | `backend/api/v1/redteam.py:229` | user | 读 | redteam.ts |  |
| 95 | GET | `/redteam/devices/{ref}/tasks` | `backend/api/v1/redteam.py:252` | user | 读 | — |  |
| 96 | POST | `/redteam/devices/{ref}/tasks/pull` | `backend/api/v1/redteam.py:266` | device_token | 读 | — |  |
| 97 | POST | `/redteam/devices/{ref}/tasks/{task_ref}/complete` | `backend/api/v1/redteam.py:277` | device_token | 读 | — |  |
| 98 | GET | `/redteam/events` | `backend/api/v1/redteam.py:296` | user | 读 | — |  |
| 99 | GET | `/redteam/guide` | `backend/api/v1/redteam.py:107` | public | — | redteam.ts |  |
| 100 | GET | `/redteam/portal/catalog` | `backend/api/v1/redteam.py:119` | public | — | — |  |
| 101 | GET | `/redteam/portal/detect` | `backend/api/v1/redteam.py:112` | public | 读 | — |  |
| 102 | GET | `/redteam/portal/download/{os_family}` | `backend/api/v1/redteam.py:124` | public | — | — |  |
| 103 | GET | `/reports` | `backend/api/v1/reports.py:85` | user | 读 | — |  |
| 104 | GET | `/reports/{report_ref}` | `backend/api/v1/reports.py:116` | user | 读 | — |  |
| 105 | GET | `/reports/{report_ref}/download` | `backend/api/v1/reports.py:130` | user | 读 | — |  |
| 106 | POST | `/tasks/{task_ref}/reports` | `backend/api/v1/reports.py:65` | user | 读 | reports.ts |  |
| 107 | GET | `/scenarios` | `backend/api/v1/scenarios.py:121` | user | 读 | — |  |
| 108 | POST | `/scenarios` | `backend/api/v1/scenarios.py:181` | superuser | 写 | — | 新增场景（仅超级管理员）；允许工具必须是已登记工具 |
| 109 | GET | `/scenarios/categories` | `backend/api/v1/scenarios.py:149` | user | 读 | — | 场景分类汇总（每个分类的场景数量与状态统计） |
| 110 | GET | `/scenarios/{scenario_ref}` | `backend/api/v1/scenarios.py:169` | user | 读 | — |  |
| 111 | PUT | `/scenarios/{scenario_ref}` | `backend/api/v1/scenarios.py:217` | superuser | 写 | scenarios.ts | 编辑场景（仅超级管理员） |
| 112 | GET | `/tasks` | `backend/api/v1/tasks.py:196` | user | 读 | http.test.ts |  |
| 113 | POST | `/tasks` | `backend/api/v1/tasks.py:234` | user | 写 | http.test.ts<br>tasks.ts | 创建测试任务（强制通过 Policy Engine create 阶段检 |
| 114 | GET | `/tasks/{task_ref}` | `backend/api/v1/tasks.py:329` | user | 读 | — |  |
| 115 | PUT | `/tasks/{task_ref}` | `backend/api/v1/tasks.py:339` | user | 写 | — | 编辑待执行任务（仅 PLANNED 状态）；修改绑定后重新执行 Poli |
| 116 | GET | `/tasks/{task_ref}/approvals` | `backend/api/v1/tasks.py:849` | user | 读 | — | 任务审批记录（提交 / 批准 / 拒绝） |
| 117 | POST | `/tasks/{task_ref}/approve` | `backend/api/v1/tasks.py:483` | user | 写 | — | 批准任务（SUBMITTED → APPROVED，仅超级管理员，走 P |
| 118 | POST | `/tasks/{task_ref}/cancel` | `backend/api/v1/tasks.py:718` | user | 写 | tasks.ts | 取消未完成任务（PLANNED/SUBMITTED/APPROVED/P |
| 119 | GET | `/tasks/{task_ref}/events` | `backend/api/v1/tasks.py:786` | user | 读 | — | 任务统一事件列表（计划 / 审批 / 尝试 / 执行 / 拦截 / 失败 |
| 120 | GET | `/tasks/{task_ref}/evidence` | `backend/api/v1/tasks.py:808` | user | 读 | — | 任务原始证据列表（只读元数据，不含文件内容） |
| 121 | POST | `/tasks/{task_ref}/execute` | `backend/api/v1/tasks.py:578` | user | 读 | — | 执行已批准任务：调用受限执行器，强制 Policy Engine exe |
| 122 | POST | `/tasks/{task_ref}/execute-async` | `backend/api/v1/tasks.py:599` | user | 读 | — | 后台执行已批准任务：立即返回 202，执行过程通过步骤/执行记录轮询 |
| 123 | GET | `/tasks/{task_ref}/executions` | `backend/api/v1/tasks.py:797` | user | 读 | tasks.ts | 任务实际执行历史（按尝试次数倒序） |
| 124 | POST | `/tasks/{task_ref}/pause` | `backend/api/v1/tasks.py:652` | user | 写 | tasks.ts | 暂停已批准任务（APPROVED → PAUSED） |
| 125 | GET | `/tasks/{task_ref}/policy-evaluations` | `backend/api/v1/tasks.py:819` | user | 读 | tasks.ts | 任务 Policy Engine 检查记录（按时间倒序） |
| 126 | POST | `/tasks/{task_ref}/reject` | `backend/api/v1/tasks.py:534` | superuser | 写 | tasks.ts | 拒绝任务（SUBMITTED → REJECTED，仅超级管理员） |
| 127 | GET | `/tasks/{task_ref}/result` | `backend/api/v1/tasks.py:899` | user | 读 | tasks.ts | 任务执行结果汇总（不虚构：未执行时明确返回 executed=false |
| 128 | POST | `/tasks/{task_ref}/resume` | `backend/api/v1/tasks.py:685` | user | 写 | — | 恢复已暂停任务（PAUSED → APPROVED） |
| 129 | GET | `/tasks/{task_ref}/status` | `backend/api/v1/tasks.py:874` | user | 读 | — | 任务执行状态与时间线 |
| 130 | GET | `/tasks/{task_ref}/steps` | `backend/api/v1/tasks.py:634` | user | 读 | — | 查询任务执行步骤（Phase 1.4：步骤级状态、耗时与错误） |
| 131 | POST | `/tasks/{task_ref}/submit` | `backend/api/v1/tasks.py:428` | user | 写 | tasks.ts | 提交审批（PLANNED → SUBMITTED），强制通过 Polic |
| 132 | POST | `/tools/imports` | `backend/api/v1/tool_intake.py:72` | admin | 写 | capabilities.ts |  |
| 133 | GET | `/tools/imports` | `backend/api/v1/tool_intake.py:114` | user | 读 | — |  |
| 134 | GET | `/tools/imports/{import_ref}` | `backend/api/v1/tool_intake.py:126` | user | 读 | — |  |
| 135 | POST | `/tools/imports/{import_ref}/health-check` | `backend/api/v1/tool_intake.py:138` | admin | 写 | — |  |
| 136 | POST | `/tools/imports/{import_ref}/review` | `backend/api/v1/tool_intake.py:155` | admin | 写 | capabilities.ts |  |
| 137 | GET | `/tools` | `backend/api/v1/tools.py:64` | user | 读 | — |  |
| 138 | GET | `/tools/runners` | `backend/api/v1/tools.py:79` | user | — | — | 后端代码中已注册的受限执行器插件（真实注册表，不含未实现插件） |
| 139 | GET | `/tools/{tool_ref}` | `backend/api/v1/tools.py:98` | user | 读 | — |  |
| 140 | PUT | `/tools/{tool_ref}` | `backend/api/v1/tools.py:110` | superuser | 写 | tools.ts | 启停 / 调整已登记工具（仅超级管理员）；不能新增未在代码中注册的执行器 |
| 141 | GET | `/api/v1/health` | `backend/main.py:222` | public | — | — | 健康检查（前端 checkBackend() 实际请求路径） |
| 142 | GET | `/api/v1/status` | `backend/main.py:231` | public | — | — | API 状态 —— 反映真实已注册的服务（不硬编码占位） |
| 143 | GET | `/health` | `backend/main.py:213` | public | — | — | 健康检查（根路径）—— 真实探测数据库连接 |

### 4.2 模块分布

| 模块 | 端点数 |
|---|---|
| `backend/api/v1/tasks.py` | 20 |
| `backend/api/v1/redteam.py` | 15 |
| `backend/api/v1/environments.py` | 14 |
| `backend/api/v1/admin.py` | 9 |
| `backend/api/v1/egress.py` | 8 |
| `backend/api/v1/projects.py` | 8 |
| `backend/api/v1/credentials.py` | 7 |
| `backend/api/v1/analysis.py` | 6 |
| `backend/api/v1/content_match.py` | 6 |
| `backend/api/v1/crawler.py` | 6 |
| `backend/api/v1/operation_modes.py` | 6 |
| `backend/api/v1/scenarios.py` | 5 |
| `backend/api/v1/tool_intake.py` | 5 |
| `backend/api/v1/auth.py` | 4 |
| `backend/api/v1/capabilities.py` | 4 |
| `backend/api/v1/evidence.py` | 4 |
| `backend/api/v1/reports.py` | 4 |
| `backend/api/v1/tools.py` | 4 |
| `backend/api/v1/attack_tools.py` | 3 |
| `backend/main.py` | 3 |
| `backend/api/v1/events.py` | 2 |

### 4.3 公开端点（8 条，安全相关）

| 路径 | 方法 | 文件 |
|---|---|---|
| `/auth/login` | POST | `backend/api/v1/auth.py` |
| `/redteam/guide` | GET | `backend/api/v1/redteam.py` |
| `/redteam/portal/catalog` | GET | `backend/api/v1/redteam.py` |
| `/redteam/portal/detect` | GET | `backend/api/v1/redteam.py` |
| `/redteam/portal/download/{os_family}` | GET | `backend/api/v1/redteam.py` |
| `/api/v1/health` | GET | `backend/main.py` |
| `/api/v1/status` | GET | `backend/main.py` |
| `/health` | GET | `backend/main.py` |

**判断**：`/auth/login`、3 条健康检查是必须公开的；`/redteam/guide`、`/redteam/portal/catalog`、`/redteam/portal/detect`、`/redteam/portal/download/{os_family}` 属"设备接入门户"，当前**完全无鉴权**（下载目录可枚举）。这不是本轮要改的代码，但已登记为 P11 安全项：门户应改为"登录或签名短链"，且下载只暴露已构建产物（现状已做到不存在即 404）。

### 4.4 无前端调用方的端点分布（91 条）

| 模块 | 无前端调用方端点数 |
|---|---|
| `backend/api/v1/redteam.py` | 11 |
| `backend/api/v1/tasks.py` | 11 |
| `backend/api/v1/environments.py` | 8 |
| `backend/api/v1/credentials.py` | 7 |
| `backend/api/v1/egress.py` | 5 |
| `backend/api/v1/projects.py` | 5 |
| `backend/api/v1/crawler.py` | 4 |
| `backend/api/v1/scenarios.py` | 4 |
| `backend/api/v1/admin.py` | 3 |
| `backend/api/v1/attack_tools.py` | 3 |
| `backend/api/v1/auth.py` | 3 |
| `backend/api/v1/content_match.py` | 3 |
| `backend/api/v1/evidence.py` | 3 |
| `backend/api/v1/operation_modes.py` | 3 |
| `backend/api/v1/reports.py` | 3 |
| `backend/api/v1/tool_intake.py` | 3 |
| `backend/api/v1/tools.py` | 3 |
| `backend/main.py` | 3 |
| `backend/api/v1/analysis.py` | 2 |
| `backend/api/v1/capabilities.py` | 2 |
| `backend/api/v1/events.py` | 2 |

**判断**：不能把这些直接判为"未实现"。典型情况是：子资源读写（`/tasks/{ref}/steps`、`/evidence`）、设备端专用（`/tasks/pull`、`/complete`）、以及管理类（`/admin/users` 只有接口无页面）。P8 的前端整合应按"管理员真正会用的动作"排序，而不是逐条造页面。

---

## 5. 前端页面与前后端映射

### 5.1 页面路由（27 条）

| 前端路由 | 组件 |
|---|---|
| `/login` | `LoginPage` |
| `dashboard` | `DashboardPage` |
| `projects` | `ProjectsPage` |
| `tasks` | `TasksPage` |
| `environments` | `EnvironmentsPage` |
| `attack-simulation` | `AttackSimulationPage` |
| `defense-intelligence` | `DefenseIntelligencePage` |
| `link-simulation` | `LinkSimulationPage` |
| `app-factory` | `TestApplicationFactoryPage` |
| `vulnerability` | `VulnerabilityAnalysisPage` |
| `capabilities` | `CapabilityCenterPage` |
| `target-analysis` | `TargetAnalysisPage` |
| `egress` | `EgressPage` |
| `content-match` | `ContentMatchPage` |
| `crawler` | `CrawlerPage` |
| `redteam` | `RedteamDevicesPage` |
| `access-control` | `AccessControlPage` |
| `tools` | `ToolRegistryPage` |
| `evidence` | `EvidenceCenterPage` |
| `optimization` | `OptimizationCenterPage` |
| `blockchain` | `BlockchainWalletPage` |
| `policy` | `PolicyPage` |
| `reports` | `ReportsPage` |
| `operation-modes` | `OperationModesPage` |
| `settings` | `SettingsPage` |
| `*` | `Navigate` |
| `*` | `Navigate` |

### 5.2 映射结论

| 检查项 | 实测结果 |
|---|---|
| 只有页面没有接口 | 6 个占位页（`ModuleStatusPage`）明确显示"尚未接入"，**不假装有数据** |
| 只有接口没有页面 | 91 个端点（分布见 §4.4），其中 `/admin/users` 3 条是真实可用但无页面 |
| 前端调用总数 | 68 处 `apiRequest`，集中在 `frontend/src/services/*.ts` |
| 权限控制 | 前端按 `role` 隐藏入口；后端 `observer_read_only_guard` 兜底；**前端隐藏不构成授权**（符合要求） |
| 错误反馈 | 统一 `apiRequest` → `ApiError` → `errorMessage()`；页面用 `message.error` 呈现 |
| 假数据 | `Phase 1.3` 已删除全部 mock；Dashboard 明确"尚未连接"的 UDA 行是文案而非假数据 |

---

## 6. 数据库盘点（head `0019_recon_cookie_redirect`，38 张表）

> 以下行数来自真实 `sqlite3` 查询（只读），不是估算。

| 表 | 行数 |
|---|---|
| `alembic_version` | 1 |
| `analysis_runs` | 14 |
| `attack_scenarios` | 8 |
| `attack_tools` | 32 |
| `capability_catalog` | 17 |
| `content_jobs` | 3 |
| `content_matches` | 10 |
| `crawl_runs` | 5 |
| `credentials` | 0 |
| `egress_profiles` | 2 |
| `environment_checks` | 7 |
| `environment_targets` | 4 |
| `evidence_records` | 4 |
| `lab_consents` | 2 |
| `lab_devices` | 1 |
| `lab_events` | 11 |
| `lab_tasks` | 2 |
| `laboratories` | 1 |
| `mode_policy_versions` | 2 |
| `network_evidence` | 0 |
| `operation_mode_configs` | 1 |
| `operation_mode_history` | 2 |
| `permissions` | 0 |
| `platform_limits` | 0 |
| `policy_evaluations` | 14 |
| `reports` | 1 |
| `roles` | 0 |
| `task_approvals` | 4 |
| `task_events` | 29 |
| `task_executions` | 2 |
| `task_steps` | 8 |
| `test_campaigns` | 1 |
| `test_environments` | 1 |
| `test_tasks` | 3 |
| `test_tools` | 3 |
| `tool_imports` | 1 |
| `user_roles` | 0 |
| `users` | 5 |

### 6.1 关键表与缺口

| 关注点 | 现状 |
|---|---|
| 工具台账 | `attack_tools` 32 行（offense 20 / defense 3 / lab 3 / reverse 3 / base 3；`status` installed 3 / not_installed 29；分组列是 `group_key`，**没有 `category`、没有 `install_status` 列**） |
| 能力目录 | `capability_catalog` 17 行（10 available = 3 Runner + 7 只读探针；7 planned） |
| Runner 注册 | `test_tools` 3 行 |
| 工具导入 | `tool_imports` 1 行（导入→静态识别→健康检查→审批链路存在） |
| 凭据 | `credentials` 0 行（只存引用，明文 422） |
| 限制 | `platform_limits` 0 行（5 个默认值走代码，改过才落库） |
| 事件 | `task_events` 29、`lab_events` 11、`operation_mode_history` 2、`task_approvals` 4 |
| 设备 | `lab_devices` 1、`lab_tasks` 2、`lab_consents`（按设备授予） |
| **缺失** | 无 `api_endpoints`、`providers`/`provider_models`、`api_calls`、`audit_log`、`config_items`、`workflows`/`workflow_runs`、`findings`/`defense_events` |

---

## 7. 工具 / 能力 / Provider 现状

| 层 | 事实 | 能否当"可用工具" |
|---|---|---|
| `capability_catalog`（能做什么） | 17 条，10 available（真实可调用）、7 planned（调用直接回 `not_implemented`） | 只有 10 条可以 |
| `attack_tools`（装没装） | 32 条，3 installed（git/nodejs/python，真实 `shutil.which`），29 not_installed | 只有 3 条具备本机执行前提 |
| `test_tools`（Runner） | 3 条，全部有真实执行记录 | 可以 |
| `tool_imports`（导入审批） | 1 条，链路可用 | 导入 ≠ 可执行，需审批 + 健康检查 |
| Provider / 模型 | **不存在**（`credentials.provider` 只表示 secret 存放位置：windows_credential_manager/env/file/external） | 不能 |

**结论**：P3 的工具管理应做成"在既有四层事实之上补配置/权限/运行态/调用测试"，而不是再建一张工具表。

---

## 8. development-monitor 审计

| 维度 | 事实 |
|---|---|
| 形态 | 独立 FastAPI 子项目（`development-monitor/server`），前端 + SQLite + WebSocket + 本地采集 Agent |
| 接口 | **20 个 REST**（health/overview/events/events batch/timeline/ai status+task/tasks/tests/tests run/git get+post/progress/matrix/gaps/issues 列表+创建+解决）+ 1 个 `/ws` |
| 鉴权 | **无**；`Host` 白名单仅 `127.0.0.1/localhost/::1/testserver`，默认端口 8787 |
| 存储 | 独立 SQLite，不碰主库 |
| 采集器 | 8 个模块（ai_task/client/file_watcher/git_monitor/run_tests/test_collector/run） |
| 测试 | 14 个测试文件；本机复跑 `pytest` → **48 passed / 8.58s** |
| 能力 | 能采集文件变更/Git/测试结果/进度矩阵；**不能**采集主项目 API 状态、工具调用、Provider 调用（主项目没有这些数据） |
| 结论 | **保留独立运行**，主后端以"内部令牌只读代理"接入（不给第二个公开端口、不合并库）；它不能替代统一调用观测 |

---

## 9. UDA-Manager 审计

| 项 | 事实 |
|---|---|
| 规模 | 90 个文件（`.github` / `admin-web` / `agent` / `api-spec` / `backend` / `deployment` / `docker-compose.yml` / `docs`） |
| 与主项目关系 | 后端 **0 处真实引用**（唯一的 `admin.py` 命中是文案 `"UDA 防御情报集成为只读同步，尚未实现（路线 S17）"`）；前端只有"尚未连接"说明（`DashboardPage.tsx`、`DefenseIntelligencePage.tsx`、`LoginPage.tsx`、`PolicyPage.tsx`、`SettingsPage.tsx`、`pages.test.tsx`） |
| 认证 / 数据库 | 自成体系，未与主项目账号打通 |
| 结论 | **仅存在目录，尚未集成**。不得描述为"主项目已具备防御情报能力"；接入需它提供认证方式与字段清单，且必须先在矩阵登记 |

---

## 10. 问题清单（P0 发现，按严重度排序）

| 编号 | 问题 | 证据 | 影响 | 归属阶段 |
|---|---|---|---|---|
| P0-01 | 无调用级观测（无 `api_calls`、无计时中间件） | 全仓检索 `api_call|request_log` 0 命中 | 实时监控/错误率/最近调用都无数据源 | P1 + P5 |
| P0-02 | 无统一审计 | 检索 `audit_|AuditLog` 0 命中 | 配置/权限/部署变更不可追溯 | P1 |
| P0-03 | 无 API Provider / 模型概念 | `credentials.provider` 仅存放位置 | API 接入中心无处落配置 | P2 |
| P0-04 | 权限判定写在函数体内 | `admin.py:266 _require_superuser` 等在体内调用 | 自动发现若只看 `Depends` 会误判 | P2（AST 扫描） |
| P0-05 | 4 个设备门户端点公开无鉴权 | `/redteam/portal/*`、`/redteam/guide` | 下载目录可枚举 | P11 |
| P0-06 | 主后端 0 个 WebSocket；开发监控无鉴权 | 检索 `WebSocket` 0 命中；`run_server.py` Host 白名单 | 实时能力无法直接对外 | P5（ticket 代理） |
| P0-07 | 主 API 无限流（仅爬虫有节流） | 检索限流仅命中 `crawler/policy.py` | 暴力尝试无成本约束 | P11 |
| P0-08 | 6 个前端占位页 | `ModuleStatusPage` 复用 | 页面数 ≠ 功能数 | P8（按需实做） |
| P0-09 | 无通用配置项表 | `/settings` 页自述"后端 API 尚未提供" | 只能改 `.env` 重启 | P7 |
| P0-10 | 无登录失败锁定 | 认证仅 JWT + 密码校验 | 撞库无阻断 | P11 |
| P0-11 | Windows 无一条命令启动 | 需两个终端；`start_cloud.sh` 是 bash | 体验断点 | P9 |
| P0-12 | 前端无 `lint` 脚本 | `frontend/package.json` 只有 dev/build/preview/test/test:ci | CI 无法做 lint 门禁 | P10 |

历史遗留 P1/P2 仍在（未修，沿用既有记录）：`authz_runner` 明文凭据写 `task_executions.output`；`windows_credential_manager` 只登记不读取；13 个钱包裸 SQL；根 `pytest.ini` 未限定 testpaths；`GET /tools/imports/{ref}` 无前端页；任务页可手填 URL 当 target；`findings`/`defense_events` 未建。

---

## 11. 重复实现风险与复用边界（写死）

| 风险 | 处理 |
|---|---|
| 再造监控 | **不新建**。复用 development-monitor，主后端持内部令牌只读代理（`/api/*` + `/ws` ticket）；两库不合并 |
| 再造工具目录 | **不新建**。在 `attack_tools.tool_key` / `capability_catalog.capability_key` 上挂配置、权限、运行态 |
| 再造权限 | **不新建**。复用 `role` + `permissions` + 中间件；新增 `devcenter` 前缀与"高风险二次确认" |
| 再造配置 | **扩展**。`platform_limits` 继续管限制项；通用参数进 `config_items` |
| 再造报告/证据 | **复用** `reports` + `evidence_records`，只做入口聚合 |
| 把 UDA 当已接入 | **不做**。保持"外部未接入"，接入需独立认证 |
| 给浏览器 shell | **不做**。部署/诊断只允许白名单动作（迁移 upgrade/verify、健康检查、受控重启），参数由后端模板生成 |

---

## 12. 保留 / 修改 / 新增 模块清单

**保留不动**：`backend/api/v1/*` 现有 20 模块、`services/*` 现有实现、`development-monitor` 全部、`UDA-Manager`（外部）、现有 25 个前端页面。

**扩展**：`attack_tools`（+配置/运行态关联）、`capability_catalog`（+权限要求字段可选）、`platform_limits`（+新键）、`admin.py`（+审计写入点）。

**新增（仅这些）**：`backend/developer_center/`（registry / discovery / monitoring / security / services / api）、迁移 `0020+` 的 5–7 张表、前端 `DeveloperCenterPage` + 12 个页签（按 P2–P9 分批）、`scripts/devctl.py`（跨平台启动器）。

---

## 13. 目标架构基线（原设计文档已并入）

### 13.1 12 中心与复用关系

| # | 中心 | 落地方式 | 复用来源 |
|---|---|---|---|
| 01 | 总览控制台 | 新建聚合页 `/developer-center` | `/admin/dashboard`、`/status`、`/health`、dev-monitor `/api/overview` |
| 02 | API 接入 | 新建 | `credentials`（引用）、`HttpBudget`（预算语义） |
| 03 | 工具管理 | 新建列表 + 复用台账 | `attack_tools`、`capability_catalog`、`test_tools`、`tool_imports` |
| 04 | 工作流 | 新建 | `task_steps` 步骤机 |
| 05 | 安全防护 | 新建聚合 | `/operation-modes`、`/access-control`、`/redteam`、`policy_evaluations` |
| 06 | 网络与服务 | 新建聚合 | `/egress`、`environment_targets`、`connect-test` |
| 07 | 实时监控 | 新建页 + 代理 | dev-monitor `/api/events`、`/ws` |
| 08 | 系统配置 | 新建通用配置 | `platform_limits`、`SettingsPage` 诊断区 |
| 09 | 自动化测试 | 新建页 | dev-monitor `/api/tests`、`reports` |
| 10 | 运行诊断 | 新建 | `/health`、`/status`、`migrate verify`、`detect` |
| 11 | 部署管理 | 新建（白名单动作） | `backend/db/migrate.py`、`scripts/start_cloud.sh` |
| 12 | 操作审计 | 新建 | `task_events`、`lab_events`、`operation_mode_history` + 新 `audit_log` |

### 13.2 新增数据实体（提案，未创建）

| 表 | 关键列 | 必要性 |
|---|---|---|
| `api_endpoints` | id, endpoint_key(唯一), method, path, module, tags, auth_kind, permission_prefix, has_frontend_page, first_seen_at, last_seen_at, status, route_hash | 119 条路径只在内存，重启即丢；差异追踪无载体 |
| `providers` | id, provider_key, name, kind(openai_compatible/ollama/http_json/mcp), base_url, auth_mode, credential_ref, timeout_s, retry, concurrency, rate_limit, budget_cents, enabled, status, last_test_at/result | 无 API 供应商概念 |
| `provider_models` | id, provider_id, model_id, modality, context_window, max_output, priority, is_default, enabled, discovered_at | 模型清单/主备切换无载体 |
| `api_calls` | id, call_id, source, provider_id, endpoint_ref, method, url_redacted, status_code, ok, duration_ms, req_bytes, resp_bytes, error_kind, actor_id, permission_result, task_ref, created_at | 调用观测唯一数据源；**禁止落 body/密钥** |
| `audit_log` | id, audit_id, actor_id, actor_name, action, target_type, target_ref, before(脱敏), after(脱敏), risk, confirm_token_used, ip, created_at | 写操作留痕 |
| `config_items` | id, key(唯一), group_key, value(JSON), value_type, label, validation, hot_reload, updated_by/at | 通用配置（限制项仍用 `platform_limits`） |
| `workflows` / `workflow_runs` / `workflow_steps` | 定义(nodes/edges/version)、运行(state/trigger/actor)、步骤(状态/耗时/输出摘要) | 编排无载体 |
| `findings` / `defense_events` | 发现(来源/严重度/证据/状态)、防御事件(关联 finding/处置/复测) | 防御闭环无载体 |

### 13.3 自动发现机制（P2 核心）

```
startup
 → 遍历 app.routes（含 _IncludedRouter.original_router 递归展平，本轮已踩过这个坑）
 → 每条取 method / path / tags / Depends 名称
 → **AST 扫描函数体**里的 _require_superuser / _require_admin / _device_auth（§3 结论 2）
 → route_hash = sha256(method + path + 依赖名 + 权限结论 + tags)
 → upsert api_endpoints；hash 变化=变更，新增/消失=新增/移除
 → 静态解析 frontend/src/router/index.tsx 回填 has_frontend_page
```

硬规则：只读、不执行被发现的代码；条数必须等于 `openapi()` 的 119，不等即阻断项；新接口显示"未验证"，必须经一次真实调用才转"已验证"。

### 13.4 统一调用网关（P4）

```
POST /api/v1/developer-center/calls
{source, provider_ref, endpoint_ref, method, url, headers, credential_ref, body_template, dry_run, budget}
→ {ok, status_code, duration_ms, response_preview(≤2KB, 脱敏), response_bytes, truncated, redactions, call_id}
```

适配器：`http_json` / `openai_compatible` / `ollama_local` / `mcp_tool`（仅已审批且健康检查通过）。
硬约束：每次调用必写 `api_calls`；响应统一脱敏；默认 1 次请求/10s/2KB，超限由 `platform_limits` 钳制；私网与环回仅在 `environment_targets` 已登记时允许（SSRF 防护）；不在页面提供压测式并发。

### 13.5 安全机制对照

| 要求 | 现状 | 结论 |
|---|---|---|
| 身份/分级授权 | `is_superuser` + `role` + `permissions` | 复用，新增 `devcenter` 前缀 |
| 密钥加密/脱敏 | 只存引用、明文 422、错误脱敏 | 复用；调用日志新增统一脱敏 |
| 变更审计 | 无 | 新增 `audit_log` |
| 高风险二次确认 | 仅模式切换类保护 | 部署/清空/批量撤销加 `confirm_token` |
| 限流与预算 | 仅 `HttpBudget` | Provider 级 rate/budget，落 `api_calls` |
| 工具白名单 | 审批 + 显式注册 | 只允许"已审批 + 已验证" |
| SSRF/CSRF/WS 鉴权 | 无 SSRF 防护、无 WS 鉴权 | 网关私网判定、写操作同源+自定义头、WS 一次性 ticket |

---

## 14. 三个决定（已由你拍板，P1 按此执行、不再扩大）

| # | 决定 | 正式口径 | P1 的实际落地 / 未做 |
|---|---|---|---|
| ① | Provider 接入范围 | **第一阶段只做 OpenAI 兼容 API + 本机 LLM.CC**；暂不开放任意 REST Provider 的通用执行能力。理由：两种接入足以建立统一 Provider 生命周期（配置 / 凭据 / 模型 / 连接测试 / 实际调用 / 调用统计），且避免任意 URL 带来的 SSRF、内网探测与资源消耗风险。后续再加的 REST Adapter 必须具备目标域名白名单、私网地址拦截、DNS 重绑定防护、超时与预算限制 | **P1 完全没碰 Provider**：没有 `providers`/`provider_models` 表，没有适配器，没有"Provider 管理"按钮。P2 一并实现，不做半套 |
| ② | 部署管理权限 | **只允许**：`migration verify`、`migration upgrade`、受控服务健康检查、重启白名单中的项目服务、查看部署日志、查看部署状态、必要的备份与恢复检查。**不允许**：Web 页面任意改 `.env`、任意 Shell 命令执行、任意进程启停、任意目录文件读写、任意服务管理器操作。`.env` 继续由本机部署人员通过受控方式维护；未来如需在线配置管理，必须走独立且带权限与审计的配置机制，而不是暴露 `.env` 编辑器 | **P1 没有做任何部署写操作**：只有迁移 `0020` 本身（人工在终端执行 verify/upgrade），页面里的"部署管理"列为未实现，没有重启/Shell/.env 入口 |
| ③ | UDA-Manager | **本轮只登记为"外部未接入"**，不做 P7 只读对接。当前后端 0 处真实引用，不能因为目录存在就当作已集成能力。本轮只记录：项目名称、外部项目路径/地址、当前集成状态、已知能力说明、依赖关系、后续集成条件；等拿到认证方式、API 字段清单、访问权限与实际接口后再单独评估只读对接 | 已在总览页"未实现能力"里显式列出"外部项目（UDA-Manager 等）"，并在 §3 保留"模块暂无 / 后端 0 引用"的事实，没有建任何对接代码 |

**端点身份口径（你指出的关键细节，已按此实现）**：API Endpoint **不按 URL 路径去重**，身份是 `endpoint_identity = HTTP_METHOD + " " + NORMALIZED_PATH`（`{id}`、`{xxx:path}` 统一归一为 `{}`）。因此 `GET /api/users`、`POST /api/users`、`DELETE /api/users/{}` 是三条不同记录。统计三口径分开给：方法级 **150** / 唯一路径 **126** / 唯一方法+路径 **150**（P0 基线 143 / 119，加上 developer-center 自身 7 条路由：overview、endpoints、endpoints/{}、modules、scan、calls、audit）。**注册只代表"接口存在 + 元数据"，不授予任何调用权限**，这条也写在接口详情的 `note` 字段里。

---

## 15. P1 实施结果（P1-01 … P1-08 八批次，全部已跑）

> 第一轮按"六批次（P1-A…P1-F）"先打通底座；第二轮按你后来给的 **P1-01…P1-08 八批次**口径做对齐与加固（迁移 `0021` 增量列、`rescan`、请求匹配索引、`actor_type`/`source_ip`、工具启停审计、`/modules`、`POST /endpoints/scan`、前端模块统计与手动扫描）。两轮都是**先检查、再修改、再验证**，下面分开记账，避免把第一轮的结论当成第二轮的实测。

### 15.1 批次与验收

| 批次 | 实施内容 | 验收要求 | 实际结果 |
|---|---|---|---|
| P1-A | `0020_developer_center_core` 迁移：`api_endpoints` / `api_calls` / `audit_log` + 索引 | 新增表、旧数据完整、可降级 | **PASS**：真库 `migrate upgrade` + `verify` 通过（迁移前备份 `test_database.db.bak-20261225090753`）；副本库实测 downgrade→0019（三表删除）→upgrade→0020（三表重建，行数 0） |
| P1-B | Endpoint 启动快照注册（含 `_IncludedRouter` 兼容、AST 权限推断、失效标记） | 方法级记录数、唯一路径数复核对齐，差异出清单 | **PASS**：`records 148 / identities 148 / paths 124`；与 P0 基线比对 `only_in_p0 = []`，`only_in_new` = 5 条 developer-center 路由（148−5=143、124−5=119），口径自洽 |
| P1-C | `GET /api/v1/developer-center/overview`、`/endpoints`、`/endpoints/{identity}` | 数字完全来自数据库 | **PASS**：三接口只读查询 `api_endpoints`，`overview` 里 `api_total`/`path_total`/`by_method`/`by_module`/`by_auth` 均为 SQL 聚合结果，无硬编码 |
| P1-D | 审计接入 | 关键操作产生结构化记录（操作人 / 类型 / 对象 / 前后脱敏摘要 / 结果 / correlation_id） | **PASS**：4 个接入点（`limits.update` 含失败分支、`limits.reset`、`user.create`、`user.update`，角色/超管/启用/权限变化记 `risk=high`），真机验收后 `audit_log` 有记录 |
| P1-E | API 调用观测基础 | 请求次数 / 状态 / 耗时 / 错误有真实数据源 | **PASS**：`observability_middleware` 生成并回显 `X-Request-ID`，`api_calls` 记录 method/path/status/duration_ms/actor/error_type/脱敏摘要；真机验收后 `api_calls` 有记录，页面 24h 请求数非 0 |
| P1-F | 前端 `/developer-center` | 可进入、显示真实基础数据、未实现项明确标注 | **PASS**：总览 4 张统计卡 + 4 个 Tab（总览 / 接口清单 / 调用记录 / 审计记录）、筛选、详情 Drawer、非 admin 提示、403 分支；未实现 11 项显式列出且无按钮 |

### 15.2 关键实现位置（全是真实代码）

| 关注点 | 文件 |
|---|---|
| 迁移 | `backend/alembic/versions/0020_developer_center_core.py`（`revision="0020_developer_center_core"`，`down_revision="0019_recon_cookie_redirect"`） |
| 模型 | `backend/db/models.py` 追加 `ApiEndpoints` / `ApiCalls` / `AuditLog` |
| 注册 | `backend/developer_center/registry/api_registry.py`：`walk_routes()` 逐层累加 prefix（**FastAPI 0.168.4 的 `_IncludedRouter` 把 `/api/v1` 放在 `include_context.prefix`，子路由 `route.path` 是相对路径，退回"只遍历 `app.routes`"会丢前缀**）、`normalize_path()`、`infer_auth()`（depends 名 + 函数体 AST 调用名）、`snapshot()`（幂等 upsert + `removed` 标记 + 未变化行批量刷 `last_seen_at`） |
| 观测 | `backend/developer_center/monitoring/call_log.py`：有界 `queue.Queue(5000)` + 单 daemon 写线程按 200 条/0.5s 批量 `bulk_insert_mappings`；`enqueue()` 不碰数据库；只记元数据，不读请求体、不落 Authorization/Cookie；队列满丢弃并计数 |
| 中间件 | `backend/main.py` `observability_middleware`（CORS 之后定义 → 最外层），`X-Request-ID` 生成/复用 + 响应头回显，`SKIP_PREFIXES=("/api/v1/developer-center",)` 防自我放大 |
| 审计 | `backend/developer_center/security/audit.py`：独立 `SessionLocal`、`sanitize()` 对 password/secret/token/api_key/authorization/cookie/private_key 等替换 `[REDACTED]`、字符串截断 200、整体限 4KB、失败计数 + ERROR 日志 |
| 只读 API | `backend/api/v1/developer_center.py`（5 条，权限 `get_current_admin_user`；`IMPLEMENTED` 4 项 / `NOT_IMPLEMENTED` 11 项显式返回） |
| 前端 | `frontend/src/services/developerCenter.ts`、`frontend/src/pages/DeveloperCenterPage.tsx`、`frontend/src/config/navigation.tsx`（治理与系统 → 开发管理中心）、`frontend/src/router/index.tsx` |

### 15.3 真实库实测数字（可复跑）

第二轮（迁移 head `0021_developer_center_alignment`，2026-12-25 实测）：

| 指标 | 数值 |
|---|---|
| 方法级 API Endpoint | **150** |
| 唯一路径 | **126** |
| 唯一 `METHOD + NORMALIZED_PATH` | **150**（`duplicate_identities = 0`、`bad_identity = 0`） |
| 模块数（Python 模块粒度） | **22** |
| 权限等级分布（`permission_level`） | 超级管理员 17 / 管理员 28 / 已认证用户 94 / 设备令牌 3 / 公开 8 / UNKNOWN 0（合计 150，无 NULL） |
| 认证类型分布（`auth_type`） | jwt 139 / device_token 3 / none 8 |
| 失效 / 未生效端点 | 0 |
| `api_calls` | 125 行（新代码之后写入的行 100% 带 `route_class`、`actor_type`，能匹配到模板的带 `endpoint_identity`） |
| `audit_log` | 5 行（`limits.update`、`limits.reset`、`user.create`、`user.update`、`tool.update`、`developer_center.scan`） |
| 重启幂等（连续 3 次真实重启） | 三次都是 `discovered=150 identities=150 paths=126 inserted=0 updated=0 changed=0 removed=0 active=150` |

> 说明：`api_calls` 里 0021 之前写入的旧行没有 `route_class`/`actor_type`（迁移不回填历史访问日志，避免编造）。所以"125 行 / 已关联 5 条"是**历史 + 新数据混合**的真实状态，不是错误。

第一轮（迁移 head `0020`）留档：

| 指标 | 数值 |
|---|---|
| 方法级 API Endpoint | 148 |
| 唯一路径 | 124 |
| 唯一 `METHOD + NORMALIZED_PATH` | 148 |
| 权限分类（快照，`auth_kind`） | 登录用户 94 / 超级管理员 17 / 管理员 26 / 公开 8 / 设备令牌 3 / 未确定 0 |
| 权限证据来源 | depends 125 / mixed 17 / none 6 / unknown 0 |
| 前端覆盖率（有前端调用方的端点） | 52 True / 96 False / 0 None |
| 快照重复执行（幂等） | inserted 0 / updated 0 / refreshed 148 / changed 0 / removed 0 / active 148 |

> "未确定 0"是指静态分析都能给出分类；`UNKNOWN` 通道已实现（判不出就走 `UNKNOWN`，不猜），只是本轮 150 条都能判出。

### 15.4 验证证据

第二轮（本轮）证据：

| 验证 | 命令 | 结果 |
|---|---|---|
| 后端全量测试 | `$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m pytest backend\tests -q` | **295 passed / 14 warnings / 300.88s**（`test_developer_center.py` 从 9 条扩到 14 条，新增迁移 `0021` 升降级 1 条） |
| 前端单测 | `cd frontend; npx vitest run --pool=threads --maxWorkers=2` | **46 passed / 7 files / 132.42s** |
| 类型检查 / 构建 | `npx tsc --noEmit` / `npm run build` | tsc exit 0；build exit 0，`✓ built in 27.64s` |
| 迁移升降级（副本库） | `scripts\audit\_p1_alignment_check.py` | 0020→0021 加列 → 回填分布 → 重复 upgrade 不报错 → downgrade 回 0020 新列消失、旧列保留 → 再 upgrade 恢复；行数 148/120/1 不变 |
| 迁移（真实库） | `-m backend.db.migrate upgrade` / `verify` | head `0021_developer_center_alignment`；备份 `test_database.db.bak-20261225100657`；`verify` 通过 |
| 真机验收 | `scripts\audit\p1_acceptance.py` | **PASS，30 项 checks 全 true**；证据 `docs/status/developer-center-p1-acceptance.json` |
| 重启幂等 | 连续重启真实 uvicorn 3 次，采集 `api endpoint snapshot` 行 | 三次 `inserted=0 removed=0 active=150`（`p1b_startup_history.log`） |
| 动态路由发现/失效 | `backend/tests/test_developer_center.py::test_new_route_is_discovered_and_removed_route_marked_inactive` | 挂上临时路由 → 发现 1 条、`is_active=True`；摘掉 → `removed=1`、`is_active=False`；清理后行数复原 |
| 页面真机截图 | Playwright 登录后访问 `/developer-center` | 总览、接口清单、模块统计、审计/调用页截图归档 `docs/acceptance/` |

第一轮留档证据：

| 验证 | 命令 | 结果 |
|---|---|---|
| 后端全量测试 | `pytest backend\tests -q` | 289 passed / 274.24s |
| 前端单测 / 构建 | vitest / build | 44 passed；`built in 43.75s` |
| 真机验收（v1） | `scripts\audit\p1_acceptance.py` | PASS（7 checks） |

### 15.5 明确未做的（不得当成已完成）

1. `providers` / `provider_models` 表、Provider 适配器、模型管理、真实调用与调用统计 → P2。
2. 部署管理（migration verify/upgrade 的页面按钮、白名单重启、日志查看）→ P9，本轮只有终端命令，没有页面写入口。
3. 工具管理、工作流、实时监控整合、安全防御中心、网络与服务中心、系统配置只读视图、自动化测试、运行诊断、外部项目（UDA-Manager）→ 各归其阶段，页面上显式列为未实现。
4. 调用观测的取舍：进程被强杀时最多丢失最后一批（≤200 条或 ≤0.5s）未落库记录。这是异步批量写库的代价，已在此处登记，未隐藏。
5. `has_frontend_page` 依赖扫描本机 `frontend/src`；纯后端部署时该列会是 False/空，不能当作"未接入"结论。

### 15.6 八批次逐条对账（P1-01 … P1-08）

| 批次 | 本轮做了什么（真实代码/命令） | 验收判据 | 结果 |
|---|---|---|---|
| P1-01 项目复核与实施前保护 | `git rev-parse` / `git status --porcelain` 复核分支与改动面；`migrate head` 确认在 `0020`；`openapi()['paths']`=124 与库内一致；全仓 grep 确认不存在第二套 api registry / audit 实现；P0 脚本可复跑 | 基线可复现、无重复实现 | **PASS**（详见 §1、§11） |
| P1-02 数据库基础设施 | 新增 `0021_developer_center_alignment`：`api_endpoints` +`auth_type`/`permission_level`/`discovery_source`/`is_active`/`metadata_json`；`api_calls` +`actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`；`audit_log` +`actor_type`/`source_ip`。**不重写 0020、不删旧列**（`metadata` 是 SQLAlchemy 保留名 → 列名 `metadata_json`） | 三表新列真实存在、旧列保留、可升降级、重复执行安全 | **PASS**：副本库升降级实测 + 真实库 `upgrade`/`verify` 通过；`test_0021_adds_columns_and_downgrades_cleanly` 固化 |
| P1-03 API 发现与幂等同步 | `api_registry`：新增 `rescan()`（强制重算、返回 `ok/source/duration_ms/error`，失败不假装成功）、`build_request_index()/match_request()/request_index_size()`（启动建索引、请求期不解析 AST）；`snapshot()` 写新列与 `is_active` | 发现数 == 真实注册数、identity 唯一、重启幂等、增删路由可识别 | **PASS**：150/126/150；`identity_unique`、`bad_identity=0`；3 次重启全 `inserted=0`；临时路由增删测试通过 |
| P1-04 请求观测 | 中间件先取/生成 `correlation_id` 并注入 `request.state`（**即使 developer-center 自身不落库，也有 correlation_id 供审计使用**）；记录 `route_class`、`actor_type`、`endpoint_identity` | 真实请求可查、匿名/用户可区分、敏感头不落库、业务响应不变 | **PASS**：真机 `GET /api/v1/admin/limits` 行 `actor_type=user/route_class=api/endpoint_identity=GET /api/v1/admin/limits`；匿名 401 行 `actor_type=anonymous`；developer-center 自身 0 行 |
| P1-05 审计真实接入 | 审计服务扩展 `actor_type`/`source_ip`/`request=`（自动补 correlation_id 与直连 IP，不解析 X-Forwarded-For）；新增工具启停接入点 `PUT /tools/{ref}`（before/after 四项，启停变化记 `risk=high`）；脱敏改为"整名/后缀/前缀"判定，修掉 `authorization_requirement` 被误脱敏 | 真实操作留痕、前后值可读、敏感字段脱敏、失败仍记 | **PASS**：`limits.update`/`user.create`/`user.update`/`tool.update`/`developer_center.scan` 均落库且带 `source_ip` + `correlation_id`；单元测试断言"非凭据字段不被误伤" |
| P1-06 Developer Center 后端 | 新增 `GET /modules`、`POST /endpoints/scan`（仅管理员、进程内锁防并发、写审计、失败返回 500 而非假成功）；`overview` 增 `active/inactive/module_total/by_permission_level/request_index_size/scan_running/最近失败/慢请求/健康检查/按调用方`；`/endpoints`、`/calls`、`/audit` 返回新字段并支持新过滤 | 数字来自数据库、权限正确、扫描幂等 | **PASS**：真机验收 `modules_sum_equals_total`、`modules_count_matches`、`scan_ok_twice`、`scan_idempotent`、`scan_and_modules_forbidden_for_observer`(403/403) 全 true |
| P1-07 前端页面 | `developerCenter.ts` 补 `ModuleRow`/`ScanResult`/新字段与 `listDeveloperModules`/`scanDeveloperEndpoints`；`DeveloperCenterPage.tsx` 加"重新扫描"（Popconfirm + 结果行）、模块统计 Tab、权限等级列、调用记录"类型/调用方/端点提示"、审计"类型/来源 IP"、失效/活跃区分 | 页面能进、数据真实、无假按钮 | **PASS**：vitest 5 条（含扫描走 `POST` 且页面显示真实结果）；tsc 0；build 27.64s；截图归档 |
| P1-08 全量验收与文档 | 后端 295 passed、前端 46 passed、tsc/build、迁移 verify、真机验收 30 checks、3 次重启幂等、动态路由增删；文档/矩阵/状态/版本/路线/差距同步 | 全部有执行输出 | **PASS** |

> 已知偏差（必须留痕）：① `api_calls` 中 0021 之前的历史行没有 `route_class`/`actor_type`——迁移不回填历史访问日志；② 调用观测仍是异步批量写，进程被强杀最多丢最后一批（≤200 条或 ≤0.5s）；③ 审计写失败目前是"计数 + ERROR 日志 + 总览暴露"，**没有独立告警通道**，这条仍列为缺口；④ 字段名与你的清单存在命名差异（`method`/`path`/`func_name`/`summary`/`metadata_json` 对应 `http_method`/`original_path`/`endpoint_name`/`endpoint_summary`/`metadata`），采取"语义对齐 + 新增列"而非整体改名，如要求逐字一致需再加一次重命名迁移。

---

## 16. 附录：本轮实际执行的命令与证据

| 用途 | 命令 | 结果 |
|---|---|---|
| 仓库状态 | `git rev-parse --abbrev-ref HEAD` / `git log --oneline -5` / `git status --porcelain` | `main` / 5 条提交 / 仅有文档改动 |
| 路由与权限盘点 | `python scripts\audit\p0_audit.py`（只读，`PYTHONPATH=.`） | 143 端点 / 119 路径 / 权限分布见 §4 |
| 数据库盘点 | 脚本内 `sqlite3` 只读查询 `alembic_version` + `sqlite_master` + 各表 `count(*)` | head `0019_recon_cookie_redirect` / 38 表 |
| 监控路由 | 解析 `development-monitor/server/api/routes.py` | 20 REST + 1 WS |
| UDA 引用 | 全仓检索 `UDA`（排除 venv） | 后端 0 真实引用 |
| 监控测试 | `pytest`（development-monitor） | 48 passed / 8.58s |
| 前端脚本 | 读取 `frontend/package.json` | 无 `lint` 脚本 |

P1 阶段新增的命令与证据（表内结果均为执行输出，非推算）：

| 用途 | 命令 | 结果 |
|---|---|---|
| 迁移升级 + 校验 | `$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade` / `verify` | head `0020_developer_center_core`；verify 通过；升级前备份 `test_database.db.bak-20261225090753` |
| 迁移降级/升回（副本库） | `.\backend\venv\Scripts\python.exe scripts\audit\_p1_migration_check.py` | 降级到 `0019` 后三表被删；升回 `0020` 后三表重建、行数 0 |
| 快照注册实测 | 启动真实 uvicorn 后读取 `api_endpoints` | 148 方法级 / 124 路径 / 148 identity；重复启动 `refreshed 148`、其余差值为 0 |
| 后端全量测试 | `.\backend\venv\Scripts\python.exe -m pytest backend\tests -q` | **289 passed / 274.24s**（新增 `backend/tests/test_developer_center.py` 9 条） |
| 前端类型检查 | `cd frontend; npx tsc --noEmit` | exit 0 |
| 前端单测 | `npx vitest run --pool=threads --maxWorkers=2` | **Tests 44 passed (44) / Test Files 7 passed (7) / 144.76s**，exit 0 |
| 前端构建 | `npm run build` | `✓ built in 43.75s`，exit 0（`dist/assets/vendor-antd-*.js 574.91 kB │ gzip 158.90 kB`） |
| 真机验收 | `.\backend\venv\Scripts\python.exe scripts\audit\p1_acceptance.py` | `result: PASS`，7 项 checks 全 true |

日志：`p1_pytest.log`、`p1_fe_tsc.log`、`p1_fe_vitest.log`、`p1_fe_build.log`、`p1_uvicorn.out.log`、`p1_uvicorn.err.log`、`p1_vite.out.log`（仓库根，临时文件）。

证据文件：`docs/status/developer-center-p1-acceptance.json`（真机 **30 项 checks 全 true**，含 DB 实查与启动日志解析）、
`docs/acceptance/developer-center-p1-overview-20261225.png`（第二轮总览：**150 端点 / 126 唯一路径 / 24h 请求与审计真实值**）、
`docs/acceptance/developer-center-p1-endpoints-20261225.png`（接口清单：方法 / 路径 / 函数 / 权限等级 / 认证类型 / 状态 / 前端覆盖）、
`docs/acceptance/developer-center-p1-modules-20261225.png`（模块统计 Tab）、
`docs/acceptance/developer-center-p1-scan-20261225.png`（手动扫描结果行：`扫描完成：发现 150 条（唯一 identity 150 / 路径 126），新增 0，失效 0，耗时 161.0 ms`）。

> 截图中的 `api_calls` / `audit_log` 行数是**活数**（随真实请求持续增长），`api_calls` 125 行、`audit_log` 5 行是验收脚本执行时点的快照值，以 JSON 里的 `captured_at` 为准；第二轮补拍截图时为 184 行 / 6 行。

P1 复跑命令：

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify
.\backend\venv\Scripts\python.exe -m pytest backend\tests -q
.\backend\venv\Scripts\python.exe scripts\audit\p1_acceptance.py
```

证据文件（已在仓库内，可复跑）：脚本 `scripts/audit/p0_audit.py`（只读），产物 `docs/status/developer-center-p0-audit.json`（全量结构化清单：143 端点 / 119 路径 / 权限推断 / DB 读写 / 前端调用方 / 38 表行数 / 监控路由 / UDA 引用）。

复跑命令：

```powershell
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe scripts\audit\p0_audit.py
```

**口径声明**：`auth` 列是"依赖名 + 函数体 AST"的静态推断（例：`/admin/users` 的 `_require_superuser` 在函数体内调用），不是运行时抓包结论；真实越权验证属于 P7/P11，测试通过前不得把推断当验收。

---

## 变更记录

| 日期 | 阶段 | 变更 | 验证 |
|---|---|---|---|
| 2026-12-25 | P0 | 建立本唯一进度文档；合并并删除原审计/设计两份文档；完成全仓只读审计（143 端点 / 119 路径 / 38 表 / 27 页面 / 68 前端调用 / 监控 20 REST） | 审计脚本真实执行；`openapi()` 条数一致；监控 48 passed；未修改任何业务代码 |
| 2026-12-25 | P1 | 落地数据底座与只读管理入口：迁移 `0020`（`api_endpoints`/`api_calls`/`audit_log`）、启动快照注册、请求观测中间件、4 个审计接入点、5 条只读 API、`/developer-center` 页面 + 导航 + 路由 | 后端 289 passed；`migrate verify` 通过 + 副本库升降级实测；快照 148/124/148 且幂等；真机验收 PASS（7 checks）；前端 44 passed / tsc 0 / build 43.75s；两张页面截图归档 |
| 2026-12-25 | P1 第二轮（八批次对齐） | 迁移 `0021` 增量列（`auth_type`/`permission_level`/`discovery_source`/`is_active`/`metadata_json`、`actor_type`/`route_class`/`endpoint_id`/`endpoint_identity`、`actor_type`/`source_ip`）；`rescan` + 请求匹配索引；`actor_type`/`route_class`/端点关联；审计支持 `request=` 自动补 correlation_id 与 source_ip、新增工具启停审计；修掉脱敏误伤；新增 `GET /modules`、`POST /endpoints/scan`；前端模块统计 + 手动扫描 + 新列展示 | 后端 **295 passed / 300.88s**；前端 **46 passed / 132.42s**；tsc 0；build 27.64s；真机验收 **PASS（30 checks）**；连续 3 次重启全 `inserted=0 removed=0 active=150`；临时路由增删测试通过；截图归档 |

### 编号操作记录（P1）

| 编号 | 操作 | 结果 / 证据 |
|---|---|---|
| P1-01 | 真实库备份 + `migrate upgrade` 到 `0020` | 备份 `test_database.db.bak-20261225090753`；`verify` 通过 |
| P1-02 | 副本库降级/升回演练 | `scripts/audit/_p1_migration_check.py`：0019 无三表 → 0020 有三表 |
| P1-03 | 启动快照注册（真实 uvicorn） | `api_endpoints` 148 行；`refreshed 148 / changed 0 / removed 0` |
| P1-04 | 请求观测接线 | `X-Request-ID` 回显一致；`api_calls` 有真机请求记录（含 4xx/5xx 分支） |
| P1-05 | 审计接线（4 处） | `audit_log` 有 `limits.update` 等记录，敏感字段 `[REDACTED]` |
| P1-06 | 后端全量测试 | `289 passed / 274.24s`（修掉迁移 HEAD 常量、审计取行、异步化后 `duration_ms` 三处） |
| P1-07 | 前端类型检查 / 单测 / 构建 | tsc exit 0；44 passed；build 43.75s |
| P1-08 | 真机验收脚本 | `scripts/audit/p1_acceptance.py` → `PASS`，证据 `docs/status/developer-center-p1-acceptance.json` |
| P1-09 | 页面真机截图（重拍） | 首次误拍到 `/dashboard` 与红方设备中心，已重拍并逐张核对；`docs/acceptance/` 两张 |
| P1-10 | 文档联动 | 本文档 §0/§2/§14/§15/§16/变更记录；矩阵、当前状态、版本、路线、差距五份同步 |
| P1-11 | 迁移 `0021_developer_center_alignment`（增量列，不重写 0020） | 副本库 `_p1_alignment_check.py`：加列 → 回填 → 重复 upgrade → downgrade 回 0020 → 再 upgrade，行数不变；真实库 `migrate upgrade`/`verify` 通过，备份 `test_database.db.bak-20261225100657` |
| P1-12 | 注册/观测加固：`rescan`、请求匹配索引、`auth_type`/`permission_level`、`route_class`、`actor_type`、`endpoint_identity` | 启动日志 `request_index=150`；真机请求行 `actor_type=user / route_class=api / endpoint_identity=GET /api/v1/admin/limits` |
| P1-13 | 审计扩展：`request=` 自动补 correlation_id/source_ip + `PUT /tools/{ref}` 接入 | `tool.update` 记录带 before/after 四项、`source_ip=127.0.0.1`、`risk` 按启停变化为 high |
| P1-14 | 修脱敏误伤：`authorization_requirement` 不再被当成凭据 | 单测 `test_sanitize_redacts_sensitive_values` 同时断言"该脱的脱、不该脱的不脱" |
| P1-15 | 后端接口补全：`GET /modules`、`POST /endpoints/scan`、`overview`/`endpoints`/`calls`/`audit` 新字段 | 真机 403（observer）/ 200（admin）；两次扫描 `inserted=0 removed=0`；模块汇总 == 端点总数 |
| P1-16 | 前端补全：模块统计 Tab、手动扫描（Popconfirm + 结果行）、权限等级/调用方/来源 IP 展示 | vitest 5 条通过（含扫描走 POST）；tsc 0；build 27.64s；截图归档 |
| P1-17 | 修测试污染：工具启停审计改用专用临时工具并还原 | 全量后端由"31 failed"回到 **295 passed**（原因留档：旧写法直接翻转真实工具 `enabled`，让后续策略检查 `tool_registered` 全部 deny） |
| P1-18 | 全量验收 + 文档联动 | 后端 295 passed / 前端 46 passed / tsc 0 / build 27.64s / 真机 30 checks PASS / 3 次重启幂等 / 动态路由增删；本文档 §14/§15/变更记录更新 |



---

## 附录 A（2026-12-25 追加）：控制中心「内部功能架构」不再新建后台，新增两个业务模块

用户要求把控制中心当作**唯一入口**，其内部再分模块，而不是再造一个后台。本轮按这一口径落地：

### A.1 新增的内部模块（目录声明，不新增表）

| 模块 key | 分组 | 名称 | 声明状态 | 现场核对结果（真机 2026-12-25） |
|---|---|---|---|---|
| `yl_devops_intel` | 全局权限 | 通用项目情报与安全测试能力 | PARTIAL | 接口 5/5、表 5/5 → `PARTIAL_VERIFIED` |
| `yl_approval_policy` | 全局权限 | 预先授权自动批准策略 | PARTIAL | 接口 2/2、表 3/3 → `PARTIAL_VERIFIED` |

`yl_devops_intel` 复用已有能力，不复制实现：`capability_catalog`（能力目录）、`attack_tools`（工具台账）、`analysis_runs`（方案分析）、`content_jobs` + `content_matches`（图片/名称匹配）、`crawl_runs`（爬虫采集，迁移 `0016`），对应页面 `/capabilities`、`/tools`、`/target-analysis`、`/content-match`、`/crawler`。

> 纠错记录：初版把爬虫表写成 `crawler_runs`，真实表名是 `crawl_runs`，导致该模块一度显示 `CLAIM_UNVERIFIED`（表 1/5 不存在）；改正后 5/5，目录不再有 `CLAIM_UNVERIFIED`。

### A.2 控制中心页面新增「控制中心架构」Tab

`/developer-center` 原有 5 个 Tab（总览 / 接口清单 / 模块统计 / 调用记录 / 审计记录）之外，新增第 6 个 Tab：读 `GET /api/v1/platform/catalog` 中 `workspace=yeling` 的模块，逐行给出分组、模块、职责、接口 n/m、表 n/m、核对状态，展开可看"能做/做不到/如何产生/如何使用"。

这样管理员点进控制中心就能回答两件事：**这套后台里到底有哪些模块**、**哪个模块数字是真实的、哪个是预留的**。页面不自带任何数字，全部来自后端现场核对。

### A.3 与「红方活动台账 / 自动批准策略」的关系

- 台账接口在红方域：`GET /api/v1/redteam/activity-ledger`（页面 `/redteam/activity-ledger`）。
- 策略接口在平台域：`GET /api/v1/platform/approval-policy`、`POST /api/v1/platform/approval-policy/preview`（同一页面的第二个 Tab）。
- 两者都复用控制中心已有的鉴权、审计与请求观测基础设施，未新建服务、未新建表、未新增迁移。

详细证据与未做项见 `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md`。

## 17. TASK-AUTH-002：开发中心权限联动（2026-12-25 第六批）

### 17.1 权限模型：从"管理员"改为"全局 + 项目"两层

| 层 | 权限码 | 语义 | 谁能拿到 |
|---|---|---|---|
| 全局系统监控 | `developer.center.read` | 端点清单、模块统计、全量调用记录、全量审计、启动扫描 | `superadmin`（46 码全集） |
| 项目业务监控 | `developer.center.project.read` | 只看自己可访问项目内的活动 / 日志 / 统计 / 审计 | `superadmin` + `redteam` / `blueteam` / `observer`（各 1 个只读码） |

- 本轮 `rbac_catalog` 权限码 44 → **46**，`role_permissions` 88 → **93**（redteam 19 / blueteam 14 / observer 14）；
- 所有开发中心端点从 `get_current_admin_user` 改为 `get_authz` + `AuthzContext`，`actor=ctx.user`，不再使用旧的 `current_user` 旁路；
- **没有第二套项目权限机制**：项目可见范围一律来自 `AuthzContext.campaign_ids`（`resolve_identity()` 已算好，含"停用成员立即失效"语义）。

### 17.2 端点矩阵（本轮后 11 条）

| 端点 | 权限 | 项目过滤 |
|---|---|---|
| `GET /developer-center/overview` | `developer.center.read` | 全局计数（系统级） |
| `GET /developer-center/endpoints` | 同上 | 无（端点注册表是系统级） |
| `GET /developer-center/endpoints/{identity}` | 同上 | 无 |
| `POST /developer-center/endpoints/scan` | 同上 | 无（进程内锁，写 `audit_log`） |
| `GET /developer-center/modules` | 同上 | 无 |
| `GET /developer-center/calls` | 同上 | 无（全局调用观测） |
| `GET /developer-center/audit` | 全局码 → `scope=system`；否则 `developer.center.project.read` → `scope=project` | 项目分支强制 `AuditLog.campaign_id.in_(可访问项目)` |
| `GET /developer-center/project/overview` | `developer.center.project.read` | **必需** `campaign_id`（成员 1 项目自动定位） |
| `GET /developer-center/project/activity` | 同上 | 同上 |
| `GET /developer-center/project/logs` | 同上 | 同上 |
| `GET /developer-center/project/statistics` | 同上 | 同上 |

`_require_project_scope(authz, campaign_id)` 的判定顺序：全局管理员不传 → **422**（要求显式指定，避免拿"全局数字"冒充项目数字）；成员 0 个项目 → **404**；成员 1 个项目且未传 → 自动定位；成员多个项目未传 → **422** 且返回 `accessible` 列表供前端选择；显式传了但不是自己项目 → **404**（不泄露项目是否存在）。

### 17.3 项目业务监控的真实数据源

`GET /project/overview` 的 11 类计数全部来自真实表，并附 `data_sources` 供核对：

| 计数 | 数据源 |
|---|---|
| tasks / environments / targets | `test_tasks` / `test_environments` / `range_targets`（按 `campaign_id`） |
| analysis_runs / crawl_runs / content_jobs / egress_profiles / labs | 五组模块表（`project_id`） |
| task_events / documents / credentials | `task_events`→task 所属项目 / `documents` / `credentials` |
| lab_devices | `lab_devices.environment_id → test_environments.project_id`（该表**没有** `project_id`，本轮修正过的真实缺陷） |

`/project/logs` 用 `task_events` 作数据源（`severity=all|error|info`）；`/project/statistics` 输出任务状态分布、执行结果分布、事件分类、按天趋势、审计动作 top。**没有任何一条返回编造数字**：表里没有就返回 0 并在 `not_available` 里说明。

### 17.4 仍然未实现（如实保留 `NOT_IMPLEMENTED`）

`source_analysis`（项目源码分析）、`project_intelligence`（项目情报）、`llm_call_records`（LLM 调用记录）、`build_jobs`、`test_jobs`、`deploy_jobs`、`runtime_logs`、`error_logs` —— 仓库中**没有对应表、没有对应接口**，`GET /developer-center/overview` 的 `NOT_IMPLEMENTED` 列表与前端页面继续按"未实现"展示，本轮没有为此新增任何假端点或假表。

### 17.5 前端

开发中心页面（`/developer-center`）本轮**未改动**：它的 7 个全局 Tab 对没有 `developer.center.read` 的账号会自然收到 403，页面按既有错误处理展示后端真实文案。项目成员与角色管理的界面挂在 `/access-control/members`（见 `FOUR_IDENTITY_PLATFORM_IMPLEMENTATION.md` §11.7），没有塞进开发中心，避免把"系统监控"和"人员授权"混成一个模块。

### 17.6 验证

- 专项 `backend/tests/test_project_scope_extensions.py`：DOC 相关 4 条（项目日志隔离 / 项目统计隔离 / 审计双模 / 全局端点对项目角色 403）+ 多项目必传 `campaign_id` 1 条；
- 既有 `backend/tests/test_developer_center.py` 14 条按新权限口径同步（端点基线 173 → 180）后全绿；
- 真实库探针：`GET /developer-center/audit?action=member` → 200；`operator` / `observer` 旧账号访问全局端点 → 403。
