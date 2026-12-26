# LOCAL_AI P3-B 模型安装与校验报告 (P3B-05)

- 任务：P3-B 阶段（P3B-05 真实 GGUF 模型安装）
- 日期：2026-12-26（UTC+8）
- 执行环境：GitHub Codespaces (Linux, x86_64, CPU-only)

## 1. 存储位置（仓库外）

- 模型存储根：`/workspaces/model-storage`（仓库 `/workspaces/MyRemote-Admin-1.0-main` 之外，`_assert_root_outside_repo` 校验通过）
- GGUF 目录：`/workspaces/model-storage/gguf/`
- 清单目录：`/workspaces/model-storage/manifests/`
- 缓存目录：`/workspaces/model-storage/cache/`
- 日志目录：`/workspaces/model-storage/logs/`

## 2. 已安装模型（实测）

| 项 | 值 |
|---|---|
| 模型名称 | `tinyllama-1.1b-chat-v1.0.Q4_0.gguf` |
| 来源 | Hugging Face `TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF` |
| 下载 URL | `https://huggingface.co/TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF/resolve/main/tinyllama-1.1b-chat-v1.0.Q4_0.gguf` |
| 量化方式 | Q4_0 (4-bit) |
| 参数量 | 1.1B |
| 上下文长度 | 2048 |
| 许可证 | llama-2 community license |
| 格式 | GGUF v3（魔数 `GGUF`，201 tensors，23 metadata） |
| llama.cpp 兼容 | 是（实测加载与推理成功） |
| 文件大小 | 637,699,456 bytes (608 MiB) |
| SHA-256 | `da3087fb14aede55fde6eb81a0e55e886810e43509ec82ecdc7aa5d62a03b556` |
| SHA-256 校验 | PASS（与清单一致） |
| GGUF 头校验 | PASS（魔数/版本/长度） |
| 入 Git | 否（`.gitignore` 含 `*.gguf`，`git ls-files` 0 个 GGUF） |

## 3. 持久化方案

- Codespaces 工作空间重建会丢失 `/workspaces/model-storage/` 下的模型文件。
- 不将模型文件提交到 GitHub。
- 重建后按 `model_manifest.json` 中的下载 URL 与 SHA-256 重新下载并校验。
- 长期持久化应使用用户私有对象存储或 Hugging Face 私有仓库（本阶段未执行）。

## 4. 结论

模型真实安装完成，SHA-256 校验通过，格式与 llama.cpp 兼容，存储于仓库外，未误提交。

（完）
