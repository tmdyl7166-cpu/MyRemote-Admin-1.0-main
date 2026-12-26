# LOCAL_AI P3 模型 API 与前端页面映射（API Mapping）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-06 / P3A-08）
- 日期：2026-12-26（UTC+8）
- 后端实现：`backend/api/v1/models.py`（prefix `/models`，注册到 `/api/v1/models*`）
- 前端实现：`frontend/src/services/models.ts`、`frontend/src/components/models/ModelsShared.tsx`、`frontend/src/pages/Models*.tsx` 9 页
- 状态：`IMPLEMENTED` + `LOGIC_VERIFIED`（API mock 组件测试） + 真实浏览器/真实 llama-server **`RUNTIME_NOT_TESTED`**

---

## 1. 通用约定（实际代码）

- 全部端点要求 JWT（`Depends(get_current_user)`）+ 服务层 `AuthzContext.require(...)`；未登录 401，无权限 403，跨项目/不可见资源 404/403，项目参数非法 400/403。
- 请求体 Pydantic 模型全部 `extra="forbid"`；`model_ref` / `instance_ref` 路径参数经 `encodeURIComponent`。
- 响应模型不含绝对路径、`process_identity`、可执行文件路径、prompt 原文、环境变量值；不把内部异常堆栈返回前端。
- 错误格式：`HTTPException(status_code, detail={"code": "<DOMAIN_CODE>", "message": "<中文说明>"})`；前端 `extractDetail` 展示 `message`。
- 写操作审计（`backend.developer_center.security.audit.write_audit`）：`model.scan`、`model.register`、`model.update`、`model.delete`、`model.instance.create`、`model.instance.load`、`model.instance.stop`、`model.instance.health_check`、`model.test_run.create`；成功 `result="success"`，失败分支 `result="failed"`；审计不记 prompt/绝对路径。
- 分页：列表端点支持 `limit`（上限 200）/`offset`；响应 `{items, total, limit, offset}`（不同资源字段一致）。
- 注册总数（`app.openapi()` 实测，见 `local_ai_p3_verification.json`）：模型端点 **23** 个；全应用 paths/operations 以脚本实测值为准（P0 旧基线为 206/244）。

---

## 2. 端点清单（23 个）

