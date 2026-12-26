# LOCAL_AI 模型领域架构（Model Architecture）

- 文档编号：`ARCH-LOCAL-AI-MODEL`
- 阶段：`TASK-LOCAL-AI-P3-001` / **P3-A**（P3A-01～P3A-11）
- 日期：2026-12-26（UTC+8）
- 阶段状态：**`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`**（不把 P3 标为 `VERIFIED`；P4–P12 保持 `NOT_STARTED`）
- 适用边界：仅本地 GGUF 模型制品/版本/实例生命周期、受控存储、正式 llama.cpp Adapter、模型 API 与 `/models` 9 页；**不包含** P4 Provider/Model Router、P5 Agent、P6 新 DAG 节点、P8 RAG/向量库。
- 机器证据：`docs/status/evidence/local_ai_p3_verification.json`、`local_ai_p3_runtime_poc.json`、`local_ai_p3_environment.json`

---

## 1. 目标与非目标

### 1.1 P3-A 目标

1. 以**仓库外受控存储 + DB 元数据**管理本地 GGUF 模型文件：扫描、登记、版本、SHA-256/GGUF 头校验、注销登记（不删文件）。
2. 以**正式 `LlamaCppRuntimeAdapter`** 实现 llama.cpp 服务检测/版本探测、模型文件校验、受控参数白名单、启动、`GET /health` 健康检查、`POST /v1/chat/completions` 推理测试、停止与进程身份校验；缺少依赖时如实返回错误，不伪造成功。
3. 以**模型生命周期服务**统一管理模型制品、版本、能力声明/核验、实例（`STOPPED/LOADING/READY/UNHEALTHY/FAILED/STOPPING`）、测试记录（`model_test_runs`）、启动恢复核实与统一状态派生。
4. 以既有 `AuthzContext` + RBAC + 项目成员关系提供权限/项目隔离、审计与脱敏响应；不新建第二套 RBAC/任务队列/审计/执行控制。
5. `/models` 9 个前端页面全部接入真实 `/api/v1/models*` API，删除假数据/假操作；`PlannedModulePage` 不再用于模型页。

### 1.2 明确不做（本阶段）

- 不自动下载/安装真实 GGUF 模型或 llama.cpp；**Windows 阶段不执行真实模型推理**。
- 不把真实运行验证写成通过：真实模型加载/推理保持 `RUNTIME_NOT_TESTED`，`runtime_poc_status = NOT_RUN`。
- 不实现 Provider 抽象/路由/外部 OpenAI 兼容调用/请求日志（P4）。
- 不建第二套任务队列或 Worker；模型实例是后端本地管理的 `llama-server` 子进程，执行权限走 `model.execute`。
- 不提前实现 Agent / 新 DAG 节点 / 知识库 / Embedding 向量库 / 评估中心。
- 不改既有 `network_evidence` ORM、H-01～H-07、`SECRET_KEY` 轮换、Git 历史、13 个裸 SQL、根目录历史日志/DB 备份；不迁移主库 `test_database.db`（仅在副本/临时库验证 0036）。

---

## 2. 分层结构（实际落位）

```text
backend/
├── core/
│   ├── config.py                         # MODEL_STORAGE_ROOT / MODEL_RUNTIME_* / MODEL_MAX_FILE_BYTES / MODEL_SCAN_MAX_FILES
│   └── rbac_catalog.py                   # + model.read / model.manage / model.execute（54 权限 / 112 角色权限）
├── db/models.py                          # + ModelArtifacts/ModelVersions/ModelInstances/ModelCapabilities/ModelTestRuns（ORM 72 表）
├── alembic/versions/0036_local_ai_models.py  # 单 revision：5 表 + 3 权限码种子 + 角色映射；可 downgrade
├── domains/
│   ├── models/
│   │   ├── constants.py                  # 状态枚举、参数边界、统一状态派生 derive_unified_state
│   │   ├── storage.py                    # ModelStorageService：路径安全/GGUF/SHA-256/扫描
│   │   └── service.py                    # 生命周期/权限/隔离/测试记录/总览/运行时状态/启动恢复
│   └── model_runtimes/
│       ├── registry.py                   # 生产单例固定返回正式 LlamaCppRuntimeAdapter；Mock 仅测试注入
│       ├── interfaces/runtime_adapter.py # 适配器协议与错误类型
│       ├── adapters/llama_cpp_adapter.py # 正式 llama.cpp 适配器（真实实现，非占位）
│       ├── adapters/mock_adapter.py      # 仅测试用 Mock/Fake 行为注入
│       ├── process/{process_manager,process_monitor,process_registry}.py  # subprocess 受控启动/身份/健康探测/资源
│       └── schemas/runtime_schemas.py    # RuntimeDetection/LaunchResult/HealthResult/InferenceResult 等
├── api/v1/models.py                      # /api/v1/models* 共 23 个端点（Pydantic extra=forbid + AuthzContext + 审计）
└── main.py                               # include models router；写前缀加 /api/v1/models；CORS 允许 PATCH；启动 reconcile（非 test）

frontend/src/
├── services/models.ts                    # 真实 API 客户端（复用 apiRequest）
├── components/models/ModelsShared.tsx    # 能力标签/状态 Tag/格式化/权限视图/ModelRegisterModal
├── pages/Models*.tsx                     # 9 页：Overview/Library/Files/Versions/Instances/Runtime/Capabilities/TestRuns/Resources
├── config/navigationData.ts              # models 模块 + 9 子页 PARTIAL
├── config/pageCapabilities.ts            # 9 页 real(...) 注册，backendApis 全部 /api/v1/models*，plannedApis=[]
└── test/p3Models.test.tsx                # 14 用例
```

