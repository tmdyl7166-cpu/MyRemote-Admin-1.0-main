# LOCAL_AI P3-A 执行前基线与环境审计报告

- 任务：`TASK-LOCAL-AI-P3-001` / P3-A 阶段（P3A-01、P3A-02 只读审计）
- 审计日期：2026-12-26（UTC+8）
- 仓库：`D:\D\MyRemote-Admin-1.0-main`
- 基线 HEAD：`432bd179ff489809ab0284ea505d2a44d9840665`（`main`，提交信息 `P2更新`；父提交 `1f9e575f9fc5af31df18b476c6d9d5e59959d857`）
- 工作区：`git status --porcelain=v1` 为空（审计开始前 clean；本报告及探针脚本为 P3-A 新增文档/审计脚本）
- 机器证据：`docs/status/evidence/local_ai_p3_environment.json`（由 `scripts/audit/local_ai_p3_environment_probe.py` 实测生成）
- 环境审计结论：**DEGRADED**（P3-A 允许继续实现正式适配器与自动化逻辑验证；真实模型加载/推理 POC 状态 **NOT_RUN**，阶段运行验证状态 **RUNTIME_NOT_TESTED**）

> 说明：P2 的历史验收/测试报告及其中记录的“执行时 HEAD / 未提交”描述属于历史事实，本次不修改。P3 以当前真实 HEAD `432bd179`、P2 已提交、主库 `0035_execution_control` 为基线。

---

## 1. 仓库与 Git 基线（实测）

| 项 | 实测值 | 验证方式 |
|---|---|---|
| 当前分支 | `main` | `git rev-parse --abbrev-ref HEAD` |
| 当前 HEAD | `432bd179ff489809ab0284ea505d2a44d9840665`（P2 提交） | `git rev-parse HEAD` |
| 父提交 | `1f9e575f9fc5af31df18b476c6d9d5e59959d857`（P1 提交） | `git rev-parse HEAD^` |
| 提交链 | `8831e4e` P0 → `1f9e575` P1 → `432bd179` P2 | `git log -3 --oneline` |
| 工作区（审计开始前） | clean，0 项 | `git status --porcelain=v1` |
| P2 提交范围 | 63 文件（39 新增 / 24 修改 / 0 删除）；未改 `backend/`、Worker、客户端、Alembic 迁移；无 `node_modules`/`dist` 夹带 | 用户核对结论 + 当前仓库代码实测一致 |
| 远端 | `origin https://github.com/tmdyl7166-cpu/MyRemote-Admin-1.0-main.git` | `git remote -v` |

---

## 2. 数据库基线（只读实测，未改主库）

| 项 | 实测值 | 证据 |
|---|---|---|
| 主库 | `test_database.db`（根目录，Git 忽略） | `local_ai_p3_environment.json.database` |
| 主库 SHA-256（执行 P3-A 前） | `6f9f161239ac061695f09f985d36514f876b26588465cd6eece6a341df10e1b3` | 只读 SHA-256 计算 |
| Alembic head/current | `0035_execution_control` | `python -m backend.db.migrate head/current`；`alembic_version` 表 |
| 实际表数 | **69** | `sqlite_master`（排除 `sqlite_%`） |
| ORM 映射表数 | **67**（`backend.db.models.Base.metadata.tables`） | 差额为已知遗留 `network_evidence` 等；**P3-A 不触碰** |
| 关键既有数据 | `users=5`、`test_campaigns=9`、`test_tasks=3`、`permissions=51`、`role_permissions=105`、`network_evidence=0` | 只读 SQLite 查询 |
| 既有 RBAC | 4 角色 `superadmin/redteam/blueteam/observer`；51 权限码；无 `model.*` 权限码 | `backend/core/rbac_catalog.py` + 数据库实测 |
| 迁移风格 | SQLite 幂等 `_has_table/_has_column` 建表/回滚；`0035` 最新 | `backend/alembic/versions/0035_execution_control.py` |

