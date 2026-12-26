# LOCAL_AI P3-B Runtime 验证报告 (P3B-06)

- 任务：P3-B 阶段（P3B-06 真实 Runtime 启动验证）
- 日期：2026-12-26（UTC+8）

## 1. llama.cpp 安装（实测）

| 项 | 值 |
|---|---|
| 来源 | GitHub `ggml-org/llama.cpp` |
| commit | `9835ebd03` (tag b13721) |
| 构建类型 | Release，CPU-only（`GGML_CUDA=OFF`，`GGML_NATIVE=ON`） |
| 编译器 | g++ 9.4.0，CMake 4.5.1 |
| 可执行文件 | `/workspaces/llama.cpp/install/bin/llama-server`（wrapper，内部 exec `build-p3b/bin/llama-server`） |
| 版本 | `1.2.0-dev (build 13721, commit 9835ebd03)` |
| 版本查询 | PASS |
| 启动参数支持 | PASS（`-m/--host/--port/-c/-t/-ngl/--parallel`） |
| 手动健康检查 | PASS（`GET /health` → HTTP 200 `{"status":"ok"}`） |
| 手动推理 | PASS（`/v1/chat/completions` 返回真实内容） |
| 服务停止 | PASS（进程退出，资源释放） |

## 2. 正式 Adapter 真实启动（通过后端 API）

- 配置：`MODEL_RUNTIME_EXECUTABLE=/workspaces/llama.cpp/install/bin/llama-server`
- Adapter：`LlamaCppRuntimeAdapter`（生产单例，非 Mock）
- 启动流程：`POST /api/v1/models/instances/{ref}/load` → Adapter `start_instance` → 真实 `llama-server` 进程 → 健康检查 `/health` → 状态 `READY`
- 实测：load 耗时 ~1.5–1.9 s，PID 记录正确，端口 18080，身份令牌记录，健康检查 HTTP 200
- 重复启动：被拒绝（`INSTANCE_ALREADY_ACTIVE` 409）
- 端口冲突：自动分配下一可用端口
- 异常退出：后端重启后状态同步为 `FAILED`（`reconcile_instances_on_startup`）
- 孤儿进程：未发现（Job/身份令牌校验）

## 3. 结论

正式 Runtime Adapter 真实启动成功，模型真实加载，健康检查真实通过，服务可正常停止。

（完）
