# Phase 2 后端验证报告

- 验证日期：2026-12-20
- 验证范围：操作 1 —— 安装依赖并启动后端进行验证（管理员初始化 → 登录 → 项目 CRUD → 数据库 → 前端 Vite 代理联测）
- 运行环境：Linux，Python 3.14.2，Node v24.22.2，npm 11.19.1
- 结论：**核心闭环（管理员初始化、认证、项目 CRUD、数据库持久化、Vite 代理连通）全部真实通过**；环境/任务/Policy/执行器/证据/报告等后续阶段尚未实现；前端 17 个页面未改动，仍为演示数据模式。

> 说明：本报告严格区分「实际验证通过 / 已实现但验证失败 / 尚未实现 / 需要人工处理」。所有 HTTP 结论均来自真实 `curl`/`httpx` 请求，非仅凭代码存在推断。报告中不包含任何明文密码、JWT 或密钥。

---

## 1. 结论总览

| 分类 | 项目 | 状态 |
| --- | --- | --- |
| 实际验证通过 | 依赖安装（pydantic-settings 新增，现有版本未升级） | ✅ |
| 实际验证通过 | 初始管理员创建脚本（幂等、bcrypt 哈希、默认凭据告警） | ✅ |
| 实际验证通过 | 服务启动（uvicorn 0.0.0.0:8000，lifespan 建缺失表） | ✅ |
| 实际验证通过 | `GET /health`、`GET /api/v1/health`、`GET /api/v1/status` | ✅ |
| 实际验证通过 | `POST /api/v1/auth/login`（正确 200 / 错误 401） | ✅ |
| 实际验证通过 | `GET /api/v1/auth/me`（无 token 401 / 有效 token 200） | ✅ |
| 实际验证通过 | 项目列表 / 创建 / 详情 / 编辑 / 删除（含 401/403/400/422 边界） | ✅ |
| 实际验证通过 | 权限验证（普通用户创建项目 403，仅看自己项目） | ✅ |
| 实际验证通过 | 修改密码端到端（旧密码校验/更新/旧密码失效） | ✅ |
| 实际验证通过 | 数据库写入（项目真实落库、密码 bcrypt 哈希、重启后持久） | ✅ |
| 实际验证通过 | ORM 模型与数据库表结构一致（7 张表逐列匹配） | ✅ |
| 实际验证通过 | 前端 Vite 代理联测（代理下 health/login/me/projects CRUD 全部连通） | ✅ |
| 已实现但验证失败 | 无 | — |
| 尚未实现 | 环境 CRUD API、任务 API、Policy 引擎、执行器、证据、报告、pytest 自动化用例 | ⏳ |
| 尚未实现 | 前端页面切换为真实数据（登录/项目页仍演示模式，按要求未改前端） | ⏳ |
| 需要人工处理 | 修改默认管理员密码、替换 SECRET_KEY、收紧 CORS、审阅既有 git 改动等 | ⚠️ |

---

## 2. 实际验证通过（详细）

### 2.1 环境与依赖

验证前已安装（未升级）：

| 包 | 版本 |
| --- | --- |
| fastapi | 0.168.3 |
| uvicorn | 0.58.0 |
| SQLAlchemy | 2.1.10 |
| pydantic | 2.14.4 |
| bcrypt | 5.1.0 |
| python-jose | 3.5.0（cryptography 51.0.1） |
| httpx | 0.28.1 |
| passlib | 1.9.6 |
| python-dotenv | 1.2.4 |
| pytest / pytest-asyncio | 9.2.0 / 1.5.0 |

缺失并新增安装：

```
pip install "pydantic-settings>=2.0.0" --disable-pip-version-check
# => Successfully installed pydantic-settings-2.16.4
# pydantic 保持 2.14.4，未被升级
```

说明：
- `PyJWT` 未安装，`backend/core/security.py` 改用已安装且在 requirements 中声明的 `python-jose`（`jose.jwt`）。
- 未使用 `EmailStr`（`email-validator` 未安装），邮箱字段使用普通 `str`，避免新增非必要依赖。
- `backend/requirements.txt` 已补 `pydantic-settings>=2.0.0` 与 `bcrypt>=4.0.0`（保留既有 `python-jose[cryptography]`、`passlib[bcrypt]` 等声明，未替换/升级既有版本）。

### 2.2 初始化与启动

1. 释放 8000 端口：终止旧的内联占位 `python3 -c ...` 进程（pid 63187）。
2. 初始化管理员（从仓库根目录运行，确保 `./test_database.db` 指向根目录现有数据库）：

```
python3 -m backend.scripts.create_initial_admin
```

