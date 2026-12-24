# Phase 2 前端真实接入报告（认证 + 项目管理）与部署前安全修复

- 日期：2026-12-20
- 范围：Phase 1 前端（保留全部 17 个页面与 UI 结构）接入已通过 HTTP 验证的后端认证与项目 CRUD；完成 3 项部署前安全修复；不进入 S4（任务/证据/报告等模块仍保持显式 Demo）
- 状态：**已完成并停止，等待验收**

---

## 1. 完成内容概览

| 类别 | 内容 | 状态 |
| --- | --- | --- |
| 认证 | 登录页改真实 `POST /api/v1/auth/login`，启动时 `GET /api/v1/auth/me` 校验身份，JWT 持久化，401 全局失效回登录页，移除 `demoLogin` / `art_demo_session` | 已完成 |
| 项目管理 | `ProjectsPage` 全量接入 `GET/POST/PUT/DELETE /api/v1/projects`，真实落库，权限不足显示后端真实错误，标注 Real | 已完成 |
| 总览 | `DashboardPage` 显示真实项目数量与当前项目（含失败降级提示），数据库状态取 `/health` 真实返回，其余模块显式 Demo | 已完成 |
| 安全 1 | 生成强 `SECRET_KEY`；非 `development/test` 环境遇弱密钥直接启动失败（`RuntimeError`） | 已完成 |
| 安全 2 | 轮换默认管理员口令（`admin123` 现返回 401）；`create_initial_admin.py` 强制密码必填、≥8 位、弱口令告警 | 已完成 |
| 安全 3 | CORS 收敛为显式来源列表（移除 `*`）；根 `.gitignore` 忽略 `backend/.env` 与 SQLite WAL/SHM 文件 | 已完成 |

---

## 2. 部署前安全修复明细

### 2.1 SECRET_KEY 强化与弱密钥启动拦截

- `backend/core/config.py`：新增 `CORS_ORIGINS`、`cors_origins_list`、`is_weak_secret_key`、`WEAK_SECRET_KEYS`；`FIRST_SUPERUSER_PASSWORD` 默认值改为空字符串（不再内置默认口令）。
- `backend/main.py`：当 `ENVIRONMENT` 不属于 `development` / `test` 时，若 `SECRET_KEY` 为弱密钥/默认值，启动阶段直接 `raise RuntimeError`，避免生产使用弱签名密钥。
- `backend/.env.example`：移除默认密码示例，补充强密钥生成方式与 `CORS_ORIGINS` 说明。
- `backend/.env`（已被 `.gitignore` 忽略，不入库）：已写入新生成的强 `SECRET_KEY`（长度 64+ 随机字符）。

### 2.2 默认管理员口令轮换

- 通过真实 API 完成管理员密码轮换（旧口令 `admin123` 现在返回 `401 用户名或密码错误`）。
- `backend/scripts/create_initial_admin.py`：密码改为必填参数，长度 < 8 拒绝创建，常见弱口令打印告警。
- 新密码仅保存在 `backend/.env` 的 `FIRST_SUPERUSER_PASSWORD`（已忽略提交），**本报告不记录任何口令与密钥**。

### 2.3 CORS 收敛与敏感文件保护

- `backend/main.py`：CORS 改为读取 `settings.cors_origins_list`，显式允许方法与请求头，不再使用 `allow_origins=["*"]`。
- 当前 `CORS_ORIGINS` 取值（非敏感）：`http://localhost:5173`、`http://127.0.0.1:5173`、`https://upgraded-potato-4q9qqgrggg6v3qggv-5173.app.github.dev`。
- 根目录新增 `.gitignore`：忽略 `backend/.env`、`*.db-shm`、`*.db-wal`。

---

## 3. 修改与新增文件清单

### 后端