**P3-A 迁移计划（设计约束）**：仅新增单个 revision `0036`，只创建模型领域 5 张表 + 种子 `model.read/manage/execute` 权限与角色映射；不修改既有表、不修改 `network_evidence`、不重写历史迁移。迁移在隔离临时数据库副本上完成 upgrade→downgrade→upgrade，不直接迁移主库。

---

## 3. 后端现状审计

### 3.1 已存在、可复用

| 能力 | 现有实现 | P3-A 复用方式 |
|---|---|---|
| FastAPI 入口与生命周期 | `backend/main.py`（`verify_database_revision()`、CORS、请求校验错误处理、写中间件） | 新增 `/api/v1/models` 路由；需要把前缀加入 `RBAC_WRITE_PREFIXES`，CORS 允许 `PATCH`；启动时执行模型实例恢复核实（不建第二套启动框架） |
| 鉴权与项目隔离 | `backend/core/authz.py` `AuthzContext`、`ensure_project/can_access_campaign`、420 条既有测试覆盖 | 模型读写/管理/执行全部走 `AuthzContext` + 项目成员关系；不建第二套 RBAC |
| RBAC 目录 | `backend/core/rbac_catalog.py` | 新增 3 个权限码 `model.read/manage/execute`，扩展角色权限矩阵与写权限码 |
| 审计 | `backend/developer_center/security/audit.py` `write_audit()`（自动脱敏、限长） | 模型扫描/登记/更新/注销/实例创建/加载/停止/状态核实/测试均写审计（仅 ref/状态/错误码，不写路径与 prompt） |
| 进程安全基础 | `backend/services/process_control.py`（`pid_alive`、`WindowsJob`、`SupervisedProcess`、安全 argv） | 复用 PID 存活与 Windows Job Object 经验；模型 Runtime 使用独立 `shell=False` 参数数组与进程身份校验，不改变旧执行控制 |
| 配置 | `backend/core/config.py` `Settings`（pydantic-settings） | 新增 `MODEL_STORAGE_ROOT`、`MODEL_RUNTIME_*` 等配置默认值与校验 |
| 数据库会话 | `backend/db/session.py`、`backend/db/base.py`、`backend/db/models.py` | 在 `models.py` 追加 5 个 ORM 模型 |
| 测试框架 | pytest；`backend/tests/conftest.py` 用临时 DB + 自动迁移；`factories.py` | P3-A 测试沿用同一 fixture 与临时库，不触碰主库 |
| 证据/凭据 | `evidence_records`、`credentials` 已存在 | P3 只给 `evidence_ref` 留空/引用（无真实证据不伪造）；不提前实现 P4 Provider |

### 3.2 尚不存在（P3-A 需实现）

- 模型领域 ORM：无 `model_artifacts`、`model_versions`、`model_instances`、`model_capabilities`、`model_test_runs`。
- 模型存储服务：无 `MODEL_STORAGE_ROOT` 配置、无路径穿越/符号链接逃逸/格式头/SHA-256 校验服务。
- llama.cpp Runtime Adapter：仓库无 `llama-server` 集成、无进程生命周期/健康检查/推理客户端/进程身份校验。
- 生命周期服务：无模型注册/注销/实例创建/加载/停止/测试记录/启动恢复逻辑。
- 后端 API：`backend/api/v1/` 无 `models.py`，OpenAPI 无 `/api/v1/models*`。
- 前端真实模型页面：P2 的 `/models` 9 个页面全部是 `PlannedModulePage`（`/models` 为 `INTERFACE_ONLY`，其余 8 个 `PLANNED`），无真实 API 调用。
- P3 文档与机器证据：无 `LOCAL_AI_P3*` 文档，无 `local_ai_p3_*` JSON。

### 3.3 需要修改的既有文件

