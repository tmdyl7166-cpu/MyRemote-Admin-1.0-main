# LOCAL_AI P3 真实模型运行时 POC 记录（Runtime POC）

- 任务：`TASK-LOCAL-AI-P3-001`
- 日期：2026-12-26（UTC+8）
- **POC 状态：`NOT_RUN`**
- **运行验证状态：`RUNTIME_NOT_TESTED`**
- 环境审计状态：`DEGRADED`
- 机器证据：`docs/status/evidence/local_ai_p3_runtime_poc.json`、`docs/status/evidence/local_ai_p3_environment.json`
- 关联：`LOCAL_AI_P3_ENVIRONMENT_AUDIT.md`、`LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`、`LOCAL_AI_MODEL_ARCHITECTURE.md`

> 本文件诚实记录：**没有执行真实 GGUF 模型加载、没有启动真实 llama-server、没有执行真实推理**。P3-A 不将 Mock/HTTP stub/真实子进程（不加载模型）测试结果冒充真实运行时验证。

---

## 1. 本次 POC 是否执行

| 项 | 结果 | 证据 |
|---|---|---|
| 真实 `llama-server` 版本探测 | **NOT_RUN**（本机无 llama-server，`MODEL_RUNTIME_EXECUTABLE` 为空） | `local_ai_p3_environment.json.model_runtime`；`local_ai_p3_verification.json` |
| 真实 GGUF 文件发现/校验 | **NOT_RUN**（仓库与常见模型目录 `.gguf` 数量 0；未自动下载） | 同上（`model_files.gguf_count=0`） |
| 真实 GGUF 加载 / 实例 READY | **NOT_RUN** | 无 llama-server / 无 GGUF / 无 GPU，且任务边界禁止 Windows 阶段真实推理 |
| 真实 `llama-server` 健康检查（`GET /health`） | **NOT_RUN**（仅对本地 HTTP stub 验证正式适配器契约） | `backend/tests/test_local_ai_p3_runtime.py::test_formal_adapter_health_check_contract_with_stub` |
| 真实 `chat_completion` 推理 / token 统计 / 延迟 | **NOT_RUN**（仅对本地 HTTP stub 验证正式适配器推理协议；`first_token_latency_ms` 固定 `null` 未采集） | 同上 `test_formal_adapter_inference_contract_with_stub` |
| GPU/CUDA 加速 / 显存采集 | **NOT_RUN**（VirtualBox Graphics Adapter，无 nvidia-smi/nvcc） | `local_ai_p3_environment.json.host.windows.gpu`、`model_runtime.cuda_or_nvidia_smi=false` |
| 真实 stop / 崩溃 / 重启恢复 | **NOT_RUN**（仅真实 Python 子进程（sleep，不加载模型）与 Mock 生命周期验证） | `test_real_managed_process_lifecycle_identity_and_no_wrong_kill` 等 |

**结论**：`runtime_poc_status = NOT_RUN`；`runtime_verification = RUNTIME_NOT_TESTED`；**不得**把 P3-A 标为 `VERIFIED` 或声称真实模型推理已跑通。

---

## 2. 为什么未执行（环境实测）

来自 `scripts/audit/local_ai_p3_environment_probe.py` → `local_ai_p3_environment.json`：

- 主机：Microsoft Windows 10 专业版 10.0.19045 64 位；AMD Ryzen 7 5800H（6 核/6 逻辑处理器）；内存总 9.78 GB（审计时空闲约 2.12 GB）；GPU 为 `VirtualBox Graphics Adapter (WDDM)`，AdapterRAM 0。
- `llama-server` / `llama-server.exe` / `llama-cli` / `llama-cli.exe` / `cmake` / `nvcc` / `nvidia-smi` **全部 NOT FOUND**；常见目录 `C:\llama.cpp`、`D:\llama.cpp`、`C:\models`、`D:\models`、`~/llama.cpp`、`~/.cache/llama.cpp` 均不存在。
- 仓库（排除 venv/node_modules/.git/development-monitor）`.gguf` 文件数 **0**；无 `MODEL_*`/`LLAMA_*`/`CUDA_*`/`GPU_*` 环境变量配置。
- Python 3.12.10；`fastapi 0.168.4`、`SQLAlchemy 2.1.10`、`alembic 1.20.1`、`pydantic 2.14.4`、`httpx 0.29.0` 已装；`torch`、`onnxruntime`、`llama_cpp`、`psutil` **未安装**。
- 任务边界：**不自动下载/安装真实 GGUF 模型或 llama.cpp；Windows 阶段不执行真实模型推理**；不修改主库。

