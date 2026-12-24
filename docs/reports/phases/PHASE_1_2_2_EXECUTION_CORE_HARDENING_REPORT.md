# Phase 1.2.2 — 后端执行核心稳定性与安全边界修复报告

## 1. 阶段目标

本阶段基于基线 `4fa762f3f7d101990d42f39b83b88d00e3fa148a`，修复后端执行链路的语法、导入与安全边界问题，恢复 Phase 1.2.1 之前已有的严格执行约束，并建立可验证的 HTTP 执行预算。

目标包括：

- 修复 Python 语法 / 导入错误，恢复后端可编译、可测试状态；
- 完成真实可用的 `HttpBudget`；
- 恢复 DNS/IP 固定与 TLS 证书验证；
- 修复 Runner 生命周期与 `RunnerResult` 兼容性；
- 恢复 Executor 对 Policy Engine 的强制授权；
- 修复 `llama.cpp` 失效 gitlink；
- 检查三个内置 Runner，补充专项自动化测试并确认 CI 通过。

本阶段提交：`b5c798a9bc255b25bb8ec3694d8e771221e40c77`（2026-12-22，分支 `main`）。

## 2. 实际修改文件

| 文件 | 修改说明 |
|---|---|
| `.gitignore` | 增加 `llama.cpp/`，将本地模型目录保留在本地但不纳入 Git 提交。 |
| `llama.cpp` | 从 Git 索引移除失效 gitlink（原仓库缺少 `.gitmodules`）；本地目录保留。 |
| `backend/core/config.py` | 恢复严格执行上限：`EXECUTION_REQUEST_TIMEOUT=5`、`EXECUTION_MAX_TIMEOUT=30`、`EXECUTION_MAX_REQUESTS=10`、`EXECUTION_MAX_FILE_BYTES=4096`。 |
| `backend/services/environment_service.py` | 恢复严格网络范围、DNS 解析固定、隔离验证证据、环境检查与授权逻辑；修复第 222 行 f-string 语法错误。 |
| `backend/services/policy_engine.py` | 恢复项目授权、环境授权、执行隔离、工具环境要求、人工审批等严格检查。 |
| `backend/services/executor.py` | 恢复 `PolicyDenied` 强制拒绝；写入 `policy_denied` TaskEvent 并保留拒绝原因；安全处理 `evidence or []` 与 `result.cleanup`；在 blocked / failed 结果中保存清理信息。 |
| `backend/services/runners/base.py` | 重写 `HttpBudget` 与 `BaseRunner` 生命周期；增加 `RunnerLimitExceeded(RunnerBlocked)`、`RunnerResult.cleanup`、`_check_peer_ip`、`_verify_connected_peer`、`_prepare_target`、`last_cleanup` 等。 |
| `backend/services/runners/web_security.py` | 向 `HttpBudget` 传入目标固定 IP 列表 `expected_ips`。 |
| `backend/services/runners/authz.py` | 向 `HttpBudget` 传入目标固定 IP 列表 `expected_ips`。 |
| `backend/services/runners/data_integrity.py` | 向 `HttpBudget` 传入目标固定 IP 列表 `expected_ips`。 |
| `backend/tests/test_phase_1_2_2_hardening.py` | 新增 16 项专项测试。 |

## 3. Policy Engine 恢复内容

恢复以下强制检查，策略拒绝时 `Executor` 抛出 `PolicyDenied`，不启动 Runner：

- 操作用户权限（`user_permission`）；
- 项目存在且未归档（`project_exists`）；
- 项目授权状态与有效期（`project_authorization`）；
- 环境归属与激活状态（`environment_exists`、`environment_active`）；
- 环境授权状态与有效期（`environment_authorization`）；
- 目标登记、启用、网段范围与固定解析地址（`target_registered`、`target_in_scope`、`target_dns_pinned`）；
- 场景可用性与允许工具（`scenario_available`、`tool_allowed_by_scenario`）；
- 工具登记、启用与执行器可用（`tool_registered`）；
- 工具环境要求与场景执行条件（`tool_environment_requirements`、`scenario_conditions`）；
- 执行隔离证据（`execution_isolation`）；
- 人工审批记录（`manual_approval`）。

## 4. Executor 授权恢复内容

- `execute_task()` 在任务状态检查后强制执行 execute 阶段 Policy Engine 评估。
- 策略拒绝时：
  - 写入 `policy_denied` 事件，`status=BLOCKED`，保留 `reasons`、`decision`、`checks` 与 `policy_evaluation_id`；
  - 提交事件记录后抛出 `PolicyDenied`；
  - 不创建 `TaskExecutions` 记录，不调用任何 Runner。
- 执行前纵深校验仍检查环境隔离证据与目标固定地址。
- 记录执行结果时将 `cleanup`、`policy_evaluation_id`、隔离证据与证据列表写入执行输出。

## 5. HttpBudget 真实请求能力

`HttpBudget` 在 Phase 1.2.2 中支持：