| 文件 | 最小改动 |
|---|---|
| `backend/db/models.py` | 追加 5 个模型领域 ORM 类与索引/约束 |
| `backend/core/config.py` | 追加模型存储/Runtime 配置与启动校验 |
| `backend/core/rbac_catalog.py` | 追加 `model.read/manage/execute`，加入角色矩阵与写权限码 |
| `backend/main.py` | 注册 models router；`RBAC_WRITE_PREFIXES` 加 `/api/v1/models`；CORS 允许 `PATCH`；lifespan 追加模型实例恢复调用 |
| `backend/tests/test_authz_rbac_isolation.py`、`test_task_queue.py`、`test_execution_nodes.py`、`test_project_scope_extensions.py` | 仅更新“当前 head 的权限条数/角色权限条数”断言（51/105 → 54/112）；保留历史迁移步骤断言，不改变任何权限行为测试 |
| `frontend/src/config/pageCapabilities.ts` | 将 models 9 页登记为真实组件/真实 API/`REAL_IMPLEMENTED` 或 `PARTIAL`；移除/更新 models 规划 API 列表 |
| `frontend/src/config/navigationData.ts` | 将 models 入口与 9 个子页 `feature_status` 更新为实际状态（保留原路由与结构，不建第二套导航） |
| `.gitignore` | 追加 `*.gguf`（确保模型权重不会误入 Git；默认存储根 `var/` 已被忽略） |
| `docs/README.md`、状态/台账/路线/总计划/缺口清单/架构与 API 合同/数据库设计 | 追加或更新 P3-A 实施事实，不改写 P0/P1/P2 历史报告与历史证据 JSON |

### 3.4 需要新增的文件（计划）

```text
backend/domains/__init__.py
backend/domains/models/{__init__.py,constants.py,storage.py,service.py}
backend/domains/model_runtimes/{__init__.py,config.py,registry.py}
backend/domains/model_runtimes/interfaces/{__init__.py,runtime_adapter.py}
backend/domains/model_runtimes/adapters/{__init__.py,llama_cpp_adapter.py,mock_adapter.py}
backend/domains/model_runtimes/process/{__init__.py,process_manager.py,process_monitor.py,process_registry.py}
backend/domains/model_runtimes/schemas/{__init__.py,runtime_schemas.py}
backend/api/v1/models.py
backend/alembic/versions/0036_local_ai_models.py
backend/tests/test_local_ai_p3_storage.py
backend/tests/test_local_ai_p3_runtime.py
backend/tests/test_local_ai_p3_migrations.py
backend/tests/test_local_ai_p3_models_api.py
backend/tests/test_local_ai_p3_security.py
frontend/src/services/models.ts
frontend/src/pages/ModelsCenterPage.tsx（或按 9 页复用的页面实现，直接登记到现有路由/能力表）
frontend/src/test/p3Models.test.tsx
scripts/audit/local_ai_p3_environment_probe.py（已新增）
scripts/audit/local_ai_p3_runtime_poc.py（离线 POC 状态记录）
scripts/audit/local_ai_p3_verification.py（最终验证证据生成）
docs/status/LOCAL_AI_P3*.md
docs/status/evidence/local_ai_p3_{environment,runtime_poc,verification}.json
docs/architecture/LOCAL_AI_MODEL_ARCHITECTURE.md
docs/operations/LOCAL_AI_P3_MODEL_RUNTIME_DEPLOYMENT.md（或 docs/status 下 Runtime 部署说明）
```

