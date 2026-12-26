# LOCAL_AI P3 模型运行时实现记录（正式 llama.cpp Adapter）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-05）
- 日期：2026-12-26（UTC+8）
- 目录：`backend/domains/model_runtimes/`
- 接口：`interfaces/runtime_adapter.py`
- 正式适配器：`adapters/llama_cpp_adapter.py`（**真实实现，非占位**）
- 测试专用：`adapters/mock_adapter.py`（仅测试注入，生产不可切换）
- 单例：`registry.py`（生产固定返回 `LlamaCppRuntimeAdapter(settings)`）
- 状态：`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（真实 llama-server/GGUF 未执行，见 `LOCAL_AI_P3_RUNTIME_POC.md`）

---

## 1. 模块与职责

| 文件 | 职责 |
|---|---|
| `interfaces/runtime_adapter.py` | `RuntimeAdapter` 协议；`RuntimeDetection`、`ModelValidation`、`LaunchResult`、`HealthResult`、`InferenceRequest`、`InferenceResult`、`ProcessInspection`、`ResourceMetrics`、`StopResult` 等数据合同；`RuntimeStartError` / `RuntimeInferenceError` / `RuntimeUnavailableError` 异常类型 |
| `adapters/llama_cpp_adapter.py` | 正式 llama.cpp 适配器：`detect_runtime()`、`validate_model()`、`build_launch_argv()`、`start_instance()`、`health_check()`、`inference()`、`inspect_process()`、`stop_instance()`、`collect_metrics()`、`get_capabilities()` 等 |
| `adapters/mock_adapter.py` | 测试专用 Mock：可注入端口耗尽、健康失败、崩溃、推理错误（timeout/http_error/invalid_response）等；明确继承 `RuntimeAdapter`，不注册到生产 registry |
| `process/process_manager.py` | `ManagedProcessManager`：受控端口分配、`subprocess.Popen` 启动、PID/创建时间派生 `process_identity`、进程检查、安全停止、资源采集；Windows 使用系统 API/标准库能力，无 psutil 时如实返回未采集 |
| `process/process_monitor.py` / `process_registry.py` | 进程巡检/登记辅助结构（内部使用） |
| `schemas/runtime_schemas.py` | 运行时配置/请求/响应 Pydantic 模型（`extra="forbid"`） |
| `registry.py` | `get_runtime_adapter()` 单例；`set_runtime_adapter_for_tests()` 仅测试替换/清空 |

---

## 2. 配置（`backend/core/config.py`）

| 配置 | 默认 | 说明 |
|---|---|---|
| `MODEL_RUNTIME_EXECUTABLE` | `""` | 空 = `RUNTIME_NOT_CONFIGURED`；必须为**绝对路径**，不搜索 PATH；`settings.model_runtime_executable_path` 仅接受绝对路径（`~` 展开），相对/缺失返回 `None`/`RUNTIME_NOT_CONFIGURED` 或 `RUNTIME_EXECUTABLE_NOT_FOUND` |
| `MODEL_RUNTIME_HOST` | `127.0.0.1` | 仅允许回环 IP（`127.0.0.1`/`::1`），校验 `ipaddress.ip_address(...).is_loopback` |
| `MODEL_RUNTIME_PORT_RANGE` | `18080-18099` | 格式 `start-end`，1024–65535，范围 ≤ 200 个端口 |
| `MODEL_RUNTIME_START_TIMEOUT` | `60` | 启动/健康轮询总超时（秒） |
| `MODEL_RUNTIME_HEALTH_INTERVAL` | `5` | 健康检查间隔（秒） |
| `MODEL_RUNTIME_HEALTH_TIMEOUT` | `3` | 单次健康请求超时（秒） |
| `MODEL_RUNTIME_INFERENCE_TIMEOUT` | `120` | 推理请求超时（秒） |
| `MODEL_RUNTIME_STOP_TIMEOUT` | `10` | 停止等待超时（秒） |
| `MODEL_RUNTIME_POLL_INTERVAL` | `0.5` | 轮询间隔（秒，`(0, 30]`） |

均通过 Pydantic validator 校验；不合法配置在启动加载配置时报错，不会静默降级成不安全值。

---

## 3. 正式适配器关键契约

### 3.1 运行时检测 `detect_runtime()`

| 情形 | `status` | `available` | `detail_code` |
|---|---|---|---|
| 未配置/非绝对路径 | `NOT_CONFIGURED` | `False` | `RUNTIME_NOT_CONFIGURED` |
| 可执行文件不存在/不可访问 | `UNAVAILABLE` | `False` | `RUNTIME_EXECUTABLE_NOT_FOUND` |
| 文件不可执行（非 Windows 权限位） | `UNAVAILABLE` | `False` | `RUNTIME_EXECUTABLE_NOT_EXECUTABLE` |
| `<exe> --version` 超时 | `UNAVAILABLE` | `False` | `RUNTIME_VERSION_TIMEOUT` |
| 版本输出异常/非 llama.cpp | `UNAVAILABLE` | `False` | `RUNTIME_VERSION_UNEXPECTED` |
| 探测成功（stdout/stderr 含 `llama` 版本标识） | `READY` | `True` | `None` + `version` 文本 |

- 仅用 `subprocess.run([exe, "--version"], shell=False, timeout=...)`；结果 `detail` 不包含可执行绝对路径；不搜索 PATH、不接受用户输入可执行文件。
- 当前基线环境未配置 `MODEL_RUNTIME_EXECUTABLE`，`get_runtime_adapter().detect_runtime()` 实测返回 `NOT_CONFIGURED/available=False`（测试 `test_registry_returns_formal_adapter_by_default`）。

### 3.2 模型文件校验 `validate_model()`

错误码：`MODEL_FILE_NOT_FOUND`、`MODEL_FORMAT_UNSUPPORTED`（非 `.gguf`/非 GGUF 魔数/版本不支持）、`MODEL_FILE_CORRUPT`（过短/读取失败）、`MODEL_HASH_MISMATCH`；错误 `detail` 不包含绝对路径。

### 3.3 启动参数白名单 `build_launch_argv()`

允许参数与边界（`constants.RUNTIME_PARAM_BOUNDS`）：`context_length` 128–131072（默认 2048）、`threads` 1–64（默认 2）、`gpu_layers` 0–200（默认 0）、`parallel` 1–4（默认 1）。未知键、布尔/非整数、越界 → `RuntimeStartError("INVALID_RUNTIME_PARAMETER")`。实际 argv 示例：

```text
[exe, "-m", <model_abs_path>, "--host", "127.0.0.1", "--port", "18222", "-c", "4096", "-t", "4", "-ngl", "0", "--parallel", "2"]
```

同时拒绝非回环 `host`（`INVALID_HOST`）、相对模型路径（`INVALID_MODEL_PATH`）、<1024/非法端口（`INVALID_PORT`）。模型路径由服务层 `resolve_for_runtime` 提供，仅用于 argv，不出现在响应。

### 3.4 启动 `start_instance()`

1. 调 `detect_runtime()` 确认可用（不可用抛 `RuntimeStartError(detail_code)`，如 `RUNTIME_NOT_CONFIGURED` / `RUNTIME_EXECUTABLE_NOT_FOUND` 等）。
2. 调 `validate_model(model_path, expected_sha256)`（失败抛 `RuntimeStartError(error_code)`）。
3. 选择端口（`port_range` 内首个可用端口，检查占用）。
4. `build_launch_argv` → `ManagedProcessManager.spawn(argv, env_extra={"LOCAL_AI_MODEL_INSTANCE": instance_ref}, port=...)`。
5. 轮询 `health_check(host, port, pid, identity)` 直到健康或超 `start_timeout`；健康成功返回 `LaunchResult`（pid/port/process_identity/started_at）；失败/超时清理子进程并抛 `RuntimeStartError`（如 `MODEL_START_FAILED` / `HEALTH_CHECK_TIMEOUT` 等）。
6. 服务层捕获 `RuntimeUnavailableError` → HTTP 503（如 `RUNTIME_NOT_CONFIGURED`）；失败分支实例置 `FAILED` 并写 `error_code`/`error_message`。

### 3.5 健康检查 `health_check(host, port, pid, identity)`

- 先验证 host 为回环 IP 且端口合法（否则 `INVALID_RUNTIME_ENDPOINT`）。
- 先 `inspect_process(pid, identity)`：进程不存在 → `PROCESS_EXITED`；身份不匹配 → `PID_IDENTITY_MISMATCH`（**不杀进程**）。
- 再 `GET http://{host}:{port}/health`（超时 `health_timeout`）：`200` → `healthy=True` + `latency_ms`；`503` → `healthy=False, error_code=MODEL_LOADING`（加载中）；其它状态 → `HEALTH_CHECK_FAILED`；请求超时 → `HEALTH_CHECK_TIMEOUT`；不可达 → `HEALTH_CHECK_UNREACHABLE`。