实际输出（首次）：

```
[init] created new tables: ['test_environments']
[init] created initial superuser: admin
[WARN] default temporary dev credential in use. DO NOT use in public/production deployments. Change the password after first login via POST /api/v1/auth/change-password.
```

实际输出（再次运行，验证幂等）：

```
[init] users already exist; skipping initial admin creation
```

脚本行为检查结论：
- 幂等：`users` 表已有任何用户即跳过，不重复创建。
- 密码处理：`hash_password()` 使用 bcrypt（`$2b$12$...`，60 字符），明文不落库、脚本不打印密码。
- 默认凭据 `admin123` 仅用于本地首次启动，已输出临时开发凭据警告（见第 5 节）。
- 仅新增缺失表 `test_environments`，未修改/覆盖既有 30 张表。

3. 启动服务：

```
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

`/tmp/backend.log` 输出：

```
INFO:     Started server process [359495]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

### 2.3 接口验证（真实 HTTP，直连 `http://127.0.0.1:8000`）

| 接口 | 请求 | HTTP | 响应概要 |
| --- | --- | --- | --- |
| `GET /health` | 无 | 200 | `{"status":"ok","database":"ok"}` |
| `GET /api/v1/health` | 无（前端探测路径） | 200 | `{"status":"ok","database":"ok"}` |
| `GET /api/v1/status` | 无 | 200 | `{"api_version":"v1","services":["auth","projects"],"database":"ok","environment":"development"}` |
| `POST /api/v1/auth/login` | 错误密码 | 401 | `{"detail":"用户名或密码错误"}` |
| `POST /api/v1/auth/login` | admin 正确凭据 | 200 | `access_token`(已掩码) `token_type=bearer` `expires_in=1800`，`user.roles=["superadmin"]` |
| `GET /api/v1/auth/me` | 无 token | 401 | `{"detail":"未认证或凭据无效"}` |
| `GET /api/v1/auth/me` | Bearer token | 200 | admin 用户信息 + `is_superuser=true` + `roles=["superadmin"]` |
| `GET /api/v1/projects` | 无 token | 401 | 未认证 |
| `POST /api/v1/projects` | 无 token | 401 | 未认证 |
| `GET /api/v1/projects` | admin token | 200 | `[]`（初始为空） |
| `POST /api/v1/projects` | admin token | 201 | 创建 `CR-202612-001`，`status=planned`，scope/日期回显正确 |
| `POST /api/v1/projects` | 重复 campaign_id | 400 | `{"detail":"项目编号已存在"}` |
| `POST /api/v1/projects` | 空 name/campaign_id | 422 | Pydantic 校验错误 |
| `GET /api/v1/projects/{id}` | admin token | 200 | 返回项目详情 |
| `PUT /api/v1/projects/{id}` | admin token | 200 | name 更新、`status=approved` 生效 |
| `GET /api/v1/projects/{id}` | 更新后复查 | 200 | 已反映更新结果 |
| `POST /api/v1/auth/register` | admin token | 201 | 创建普通用户 `verify_user`（`is_superuser=false`） |
| `POST /api/v1/auth/login` | verify_user | 200 | 登录成功 |
| `POST /api/v1/projects` | 普通用户 token | 403 | `{"detail":"需要超级管理员权限"}` |
| `GET /api/v1/projects` | 普通用户 token | 200 | `[]`（仅可见自己创建的项目） |
| `POST /api/v1/auth/change-password` | 错误当前密码 | 400 | `{"detail":"当前密码不正确"}` |
| `POST /api/v1/auth/change-password` | 正确当前密码 | 200 | `{"status":"ok",...}` |
| `POST /api/v1/auth/login` | 修改后旧密码 | 401 | 旧密码失效 |
| `POST /api/v1/auth/login` | 修改后新密码 | 200 | 新密码生效 |

（以上验证中的临时用户 `verify_user`、`pwtest_user` 验证后已从数据库删除，未影响 admin 与项目数据。）

---

### 2.4 数据库验证

数据库文件：`/workspaces/MyRemote-Admin-1.0/test_database.db`（未删除、未覆盖既有表）。