> 实施落位校正（P3-A 完成后补记，不改变上方“执行前计划”历史记录）：实际落位采用 P1 目标目录合同 `backend/domains/models/`、`backend/domains/model_runtimes/`（而不是把 `model_runtime/` 平铺到仓库根），与现有 `backend/api/v1`、`backend/services`、`backend/tests` 风格一致；测试文件实际为 `backend/tests/test_local_ai_p3_runtime.py`（存储/runtime/安全/正式适配器）、`test_local_ai_p3_models_api.py`（API/生命周期/RBAC/项目隔离）、`test_local_ai_p3_migrations.py`（0036 副本往返）；前端实际为 `frontend/src/services/models.ts` + `frontend/src/components/models/ModelsShared.tsx` + 9 个 `frontend/src/pages/Models*.tsx` 页面 + `frontend/src/test/p3Models.test.tsx`；验证证据脚本实际合并为 `scripts/audit/local_ai_p3_verification.py`（生成 `local_ai_p3_verification.json` 与 `local_ai_p3_runtime_poc.json`）。详见 `LOCAL_AI_P3_MODEL_STORAGE.md` / `LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md` / `LOCAL_AI_P3_TEST_REPORT.md`。

### 3.5 不能修改的既有模块 / 红线

- 不修改 P0/P1/P2 历史验收报告、P0/P1 证据 JSON、P2 测试结论与历史执行 HEAD 记录。
- 不触碰 `network_evidence` ORM 缺映射、H-01～H-07、`SECRET_KEY` 轮换、Git 凭据历史、13 个裸 SQL、根目录历史日志/DB 备份清理。
- 不重写/删除既有 `backend/services/{workflow_engine,task_queue,execution_control,tool_run,process_control,...}`、`backend/core/authz.py` 判定语义、旧 Worker/客户端/旧业务表。
- 不建立第二套 RBAC/任务队列/审计/执行控制/Workflow Engine。
- 不实现 P4 Provider 中心/Model Router、P5 Agent、P6 新 DAG 节点、P8 RAG/向量库。
- 不自动下载/安装 GGUF 模型；不在 Windows 阶段执行真实模型推理；不用 mock 结果宣称真实运行成功。

---

## 4. 前端现状审计（P2 遗留）

- P2 已建立统一导航/页面能力/路由：`frontend/src/config/navigationData.ts`、`pageCapabilities.ts`、`legacyRoutes.ts`、`frontend/src/router/index.tsx`、`frontend/src/layouts/AdminLayout.tsx`、`frontend/src/services/http.ts`。
- 页面能力注册表中 models 模块现有 9 页：
  - `/models`（模型总览）`INTERFACE_ONLY`
  - `/models/library`、`/models/files`、`/models/versions`、`/models/instances`、`/models/runtime`、`/models/capabilities`、`/models/test-runs`、`/models/resources` 均为 `PLANNED`
- 现状：全部回退 `PlannedModulePage`（`allowOperations=false`、`backendApis=[]`），`PLANNED_MODULE_META.models` 仍是 P3 前规划 API（`POST /models/scan`、`GET /models/{id}/files`、`POST /models/{id}/load`、`POST /models/{id}/unload`）。P3-A 将按真实 API 合同更新登记，不新建第二套路由/导航。
- 前端调用层：`frontend/src/services/http.ts` `apiRequest` 统一 JWT、错误归一化、超时与取消；模型页面将新建 `frontend/src/services/models.ts` 复用它。
- 前端测试框架：Vitest；`frontend/package.json` `test:ci = vitest run --maxWorkers=2`；P2 既有测试对 `models` 模块有“规划态”断言（`p2Architecture.test.tsx`、`p2Pages.test.tsx`），P3 实施后需同步更新这些断言，同时保持其余 P2 架构/路由/权限测试通过。

---

## 5. 实测运行环境摘要（详细见环境审计文档与 JSON）