| # | 方法与路径 | 权限（服务层） | 审计 | 说明 / 主要失败码 |
|---:|---|---|---|---|
| 1 | `GET /api/v1/models/overview` | `model.read` | — | 模型总览统计：模型/版本/实例/异常实例/测试记录/运行时/存储状态；不含路径 |
| 2 | `POST /api/v1/models/scan` | `model.manage` | `model.scan` | 只读扫描受控存储目录；不自动登记/下载；`truncated`/`skipped_symlinks` 如实返回；根不安全 `MODEL_STORAGE_UNSAFE`(503) |
| 3 | `GET /api/v1/models/runtime/status` | `model.read` | — | 正式适配器 `detect_runtime()` 结果 + 存储状态 + 活跃实例统计；未配置 → `NOT_CONFIGURED`；`runtime_poc_status=RUNTIME_NOT_TESTED` |
| 4 | `GET /api/v1/models/runtime/capabilities` | `model.read` | — | 适配器声明的参数范围（context_length/threads/gpu_layers/parallel）、推理限制、支持格式/推理类型、GPU 状态与说明 |
| 5 | `GET /api/v1/models/instances` | `model.read` | — | 实例列表（`limit/offset/status/project_ref/model_ref`）；仅返回可见实例；含统一/实时派生信息（只读） |
| 6 | `GET /api/v1/models/instances/{instance_ref}` | `model.read` | — | 实例详情（不返回 `process_identity`） |
| 7 | `GET /api/v1/models/instances/{instance_ref}/status` | `model.read` | — | **只读**实时核实：返回 DB 状态 + `effective_status`/`live_status`/`live`/可能 `effective_error_code`/`needs_attention`；**不改库（persist=False）** |
| 8 | `POST /api/v1/models/instances/{instance_ref}/health-check` | `model.execute` | `model.instance.health_check` | 主动健康核实并持久化状态/错误码/最近检查时间；失败如实落库 |
| 9 | `POST /api/v1/models/instances/{instance_ref}/load` | `model.execute` | `model.instance.load` | 原子 claim `LOADING` → 校验文件 SHA-256/GGUF → 正式适配器启动；成功 `READY`；未配置运行时 → 503 `RUNTIME_NOT_CONFIGURED`；文件缺失/篡改 `MODEL_FILE_MISSING`/`MODEL_FILE_CORRUPT` 等 503/409/500；适配器拒绝如实 `FAILED` |
| 10 | `POST /api/v1/models/instances/{instance_ref}/stop` | `model.execute` | `model.instance.stop` | 幂等停止；PID 身份核对；不匹配不杀进程并标 `FAILED/PID_IDENTITY_MISMATCH`；未运行返回真实状态 |
| 11 | `GET /api/v1/models/versions` | `model.read` | — | 全局版本列表（`limit/offset/model_ref`），含 `file_status`/能力声明数量；仅可见模型 |
| 12 | `GET /api/v1/models/capabilities` | `model.read` | — | 全局能力列表（`model_ref/verified` 过滤），区分 `verified=false` 仅声明与 `verified=true` 已核验（`verification_ref`） |
| 13 | `GET /api/v1/models/test-runs` | `model.read` | — | 全局测试记录列表（`limit/offset/model_ref/instance_ref/status`），按可见项目过滤；不含 prompt |
| 14 | `GET /api/v1/models` | `model.read` | — | 模型列表（`q/status/project_ref/limit=200/offset`），按 GLOBAL/项目成员可见性过滤 |
| 15 | `POST /api/v1/models` | `model.manage` | `model.register` | 登记模型/版本：校验 `storage_ref`（相对、无穿越/链接）、GGUF 头/SHA-256/期望哈希/大小；写声明能力 `verified=false`；非法 → `MODEL_STORAGE_UNSAFE`/`MODEL_SYMLINK_ESCAPE`/`MODEL_HASH_MISMATCH`/`MODEL_FILE_CORRUPT`/`MODEL_FORMAT_UNSUPPORTED` 等；重复/冲突 409 |
| 16 | `GET /api/v1/models/{model_ref}` | `model.read` | — | 模型详情：制品 + 版本（含能力）+ 可见实例 + 测试记录摘要；注销后行为按真实状态 |
| 17 | `PATCH /api/v1/models/{model_ref}` | `model.manage` | `model.update` | 更新元数据（name/description/family/source 等）；不修改已登记文件哈希 |
| 18 | `DELETE /api/v1/models/{model_ref}` | `model.manage` | `model.delete` | 注销登记（软删除 `RETIRED`）；有关联/活跃实例时 409 阻止；**不删除磁盘权重文件** |
| 19 | `GET /api/v1/models/{model_ref}/versions` | `model.read` | — | 指定模型的版本列表（`limit/offset`） |
| 20 | `GET /api/v1/models/{model_ref}/instances` | `model.read` | — | 指定模型的可见实例列表 |
| 21 | `POST /api/v1/models/{model_ref}/instances` | `model.execute` | `model.instance.create` | 创建实例（初始 `STOPPED`）；`runtime_config` 白名单校验并规范化默认值；`project_ref` 上下文规则（见权限文档）；失败 400/403/404/409 |
| 22 | `GET /api/v1/models/{model_ref}/test-runs` | `model.read` | — | 指定模型的测试记录列表（按可见项目） |
| 23 | `POST /api/v1/models/{model_ref}/test-runs` | `model.execute` | `model.test_run.create` | 发起 `chat_completion` 测试：校验实例归属 + `READY` + 有 pid；参数边界 prompt 1–8000 / max_tokens 1–2048 / temperature 0–2；成功写 latency/tps/token 计数/`reply_preview[:500]`/`first_token_latency_ms=None`，不存 prompt；失败写错误码并返回真实失败结果；指定 `capability_key` 成功时 upsert `verified=True + verification_ref=test_run_ref`；失败分支审计不记 prompt |

### 2.1 非业务端点/注册表关键点

- `backend/main.py`：`RBAC_WRITE_PREFIXES` 增加 `/api/v1/models`（写方法经既有只读中间件判定；observer 无法写入）；CORS `allow_methods` 增加 `PATCH`。
- `lifespan`：非 `test` 环境 best-effort 调用 `model_service.reconcile_instances_on_startup(db)`，异常捕获不影响启动。
- OpenAPI 安全：全部 `/api/v1/models*` 在 `app.openapi()` 注册；前端 `pageCapabilities.ts` 中 9 页的 `backendApis` 均为 `/api/v1/models*` 前缀且 `plannedApis=[]`（`p3Models.test.tsx` 断言）。

---

## 3. 前端服务层（`frontend/src/services/models.ts`）

全部复用 `frontend/src/services/http.ts` 的 `apiRequest`（统一 JWT、错误归一化、超时/取消）；请求路径相对 `/models...`（`apiRequest` 自动拼 `/api/v1`）：

| 导出函数 | 方法 / 路径 | 备注 |
|---|---|---|
| `listModels` / `getModel` / `registerModel` / `updateModel` / `deleteModel` | `GET/POST /models`、`GET/PATCH/DELETE /models/{ref}` | `registerModel`/`updateModel` payload 省略空可选字段、`expected_sha256` 小写、`capabilities` 默认 `[]` |
| `scanModels` | `POST /models/scan` | 超时 60s |
| `getModelsOverview` | `GET /models/overview` | — |
| `listVersions` / `listCapabilities` / `listTestRuns` | `GET /models/versions`、`/models/capabilities`、`/models/test-runs` | 支持 `limit`/`offset`/过滤参数 |
| `listInstances` / `createInstance` | `GET /models/instances`、`POST /models/{ref}/instances` | 支持 `model_ref`/`status`/`project_ref` |
| `loadInstance` / `stopInstance` / `getInstanceStatus` / `healthCheckInstance` | `POST /models/instances/{ref}/load|stop|health-check`、`GET .../status` | `loadInstance` 超时 90s；`stop` 默认 |
| `createTestRun` | `POST /models/{ref}/test-runs` | 超时 150s；请求体 `instance_ref/test_type='chat_completion'/prompt/max_tokens/temperature` + 可选 `capability_key/system_prompt`；**不传 `project_ref`**（后端按实例上下文判定） |
| `getRuntimeStatus` / `getRuntimeCapabilities` | `GET /models/runtime/status`、`/models/runtime/capabilities` | 不展示绝对路径 |