---

## 3. 数据模型与不变量

5 张表（见 `LOCAL_AI_P3_DATABASE_MIGRATION.md`）：

| 表 | 关键字段 | 不变量 |
|---|---|---|
| `model_artifacts` | `artifact_ref`(唯一)、`name`、`family/source/format/status`、`project_id` FK `test_campaigns.id` (`SET NULL`)、`created_by` FK `users.id` | `project_id=NULL` = GLOBAL 公共模型，非空 = 项目私有；只存相对存储引用与元数据，不存权重/blob；注销为状态 `RETIRED` + 软删除（`deleted_at`），不删除磁盘文件 |
| `model_versions` | `version_ref`(唯一)、`artifact_id`、`storage_ref`、`file_size`、`sha256`、`architecture/quantization/context_length`、`status/file_status`、`validated_at` | `storage_ref` 始终为相对受控根的 POSIX 风格路径；不存绝对路径；`file_status` 为 `VALID/MISSING/CORRUPT/HASH_MISMATCH/UNSUPPORTED/TOO_LARGE` |
| `model_instances` | `instance_ref`(唯一)、`version_id`、`project_id` FK `test_campaigns.id` (`SET NULL`)、`runtime/host/port/process_id/process_identity/status/runtime_config/resource_summary/error_code` | 创建为 `STOPPED`；加载原子 claim `STOPPED|FAILED → LOADING → READY|FAILED`；`process_identity` 仅内部保存，不返回 API；项目私有模型实例固定 `project_id=模型项目`，GLOBAL 模型实例由创建者所在项目上下文决定 |
| `model_capabilities` | `version_id`、`capability_key`、`capability_value` JSON、`verified`、`verification_ref`、`(version_id, capability_key)` 唯一 | 登记时能力为“仅声明”（`verified=False`）；仅 `chat_completion` 测试成功且指定 `capability_key` 时 upsert `verified=True` + `verification_ref=test_run_ref`；不伪造能力核验 |
| `model_test_runs` | `test_run_ref`(唯一)、`instance_id`、`version_id`、`project_id`、`trace_id`、`test_type`、`status`、`latency_ms`、`first_token_latency_ms`、`tokens_per_second`、`prompt_tokens`、`completion_tokens`、`result_summary`、`error_code/error_message`、`evidence_ref` | `test_type` 仅 `chat_completion`；不持久化 prompt/system_prompt；`result_summary` 仅存 `reply_preview[:500]` 等摘要；`first_token_latency_ms=None` 如实表示非流式未采集；`evidence_ref` 预留不伪造 |

状态口径：

- **统一模型态**（`UNIFIED_MODEL_STATES`，来自 P2 9 态 + 模型领域补充）：`DISCOVERED / REGISTERED / VALIDATING / AVAILABLE / LOADING / LOADED / RUNNING / STOPPING / STOPPED / ERROR / UNAVAILABLE`。`LOADED`/`RUNNING` 由实例/实时核实**派生**，不直接落库。
- **实例状态**：`STOPPED / LOADING / READY / UNHEALTHY / FAILED / STOPPING`；`ACTIVE_INSTANCE_STATUSES = LOADING, READY, UNHEALTHY, STOPPING`。
- **统一派生**（`derive_unified_state`）：`LOADING/STOPPING` 原样；`READY` 且实时健康且进程存活 → `RUNNING`；`READY` 且进程存活但健康失败 → `UNHEALTHY`；`FAILED/UNHEALTHY` → `ERROR`；版本/制品 `ERROR/UNAVAILABLE` → 对应值；其余回退到版本/制品状态。**GET 实例状态接口只读（`persist=False`）返回 DB 状态 + 实时状态/`effective_status`，不修改数据库**；POST 健康核实才持久化。

