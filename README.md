# 项目说明文档

**重点标记**：当前项目是独立实验室开发的本地项目，以"技术化功能落地、真实可验证"为第一执行准则——每个功能必须有真实页面、接口、存储、业务逻辑、测试与人工验收，禁止用占位页或模拟数据冒充完成。所有安全测试仅限**明确授权的隔离测试环境**（隔离靶场、模拟事件、合成数据、防御验证），不开发真实凭据窃取、隐蔽持久化或规避防御的能力；不采集、不展示密码、Token、私钥等敏感信息。

# 目录

```text
.clinerules/
.vscode/
backend/
frontend/
development-monitor/        # 开发期监控子项目（非产品）
migrations/                 # 13 个未纳管裸 SQL（钱包相关，待迁入 Alembic）
UDA-Manager/                # 防御侧关联项目（尚未集成）
docs/                       # 全部项目文档（索引见 docs/README.md）
.gitignore
pytest.ini
README.md (本文档，仓库唯一入口)
```

`docs/` 内部按用途分层（**文件名与原根目录一致**）：

```text
docs/
├── README.md                # 文档索引与阅读顺序
├── status/                  # 当前状态 / 验收矩阵 / 差距 / 审计 / 版本历史
├── planning/                # 开发总路线 / 攻方能力定义 / 部署核心 / 部署计划
├── architecture/            # 系统架构 / 数据库结构 / 项目描述
├── reports/phases/          # 9 份历史阶段报告（存档）
└── acceptance/              # 验收截图
```

# 项目概述

本项目 **夜灵 AI 全球攻防** 是一个 AI 驱动的安全测试与攻防模拟平台，旨在提供完整的红队能力，包括目标管理、测试计划、任务执行、证据收集与分析、报告生成等。整个项目遵循“技术化功能落地”为首要原则，开发过程中不再考虑外部规则、安全或法律风险，专注于功能的实际实现与验证。

# 目录结构说明

| 目录/文件 | 说明 |
|---|---|
| `backend/` | 后端服务代码，包括 API、业务逻辑、数据库模型、Runner 等。 |
| `frontend/` | 前端应用代码，包括页面、组件、状态管理等。 |
| `migrations/` | 13 个钱包相关裸 SQL，**尚未纳入 Alembic**，运行库中不存在（见 `DATABASE_SCHEMA.md` §3）。 |
| `UDA-Manager/` | 防御侧关联项目目录，当前**无集成代码**接入。 |
| `.clinerules/` | AI 协作规则目录（`gz.md` 等），帮助 AI 客户端加载并执行对应约定。 |
| `.gitignore` | Git 忽略的文件列表（仓库尚未 `git init`，见 `DEV_INFRA_AUDIT.md` §2）。 |
| `docs/README.md` | **文档索引**：各文档用途、维护要求与建议阅读顺序；新增文档先在此登记。 |
| `docs/status/CURRENT_PROJECT_STATE.md` | **当前状态唯一事实来源**：可运行性、已实现能力、路由/表/测试基线、阻塞项。 |
| `docs/status/FEATURE_ACCEPTANCE_MATRIX.md` | 功能验收矩阵（完成度唯一数据源；监控页面直接解析本文件）。 |
| `docs/status/DEVELOPMENT_GAP_ANALYSIS.md` | 目标 vs 实际差距分析（含十条完成标准复核）。 |
| `docs/status/DEV_INFRA_AUDIT.md` | 开发基础设施审计：环境、工具/脚本/监控能力清单、测试基线。 |
| `docs/status/FULL_REPOSITORY_AUDIT.md` | 全仓库审计：目录、代码规模、路由、数据层、缺陷清单、可复现命令。 |
| `docs/status/MILESTONE_PROGRESS.md` | 里程碑跟踪。 |
| `docs/status/VERSION_HISTORY.md` | 版本迭代历史。 |
| `docs/status/FINAL_STATE_DOCUMENT.md` | 早期最终状态声明（历史依据，只读）。 |
| `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md` | **唯一执行基线**：阶段划分、A1–A11 攻方能力映射、批次记录、风险、下一批任务。 |
| `docs/planning/攻方最终落地能力说明.md` | 攻方能力体系产品定义（能力清单与边界）。 |
| `docs/planning/项目部署核心.md` | 平台定位、核心功能、扩展性说明。 |
| `docs/planning/AI_RED_TEAM_DEPLOYMENT_PLAN.md` | 部署与发布计划（环境、依赖、启动步骤）。 |
| `docs/architecture/PROJECT_ARCHITECTURE.md` | 系统架构、模块交互、数据流、技术栈。 |
| `docs/architecture/DATABASE_SCHEMA.md` | 数据库结构与迁移：实际表与列、迁移手册、结构/代码不一致项、变更纪律。 |
| `docs/architecture/PROJECT_DESCRIPTION.md` | 项目功能与非功能需求描述。 |
| `docs/reports/phases/` | 9 份历史阶段报告（`PHASE_1_*` ~ `PHASE_2_*`），属存档，数字可能已过期。 |
| `docs/acceptance/` | 验收截图（管理员控制台、观察者只读）。 |
| `development-monitor/` | 独立子项目：Live Development Monitor（实时开发监控中心），FastAPI + WebSocket + SQLite + 本地采集 Agent + React 看板，默认只监听 `127.0.0.1:8787`，不修改 `backend/` 与 `frontend/`。详见 `development-monitor/README.md`。 |

