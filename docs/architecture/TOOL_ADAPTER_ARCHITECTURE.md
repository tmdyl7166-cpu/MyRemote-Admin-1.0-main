# 工具适配器与统一执行架构（TASK-TOOL-001 / 迁移 0033）

> 本文只描述**已经存在并能真实跑起来**的机制。文中每条能力都对应仓库里可打开的文件与可复跑的命令；
> 没有落地的部分集中在最后一节，明确标注为 `NOT_IMPLEMENTED`，不写"规划中即已完成"。

## 1. 三层结构（不要混用）

```
调用方（API / 前端 / 队列 Worker）
        │  只提交"工具键 + 环境 + 目标 + 入参"，不直接碰适配器
        ▼
统一执行引擎  backend/services/tool_run.py
        │  ① 前置校验（工具状态 / 环境隔离 / 目标授权与在范围 / 入参 schema）
        │  ② 落 QUEUED 行（tool_execution_runs）+ 提交有界线程池
        │  ③ 执行适配器、证据写盘、结果契约校验、写终态
        ▼
适配器层  backend/services/tool_adapters/
        │  只做"能不能调"的判定与"真的调一次"的执行，返回结构化 AdapterOutcome
        ▼
外部世界（HTTP 服务 / DNS / TLS 端点 / 本机 OS / 外部二进制）
```

- **状态机**（`backend/services/tool_state.py`）不属于适配器：适配器不写 `attack_tools.lifecycle_state`，
  只把观察结果交给引擎与健康检查服务，由状态机的合法迁移函数推进并记账。
- **不新增第二套执行入口**：`backend/services/runners/` 的内置受限 Runner 仍服务于任务执行链；
  工具适配器服务的是"工具能力"这一层，两者通过 `tool_key` 对齐但不互相调用。

## 2. 适配器契约（`base.py`）

`ToolAdapter` 抽象出四个可被单独调用的判定方法 + 一个执行方法：

| 方法 | 作用 | 真实证据 |
| --- | --- | --- |
| `detect_installation()` | 该工具在执行节点上是否可用（内置适配器恒 `installed=True`） | CLI 型走 `shutil.which` + `--version` 真实子进程 |
| `compatibility(ctx)` | 环境隔离等级/执行节点是否满足 | `environment_isolation_reasons()` |
| `authorization(ctx)` | 项目/环境授权是否有效 | `authorization_gate()` 读 `scope.authorization` 与 `authorization_status` |
| `build_*_spec()/validate_*()` | 把入参收敛成白名单形式（主机名、端口区间、URL、记录类型） | 越界直接 `ValueError` → 引擎记 `BLOCKED` |
| `observe(ctx)` | 真正执行一次，返回 `AdapterOutcome` | 见第 3 节 |

`AdapterOutcome` 字段：`status`（`executed` / `failed` / `blocked`）、`summary`、`metrics`、
`findings`、`evidence`（含原始字节）、`limitations`、`error`、`tool_version`。

`PythonAdapter` 是 0033 新增的内置适配器基类，把"环境隔离 → 授权 → observe"的通用流程固化，
子类只实现 `observe()`；`AdapterContext` 新增 `params`，让同一适配器承载不同入参。

## 3. 已注册的 8 个适配器

| tool_key | 类型 | 真实动作 | 明确不做 |
| --- | --- | --- | --- |
| `http_probe` | 内置 Python | `urllib` 发一次 GET/HEAD（不跟随重定向），记状态码、响应头、正文长度、**正文 SHA-256**、缺失安全响应头清单 | 不发写请求、不带凭据、不做 fuzz |
| `dns_probe` | 内置 Python | `socket.getaddrinfo` 取 A/AAAA + `nslookup` 查 NS/MX/TXT/CNAME/PTR | 不做区域传送、不做爆破 |
| `tls_probe` | 内置 Python | 校验/不校验双握手，`cryptography.x509` 解析 DER：subject/issuer/有效期/SAN/serial/签名算法，算 `days_left` | 不做协议降级攻击、不出具合规结论 |
| `host_audit` | 内置 Python | 只读采集本机 OS/架构/CPU/内存/磁盘/网卡/监听端口基线 | 不写注册表、不改配置、不采集文件内容 |
| `nmap` | CLI 子进程 | 端口可达性（白名单参数） | 不做 `-sS` 提权扫描、不做脚本引擎 |
| `zaproxy` | CLI/服务型 | ZAP 基线被动扫描 | 不做主动攻击扫描 |
| `syft` | CLI 子进程 | 源码目录 → SBOM | 不上传代码 |
| `grype` | CLI 子进程 | SBOM → 依赖漏洞 | 不自动修复 |

`http_probe` 的跨主机保护：请求 URL 的主机必须与已登记 `target.address` 一致，或解析到与目标相同的 IP，
否则 `ValueError` → 引擎按 `BLOCKED` 落库，不发出请求。

## 4. 统一执行引擎（`tool_run.py`）

**执行阶段顺序**（任一阶段失败都不进入下一阶段，且都留可查证据）：

1. **前置校验**：工具存在 → `lifecycle_state == READY` 且未被禁用 → 环境属于当前账号可见范围且隔离/授权通过 →
   目标在 `network_cidr` 内且 `verified_ips` 与当前解析一致 → 入参 JSON 可解析。
2. **落队列**：写一行 `tool_execution_runs`（`run_ref = TRUN-XXXXXXXX`，`status=QUEUED`），提交到 2 线程有界池，
   接口立即返回 `202 + run_ref + poll`。