---

## 3. 本阶段实际完成并已验证的替代验证（逻辑层）

严格按照 production-reality 原则，以下仅为**逻辑/契约验证（`LOGIC_VERIFIED`）**，不等价于真实运行时验证：

1. **正式适配器实现**：`LlamaCppRuntimeAdapter` 完整实现 `detect_runtime()` / `validate_model()` / `build_launch_argv()` / `start_instance()` / `health_check()` / `inference()` / `inspect_process()` / `stop_instance()` / 能力声明；无 llama.cpp 时如实返回 `RUNTIME_NOT_CONFIGURED` / `RUNTIME_EXECUTABLE_NOT_FOUND` / `RUNTIME_VERSION_UNEXPECTED`，不伪造 READY（`test_formal_adapter_detects_not_configured_and_never_fakes_available`、`test_registry_returns_formal_adapter_by_default` 等）。
2. **真实子进程（非模型）**：`test_real_managed_process_lifecycle_identity_and_no_wrong_kill` 真实启动 `python -c "time.sleep(30)"` 子进程，验证端口分配、PID/身份核对、错误身份不误杀、停止后退出；**不加载模型、不推理**。
3. **本地 HTTP stub**：`stub_llama_server` 本地测试 HTTP 服务模拟 `/health` 与 `/v1/chat/completions` 的 200/503/超时/非法响应，验证**正式适配器** HTTP 契约（非真实 llama-server，仅协议逻辑）。
4. **Mock 适配器**（仅测试注入）：`MockRuntimeAdapter` 支持错误注入/端口耗尽/崩溃模拟；生产 registry 不返回 Mock。后端 API 生命周期/API/权限测试通过 `set_runtime_adapter_for_tests` 覆盖成功与失败分支，并断言失败时如实错误、不伪造 READY。
5. **存储与迁移**：合成 GGUF 头文件验证路径安全/魔数/SHA-256/扫描/篡改检测；0036 迁移在隔离临时库完成 `upgrade → downgrade → upgrade` 往返验证。

详见 `LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`、`LOCAL_AI_P3_MODEL_STORAGE.md`、`LOCAL_AI_P3_TEST_REPORT.md`。

---

## 4. 后续真实 POC 执行前提与步骤（待授权/待环境）

> 以下步骤在具备 llama.cpp 的主机（建议 Linux + NVIDIA GPU，或管理员授权安装 llama-server 的 Windows/Linux 主机）执行；当前阶段**未执行**。禁止自动下载模型或把模型放进仓库。

### 4.1 前提

1. 管理员提供合法授权的 `llama-server` 可执行文件（真实 llama.cpp 构建），并配置绝对路径：
   ```powershell
   $env:MODEL_RUNTIME_EXECUTABLE = "D:\tools\llama.cpp\llama-server.exe"   # 示例，需真实存在
   $env:MODEL_RUNTIME_HOST = "127.0.0.1"
   $env:MODEL_RUNTIME_PORT_RANGE = "18080-18099"
   $env:MODEL_STORAGE_ROOT = "D:\local-ai-models"   # 仓库外，管理员手动放入合法 GGUF
   ```
   先验证真实版本：`& $env:MODEL_RUNTIME_EXECUTABLE --version`（预期输出含 `llama-server`/`version`）。
