# LOCAL_AI P3-A 自动化测试与回归报告（Test Report）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-09 自动化测试 / P3A-10 全项目回归）
- 日期：2026-12-26（UTC+8）
- 环境：Windows 10 专业版 10.0.19045 x64；Python 3.12.10（`backend/venv`）；Node v22.23.2 / npm 10.9.8；Vitest 5.1.2
- 机器证据：`docs/status/evidence/local_ai_p3_verification.json`
- 结论：**P3 专项测试、前端全量测试与后端全量回归（585 passed, 1 skipped）均已通过**（后端全量第 3 轮单独运行干净通过；第 1/2 轮失败与修复/隔离复跑见 §2–§3）。真实 GGUF/llama-server 推理与真实浏览器登录未执行（见 §6），P3-A 状态 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（非 `VERIFIED`）。

---

## 1. 测试环境与隔离

- 后端 pytest 使用 `backend/tests/conftest.py`：临时 `DATABASE_URL`（SQLite 临时文件）→ `run_migrations()` 到 `0036_local_ai_models`；临时 `EVIDENCE_STORAGE_PATH`；`ENVIRONMENT=test`；`SECRET_KEY` 测试值；`TestClient(app)` 触发 lifespan（`ENVIRONMENT=test` 不跑真实启动 reconcile 外部进程）。
- P3 专项测试全部使用 `tmp_path` 合成 GGUF 头文件 + 临时存储根（如 `tmp_path/"model-store"`，通过 `p3_env` fixture 设置 `MODEL_STORAGE_ROOT`）；**不读取/不写入仓库主库 `test_database.db`，不触碰真实模型文件，不下载 llama.cpp/模型**。
- 前端测试 Mock HTTP（`installApiMock` + `jsonResponse`），不连接真实后端/真实模型；不产生真实写操作。
- 日期/平台限制：Windows 符号链接用例 `test_storage_rejects_symlink_escape_and_scan_skips_symlink` 因当前账户无 `SeCreateSymbolicLinkPrivilege` 在测试内 `pytest.skip`（1 skipped）。

---

## 2. 后端测试（实测）

### 2.1 P3 专项与受影响旧测试

| 命令 | 结果 | 说明 |
|---|---|---|
| `.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_runtime.py -q` | **17 passed, 1 skipped** | 存储/安全 7 用例（1 个符号链接用例 skipped）+ 正式 `LlamaCppRuntimeAdapter` 契约/真实子进程（不加载模型）/Mock 边界；见 `LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`、`LOCAL_AI_P3_MODEL_STORAGE.md` |
| `.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_models_api.py -q` | **11 passed** | 认证/登记安全/扫描/详情/PATCH/注销/审计、RBAC+项目隔离、生命周期加载/健康/停止、文件篡改检测、测试记录+能力核验+prompt 不落库、启动恢复+身份安全、总览/运行时脱敏、删除阻止、生产默认正式适配器 |
| `.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_migrations.py -q` | **1 passed** | 隔离临时库 0036 upgrade→downgrade(0035)→upgrade 往返、表/列/索引/唯一约束、54/112 权限、`network_evidence` 保留、业务样本保留 |
| `.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_developer_center.py -q` | **14 passed**（12.28s） | 修复 P3 端点计数断言后单文件重跑通过（见 §3） |
| `.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_execution_control.py -q` | **20 passed**（39.82s） | 隔离重跑确认并发负载下失败的旧用例单独运行通过（见 §3） |

### 2.2 后端全量回归

命令：`.\backend\venv\Scripts\python.exe -m pytest backend/tests -q`（工作目录仓库根）

| 轮次 | 条件 | 结果 | 说明 |
|---|---|---|---|
| 第 1 轮 | 单独运行 | **1 failed, 584 passed, 1 skipped, 30 warnings in 785.71s** | 唯一失败：`test_developer_center.py::test_startup_snapshot_registers_method_level_endpoints` 仍断言旧端点数 244，实际 P3 新增 23 个模型端点后为 **267**；属当前 head 计数断言未同步，不是功能缺陷 |
| 修复 | — | `test_developer_center.py` 更新预期 267 并注明 0036 新增 23 条模型端点；单文件重跑 **14 passed** | 未弱化断言、未跳过测试 |
| 第 2 轮 | 与前端全量测试**并发**运行（高 CPU/IO 争用） | **1 failed, 584 passed, 1 skipped, 30 warnings in 1088.80s** | 唯一失败：`test_execution_control.py::test_cancel_kills_child_process_too`，`assert proc_row.tree_killed is True` 为 False；该文件本阶段未改、与模型中心无关，属时序竞态（子进程退出与取消树杀标记竞争）；单独重跑 `test_execution_control.py` **20 passed**（39.82s） |
| 第 3 轮 | 单独运行（无并发负载；前端测试/构建/tsc 已全部结束） | **585 passed, 1 skipped, 30 warnings in 890.42s（0:14:50），exit 0** | 全量通过（含 `test_developer_center.py`、`test_execution_control.py`、全部 P3 专项、旧 RBAC/任务队列/Worker/Workflow/Execution Control/项目管理/审计/报告等回归）；仅既有警告；1 skipped 为 Windows 符号链接权限用例（测试内 skip） |