### 3.6 推理测试 `inference(host, port, pid, identity, InferenceRequest)`

- 校验参数边界（`INFERENCE_BOUNDS`）：prompt 1–8000 字符、`max_tokens` 1–2048、`temperature` 0.0–2.0；非法 → `INVALID_INFERENCE_REQUEST`。
- 校验进程身份（不匹配/退出返回对应错误码）。
- `POST http://{host}:{port}/v1/chat/completions`，body `{messages:[{role:"system"...},{role:"user",content:prompt}], max_tokens, temperature, stream:false}`。
- 成功解析 `choices[0].message.content` 与 `usage`（`prompt_tokens`/`completion_tokens`/`total_tokens`），计算 `latency_ms` 与 `tokens_per_second`；**`first_token_latency_ms=None`**（非流式，如实不采集）。
- 失败映射：超时 `INFERENCE_TIMEOUT`、不可达/HTTP 错误 `INFERENCE_FAILED`、响应结构非法 `INFERENCE_INVALID_RESPONSE`；错误消息不回显 prompt 原文。

### 3.7 进程身份与停止

- `ManagedProcessManager` 记录 `pid` + 创建时间/进程标识派生的 `process_identity`；`inspect(pid, identity)` 返回 `alive`/`identity_matches`/错误码。
- `stop_instance()` 幂等：先核对身份，匹配则终止并等待退出（超时按真实结果返回）；身份不匹配时**拒绝终止**并返回 `PID_IDENTITY_MISMATCH`。服务层据此将实例标 `FAILED/PID_IDENTITY_MISMATCH` 而不杀进程。
- 资源采集：`collect_metrics(pid, identity)` 返回内存 RSS/CPU 时间等；不可采集时 `available=False`（不编造）；GPU 显存仅当 `gpu_available=true` 才返回，当前环境为 VirtualBox 虚拟显卡 → 未采集。

