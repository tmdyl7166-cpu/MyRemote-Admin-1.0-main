# LOCAL_AI P3-01 执行环境审计（P3-A）

- 审计日期：2026-12-26（UTC+8）
- 采集方式：只读命令 + 可复跑探针 `scripts/audit/local_ai_p3_environment_probe.py`
- 机器证据：`docs/status/evidence/local_ai_p3_environment.json`
- 结论：**`DEGRADED`**（P3-A 实现可继续；真实模型运行时验证 `RUNTIME_NOT_TESTED`）
- 实际执行主机：当前本地 Windows PC（`client:582478:1175801550094195`，仓库 `D:\D\MyRemote-Admin-1.0-main`）。模型存储与 `llama-server` 将运行在同一后端主机；未使用 Codespaces/远程编辑器环境替代。

## 1. 主机与硬件（实测）

| 项 | 结果 | 命令/来源 |
|---|---|---|
| OS | Microsoft Windows 10 专业版 10.0.19045，64 位 | `Get-CimInstance Win32_OperatingSystem` |
| CPU | AMD Ryzen 7 5800H with Radeon Graphics；6 核 / 6 逻辑处理器；MaxClockSpeed 3194 MHz | `Get-CimInstance Win32_Processor` |
| 内存 | 总 9.78 GB；审计时空闲 2.12 GB | `GlobalMemoryStatusEx` / CIM |
| GPU | `VirtualBox Graphics Adapter (WDDM)`，AdapterRAM 0，驱动 7.2.22.25245 | `Get-CimInstance Win32_VideoController` |
| CUDA / NVIDIA | `nvidia-smi` NOT FOUND；`nvcc` NOT FOUND；无 CUDA 工具链 | `Get-Command` / `shutil.which` |
| 磁盘 | C: 总约 84.7 GB，空闲 25.72 GB；D: 空闲 4.42 GB；E: 0 GB | `Get-PSDrive` / `shutil.disk_usage` |
| Python | `backend\venv\Scripts\python.exe`：Python 3.12.10（MSC v.1943 64bit） | `python --version` |
| Node / npm | v22.23.2 / 10.9.8 | `node/npm --version` |

## 2. Python 运行依赖（实测）

| 包 | 是否安装 | 版本 |
|---|---|---|
| `fastapi` | 是 | 0.168.4 |
| `SQLAlchemy` | 是 | 2.1.10 |
| `alembic` | 是 | 1.20.1 |
| `pydantic` / `pydantic-settings` | 是 | 2.14.4 / 2.16.4 |
| `httpx` | 是 | 0.29.0 |
| `torch` | 否 | — |
| `onnxruntime` | 否 | — |
| `llama_cpp`（llama-cpp-python） | 否 | — |
| `psutil` | 否 | — |
| `requests` | 否 | — |

`backend/requirements.txt` 不包含 `torch`、`onnxruntime`、`llama-cpp-python`、`psutil`。P3 Runtime 适配器采用标准库 `subprocess` + 已安装的 `httpx`，不新增重型推理 Python 依赖；资源采集在无 `psutil` 时使用标准库/操作系统 API，无法采集的指标如实返回未采集。

## 3. llama.cpp / GGUF 可用性（实测）

| 检查项 | 结果 |
|---|---|
| `llama-server` / `llama-server.exe` / `llama-cli` / `llama-cli.exe` / `llama.cpp` | 全部 `NOT FOUND` |
| `cmake` / `nvcc` / `nvidia-smi` | 全部 `NOT FOUND` |
| 常见目录 `C:\llama.cpp`、`C:\tools\llama.cpp`、`D:\llama.cpp`、`D:\tools\llama.cpp`、用户目录 `llama.cpp`、`.cache\llama.cpp`、`D:\models`、`C:\models` | 全部 MISSING |
| 仓库 `.gguf` 文件（排除 `venv/node_modules/.git/development-monitor`） | 0 个 |
| 模型相关环境变量（仅检查键名，不输出值） | 无 `MODEL_*`/`LLAMA_*`/`CUDA_*`/`GPU_*` |
| 默认模型存储目录 | 代码实际默认 `MODEL_STORAGE_ROOT=~/.local-ai/models`（仓库外；可由环境变量覆盖，仓库内路径被存储服务拒绝）；审计时默认目录尚不存在。早期草稿写作 `var/models`，已按代码实际值校正 |
| 是否可以真实启动 GGUF | **否**：无 llama-server、无 GGUF、无 GPU/CUDA；且 P3-A 任务边界明确禁止在 Windows 阶段执行真实模型推理 |

## 4. 数据库基线（只读）

- 文件：`test_database.db`（根目录，Git 忽略）
- SHA-256：`6f9f161239ac061695f09f985d36514f876b26588465cd6eece6a341df10e1b3`
- Alembic head/current：`0035_execution_control`
- 表数：69；ORM 表数：67；`users=5`、`test_campaigns=9`、`test_tasks=3`、`permissions=51`、`role_permissions=105`、`network_evidence=0`

## 5. 结论与边界

- `environment_status = DEGRADED`：代码实现、迁移、存储安全测试、正式 `LlamaCppRuntimeAdapter` 实现、Fake Process/Mock 生命周期与 API/前端逻辑测试可在本机完成；真实 `llama-server` 加载与推理不能在本机/本阶段完成。
- `runtime_poc_status = NOT_RUN`：见 `LOCAL_AI_P3_RUNTIME_POC.md`；正式 Adapter 不得伪造运行成功，缺少可执行文件时必须返回 `NOT_CONFIGURED`/`UNAVAILABLE` 并说明依赖缺失。
- P3-A 最终状态按任务书记录为 `IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`，不把完整 P3 标记为 `VERIFIED`。
- 不自动下载/安装 GGUF 模型或 llama.cpp；不修改主数据库；不在 Windows 阶段启动真实模型推理。