3. **执行**：调用适配器 `observe()`，把每条 `evidence` 的原始字节写到
   `EVIDENCE_STORAGE_PATH/tool_runs/<run_ref>/evidence-NN.bin`，同时算 **内存 SHA-256** 与 **落盘 SHA-256**，
   两者不一致即 `integrity=false`。
4. **契约校验**：`build_tool_result()` 组装统一结果，`validate_tool_result()` 校验；
   校验不通过不许当成功，直接置 `FAILED` 并把问题写进 `error`。
5. **终态 + 台账降级**：写 `SUCCEEDED`/`FAILED`/`BLOCKED`；若 `BLOCKED` 且原因指向"未安装/未配置/未找到"，
   **先**把工具状态从 `READY/INSTALLED/DEGRADED` 降级为 `CONFIG_REQUIRED`，**再**写 run 终态，
   避免出现"run 已拦截但台账仍 READY"的时间窗。

**结果字段**：`status`、`summary`、`metrics`、`findings`、`evidence[]`（`file` / `path` / `bytes` / `sha256` /
`sha256_on_disk` / `integrity`）、`aliases`、`limitations`、`started_at` / `finished_at`。

**产物校验**：`verify_artifacts(run)` 从磁盘重新读文件复算 SHA-256，返回 `{total, verified, failed, items}`；
`GET /tools/runs/{run_ref}` 附 `integrity` 字段，前端直接展示"校验 N/N 份，失败 0 份"。

## 5. 15 态状态机

状态：`DRAFT` `REGISTERED` `CONFIG_REQUIRED` `INSTALL_PENDING` `INSTALLING` `INSTALLED` `HEALTH_CHECKING`
`READY` `DEGRADED` `DISABLED` `UPDATE_PENDING` `UPDATING` `FAILED` `REMOVING` `REMOVED`。

- **可执行态只有一个**：`READY`（`EXECUTABLE_STATES`）。
- **人工动作 vs 系统动作**：`SYSTEM_ACTIONS` 内的动作（如 `install_ok`、`begin_health_check`）只接受系统内部触发，
  API 提交一律 409 并写明"由系统触发"。
- **非法迁移**：写一条 `result=rejected` 的 `tool_state_events` 账本行，再抛 `IllegalTransition`（API 转 409），
  错误文本包含"当前状态 X 不允许执行「动作」，允许来源：…"。
- **健康检查驱动**：`tool_health._sync_state_machine()` 用真实探测结果推进
  `REGISTERED/INSTALLED → HEALTH_CHECKING → READY`（治理条件满足）或 `→ CONFIG_REQUIRED`（缺适配器/未安装）。
  `begin_health_check` 允许来源包含 `REGISTERED`，否则工具一旦被 `enable` 回到 `REGISTERED` 就永久卡死。
- **禁用/恢复**：`disable` 任意可执行态 → `DISABLED`；`enable` → `REGISTERED`（需再经健康检查回 `READY`），
  这是刻意的"不跳过体检"设计。

## 6. 审计与账本

| 事件 | 落点 |
| --- | --- |
| 每次状态迁移（含被拒） | `tool_state_events`（`event_ref=TEV-*`，`result=ok/rejected/failed`） |
| 人工提交状态动作 | `audit_log.action='tool.state'`，`before/after` 带 `lifecycle_state` 与 `event_ref` |
| 发起真实执行 | `audit_log.action='tool.run.start'` |
| 健康检查 | `audit_log.action='tool.health_check'`（含每工具结果汇总） |

账本与审计都用**独立会话**写，业务事务回滚不会带走审计；写失败只计数 + ERROR 日志，不静默丢弃。

## 7. API 面（`backend/api/v1/tools.py`，6 条新端点）

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/tools/state-machine` | 登录 | 返回 15 态定义、迁移边、可执行态、系统动作 |
| GET | `/tools/runs` | `tool.read` | 项目作用域内的执行记录分页列表 |
| GET | `/tools/runs/{run_ref}` | `tool.read` | 单次执行详情 + `integrity` 复算 |
| GET | `/tools/{tool_key}/state` | `tool.read` | 当前状态 + 合法动作 + 迁移账本 |
| POST | `/tools/{tool_key}/state` | `tool.manage` | 提交动作，返回 `{tool_key, event, state}`，非法 409 |
| POST | `/tools/{tool_key}/runs` | `tool.manage` + 环境写权限 | 发起真实执行，`202 + run_ref + poll` |

路由顺序约束：这 6 条必须定义在 `@router.get("/{tool_ref}")` **之前**，否则会被通配路径吃掉。

## 8. 前端

`frontend/src/services/toolState.ts` 提供 6 个调用与 `STATE_META` / `RUN_STATUS_META`；
`ToolLifecyclePage.tsx` 在详情抽屉内渲染状态机（当前态 / 是否可执行 / `allowed_actions` 按钮 / 迁移账本）、
真实执行面板（环境编号 / 目标编号 / 入参 JSON / 发起 / 轮询 / 结果 / 产物与 integrity），
页面底部新增「工具真实执行记录」面板。`BLOCKED` 一律显示为「已拦截」，不显示成功。

## 9. 未落地（明确标注）

- 取消后硬终止正在执行的适配器（线程无法被打断）→ 归 TASK-EXECUTION-004。
- 超时强杀与分级预算（仅记录了 `timeout_seconds`，执行侧未强制中断）。
- 外部二进制工具（nmap/zap/syft/grype）的自动安装与版本升级流程：本机全部 `NOT_FOUND`，
  只能如实标 `CONFIG_REQUIRED`。
- 适配器结果的跨执行聚合与趋势分析。
- PostgreSQL 真库上的迁移与索引实测（本机无实例）。