> 最终结论：后端全量第 3 轮 **585 passed, 1 skipped**，0 failed；前端全量 **25 files / 222 tests passed**；专项结果如上。第 2 轮暴露的 `test_execution_control.py::test_cancel_kills_child_process_too` 是既有测试在资源争用下的时序竞态（第 1、3 轮全量均通过，第 2 轮并发失败后单独重跑 20 passed），本阶段未改该模块代码/测试；风险留待后续治理。

---

## 3. 失败与修复记录（真实失败，按根因处理）

1. **`test_developer_center.py::test_startup_snapshot_registers_method_level_endpoints`（第 1 轮失败）**
   - 现象：`AssertionError: expected 244 method-level endpoints, got 267`。
   - 根因：该测试硬编码当前 head 的 OpenAPI 方法级端点数；P3-A 注册 23 个 `/api/v1/models*` 端点（244 + 23 = 267，OpenAPI 另实测 224 paths / 267 operations）。
   - 修复：在测试中追加 0036 新增 23 条端点的清单注释并把断言值更新为 267；不改业务代码、不跳过断言。单文件重跑 14 passed。
   - 同类更新：`test_authz_rbac_isolation.py`（当前 head 54 权限/112 角色权限/observer 17）、`test_execution_nodes.py`（51→54）、`test_task_queue.py`（54/112）、`test_project_scope_extensions.py`（re-upgrade 54/112，保留 0024 downgrade 历史断言 44/88）；均为当前 head 计数同步，权限行为未改。
2. **`test_execution_control.py::test_cancel_kills_child_process_too`（第 2 轮并发运行失败）**
   - 现象：进程均已退出但 `proc_row.tree_killed` 仍为 False；该轮与前端全量测试并发运行，CPU 持续满载（后端耗时由 785.71s 拉长到 1088.80s）。
   - 定位：该用例/执行控制模块本阶段未修改，模型域代码不参与取消路径；第 1 轮全量通过，单文件 20 个用例重跑全部通过（39.82s）。判定为既有测试时序竞态受并发负载触发。
   - 处理：不修改/不跳过该既有测试（超出 P3-A 范围）；改为单独运行后端全量（第 3 轮），并在证据中保留第 2 轮失败事实与单独重跑结果。**未验证/风险**：该竞态在后续高负载 CI 中可能再次出现，建议后续阶段单独治理（不在 P3-A 内顺手修改）。
3. **前端专项测试踩坑（已修复）**：AntD 按钮两汉字自动插空格（用正则匹配）、带图标按钮 accessible name 含图标名、重复文本用 `getAllBy*`；`destroyOnClose` 废弃改 `destroyOnHidden`。最终 `p3Models.test.tsx` 14 passed。

---

## 4. 前端测试与构建（实测）

| 命令（工作目录 `frontend/`） | 结果 | 说明 |
|---|---|---|
| `npx vitest run src/test/p3Models.test.tsx --maxWorkers=2 --reporter=dot` | **14 passed** | `/models` 9 页注册/总览/库/文件扫描登记/实例生命周期+503 不伪造 READY/运行时无绝对路径/版本+能力核验/测试记录+无 READY/资源实时采样/observer 只读 |
| `npx vitest run src/test/p2Architecture.test.tsx src/test/p2Pages.test.tsx src/test/frontendIa.test.tsx --maxWorkers=2 --reporter=dot` | **55 passed** | P2 回归：models 9 页 `PARTIAL/REAL_IMPLEMENTED`、组件非 `PlannedModulePage`、`backendApis` 全部 `/api/v1/models*`、`plannedApis=[]`；providers/agents/knowledge/evaluations 仍 PLANNED/INTERFACE_ONLY；其余 P2 页面/导航不回归 |
| `npx tsc --noEmit` | **exit 0**（43.99s） | 全量 TypeScript 类型检查通过 |
| `npm run build`（`tsc --noEmit && vite build`） | **exit 0**（总 64.63s；vite 34.20s） | 3190 modules；生成 9 个 `Models*.tsx` 页面 + `ModelsShared` chunk；仅既有 Circular chunk / vendor-dayjs 空 chunk 警告，无错误；`dist/` 被 `frontend/.gitignore` 忽略未提交 |
| `npm run test:ci`（`vitest run --maxWorkers=2`） | **25 test files passed / 222 tests passed**（Duration 995.88s） | 前端全量回归通过（含 `p3Models`、`p2Architecture`、`p2Pages`、`frontendIa` 等）；仅有既有 React `act`/AntD 警告，无失败 |

---

## 5. 覆盖矩阵（P3-A 验收点 ↔ 测试证据）