| 文件 | 变更 |
| --- | --- |
| `backend/core/config.py` | 新增 `CORS_ORIGINS`、`cors_origins_list`、`is_weak_secret_key`、`WEAK_SECRET_KEYS`；默认管理员密码默认空 |
| `backend/main.py` | 弱 `SECRET_KEY` 启动拦截；CORS 改用显式来源列表 |
| `backend/.env.example` | 移除默认密码；补充强密钥与 CORS 说明 |
| `backend/scripts/create_initial_admin.py` | 密码必填、≥8 位、弱口令告警 |
| `backend/.env`（未入库） | 强 `SECRET_KEY`、新管理员口令、`CORS_ORIGINS` |

### 前端（新增）

| 文件 | 说明 |
| --- | --- |
| `frontend/src/types/api.ts` | 后端响应类型：`BackendUser`、`LoginResponse`、`ApiProject`、`ProjectScope`、创建/更新载荷 |
| `frontend/src/services/http.ts` | 统一请求层：Bearer 注入、`ApiError`、10s 超时、401 全局处理器、`art_auth_session` 存储（localStorage / sessionStorage） |
| `frontend/src/services/auth.ts` | `loginRequest`（`/auth/login`）、`fetchCurrentUser`（`/auth/me`） |
| `frontend/src/services/projects.ts` | 项目 CRUD 五个接口封装 |
| `frontend/src/utils/project.ts` | `scopeItems/scopeEnvironment/scopeOwner`、`formatDateTime`、`suggestCampaignId` |
| `frontend/src/components/DataSourceTag.tsx` | Real / Demo 数据来源标签 |
| `frontend/src/components/StatusTag.tsx`（修改） | 补充后端项目小写状态映射（attempted/executed/detected/blocked/received/failed） |

### 前端（修改）

| 文件 | 变更 |
| --- | --- |
| `frontend/src/contexts/AuthContext.tsx` | 重写：真实 `login`、`logout`、`refreshUser`、`initializing`；启动用 `/auth/me` 校验本地 token；401 全局登出；清理旧 `art_demo_session`；新增 `describeUserRole` |
| `frontend/src/contexts/BackendContext.tsx` | `BackendState` 增加真实 `database` 状态字段 |
| `frontend/src/services/api.ts` | 健康检查解析真实 `database` 字段；文案改为「已接入/未接入模块」语义；保留 `demoActionText` |
| `frontend/src/router/index.tsx` | `RequireAuth` 增加鉴权初始化等待（Spin），未登录跳转 `/login` 并记录来源 |
| `frontend/src/layouts/AdminLayout.tsx` | 顶栏与用户菜单展示真实用户名、邮箱、角色（`is_superuser`/`roles`）；退出登录清会话并跳 `/login` |
| `frontend/src/pages/LoginPage.tsx` | 真实登录；展示后端错误（401 / 连接失败 / 账户禁用）；移除演示登录提示与演示账号说明 |
| `frontend/src/pages/ProjectsPage.tsx` | 重写为真实 CRUD（列表/详情/创建/编辑/删除），字段映射与权限控制，错误与空态提示，Real 标签 |
| `frontend/src/pages/DashboardPage.tsx` | 真实项目数量与当前项目（加载中/失败/空态），数据库状态取真实健康检查，其余模块显式 Demo |

---

## 4. 前端与后端 API 对接明细