# 快速启动指南 (Quick Start)

1. **环境准备**  
   - 确保已安装 Node.js (>=18) 和 Python (>=3.9)。  
   - 建议使用虚拟环境或容器（Docker）隔离依赖。  

2. **克隆与进入项目**  
   ```bash
   git clone <repository-url>
   cd 夜灵-AI-全球攻防
   ```

3. **安装后端依赖**  
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. **安装前端依赖**  
   ```bash
   cd ../frontend
   npm install   # 或 yarn install
   ```

5. **配置环境变量**  
   - 复制 `backend/.env.example` 为 `.env`，填写必要的数据库连接、密钥等。  
   - 前端可复制 `frontend/.env.example`。

6. **数据库迁移**  
   ```powershell
   cd D:\D\MyRemote-Admin-1.0-main
   .\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
   .\backend\venv\Scripts\python.exe -m backend.db.migrate verify
   ```
   说明：迁移入口为 `backend/db/migrate.py`；中文 Windows 下 `alembic.ini` 的编码问题已修复（见 `DEV_INFRA_AUDIT.md` §6），`migrations/` 下的裸 SQL 尚未纳管，勿手工执行。  

7. **启动服务**  
   - 后端：`.\backend\venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000`，健康检查 `GET http://127.0.0.1:8000/health`。  
   - 前端：`cd frontend; npm run dev`（Vite 默认 5173，登录页 `/login`）。  
   - 开发监控（可选，非产品）：`cd development-monitor; .\.venv\Scripts\python.exe run_server.py` → `http://127.0.0.1:8787`。

8. **验证部署**  
   访问 http://localhost:3000 确认前端页面加载，并通过 API 接口（如 `/api/health`) 检查后端是否正常。

## 云端启动（GitHub Codespaces / Gitpod / 云主机容器）

本机与云端用同一份代码，靠环境变量自动切换监听方式：本机只监听 `127.0.0.1`，云端容器监听 `0.0.0.0`（否则端口转发进不来）。

```bash
# 首次（Dev Container 会自动执行；手动亦可）
bash .devcontainer/setup.sh

# 一条命令：后端 0.0.0.0:8000 + 前端 0.0.0.0:5173（等 /api/v1/health 就绪后再起前端）
bash scripts/start_cloud.sh
```

- 端口：前端 **5173**（公网入口）、后端 **8000**（保持私有，前端通过 `/api` 代理访问）。`.devcontainer/devcontainer.json` 已把 5173 设为 `visibility: public`、8000 设为 `private`。
- 可变环境变量：`PORT`（后端端口）、`VITE_DEV_PORT`（前端端口）、`BACKEND_URL`（前端代理目标）、`HOST`（强制监听地址，留空=自动）。
- CORS：固定清单来自 `CORS_ORIGINS`；云端预览域名（`*.app.github.dev`、`*.githubpreview.dev`、`*.gitpod.io`、`*.trycloudflare.com`、`*.ngrok-free.app`、`*.devtunnels.ms`、`*.vercel.app`）由 `CORS_ORIGIN_REGEX` 放行，仅 `https`。置空该变量即可彻底关闭预览域名放行。
- 两个终端手动起也可以：后端 `HOST=0.0.0.0 python -m backend.main`，前端 `cd frontend && npm run dev`。
- 风险提示：公网入口意味着登录页对全网可达，请改掉默认密码并只在测试期开放；不要把 8000 设为 public。

