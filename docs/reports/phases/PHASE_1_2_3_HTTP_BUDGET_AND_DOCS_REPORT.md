# Phase 1.2.3 — HTTP 执行预算完善与项目版本文档统一报告

## 一、阶段信息

- 阶段编号：Phase 1.2.3
- 功能实现 Commit：`42a243dbf47f7870b3720cc7f263943de2846388`
- 文档同步 Commit：`bda3c6bb269384fdc0061a9e3982863066b32b9c`
- 功能提交 CI：`51150449017`（Backend tests、Frontend type-check and build 全部成功）
- 文档基线 CI：`51151033187`
- 上一阶段基线：Phase 1.2.2 `b5c798a9bc255b25bb8ec3694d8e771221e40c77`

## 二、实现内容

1. 新增 `EXECUTION_MAX_RESPONSE_BYTES`（默认 65536），作为所有 Runner 响应体读取的统一默认上限。
2. `HttpBudget` 增加系统硬上限钳制，工具或 Runner 配置不能突破系统最大响应 / 请求数 / 上传限制。
3. 流式读取响应：达到上限立即中断并返回明确失败，不把截断数据当作完整结果。
4. 上传文件在发起请求前按实际内容大小预检并限制总大小；流式输入有界读取。
5. 三个内置 Runner（`web_security_runner`、`authz_runner`、`data_integrity_runner`）统一使用同一套预算参数。
6. Executor 在证据保存 / 复核失败时显式记录失败状态与原因，补齐执行关联字段，不静默伪装成功。
7. 新增 20 项专项测试（`backend/tests/test_phase_1_2_3_budget.py` 等）覆盖预算边界、响应截断、上传大小限制与证据失败路径。
8. 建立 `VERSION_HISTORY.md`、Phase 1.2.2 报告，并更新里程碑、差距评估、Phase 1.2.1 过时标注与部署基线文档。

## 三、CI 结果

| Job | 结果 |
|---|---|
| Backend tests (pytest) | **135 passed, 0 failed**（GitHub Actions 实测） |
| Frontend type-check and build | **通过**（`npm ci && npm run build`） |

## 四、说明

- 本阶段报告为 Phase 1.3 文档同步要求补充的独立阶段报告，内容依据历史记录 `42a243dbf47f7870b3720cc7f263943de2846388` 与 CI `51150449017` 整理。
- Phase 1.3 将后端测试扩展到 **140 passed**（新增 5 项 Phase 1.3 集成回归测试），原有 135 项全部保持通过。