| 前端调用点 | 方法 / 路径 | 说明 |
| --- | --- | --- |
| `services/auth.ts::loginRequest` | `POST /api/v1/auth/login` | 提交 `{username, password}`；成功返回 `{access_token, token_type, expires_in, user}`；401 → 「用户名或密码错误」，403 → 「账户已被禁用」 |
| `services/auth.ts::fetchCurrentUser` | `GET /api/v1/auth/me` | 启动时校验本地 token，刷新用户信息与角色；401 触发全局登出 |
| `services/projects.ts::listProjects` | `GET /api/v1/projects` | 超管返回全部项目，普通用户仅返回自己创建的；页面加载与刷新使用 |
| `services/projects.ts::getProject` | `GET /api/v1/projects/{id}` | 打开详情抽屉时请求；删除后复查是否被转为归档 |
| `services/projects.ts::createProject` | `POST /api/v1/projects` | 仅超级管理员（非超管 403 → 页面提示「需要超级管理员权限」）；编号重复 400 → 「项目编号已存在」 |
| `services/projects.ts::updateProject` | `PUT /api/v1/projects/{id}` | 编辑名称/说明/scope/状态；非本人项目 403 |
| `services/projects.ts::deleteProject` | `DELETE /api/v1/projects/{id}` | 仅超级管理员；存在关联任务时后端转为 `archived`，前端重新拉取详情并提示 |
| `services/api.ts::checkBackend` | `GET /api/v1/health` | 解析 `status` 与真实 `database` 字段；失败时返回「无法连接后端 API，请确认后端服务已启动」 |

### 字段映射（`ApiProject` ↔ 前端界面）

| 后端字段 | 前端展示 | 说明 |
| --- | --- | --- |
| `campaign_id` | 项目编号 | 创建时必填且全局唯一，创建后不可修改 |
| `name` / `description` | 项目名称 / 项目说明 | 长度校验与后端一致（100 / 1000） |
| `scope.items` | 授权测试范围（逐条 Tag） | 表单每行一项 |
| `scope.environment` | 测试环境 | 使用 `scope` 自由 JSON 承载，无独立后端字段 |
| `scope.owner` | 负责人 | 同上 |
| `status` | 项目状态 | 使用后端枚举（planned/approved/executed/detected/blocked/received/failed/unknown/paused/completed/archived） |
| `created_at` | 创建时间 | `formatDateTime` 按 UTC 转本地时间 |
| `start_date` / `end_date` / `id` | 详情抽屉 | 只读展示 |
| 无对应后端字段 | 原演示的「进度」「授权状态」「最近执行」 | **已移除**，不再用假数据填充（后端暂无这些字段） |

### 认证与权限行为

- 会话存储键：`art_auth_session`（勾选「记住登录状态」存 localStorage，否则 sessionStorage）；旧的 `art_demo_session` 在 `AuthProvider` 启动时主动删除，演示登录入口已彻底移除。
- 启动流程：读取本地会话 → `RequireAuth` 显示「正在校验登录状态…」→ 调 `/auth/me` 校验 → 成功更新用户信息；401/403 清除会话回登录页；网络不可用时保留本地会话，由页面显示真实连接失败状态。
- 全局 401：`http.ts` 统一回调 `AuthContext` 清会话并提示「登录状态已失效」，路由守卫随即跳转 `/login`（1 秒内去重，避免并发请求重复提示）。
- 权限：`ProjectsPage` 依据 `session.user.is_superuser` 控制新建/删除按钮（非超管禁用并提示），后端仍做最终校验；页面顶部明示当前账号的可见范围。

---

## 5. 验证结果

### 5.1 后端 API + 数据库（`/tmp/phase2_verify.py`，25/25 通过）