| 项 | 实测值 |
|---|---|
| 操作系统 | Microsoft Windows 10 专业版 10.0.19045，64 位（当前执行环境为本地 Windows PC） |
| CPU | AMD Ryzen 7 5800H with Radeon Graphics，6 核 / 6 逻辑处理器，MaxClockSpeed 3194 MHz |
| 内存 | 总 9.78 GB，可用约 2.12 GB |
| GPU / CUDA | `VirtualBox Graphics Adapter (WDDM)`，AdapterRAM 0；`nvidia-smi`、`nvcc` 不存在；无可用 CUDA/NVIDIA GPU |
| 磁盘 | C: 空闲 25.72 GB；D: 空闲 4.42 GB；E: 0 |
| Python | `backend\venv\Scripts\python.exe` Python 3.12.10；fastapi 0.168.4、SQLAlchemy 2.1.10、alembic 1.20.1、pydantic 2.14.4、httpx 0.29.0、pytest 已装 |
| 模型运行依赖 | `torch`、`onnxruntime`、`llama_cpp`、`psutil` **均未安装**；`fastapi`/`httpx` 已装 |
| Node | v22.23.2 / npm 10.9.8 |
| llama.cpp | `llama-server`、`llama-cli`、`llama.cpp`、`cmake`、`nvcc`、`nvidia-smi` 均 `NOT FOUND`；常见目录 `C:\llama.cpp`、`D:\llama.cpp`、`D:\models` 等均不存在 |
| GGUF 模型 | 仓库（排除 venv/node_modules/.git/development-monitor）扫描 `.gguf` 数量 **0**；无系统模型目录配置；无 `MODEL_*`/`LLAMA_*`/`CUDA_*`/`GPU_*` 环境变量 |
| 模型存储目录 | 代码实际默认 `MODEL_STORAGE_ROOT=~/.local-ai/models`（仓库外，可由环境变量覆盖；保存/扫描/运行时解析均拒绝仓库内路径）；审计时默认目录尚不存在 |
| 能否真实启动 GGUF | **否**：无 llama-server、无 GGUF、无 GPU/CUDA、内存 9.78 GB 且当前空闲 2.12 GB；且 P3-A 任务边界禁止 Windows 阶段真实模型推理 |

**P3-A 判定**：
- `environment_status = DEGRADED`（可以完成代码实现、自动化逻辑/安全测试；真实 llama-server 未安装，运行时真实加载/推理不能在本阶段执行）。
- `runtime_poc_status = NOT_RUN`（P3-02 真实 `llama-server` 生命周期/推理 POC 需在具备 llama.cpp 的 Linux/GPU 或管理员授权的主机上执行；本阶段按 P3-A 要求用 Fake Process / Mock Runtime 验证行为，正式 Adapter 缺失依赖时真实返回 `NOT_CONFIGURED`/`UNAVAILABLE`，不伪造成功）。
- `P3-A` 完成后允许记录的状态：`IMPLEMENTED`（代码/迁移/API/前端实现）、`LOGIC_VERIFIED`（自动化逻辑/安全/回归测试通过）、`RUNTIME_NOT_TESTED`（真实 GGUF 加载/推理未执行）；**不得**记完整 P3 为 `VERIFIED`。

---

## 6. 当前环境不能执行的真实运行验证项

1. 真实 GGUF 文件发现/校验（无真实模型文件；仅可用符合 GGUF 头结构的合成小文件验证存储与文件识别逻辑，不把它当真实权重推理）。
2. 真实 `llama-server` 启动、版本检查、健康检查、真实自然语言推理、停止与进程退出（无 `llama-server` 可执行文件）。
3. GPU/CUDA 加速与显存占用验证（当前为 VirtualBox 虚拟显卡，无 NVIDIA/CUDA）。
4. P2 遗留的真实浏览器登录/菜单验收（P3-A 任务书未要求重做 P2，且未提供真实运行凭据/临时后端授权；P3 前端通过 Vitest 组件/接口 mock 测试 + `tsc` + `build` 验证，真实浏览器验收留待真实运行环境）。

---

## 7. 基线审计结论

- P3-A-01 基线审计通过（只读），可按 P3-A-02 起实施模型领域、0036 迁移、存储、Runtime、API、前端与测试。
- 后续所有阶段记录遵守：模型文件不入库/Git；不自动下载模型；不在 Windows 阶段执行真实模型推理；P3-A 完成后停止，不进入 P4；P4–P12 保持 `NOT_STARTED`。