- 真实 HTTP GET、POST JSON、multipart 文件上传；
- Bearer Token 注入；
- 请求次数预算计数与超限抛出 `RunnerLimitExceeded`；
- 单请求超时；
- 响应大小限制与流式读取；
- `follow_redirects=False` 禁止自动重定向；
- `trust_env=False` 禁止使用环境变量代理；
- 上下文退出或异常时正确关闭 `httpx.Client`；修复了 `httpx.Client.post_json()` 的调用方式；
- 每次请求前解析目标主机并与固定地址比对，地址漂移时拒绝；
- 将请求 URL 主机改写为已固定 IP，同时保留原始 `Host` 头；
- HTTPS 通过 `sni_hostname` 扩展保留原始主机名、SNI 与证书验证；
- 连接建立后通过底层 `network_stream` 的 `server_addr` 校验实际 TCP 对端 IP。

## 6. DNS / IP 固定验证

- 解析结果必须与 `ctx.target.verified_ips` 固定列表完全一致，变化时拒绝请求；
- 实际连接对端 IP 必须属于验证通过的地址集合；
- 无法获取对端地址时拒绝连接；
- 本地回环测试验证了 `localhost` 连接固定 IP `127.0.0.1` 的路径。

## 7. TLS 验证

- 连接固定 IP 时仍保留原始主机名用于 SNI 与证书主机名校验；
- 使用本地自建 CA 与 `localhost` 证书验证了 HTTPS 正常访问；
- 直接以 IP 访问仅签发给 `localhost` 的证书时，因主机名校验失败而被拒绝。

## 8. Runner 生命周期

- 统一顺序为 `guard → execute → cleanup`；
- `guard` 或 `execute` 抛出异常时仍执行 `cleanup`，随后重新抛出原始异常；
- `cleanup` 自身异常不会覆盖原始执行异常，清理结果记录为 `failed` 并保存到 `last_cleanup`；
- 正常返回时结果统一补齐 `output`、`evidence`、`cleanup`；
- `RunnerResult` 增加 `cleanup` 字段，保持与现有调用方兼容。

## 9. 新增测试

`backend/tests/test_phase_1_2_2_hardening.py` 新增 16 项测试，覆盖：

1. 请求次数计数与客户端关闭；
2. 本地慢目标真实超时；
3. POST JSON 与 Bearer Token；
4. multipart 上传与下载；
5. 超大响应拒绝；
6. DNS 解析变化拒绝；
7. `localhost` 固定 IP 连接；
8. 实际对端 IP 不一致拒绝；
9. HTTPS 主机名 / SNI / 证书验证成功，以及主机名校验失败拒绝；
10. Runner 成功路径执行 cleanup；
11. Runner 异常路径执行 cleanup；
12. Runner 拦截路径执行 cleanup；
13. cleanup 异常不覆盖执行异常；
14. Executor 拒绝未授权用户并记录 `policy_denied` 事件且无执行记录；
15. Executor 拒绝未审批任务且无执行记录；
16. 三个内置 Runner 已注册且可实例化。

## 10. 验证结果（CI 实测）

- **后端测试**：115 passed, 0 failed（GitHub Actions Backend Job 实测 115 passed）。
- **前端构建**：`npm ci && npm run build` 通过。
- **GitHub Actions**：[运行 51135228118](https://github.com/shice0200-ux/MyRemote-Admin-1.0/actions/runs/51135228118)
  - Backend tests (pytest)：success；
  - Frontend type-check and build：success；
  - 仅有 Node.js 20 弃用告警，不影响通过。
- **代码格式检查**：`git diff --check` 通过。
- **字节码编译检查**：`python -m compileall -q backend` 通过。

## 11. 已知遗留问题与尚未完成的功能

### 11.1 已实现且经本阶段 CI 验证

- 严格执行配置与安全边界；
- Policy Engine 强制授权；
- Executor 执行编排与 `policy_denied` 事件；
- `HttpBudget` 受限 HTTP 请求能力；
- DNS/IP 固定、实际对端 IP 校验与 TLS 验证；
- 三个内置 Runner 的执行链路与生命周期清理；
- 证据存储、SHA-256 校验与任务事件记录。

### 11.2 已实现但尚未完整验证

- Docker 隔离执行路径：仅有单元级开关与证据校验，未在真实 Docker 守护进程上完成隔离容器实跑；
- 前端环境页面尚未展示后端已返回的 `isolation_evidence`、`verified_ips` 等字段；
- 真实浏览器端到端交互尚未自动化覆盖。

### 11.3 尚未实现（不属于 Phase 1.2.2 范围）

- 前端与后端完整真实业务集成：`ReportsPage`、`PolicyPage`、`OptimizationCenterPage`、`TestApplicationFactoryPage`、`BlockchainWalletPage`、`LinkSimulationPage`、`VulnerabilityAnalysisPage`、`DefenseIntelligencePage` 仍主要使用演示数据；`DashboardPage` 仍混用演示数据；
- 多执行节点部署与调度、执行节点注册；
- 多平台（Android / iOS / Windows）执行适配器；
- UDA-Manager 只读防御情报 API 对接；
- 完整漏洞验证流程、攻防对比报告与自动报告生成；
- AI 自动规划与优化闭环（本地 AI 为可选能力，未集成）；
- 正式生产部署验收、备份恢复与安装包；
- 历史提交中曾出现凭据，建议轮换相关密钥与口令（仅建议，未改写 Git 历史）。