---

## 4. 受控存储（D02 安全边界）

- 默认根 `MODEL_STORAGE_ROOT=~/.local-ai/models`（仓库外，可环境变量覆盖；相对路径按仓库根解析后校验）。根位于仓库内 → `MODEL_STORAGE_UNSAFE`（HTTP 503），拒绝服务。
- `storage_ref` 只允许相对 POSIX 风格路径：拒绝绝对路径、盘符（`C:`）、反斜杠、`..`、空段、非法字符；逐段 `lstat` 拒绝符号链接（`MODEL_SYMLINK_ESCAPE`），解析后再次确认仍在根内。
- 文件校验：扩展名 `.gguf`、GGUF 魔数 `GGUF` + 版本校验、大小 ≤ `MODEL_MAX_FILE_BYTES`（默认 200 GiB）、流式 SHA-256；扫描上限 `MODEL_SCAN_MAX_FILES=500`，超限返回 `truncated=true`；符号链接跳过并计入 `skipped_symlinks`。
- 扫描不自动登记：`POST /api/v1/models/scan` 只读扫描并把每个文件标为 `registered / duplicate / error / skipped_symlinks`，返回相对 `storage_ref`，**不返回绝对路径**。
- 错误码映射：缺失 → `MODEL_FILE_MISSING`，损坏/非法 → `MODEL_FILE_CORRUPT`，其它存储错误 → `MODEL_STORAGE_ERROR`（由 `classify_error_code` 统一）。
- 运行时解析 `resolve_for_runtime(storage_ref)` 仅在内部返回受控绝对路径（用于启动 `llama-server`），API/审计/响应永不出绝对路径。

---

## 5. 模型运行时（正式 llama.cpp Adapter）

### 5.1 设计约束

- 可执行文件仅来自管理员配置的绝对路径 `MODEL_RUNTIME_EXECUTABLE`；**不在 PATH 搜索**，不接受用户传入可执行文件或任意 CLI 参数。
- `MODEL_RUNTIME_HOST` 仅允许回环 IP（`127.0.0.1` / `::1`），端口从 `MODEL_RUNTIME_PORT_RANGE`（默认 `18080-18099`）分配并检查占用。
- 子进程使用 `subprocess` 参数数组（`shell=False`），环境仅附加 `LOCAL_AI_MODEL_INSTANCE=<instance_ref>` 等受控项。
- `registry.get_runtime_adapter()` 在生产只返回 `LlamaCppRuntimeAdapter(settings)`；`MockRuntimeAdapter` 只能通过 `set_runtime_adapter_for_tests` 注入，生产代码不调用，无环境变量开关可切到 Mock。

### 5.2 正式适配器实现点（`llama_cpp_adapter.py`）

| 能力 | 行为 |
|---|---|
| `detect_runtime()` | 未配置/非绝对 → `available=False, detail_code=RUNTIME_NOT_CONFIGURED`；不存在/不可执行 → `RUNTIME_EXECUTABLE_NOT_FOUND`；执行 `<exe> --version` 解析版本，超时 `RUNTIME_VERSION_TIMEOUT`、输出不符 `RUNTIME_VERSION_UNEXPECTED`；成功才 `available=True` + `version`；**不暴露可执行路径** |
| `validate_model()` | 文件存在/可读、`.gguf` 扩展、GGUF 魔数/版本、大小限制、SHA-256 校验；错误码 `MODEL_FILE_NOT_FOUND / MODEL_FORMAT_UNSUPPORTED / MODEL_FILE_CORRUPT / MODEL_HASH_MISMATCH` |
| 启动参数白名单 | 仅 `context_length(128-131072)`、`threads(1-64)`、`gpu_layers(0-200)`、`parallel(1-4)`；未知/非整数/越界 → `RuntimeStartError(INVALID_RUNTIME_PARAMETER)`；默认 `2048/2/0/1` |
| `start_instance()` | 分配端口 → 构造 argv（`--model/--host/--port/--ctx-size/--threads/--n-gpu-layers/--parallel` 等）→ `spawn` → 轮询 `GET /health`（`start_timeout=60s`, `poll_interval=0.5s`）→ 返回 pid/port/process_identity；启动失败清理子进程并抛 `RuntimeStartError`；错误/超时映射 `MODEL_START_FAILED` 等 |
| `health_check()` | `GET http://host:port/health`；`200` 健康、`503` → `MODEL_LOADING`（请求超时/不可达按独立错误码）；不伪造健康 |
| `inference()` | `POST /v1/chat/completions`；prompt 1–8000 字符、max_tokens 1–2048、temperature 0–2.0；解析回复/usage/token 统计；`first_token_latency_ms=None`（非流式不采集）；超时 `INFERENCE_TIMEOUT`、不可达 `INFERENCE_FAILED`、非法响应 `INFERENCE_INVALID_RESPONSE`；计算 `tokens_per_second`（有 completion_tokens 与 latency 时） |
| `stop_instance()` | 先校验 PID 身份（`process_identity`）再终止；不匹配不杀进程；幂等；返回 `stop_result` |
| metrics | 资源采集有真实数据才返回（无 psutil 时使用标准库/操作系统能力；GPU 不可用时 `gpu_available=false`、显存未采集） |