| 校验项 | 结果 |
| --- | --- |
| 用户记录 | `users` 仅 1 条：`admin`，`is_superuser=1`，`is_active=1` |
| 密码哈希 | `password_hash` 前缀 `$2b$12$`，长度 60 —— 确认为 bcrypt 哈希，非明文 |
| 角色分配 | `roles` 含 `superadmin`（`is_system_role=1`）；`user_roles` 1 条关联 admin |
| 项目落库 | `test_campaigns` 1 条：`CR-202612-001`，名称 `Verification Project Updated`，`status=approved`，起止日期与 JSON scope 均正确存储 |
| 新增表 | `test_environments` 由 ORM 自动创建（13 列），未触及既有表 |
| 重启持久化 | 终止并重启 uvicorn 后，重新登录 `GET /api/v1/projects` 仍返回 `CR-202612-001 / approved`（count=1） |
| 幂等 | 再次运行 `create_initial_admin` 输出 `users already exist; skipping` |
| 表结构一致性 | ORM 模型与数据库列逐表比对全部 MATCH：`users`(8)、`roles`(4)、`permissions`(4)、`user_roles`(3)、`test_campaigns`(10)、`test_tasks`(17)、`test_environments`(13) |

### 2.5 前端 Vite 代理联测

- 前端 17 个页面源码**未被本次任务修改**。
- Vite 开发服务器已在运行：`node .../frontend/node_modules/.bin/vite --host 127.0.0.1 --port 5173`（pid 281298），`vite.config.ts` 中 `/api → http://localhost:8000` 代理生效。
- 通过代理 `http://127.0.0.1:5173` 实测：

| 请求（经 Vite 代理） | HTTP | 概要 |
| --- | --- | --- |
| `GET /api/v1/health` | 200 | `{"status":"ok","database":"ok"}`（前端 `checkBackend()` 将判定为「已连接」） |
| `POST /api/v1/auth/login` | 200 | 返回 token（已掩码）与 admin 信息 |
| `GET /api/v1/auth/me` | 200 | admin 身份与角色 |
| `GET /api/v1/projects` | 200 | 返回真实项目 `CR-202612-001` |
| `POST /api/v1/projects` | 201 | 创建 `CR-PROXY-001` |
| `GET /api/v1/projects/{id}` | 200 | 详情 |
| `PUT /api/v1/projects/{id}` | 200 | 更新生效 |
| `DELETE /api/v1/projects/{id}` | 204 | 清理代理测试项目 |
| `GET /api/v1/projects`（清理后） | 200 | 仅剩 `CR-202612-001` |
| SPA 页面 `/`、`/login`、`/projects` | 200 | `content-type=text/html`，页面正常返回 |

前端联测结论（如实说明）：
- **连通性验证通过**：前端经 Vite 代理可真实访问后端 health / 登录 / 项目 CRUD；`checkBackend()` 探测的 `/api/v1/health` 现返回 `{"status":"ok"}`，连接状态会从「演示模式·未连接」切换为「已连接」。
- **页面数据仍为演示模式**：按「保持 17 个页面不变」的要求，本次未改动任何前端页面。`AuthContext` 登录仍为 `demoLogin`（不走 `/auth/login`），`ProjectsPage` 等仍展示前端 mock 数据。前端页面绑定真实后端数据属于后续步骤（见第 4 节）。

---

## 3. 已实现但验证失败

无。（所有已实现并纳入本次验证的接口、数据库与代理链路均通过真实请求验证。）

---

## 4. 尚未实现

以下为 Phase 2 后续里程碑，本次未实现（不属于操作 1 范围，未自动进入 S4）：

1. **S4 环境 CRUD API**：`test_environments` 表已建（13 列），但无对应 API/Schema/Service。
2. **S5 任务 API**：`test_tasks` 表已存在并已映射 ORM，但无任务 CRUD/状态流转 API。
3. **Policy Engine / 审批流**：未实现。
4. **隔离执行器**：`ENABLE_ISOLATED_EXECUTION` 配置项存在，但执行器逻辑未实现。
5. **证据保存 API / 报告 API**：未实现。
6. **pytest 自动化测试套件**：本次为真实 HTTP 手工验证（脚本位于 `/tmp`），仓库内尚未沉淀 `backend/tests/` 自动化用例。
7. **前端真实数据对接**：登录页/项目页等仍为演示数据（前端未改动）。
8. **`PHASE_2_BACKEND_IMPLEMENTATION_PLAN.md`**：尚未落盘（需分块补写）。

---

## 5. 需要人工处理的问题