| 编号 | 验证项 | 结果 |
| --- | --- | --- |
| 1 | `/api/v1/health` → `{"status":"ok","database":"ok"}` | PASS |
| 2 | CORS 预检（配置来源 `http://localhost:5173`）返回 `Access-Control-Allow-Origin` | PASS |
| 3 | 错误密码登录 → 401「用户名或密码错误」 | PASS |
| 4 | 旧默认口令 `admin123` → 401 | PASS |
| 5 | 正确密码登录 → 200，token 与 user 字段完整（id/username/email/is_superuser/is_active/roles） | PASS |
| 6 | `/auth/me` 带 token → 200，`is_superuser=true`，`roles=["superadmin"]` | PASS |
| 7 | `/auth/me` 无 token → 401 | PASS |
| 8 | `/auth/me` 无效 token → 401 | PASS |
| 9 | 管理员 `GET /projects` 可见 `CR-202612-001` | PASS |
| 10 | 创建项目 → 201，状态 `planned`，scope 正确写入 | PASS |
| 11 | 重复 `campaign_id` → 400「项目编号已存在」 | PASS |
| 12 | 编辑项目（名称/状态/scope）→ 200 且字段生效 | PASS |
| 13 | 项目详情 → 200 | PASS |
| 14 | 超管注册普通用户 → 201，`is_superuser=false` | PASS |
| 15 | 普通用户登录 → 200 | PASS |
| 16 | 普通用户 `GET /projects` 仅见自己项目，看不到管理员项目 | PASS |
| 17 | 普通用户读取管理员项目 → 403「无权查看此项目」 | PASS |
| 18 | 普通用户修改管理员项目 → 403「无权修改此项目」 | PASS |
| 19 | 普通用户创建项目 → 403「需要超级管理员权限」 | PASS |
| 20 | 普通用户修改自己项目 → 200 | PASS |
| 21 | 管理员可见全部项目（含普通用户项目） | PASS |
| 22 | 普通用户删除项目 → 403 | PASS |
| 23 | 管理员删除两个测试项目 → 204 | PASS |
| 24 | 清理后 DB 仅剩原始 `CR-202612-001` | PASS |
| 25 | 测试用户清理后 `users` 仅剩 `admin` | PASS |

数据库最终状态：`users=[('admin', is_superuser=1)]`、`roles=[('superadmin',)]`、`test_campaigns=[('CR-202612-001', 'Verification Project Updated', 'approved', ...)]`（原始数据未被破坏）。

### 5.2 前端服务层运行时验证（`/tmp/fe_http_test.mjs`，15/15 通过）

通过 Vite SSR 模块加载器直接执行真实 `src/services/*.ts` 代码（非模拟）：

| 验证项 | 结果 |
| --- | --- |
| `checkBackend()` 在线：`connected=true`、`database=ok`、`demoMode=false` | PASS |
| 错误密码经 `loginRequest` → `ApiError 401:用户名或密码错误` | PASS |
| 无 token 调 `/auth/me` → `ApiError 401:未认证或凭据无效` | PASS |
| 正确登录 → 返回 token 与超管用户 | PASS |
| `writeStoredAuth` + `readStoredAuth` 持久化（`art_auth_session`，remember 标记） | PASS |
| 模拟刷新后仅凭本地 token 调 `/auth/me` → 身份保持 | PASS |
| `listProjects()` → 返回真实项目（含 `CR-202612-001`） | PASS |
| `getProject()` 详情 | PASS |
| `createProject()` → 201，`status=planned` | PASS |
| `updateProject()` → 名称/状态/scope 生效 | PASS |
| `deleteProject()` 后再查 → `404:项目不存在` | PASS |
| 无效 token 触发全局 401 处理器（调用 1 次） | PASS |
| `clearStoredAuth()` 后 `readStoredAuth()` 为 `null`（退出登录） | PASS |
| 后端关闭（端口 8999）`checkBackend()` → `connected=false`、`database=null`、提示「无法连接后端 API，请确认后端服务已启动」 | PASS |
| 后端关闭时 `listProjects()` → `ApiError 0:无法连接后端 API，请确认后端服务已启动`（页面据此显示连接失败） | PASS |

### 5.3 前端编译与构建

- `npx tsc --noEmit` → 退出码 0
- `npm run build`（`tsc --noEmit && vite build`）→ 退出码 0，产物 `dist/index.html`、`dist/assets/index-CSinGwo6.css`、`dist/assets/index-D-Xb22qs.js`（1,333.32 kB / gzip 416.16 kB）
- 构建仅有「chunk 超过 500 kB」提示，无错误

### 5.4 后端重启确认