2. 准备真实 GGUF 模型文件，手动放入 `MODEL_STORAGE_ROOT` 下的相对路径（例如 `qwen/Qwen2.5-7B-Instruct-Q4_K_M.gguf`）；不提交 Git。
3. 在**测试数据库副本**（或管理员备份后的测试环境）迁移 0036：
   ```powershell
   .\backend\venv\Scripts\python.exe -m backend.db.migrate upgrade
   .\backend\venv\Scripts\python.exe -m backend.db.migrate verify
   ```
   启动后端（`uvicorn backend.main:app --host 127.0.0.1 --port 8000`）。

### 4.2 真实 POC 流程（通过真实 API/页面）

1. 管理员登录 `POST /api/v1/auth/login` 获取 JWT；调用 `GET /api/v1/models/runtime/status`：预期 `available=true`、`version` 含真实 llama-server 版本（不暴露路径）。
2. `POST /api/v1/models/scan`：预期发现真实 GGUF（`valid=true`、真实 SHA-256、`registration_status=unregistered`）。
3. `POST /api/v1/models` 登记：`name/storage_ref/version/family/architecture/quantization/context_length/expected_sha256/capabilities`：预期 201，版本 `file_status=VALID`，能力 `verified=false`。
4. `POST /api/v1/models/{model_ref}/instances`：创建实例（`runtime_config` 可用默认或 GPU `gpu_layers`），预期 201 `STOPPED`。
5. `POST /api/v1/models/instances/{ref}/load`：预期经过 `LOADING → READY`，返回真实 `pid/port`（无 `process_identity`/绝对路径）；记录加载耗时；验证真实进程与 `GET /health` 200。
6. `GET /api/v1/models/instances/{ref}/status`：预期 `live` 健康、`effective_status=RUNNING`（只读不改库）。
7. `POST /api/v1/models/{ref}/test-runs` `{instance_ref, test_type:"chat_completion", prompt:"...", max_tokens, temperature, capability_key:"chat"}`：预期 `SUCCEEDED` + 真实回复预览/`latency_ms`/`tokens_per_second`/`prompt_tokens`/`completion_tokens`，`first_token_latency_ms=null`（非流式如实未采集）；`model_capabilities` 中 `chat` 变为 `verified=true` + `verification_ref=test_run_ref`。
8. `POST /api/v1/models/instances/{ref}/stop`：预期进程退出，`STOPPED`；`POST /api/v1/models/instances/{ref}/load` 可再次加载（验证重复加载/停止幂等）。
9. 失败注入实测：移走/篡改 GGUF 后加载预期 `503/409` + 版本 `file_status=MISSING/CORRUPT`；`stop` 后刷新状态预期 `effective_status=STOPPED`。

### 4.3 真实 POC 完成标准（全部满足才可更新状态）

- 上述 1–9 步骤在真实主机上逐项执行并留存脱敏证据（命令、HTTP 状态码、响应摘要、进程存在性、耗时；不含绝对路径/密钥/完整 prompt/模型隐私内容）；
- 记录真实 llama.cpp 版本、模型文件名/SHA-256/大小/量化、GPU/CPU 信息、加载与推理实测延迟/token/tps；
- 把 `docs/status/evidence/local_ai_p3_runtime_poc.json` 的 `status` 从 `NOT_RUN` 更新为真实结果，并同步 `runtime_verification`；**仅在真实 POC 全部通过后**，才允许将 P3 从 `IMPLEMENTED/LOGIC_VERIFIED/RUNTIME_NOT_TESTED` 评估是否升级为 `VERIFIED`。

---

## 5. 边界声明

- 本阶段未下载任何模型或 llama.cpp；未在 Windows 阶段启动真实模型推理；未修改主库；未伪造 READY/推理成功/延迟数据。
- 当前可对外声明的真实状态仅：`P3-A IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`；真实 llama.cpp POC `NOT_RUN`。

（完）