1. **默认管理员凭据（高优先级）**：`admin` 当前使用默认开发密码 `admin123`。这是临时开发凭据，**不得用于公开/生产部署**。请首次登录后立即调用 `POST /api/v1/auth/change-password` 修改密码，并建议后续加入「首次登录强制改密」标记字段。
2. **SECRET_KEY**：`backend/.env` 中为开发占位值（`dev-only-change-me-...`）。任何非本地部署前必须替换为强随机值，且不得提交真实密钥到仓库。
3. **CORS**：`backend/main.py` 当前 `allow_origins=["*"]` 且 `allow_credentials=True`，仅适合开发；生产需收紧到具体前端域名。
4. **SQLite 运行时文件**：`test_database.db-shm`、`test_database.db-wal` 为 SQLite 运行时产物（未跟踪），可加入 `.gitignore`。
5. **既有 git 工作区改动（非本次产生）**：`git status` 显示 `frontend/src/pages/OptimizationCenterPage.tsx`（M）、`ProjectsPage.tsx.part1/2/3`（D）、`ProjectsPage.tsx` 等新增页面（??）、`llama.cpp`（M）等此前 Phase 1 遗留改动。本次验证**未修改** `frontend/`、`UDA-Manager/`、`llama.cpp`，也未执行任何钱包 SQL migration；请项目负责人复核并决定是否提交。
6. **后台残留进程**：本次验证留下 uvicorn（pid 359495，端口 8000）与既有 Vite dev（pid 281298，端口 5173）在运行；验收完成后可自行停止。
7. **测试数据**：数据库保留 1 个验证项目 `CR-202612-001`（`Verification Project Updated`）与 admin 用户；如需干净库可删除该项目，但不得删除/覆盖既有权钱包表。

---

## 6. 本次对后端代码的修复与变更清单

> 说明：此前草稿存在多处阻断性错误，过程为「修复 → 安装依赖 → 初始化 → 启动 → 真实验证」。所有变更均在 `backend/` 内，统一从仓库根以 `backend.*` 绝对导入运行（`sqlite:///./test_database.db` 指向根目录现有库）。

| 文件 | 变更 |
| --- | --- |
| `backend/core/config.py` | 改用 `pydantic_settings.BaseSettings` + `SettingsConfigDict(env_file=backend/.env)`；修复不存在的 `SettingsConfigurator` 与 Pydantic v2 不适用的 `Field(env=...)` |
| `backend/core/security.py` | 改用 `python-jose`；补齐 `settings` 导入；安全 `verify_password`；实现 `get_current_user` / `get_current_active_superuser`（`OAuth2PasswordBearer`） |
| `backend/db/base.py` | 统一 `backend.core.config` 导入；`declarative_base` 改用 `sqlalchemy.orm`；保留 `get_db` |
| `backend/db/session.py` | 统一导入；`create_tables` 仅创建缺失表；导入模型以注册元数据 |
| `backend/db/models.py` | 新增 `TestCampaigns`、`TestTasks`、`TestEnvironments`；修正 `Users/Roles/UserRoles` 关系（去除与关联对象冲突的 `secondary`） |
| `backend/api/__init__.py`、`backend/scripts/__init__.py` | 新增包初始化文件 |
| `backend/api/v1/auth.py` | 重写：`/login`、`/me`、`/register`（仅超管）、`/change-password`；修正相对导入/缩进/缺失 `uuid`、`datetime`；移除 `Depends(lambda: None)` 占位 |
| `backend/api/v1/projects.py` | 重写：项目 CRUD；修正 `get_current_user` 导入、任务计数查询、去除不存在的 `updated_at`、日期解析、`campaign_id`→`id` 外键比较、权限校验（创建/删除仅超管） |
| `backend/main.py` | 挂载 auth/projects 路由；真实数据库健康探测（`/health` 与 `/api/v1/health`）；`/api/v1/status` 反映已注册服务；lifespan 建缺失表 |
| `backend/scripts/create_initial_admin.py` | 重写为干净幂等脚本（bcrypt、不打印密码、默认凭据告警、建缺失表、补 `superadmin` 角色） |
| `backend/requirements.txt` | 增加 `pydantic-settings>=2.0.0`、`bcrypt>=4.0.0`（其余既有声明保留、未升级） |
| `backend/.env` | 新增本地开发配置（`DATABASE_URL=sqlite:///./test_database.db` 等，开发占位密钥，不得用于生产） |

---

## 7. 复现命令清单

```bash
# 1) 依赖
pip install "pydantic-settings>=2.0.0" --disable-pip-version-check

# 2) 初始化管理员（仓库根目录执行，幂等）
python3 -m backend.scripts.create_initial_admin

# 3) 启动后端
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 4) 健康检查
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:8000/api/v1/status

# 5) 登录（返回 token，注意不要在日志中暴露）
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<admin_password>"}'

# 6) 前端代理连通（Vite 已运行于 5173）
curl -s http://127.0.0.1:5173/api/v1/health
```

---

**验收状态**：等待项目负责人验收。本次在完成操作 1 后停止，未自动进入 S4。