---

## 4. 前端页面 ↔ API 映射（9 页）

| 页面路由 | 组件文件 | `pageCapabilities` 状态 / 操作 | 真实调用 API | 主要验证（`p3Models.test.tsx`） |
|---|---|---|---|---|
| `/models` | `pages/ModelsOverviewPage.tsx` | `PARTIAL` / `allowOperations=false` | `GET /models/overview`（仅 GET） | 统计、运行时 NOT_CONFIGURED、`RUNTIME_NOT_TESTED`、500 错误+重试、无假数据 |
| `/models/library` | `pages/ModelsLibraryPage.tsx` | `PARTIAL` / 管理员可登记/注销 | `GET /models`、`GET /models/{ref}`、`POST /models`、`DELETE /models/{ref}` | 列表/详情 Drawer/注销（POST/DELETE payload、提示文件未删除） |
| `/models/files` | `pages/ModelsFilesPage.tsx` | `PARTIAL` / 管理员扫描+登记 | `GET /models/overview`（存储状态）、`POST /models/scan`、`POST /models` | 不自动扫描；手动扫描结果（已登记/重复/无效/skipped_symlinks/truncated）；登记预填 `storage_ref`+`sha256`；observer 无写按钮且无写请求；403 非空 |
| `/models/versions` | `pages/ModelsVersionsPage.tsx` | `PARTIAL` / 只读 | `GET /models/versions`（`limit=200`） | 版本、文件状态、能力计数/声明；空状态引导 |
| `/models/instances` | `pages/ModelsInstancesPage.tsx` | `PARTIAL` / 管理员/执行角色操作，observer 只读 | `GET /models/instances`、`GET /models`、`GET /models/{ref}`、`POST /models/{ref}/instances`、`GET /models/instances/{ref}/status`、`POST .../health-check|load|stop` | 只读刷新状态显示 DB READY + effective FAILED/PROCESS_EXITED；加载 503 显示真实错误不伪造 READY；创建 Modal 版本/项目/runtime_config；observer 仅刷新 |
| `/models/runtime` | `pages/ModelsRuntimePage.tsx` | `PARTIAL` / 只读 | `GET /models/runtime/status`、`GET /models/runtime/capabilities` | NOT_CONFIGURED 提示、参数范围表、能力标签、无绝对路径 |
| `/models/capabilities` | `pages/ModelsCapabilitiesPage.tsx` | `PARTIAL` / 只读 | `GET /models/capabilities` | 仅声明 vs 已核验 Tag（`data-verified`）、`verification_ref`、筛选 |
| `/models/test-runs` | `pages/ModelsTestRunsPage.tsx` | `PARTIAL` / 可发起测试 | `GET /models/test-runs`、`GET /models/instances?status=READY`、`POST /models/{ref}/test-runs` | 历史记录、`first_token_latency_ms=null`→“未采集（非流式）”、READY 实例表单提交 payload、成功 Alert（首 token 未采集 + 回复预览）、无 READY 提示、只读提示 |
| `/models/resources` | `pages/ModelsResourcesPage.tsx` | `PARTIAL` / 只读 | `GET /models/instances`、`GET /models/runtime/status`、`GET /models/instances/{ref}/status`（最多 20 个活跃实例） | 实时采样 RSS/CPU、GPU `未采集（GPU 不可用）`、采样失败说明、空状态 |

`frontend/src/config/navigationData.ts`：models 模块及 9 子页 `feature_status=PARTIAL`，描述如实提及 `RUNTIME_NOT_TESTED`/真实 API；`frontend/src/config/pageCapabilities.ts`：9 页 `real(...)` 定义（组件、backendApis、allowOperations、projectScoped、dependencies `['P3']`、notes）；`MODULE_OVERRIDE.models={}`；不再回退 `PlannedModulePage`。

---

## 5. 未接入/说明

- `PATCH /api/v1/models/{model_ref}` 已有后端实现与 API 测试；前端 P3A-08 未提供编辑 UI（非验收缺口，按“最小真实接入”保留，后续可补）。
- `AiOverviewPage.tsx` 的“本地模型数量”仍显示 P2 的“尚未接入”（未改 P2 范围，P2 测试断言保持通过）；模型总览以 `/models` 为准。
- 真实浏览器登录 → 页面 → 真实后端调用未在 Windows 阶段执行（前端为 Vitest mock API 组件测试 + `tsc`/`build`；真实后端 API 由 pytest TestClient + 临时库验证）；真实 llama-server 推理 `RUNTIME_NOT_TESTED`。

（完）