---

## 4. 测试专用 Mock（禁止生产使用）

- `MockRuntimeAdapter` 仅用于注入行为：检测可配置、端口耗尽（`PORT_RANGE_EXHAUSTED`）、崩溃模拟、健康/推理错误注入（`timeout` → `INFERENCE_TIMEOUT`、`http_error` → `INFERENCE_FAILED`、`invalid_response` → `INFERENCE_INVALID_RESPONSE`）、身份不匹配等。
- 测试 `test_mock_adapter_is_not_production_and_supports_error_injection` 断言它是 `RuntimeAdapter` 且只测试注入；`test_registry_returns_formal_adapter_by_default` 断言生产 registry 默认返回正式 `LlamaCppRuntimeAdapter` 而非 `MockRuntimeAdapter`。
- 后端 API 测试通过 `set_runtime_adapter_for_tests(MockRuntimeAdapter(...))` 覆盖生命周期/错误分支；**这些通过不代表真实 llama-server 已验证**。

---

## 5. 已验证内容（逻辑层，非真实模型）

文件：`backend/tests/test_local_ai_p3_runtime.py`（18 个测试函数；最近结果 **17 passed, 1 skipped**）：

| 类别 | 用例（函数名） | 说明 |
|---|---|---|
| 存储 | `test_storage_*` 共 7 个 | 见 `LOCAL_AI_P3_MODEL_STORAGE.md`（其中符号链接用例在 Windows 权限不足时 skip） |
| 正式适配器 | `test_formal_adapter_detects_not_configured_and_never_fakes_available` | 未配置时 `NOT_CONFIGURED`，不伪造 available |
| 正式适配器 | `test_formal_adapter_missing_executable_reports_unavailable_without_path` | 缺失可执行文件 → `UNAVAILABLE`，detail 不含路径 |
| 正式适配器 | `test_formal_adapter_rejects_non_llama_binary_without_claiming_ready` | 用真实可执行文件 `sys.executable` 执行 `--version`（输出非 llama）→ `RUNTIME_VERSION_UNEXPECTED/UNAVAILABLE` |
| 正式适配器 | `test_formal_adapter_real_subprocess_version_probe_parse` | 用真实 `subprocess.run` 调用（monkeypatch 返回 llama 版本输出）验证 argv=`[exe,"--version"]`、`shell=False`、timeout、版本解析 |
| 正式适配器 | `test_formal_adapter_build_launch_argv_whitelist_and_rejections` | argv 白名单、默认值、非法参数/host/路径/端口拒绝 |
| 正式适配器 | `test_formal_adapter_validate_model` | GGUF 校验/哈希不一致/扩展名/缺失/损坏（不含路径） |
| 注册表 | `test_registry_returns_formal_adapter_by_default` | 生产默认返回正式适配器；当前未配置 → 不可用 |
| 真实进程管理 | `test_real_managed_process_lifecycle_identity_and_no_wrong_kill` | 真实启动 Python 子进程（`time.sleep(30)`，**不加载模型、不推理**）验证端口分配、身份匹配、错误身份中止不误杀、停止后退出 |
| 正式适配器契约 | `test_formal_adapter_health_check_contract_with_stub` | 本地 HTTP stub 服务（`stub_llama_server` fixture）验证 `/health` 200/503/身份不匹配/已退出/非法 host |
| 正式适配器契约 | `test_formal_adapter_inference_contract_with_stub` | 同一 HTTP stub 验证 `/v1/chat/completions` 请求体/回复/usage/tps/`first_token_latency_ms=None`/超时/非法响应/身份不匹配/非法参数 |
| Mock 边界 | `test_mock_adapter_is_not_production_and_supports_error_injection` | Mock 仅测试注入与错误注入 |