- 旧 uvicorn 进程（pid 359495）已停止，新进程（pid 397208）加载新配置启动，`/api/v1/health` 返回 200；旧 `SECRET_KEY` 签发的 token 已随重启失效。

---

## 6. 尚未完成 / 已知限制

1. **未接入后端的模块仍为显式 Demo**：测试任务、测试环境、证据、漏洞、防御情报、报告、策略、审批、工具、钱包用例、应用工厂、优化中心、通知中心等页面继续使用 `mock/*`，并在页面上以 `DemoBadge` / `DemoBanner` 明示；未伪造任何“在线/成功”状态。这是本轮范围约定（不进入 S4）。
2. **浏览器端 UI 自动化验证缺失**：当前环境无 chromium / playwright（`/tmp/scan3.txt` 确认），无法做真实浏览器点击验证；已用 `tsc --noEmit` + `vite build` + Vite SSR 运行时加载真实服务层代码（含后端关闭场景）替代验证。建议在具备浏览器的环境中补做一次人工/自动化冒烟：登录 → 刷新保持登录 → 退出 → 受保护页跳转 → 项目创建/编辑/删除。
3. **后端字段缺口**：`/api/v1/projects` 未提供进度、授权状态、最近执行时间、负责人/环境独立字段；前端已移除对应假数据列，改为从 `scope.environment` / `scope.owner` 读取，若后端后续新增独立字段需同步 `types/api.ts` 与 `ProjectsPage`。
4. **删除语义**：后端在项目存在关联任务时执行“转为归档”而非物理删除；前端已按此处理并重新拉取详情，但当前数据库尚无关联任务，该分支仅通过代码路径覆盖，未在真实数据上触发。
5. **登录接口未传 `remember_me`**：后端 `LoginRequest` 支持 `remember_me` 字段，但当前 token 有效期由 `ACCESS_TOKEN_EXPIRE_MINUTES` 决定，前端“记住登录状态”仅影响本地存储位置（localStorage / sessionStorage），不影响 token 过期时间。
6. **无刷新/吊销令牌机制**：401 仅在后端返回时触发登出；重启后端更换 `SECRET_KEY` 后，已登录用户会在下一次请求时被 401 登出（符合预期）。
7. **前端构建体积**：单 chunk 约 1.33 MB（gzip 416 kB），仅告警未拆分，属既有状态，未在本次任务范围内调整。
8. **仓库状态提示**：`git status` 显示 `frontend/src/pages/ProjectsPage.tsx.part1/2/3` 处于已删除状态（历史拆分文件，已由合并后的 `ProjectsPage.tsx` 取代）；`backend/` 目录整体尚未纳入 git 跟踪；`test_database.db` 为运行期数据库文件（已产生变更）。本次未改动这些仓库结构，仅如实记录。

---

## 7. 复现验证命令

```bash
# 1) 启动后端（加载 backend/.env 新配置）
cd /workspaces/MyRemote-Admin-1.0
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 2) 后端 API + 数据库验证（25 项）
python3 /tmp/phase2_verify.py

# 3) 前端服务层运行时验证（15 项，含后端关闭场景）
cd /workspaces/MyRemote-Admin-1.0/frontend
node /tmp/fe_http_test.mjs

# 4) 类型检查与生产构建
npx tsc --noEmit
npm run build

# 5) 前端开发服务（已配置 /api 代理到 localhost:8000）
npm run dev
```

---

## 8. 凭据与敏感信息说明

- 新管理员口令与新 `SECRET_KEY` 仅保存在 `backend/.env`（已被根 `.gitignore` 忽略），**未写入本报告、未写入任何前端源码或测试脚本**；验证脚本运行时从 `backend/.env` 读取。
- 报告中出现的 `admin123` 仅为“已失效旧默认口令”的验证记录。
- 请在生产部署时再次生成独立的 `SECRET_KEY` 与管理员口令，并确保 `ENVIRONMENT` 不为 `development`，以启用弱密钥启动拦截。