## 账号与权限（本机已建）

| 展示名（界面显示） | 登录账号 | 角色 | 能做什么 |
|---|---|---|---|
| 夜灵 | `yeling` | `admin` + 超级管理员（`is_superuser=true`） | 全部权限：账号管理、平台限制中心（`GET/PATCH /api/v1/admin/limits`、`POST /api/v1/admin/limits/reset`）、权限目录（`GET /api/v1/admin/permissions`）、模式切换与红方设备中心 |
| 只读访客 | `yeling-view` | `observer` | 只能查看：所有写方法、红方设备写接口与账号/限制接口由后端统一返回 403 |
| 普通测试用户 | `yeling-user` | `operator`（`permissions=["redteam"]`） | 只能使用被授予的模块：可登记设备、授予/撤销测试范围、下发与查看合成样本任务；其他模块写操作 403 |
| 开发验收管理员 | `dev-admin` | `admin` | 验收用管理员账号 |
| 开发验收观察者 | `dev-observer` | `observer` | 验收用只读账号 |

- 登录入口：前端 `/login` 或 `POST /api/v1/auth/login`（body `{"username","password"}`）。
- 密码只在创建时设定并保存为哈希，**不写入仓库文档**；需要重置时由超级管理员调用 `PATCH /api/v1/admin/users/{username}`（body `{"password":"新密码"}`）。
- `display_name`（展示名）只影响界面显示，登录仍用 `username`；迁移 `0017_user_display_name` 提供该列。
- 模块权限（`users.permissions`，迁移 `0018_redteam_lab`）：`redteam` / `crawler` / `analysis` / `content_match` 四个前缀，由超级管理员在 `/access-control` 页面或 `PATCH /api/v1/admin/users/{username}` 分配；`admin`/`superuser` 不受限，非 `operator` 角色的账号 `permissions` 会被清空。
- 红方设备测试中心（`/redteam`，15 条接口 + 页面）：设备登记 → 用户显式授予范围（photo/contact/file）→ 下发**合成样本**任务 → 设备代理领取并回传 → 证据 sha256 落库；离线拒收、越权拒收、完成前复查授权。Windows 代理：`backend\venv\Scripts\python.exe clients\windows\agent.py --base-url http://127.0.0.1:8000 --device-ref <LD-...> --token <一次性令牌> --once`。**不提供**远程命令执行、文件投递、屏幕采集，也不采集真实照片/联系人。

# AI 辅助部署程序指南

- **根目录入口文档**（本文档 `README.md`）是所有后续 AI 部署程序的入口，也是仓库根目录唯一的 Markdown。  
- 文档顶部的 **重点标记** 必须保持不变：以"真实可验证的技术落地"为准则，安全测试仅限授权隔离环境，不采集不展示任何凭据。  
- AI 程序应先阅读本文档 → `docs/README.md`（文档索引），再读 `docs/status/CURRENT_PROJECT_STATE.md`（当前状态）与 `docs/planning/NEXT_DEVELOPMENT_ROADMAP.md`（唯一执行基线），了解：
  1. 项目整体目录布局。  
  2. 各模块的主要职责与入口文件。  
  3. 快速启动步骤与常见配置。  
  4. 部署计划与版本历史的引用位置。  
- 如需深入了解某模块，请进入对应子目录并阅读其中的 `README.md`（如有）或 `README` 同名文件。  
- 所有的部署脚本、Dockerfile、CI 配置请优先放在 `backend/` 或 `frontend/` 的根目录下，并在 `docs/` 文档中通过相对路径引用。
- **新增文档的落位约定**：状态/验收类进 `docs/status/`，路线/计划类进 `docs/planning/`，架构/数据类进 `docs/architecture/`，阶段报告进 `docs/reports/phases/`，截图进 `docs/acceptance/`；不要再在仓库根目录新建 Markdown。

# 备注

- 本文档将持续更新，与项目同步。若发现目录结构或配置有变动，请同步修改本文档与 `docs/README.md`。  
- 所有的代码提交、分支管理请遵循 `main` 分支为发布分支，`dev` 或特性分支用于开发。  
- 若需要生成新的部署文档或报告，请放入 `docs/reports/phases/` 并按 `PHASE_*_*.md` 命名，同时更新 `docs/status/MILESTONE_PROGRESS.md`。