> 注意：`stub_llama_server` 是本地测试用 HTTP 桩服务，用于验证正式适配器的 HTTP 请求/响应/错误解析契约；它**不是**真实 llama-server，不能据此声称真实模型推理已验证。`test_formal_adapter_real_subprocess_version_probe_parse` 的 `subprocess.run` 被 monkeypatch（用例名保留历史命名），而 `test_real_managed_process_lifecycle_identity_and_no_wrong_kill` 为真实子进程生命周期（无模型）。真实端到端 POC 状态见 `LOCAL_AI_P3_RUNTIME_POC.md`（`NOT_RUN`）。

---

## 6. 未验证项与限制

- 真实 `llama-server` 可执行文件版本输出格式解析：仅通过参数化/模拟输出与真实非 llama 可执行文件拒绝路径验证，未对真实 llama.cpp 二进制实测。
- 真实 GGUF 加载、KV cache/显存占用、真实推理延迟、tokens/s、并发 `parallel` 行为、停止/崩溃恢复：均 **`RUNTIME_NOT_TESTED`**。
- GPU/CUDA 加速（`-ngl`）参数构造已验证，但当前主机无 NVIDIA GPU/CUDA，真实 GPU 卸载未验证。
- 资源采集在无 `psutil` 的本机通过标准库/OS API；真实模型进程内存/CPU 采集未在真实 llama-server 上验证；GPU 显存未采集。

（完）