| 验收点 | 自动化证据 | 状态 |
|---|---|---|
| 5 表 ORM + 0036 迁移可升级/降级/保留旧数据 | `test_local_ai_p3_migrations.py`（1 passed） | LOGIC_VERIFIED |
| 主库未迁移且 SHA 不变 | 验证脚本 `local_ai_p3_verification.json`（SHA 比对、69 表、0035、无模型表） | LOGIC_VERIFIED |
| 路径穿越/绝对路径/盘符/仓库内根/GGUF 头/版本/哈希/大小上限/扫描标记 | `test_local_ai_p3_runtime.py` 存储用例；`test_local_ai_p3_models_api.py::test_model_register_security_validation` | LOGIC_VERIFIED（符号链接分支 SKIPPED：Windows 权限） |
| 正式 llama.cpp Adapter 未配置/缺失/非 llama 可执行文件不伪造可用 | `test_formal_adapter_*`、`test_registry_returns_formal_adapter_by_default`、API 503 断言 | LOGIC_VERIFIED |
| 启动参数白名单/健康/推理契约/错误映射/进程身份不误杀 | `test_formal_adapter_*`、`test_real_managed_process_lifecycle_identity_and_no_wrong_kill`、`test_formal_adapter_health_check_contract_with_stub`、`test_formal_adapter_inference_contract_with_stub` | LOGIC_VERIFIED（stub，非真实 llama-server） |
| 实例生命周期 STOPPED→LOADING→READY/FAILED、只读 status、health/stop/幂等/启动恢复 | `test_local_ai_p3_models_api.py`（生命周期/身份/启动恢复） | LOGIC_VERIFIED（Mock 注入） |
| 测试记录/能力核验/prompt 不落库/项目隔离/脱敏 | `test_test_runs_success_failure_capabilities_and_isolation`、`test_rbac_and_project_isolation_for_models_and_instances`、`test_overview_runtime_status_and_redaction` | LOGIC_VERIFIED |
| 认证 401、observer 只读 403、redteam 无 manage、blueteam 无 execute、跨项目 404 | `test_models_endpoints_require_authentication`、`test_rbac_and_project_isolation_for_models_and_instances`、旧 RBAC 回归 | LOGIC_VERIFIED |
| `/models` 9 页真实 API 接入、无假数据、错误不伪造 READY、observer 前端只读 | `frontend/src/test/p3Models.test.tsx`（14 passed） | LOGIC_VERIFIED |
| P2 导航/页面/旧路由/旧功能不回归 | 前端全量 25 files / 222 tests passed；后端全量 **585 passed, 1 skipped**（第 3 轮） | LOGIC_VERIFIED |
| 真实 GGUF 加载/推理/GPU/真实浏览器登录 | 未执行 | **RUNTIME_NOT_TESTED / NOT_RUN** |

---

## 6. 未执行 / 未验证（不得视为通过）

1. **真实 GGUF 模型加载与真实 llama-server 推理**：`NOT_RUN` / `RUNTIME_NOT_TESTED`（本机无 llama.cpp/GGUF/GPU；P3-A 边界禁止 Windows 阶段真实推理与自动下载）。详见 `LOCAL_AI_P3_RUNTIME_POC.md`。
2. **真实浏览器 + 真实后端 + 真实数据库账号的前端端到端验收**：`NOT_RUN`（P3A-08 验证为 `tsc`/`build`/Vitest mock API；P2 遗留的真实浏览器登录实测仍未获授权启动真实后端）；真实部署后复测步骤见 `LOCAL_AI_P3_RUNTIME_POC.md` §4 与 P2 测试报告。
3. **Windows 符号链接逃逸运行时分支**：`SKIPPED`（当前账户无创建符号链接权限）；需在 Linux/有权限环境或管理员授权下执行。
4. **主库迁移 0036 与真实业务数据写入**：未执行（主库保持 0035/69 表/SHA 不变）；部署前按 `LOCAL_AI_P3_DATABASE_MIGRATION.md` §4 备份后迁移。
5. **真实性能/并发/长稳测试（真实模型进程）**：未执行；当前只验证协议/生命周期逻辑与前端组件行为。

---

## 7. 复跑命令汇总

```powershell
Set-Location D:\D\MyRemote-Admin-1.0-main

# 后端 P3 专项
.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_runtime.py -q
.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_models_api.py -q
.\backend\venv\Scripts\python.exe -m pytest backend/tests/test_local_ai_p3_migrations.py -q

# 后端全量（单独运行，避免与前端全量并发争用资源）
.\backend\venv\Scripts\python.exe -m pytest backend/tests -q

# 前端专项与全量
Set-Location frontend
npx vitest run src/test/p3Models.test.tsx --maxWorkers=2 --reporter=dot
npx tsc --noEmit
npm run build
npm run test:ci

# P3 证据生成（只读采集；参数为本次实测结果）
Set-Location ..
.\backend\venv\Scripts\python.exe scripts\audit\local_ai_p3_verification.py --help
```

（完）