### 5.3 实例生命周期与启动恢复

1. `POST /{model_ref}/instances` → 校验模型/版本/项目/权限 → 写 `STOPPED` 实例 + 规范化 `runtime_config`。
2. `POST /instances/{ref}/load` → 仅 `STOPPED|FAILED` 可加载；原子 claim 为 `LOADING` → 校验文件哈希/ GGUF（失败则把版本/制品标记 `MISSING/CORRUPT/ERROR` + `UNAVAILABLE/ERROR`，实例 `FAILED`，返回 503/409/500 对应错误）→ 调用 `adapter.start_instance` → 成功写 `READY`/pid/port/identity/started_at；`RuntimeUnavailableError` → 503；适配器拒绝/不可用如实落 `FAILED` + `error_code`。
3. 健康核实：`GET /instances/{ref}/status` 只读实时核实（DB 状态 + `effective_status` + `live` + `live_status` + 可能 `effective_error_code/needs_attention`）；`POST /health-check` 持久化核实结果。
4. 停止：`POST /stop` 幂等；身份不匹配时不杀进程并把实例标 `FAILED/PID_IDENTITY_MISMATCH`。
5. 启动恢复：`main.py` lifespan 在非 `test` 环境 best-effort 调用 `reconcile_instances_on_startup`，遍历活跃实例做实时核实/状态修正，单个失败不抛异常、不阻塞启动。
6. 推理测试：`POST /{model_ref}/test-runs` → 校验实例归属 + `READY` + 有 pid + 权限 → 调 `adapter.inference` → 写 `SUCCEEDED/FAILED` 记录（延迟/tps/token 计数/回复预览[:500]；不存 prompt）；成功且带 `capability_key` → upsert 能力为 `verified=True` + `verification_ref=test_run_ref`。

---

## 6. 权限、项目隔离与审计

- 权限码（`0036` 种子 + `rbac_catalog`）：`model.read` / `model.manage` / `model.execute`；`WRITE_PERMISSION_CODES` 含 `model.manage`,`model.execute`；角色映射：`superadmin` 3 个，`redteam` read+execute，`blueteam`/`observer` 仅 read。总权限 54 / 角色权限 112。
- 可见性：GLOBAL 模型对已登录且具 `model.read` 的用户可见；项目私有模型仅成员可见；管理员（`is_admin`/全局）可管理；`observer` 只读（后端写方法拒绝，前端隐藏/禁用写操作）。
- 实例/测试记录可见性：项目私有随模型项目；GLOBAL 模型实例由创建时所在 `project_ref` 决定归属，仅该项目成员（或创建该 GLOBAL 实例的全局管理员）可见/可操作；跨项目访问返回 404/403（按既有 Authz 语义）。
- 审计动作：`model.scan / model.register / model.update / model.delete / model.instance.create / model.instance.load / model.instance.stop / model.instance.health_check / model.test_run.create`（成功 `result="success"`、失败 `result="failed"`）；审计仅记 ref/状态/错误码，不记绝对路径、process_identity、prompt。
- API 响应不返回：绝对路径、`process_identity`、可执行路径、环境变量值、prompt 原文、内部异常堆栈。

---

## 7. 前端信息架构（`/models` 9 页）

