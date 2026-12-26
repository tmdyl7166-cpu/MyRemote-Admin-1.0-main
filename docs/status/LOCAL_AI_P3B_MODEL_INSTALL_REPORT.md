# LOCAL_AI P3-B 模型选择与资源评估报告 (P3B-03)

- 任务：P3-B 阶段（P3B-03 真实模型选择和资源评估）
- 审计日期：2026-12-26（UTC+8）
- 执行环境：GitHub Codespaces (CPU-only，无 GPU)
- 机器证据：`docs/status/LOCAL_AI_P3B_ENVIRONMENT_REPORT.md`

## 1. 环境资源约束（引用 P3B-02）

| 资源 | 实测值 | 对模型选型的影响 |
|---|---|---|
| GPU | 不可用（无 NVIDIA/CUDA） | **仅 CPU 模式**，不得虚报 GPU 推理 |
| 内存总量 | 15 Gi | 可承载小型量化 GGUF（1–3B 参数） |
| 内存可用 | 10 Gi | 模型权重 + KV Cache 峰值需控制在 10 Gi 以内 |
| 交换分区 | 0 B | 无 Swap 兜底，OOM 风险需控制 |
| 磁盘可用 | 14 Gi | 足够下载 1–2 个小型 GGUF（<2 Gi） |
| 网络 | Hugging Face / GitHub 均可达 (HTTP 200) | 可从公开源下载 GGUF |
| 编译条件 | cmake 3.16.3 + g++ 9.4.0 + make 4.2.1 | 具备从源码编译 llama.cpp 的条件 |

## 2. 候选模型评估

| 候选模型 | 参数量 | 量化 | 预估文件大小 | 权重加载内存 | KV Cache(2048 ctx) | 推理峰值内存 | 许可证 | 适合 CPU | 选择 |
|---|---|---|---|---|---|---|---|---|---|
| TinyLlama-1.1B-Chat-v1.0 | 1.1B | Q4_0 | ~700 MB | ~750 MB | ~50–100 MB | ~900 MB–1.2 Gi | llama-2 类宽松 | 是（小、快） | **首选** |
| Qwen2.5-0.5B-Instruct | 0.5B | Q4_K_M | ~380 MB | ~420 MB | ~30–60 MB | ~500 MB–800 MB | qwen | 是 | 备选 |
| Phi-3-mini-4k-instruct | 3.8B | Q4_K_M | ~2.2 Gi | ~2.4 Gi | ~100–200 MB | ~2.6–3.0 Gi | MIT | 可 | 备选（较重） |
| Llama-3.2-3B-Instruct | 3B | Q4_K_M | ~1.9 Gi | ~2.0 Gi | ~90–180 MB | ~2.2–2.8 Gi | llama-3.2 | 可 | 备选 |

**不选大模型理由**：7B+ 量化模型文件 >3.5 Gi，加载后与 KV Cache 峰值可能超过 10 Gi 可用内存（无 Swap），OOM 风险高，不满足 P3B-03“资源不足不强行下载大型模型”原则。

## 3. 选定模型

| 项 | 值 |
|---|---|
| 模型来源 | Hugging Face (`TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF`) |
| 模型名称 | `tinyllama-1.1b-chat-v1.0.Q4_0.gguf` |
| 量化方式 | Q4_0 (4-bit 量化) |
| 预估文件大小 | ~700 MB |
| 上下文长度 | 2048 (TinyLlama 默认) |
| 许可证 | llama-2 类宽松许可（允许研究/商业使用，需遵守 Meta llama-2 社区许可） |
| 格式 | GGUF v2，与 llama.cpp 兼容 |
| 存储目录 | `/workspaces/model-storage/gguf/`（仓库外） |
| 下载 URL | `https://huggingface.co/TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF/resolve/main/tinyllama-1.1b-chat-v1.0.Q4_0.gguf` |

## 4. 资源评估结论（选定模型）

| 指标 | 预估值 | 环境可承受 | 结论 |
|---|---|---|---|
| 模型文件大小 | ~700 MB | 14 Gi 可用磁盘 | ✅ 充足 |
| 权重加载内存 | ~750 MB–1 Gi | 10 Gi 可用 | ✅ 充足 |
| KV Cache(2048 ctx) | ~50–100 MB | 10 Gi 可用 | ✅ 充足 |
| 推理峰值内存 | ~900 MB–1.2 Gi | 10 Gi 可用 | ✅ 充足 |
| 下载所需磁盘 | ~700 MB | 14 Gi 可用 | ✅ 充足 |
| 临时/缓存空间 | ~1 Gi | 14 Gi 可用 | ✅ 充足 |

**P3B-03 结论：选定 TinyLlama-1.1B-Chat-v1.0 Q4_0 GGUF，资源充足，未阻塞（非 BLOCKED_RESOURCE）。模型文件将存放于仓库外 `/workspaces/model-storage/gguf/`，不入 Git。**

## 5. 模型持久化方案

Codespaces 工作空间重建会导致 `/workspaces/model-storage/` 模型文件丢失。持久化方案：
- 模型文件不入 Git，不提交到 GitHub。
- 重建后需从 Hugging Face 重新下载（网络可达，可复跑）。
- 下载 URL、SHA256、量化方式记录于 `model_manifest.json`，用于重建后快速复现。
- 如需长期持久化，应上传至用户私有对象存储或 Hugging Face 私有仓库，此处不执行。

（完）