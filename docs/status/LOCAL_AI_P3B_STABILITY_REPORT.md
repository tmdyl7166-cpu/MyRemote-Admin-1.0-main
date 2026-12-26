# LOCAL_AI P3-B 稳定性与异常报告 (P3B-09)

- 任务：P3-B 阶段（P3B-09 稳定性与异常测试）
- 日期：2026-12-26（UTC+8）

## 1. 测试结果（实测）

| 测试项 | 结果 |
|---|---|
| 连续推理 | 20/20 SUCCEEDED |
| 连续加载与停止 | 通过（reload 测试） |
| 多请求并发 | 4/4 SUCCEEDED |
| 请求超时 | Adapter 1 s 超时 → `INFERENCE_TIMEOUT` |
| 模型异常退出 | kill -9 后健康检查不可达，后端重启后状态同步为 `FAILED` |
| Runtime 异常退出 | 同上 |
| 后端重启 | 状态重新同步（checked=1, changed=1） |
| 端口占用 | 自动分配下一可用端口 |
| 模型文件损坏 | GGUF 头校验 / llama-server 启动失败 → `PROCESS_EXITED_EARLY`，清理成功 |
| 模型文件缺失 | `MODEL_FILE_NOT_FOUND` |
| 资源释放 | 停止后内存释放，端口释放 |

## 2. 结论

服务异常后，数据库、进程管理器与前端显示的状态能够重新同步；资源释放正常。

（完）