| 路由 | 组件 | 状态 | 真实 API 依赖（详见 `LOCAL_AI_P3_API_MAPPING.md`） |
|---|---|---|---|
| `/models` | `ModelsOverviewPage` | `PARTIAL` | `GET /models/overview` |
| `/models/library` | `ModelsLibraryPage` | `PARTIAL` | `GET/POST /models`、`GET/PATCH/DELETE /models/{ref}`、`POST /models/scan` |
| `/models/files` | `ModelsFilesPage` | `PARTIAL` | `GET /models/overview`、`POST /models/scan`、`POST /models` |
| `/models/versions` | `ModelsVersionsPage` | `PARTIAL` | `GET /models/versions`、`GET /models` |
| `/models/instances` | `ModelsInstancesPage` | `PARTIAL` | `GET /models/instances`、`GET /models`、`GET /models/{ref}`、`POST /models/{ref}/instances`、`GET /models/instances/{ref}/status`、`POST .../health-check|load|stop` |
| `/models/runtime` | `ModelsRuntimePage` | `PARTIAL` | `GET /models/runtime/status`、`GET /models/runtime/capabilities` |
| `/models/capabilities` | `ModelsCapabilitiesPage` | `PARTIAL` | `GET /models/capabilities` |
| `/models/test-runs` | `ModelsTestRunsPage` | `PARTIAL` | `GET /models/test-runs`、`GET /models/instances?status=READY`、`POST /models/{ref}/test-runs` |
| `/models/resources` | `ModelsResourcesPage` | `PARTIAL` | `GET /models/instances`、`GET /models/runtime/status`、`GET /models/instances/{ref}/status`（最多 20 个活跃实例采样） |

前端状态规则：loading/error/empty 真实呈现；403/500 显示非空后端错误，不用演示数据回退；观察者隐藏/禁用创建、扫描、登记、加载、停止、健康核实与测试提交；实例加载失败（如 503 `RUNTIME_NOT_CONFIGURED`）显示真实错误且不伪造 READY；运行时不显示绝对路径；`AiOverviewPage` 的「本地模型数量」仍保留 P2 的“尚未接入”口径（本轮未改，避免扩大 P3A-08 范围，后续可单独同步）。

---

## 8. 失败模式与诚实降级

| 场景 | 真实行为 | 不允许 |
|---|---|---|
| 未配置 `MODEL_RUNTIME_EXECUTABLE` | runtime status `NOT_CONFIGURED`；load 返回 503 `RUNTIME_NOT_CONFIGURED`；实例落 `FAILED` | 伪造 READY/版本号 |
| 可执行文件不存在/非 llama-server/版本异常/超时 | `UNAVAILABLE` + 具体 `detail_code` | 用系统任意可执行文件冒充 |
| 模型文件缺失/损坏/被篡改 | 版本/制品标 `MISSING/CORRUPT/ERROR` + `UNAVAILABLE/ERROR`；加载失败 | 继续启动或谎报可用 |
| llama-server 未监听/健康检查失败/进程已退出 | GET status 只读派生 `effective_status`/`needs_attention`（如 `PROCESS_EXITED`）；POST health-check 持久化 | GET 改库；杀身份不符进程 |
| 推理超时/不可达/非法响应 | 测试记录 `FAILED` + 错误码/消息；响应不泄露内部细节 | 伪造回复/token 统计 |
| PID 身份不匹配 | 标 `FAILED/PID_IDENTITY_MISMATCH`，不杀进程 | 盲杀 PID |
| 无 psutil / 无 GPU | 资源指标如实“未采集”，`gpu_available=false` | 编造显存/CPU |

---

## 9. 阶段状态与证据

- **P3-A 状态**：`IMPLEMENTED`（代码/迁移/API/前端） + `LOGIC_VERIFIED`（自动化逻辑/安全/回归测试） + `RUNTIME_NOT_TESTED`（真实 GGUF/llama-server 未执行）；**不是** `VERIFIED`。
- **真实运行 POC**：`local_ai_p3_runtime_poc.json` → `status=NOT_RUN`；原因：Windows 10 虚拟机无 llama-server/GGUF/GPU，且任务边界禁止在 Windows 阶段真实推理/自动下载。
- **主库**：`test_database.db` 保持 69 表 / `0035_execution_control` / SHA-256 `6f9f1612…e1b3` 不变（未迁移 0036）；部署/真机验证前需备份并执行 `python -m backend.db.migrate upgrade`。
- 相关文档：`LOCAL_AI_P3_RUNTIME_POC.md`、`LOCAL_AI_P3_DATABASE_MIGRATION.md`、`LOCAL_AI_P3_MODEL_STORAGE.md`、`LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`、`LOCAL_AI_P3_API_MAPPING.md`、`LOCAL_AI_P3_PERMISSION_VALIDATION.md`、`LOCAL_AI_P3_TEST_REPORT.md`、`LOCAL_AI_P3_ACCEPTANCE.md`、`LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`。

（完）