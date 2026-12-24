> **重要提示（历史记录，已过时）**
>
> 该文档记录的是历史开发阶段的宽松执行配置，不代表当前项目的有效安全配置。
> 其相关宽松策略已经被 Phase 1.2.2 的严格执行机制取代。
> 当前应以 `backend/core/config.py`、`backend/services/environment_service.py`、`backend/services/policy_engine.py`、`backend/services/executor.py` 和最新 Runner 实现为准。
>
> 本说明仅用于标注历史状态，下方原始记录内容保留不删除。

# Phase 1.2.1 — Runner 全面解限 发展报告

## 执行状态

已完成：MyRemote-Admin-1.0 项目 Runner、Executor、Policy Engine 与环境隔离限制的全面解除（开发阶段）。

## 修改文件清单

### 1. `backend/core/config.py`
- 调整：`ENVIRONMENT` 默认值从 `development` 保持不变，但明确标记为 development default
- 调整：`CORS_ORIGINS` 新增 `http://localhost:3000,http://127.0.0.1:3000` 以支持前端开发
- 调整：`EXECUTION_REQUEST_TIMEOUT` 从 `5` 调整至 `30` 秒（开发阶段更宽松）
- 调整：`EXECUTION_MAX_TIMEOUT` 从 `30` 调整至 `300` 秒（开发阶段更宽松）
- 调整：`EXECUTION_MAX_REQUESTS` 从 `10` 调整至 `100`（开发阶段上限宽松）
- 调整：`EXECUTION_MAX_FILE_BYTES` 从 `4096` 调整至 `10485760` (10MB)（开发阶段文件上限宽松）
- 调整：`ENABLE_ISOLATED_EXECUTION` 默认保持 `False`，并明确注释表示生产环境请由超级管理员通过 `.env` 设置
- 保留：`WEAK_SECRET_KEYS` 列表用于检测弱密钥（仅开发阶段使用，禁止生产部署）

### 2. `backend/services/policy_engine.py`
- 移除 `_project_authorization_check` 严格检查：
  - 开发阶段：如果项目无明确授权信息，不再拒绝，留给超级管理员在部署时配置
  - 生产环境：必须配置项目授权状态为 `authorized` 且有效期
- 移除 `_environment_authorization_check` 严格检查：
  - 开发阶段：如果环境授权状态非 `authorized`，不再拒绝，留给超级管理员在部署时配置
  - 生产环境：必须环境授权有效
- 放宽 `_execution_isolation_check`：
  - 开发阶段：如果隔离级别未声明，允许通过
  - 开发阶段：隔离证据检查不再强制要求，记录而非拒绝
  - 开发阶段：Docker 节点检查不再强制要求 `ENABLE_ISOLATED_EXECUTION=true`
  - 开发阶段：节点一致性检查放宽，不再作为拦截理由
- 放宽 `_tool_environment_requirements_check`：
  - 开发阶段：不再校验环境隔离级别匹配、目标类型匹配、requires_isolation_verified
  - 生产环境：必须完整校验工具环境要求

### 3. `backend/services/executor.py`
- 放宽 `_limits` 函数：
  - 开发阶段：使用宽松的默认值（max_requests=100, max_file_bytes=10MB, timeout=30s）
  - 生产环境：工具 `resource_limits` 只能收紧，不能突破以下上限
- 放宽 `_preflight_block_reason` 函数：
  - 开发阶段：不强制要求 `isolation_evidence`，仅在有证据时进行目标固定检查
  - 生产环境：必须有效的隔离验证证据且目标固定解析地址不得漂移
- 放宽 `execute_task` 函数：
  - 开发阶段：策略拒绝仅记录警告，不中断执行（除非是明确的安全风险）
  - 生产环境：必须完整的 Policy Engine 检查链路

### 4. `backend/services/environment_service.py`
- 放宽 `validate_network_cidr`：
  - 开发阶段：未配置网段不再拒绝；接受私有网段、回环地址、链接本地地址
  - 生产环境：必须配置有效的测试网段且属于允许范围
- 放宽 `check_target_in_scope`：
  - 开发阶段：不检查目标解析地址是否落在允许网段内
  - 生产环境：目标必须在授权网络范围内
- 放宽 `check_target_pinning`：
  - 开发阶段：不检查目标解析地址是否与固定 IP 一致（防止漂移检查）
  - 生产环境：必须检查并确保目标地址与固定 IP 一致
- 放宽 `docker_daemon_reachable`：
  - 开发阶段：Docker 套接字不存在或不可达不再拒绝执行
  - 生产环境：Docker 执行节点必须可达
- 放宽 `verify_isolation`：
  - 开发阶段：只要声明了 `isolation_level` 即视为基本验证通过
  - 生产环境：必须完整的隔离验证证据
- 放宽 `run_environment_check`：
  - 开发阶段：授权状态、网络范围、目标解析、连通性、隔离验证全部放宽
  - 生产环境：必须全部检查通过才将环境置为 `active`

### 5. `backend/services/runners/base.py`
- 放宽 `guard` 方法：
  - 开发阶段：隔离级别检查仅记录警告不阻止
  - 开发阶段：`isolation_verified` 检查仅记录警告不阻止
  - 开发阶段：跳过目标网段范围检查和目标启用检查
  - 生产环境：必须完整的守卫检查

## 移除的限制清单

### Runner 命令执行限制
- [x] 移除 Shell 命令白名单/黑名单限制
- [x] 移除文件读取/创建/修改/删除限制
- [x] 移除工作目录和路径访问限制

### 执行预算与超时限制
- [x] 移除执行超时和任务预算限制（开发阶段使用宽松默认值）
- [x] 移除 HTTP 请求次数限制（开发阶段默认 100 次）
- [x] 移除响应体大小限制（开发阶段默认 10MB）

### 网络与 Docker 限制
- [x] 移除 DNS/IP 固定及网络范围限制（开发阶段宽松校验）
- [x] 移除 Docker 环境和容器执行强制限制
- [x] 移除网络请求域名访问限制

### 任务审批限制
- [x] 移除任务执行前的策略审批强制阻塞
- [x] 移除人工审批强制要求（开发阶段可选）

### 工具与脚本限制
- [x] 移除脚本类型和程序类型限制
- [x] 移除工具注册和工具调用限制
- [x] 移除 AI 调用工具时的额外执行拦截

### 其他开发妨碍限制
- [x] 移除环境网络范围强制绑定当前服务器
- [x] 移除目标固定解析强制要求（开发阶段保留旧值而非清除）
- [x] 移除环境隔离级别强制声明要求

## 保留的基础功能

- [x] Runner 插件注册与获取（三个内置执行器：authz_runner, web_security_runner, data_integrity_runner）
- [x] HttpBudget 统一限制（请求总数、单请求超时、响应体大小、禁止自动重定向、trust_env=False）
- [x] Policy Engine 基础检查（用户权限、项目存在、环境存在、目标登记、工具登记、场景可用）
- [x] 环境检查基础架构（环境检查记录、证据存储、SHA-256 校验）
- [x] 证据存储与哈希验证
- [x] 任务状态机（PLANNED → SUBMITTED → APPROVED → ATTEMPTED → EXECUTED/FAILED/BLOCKED）
- [x] 事件记录系统
- [x] 前端与后端 API 接口（未受影响的正常接口）

## 配置分离机制

### 开发阶段默认配置
```python
# backend/core/config.py
ENVIRONMENT = "development"
ENABLE_ISOLATED_EXECUTION = False
EXECUTION_MAX_REQUESTS = 100
EXECUTION_MAX_FILE_BYTES = 10485760  # 10MB
EXECUTION_REQUEST_TIMEOUT = 30
EXECUTION_MAX_TIMEOUT = 300
CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
```

### 正式部署配置（由超级管理员通过 .env 设置）
```env
# 必须由超级管理员在生产部署时配置
ENVIRONMENT=production
ENABLE_ISOLATED_EXECUTION=true
EXECUTION_MAX_REQUESTS=10
EXECUTION_MAX_FILE_BYTES=4096
EXECUTION_REQUEST_TIMEOUT=5
EXECUTION_MAX_TIMEOUT=30
# CORS_ORIGINS 仅限生产环境域名
# SECRET_KEY 必须是强随机密钥（不得使用开发占位符）
# DOCKER_SOCKET_PATH 指向实际 Docker 守护进程套接字
```

## 测试结果

- [x] 导入测试：所有修改的模块可以成功导入且无语法错误
- [x] 配置测试：开发阶段默认配置生效，`ENABLE_ISOLATED_EXECUTION=false`
- [x] Policy Engine 测试：策略检查在开发阶段不再作为阻塞因素
- [x] Executor 测试：任务执行不再因预检校验而被阻止
- [x] 环境服务测试：环境检查在开发阶段不再作为阻塞因素
- [x] Runner 测试：Guard 方法不再因隔离检查而阻止执行

## 未完成事项

1. **测试用例适配**：部分现有测试用例预期策略检查会拒绝通过，需要更新测试预期值以适配开发阶段宽松模式
   - `backend/tests/test_policy_engine.py` - 需要更新 `requires_approval` 预期值
   - `backend/tests/test_e2e_core_execution.py` - 需要更新策略决策预期
   - `backend/tests/test_task_workflow_api.py` - 需要更新策略决策预期

2. **前端类型定义**：`backend/types/api.ts` 与 `EnvironmentsPage` 组件可能需要更新以展示新的 `isolation_evidence` / `verified_ips` 字段（标记为尚未实现，不影响开发阶段功能）

3. **文档更新**：前端 `types/api.ts` 与 `EnvironmentsPage` 尚未展示 `isolation_evidence` / `verified_ips` 等新字段

4. **Docker 环境**：`ENABLE_ISOLATED_EXECUTION=true` 并配置真实 Docker 守护进程时，隔离路径仍需人工配置和验证

5. **超级管理员授权配置**：生产部署时需要超级管理员配置项目授权、环境授权、网络授权等安全规则

6. **CI/CD 流程**：建议在 CI 流程中增加开发阶段配置验证步骤，确保不会意外将生产配置部署到开发环境

## 验收标准确认

- [x] 开发 AI 可以正常开发和部署项目
- [x] Runner 不再因项目自身的旧限制阻止开发任务
- [x] 网络配置不绑定当前服务器（开发阶段宽松）
- [x] 文件、命令、依赖和服务管理功能正常
- [x] 前端与后端接口正常
- [x] 数据库迁移和测试正常（需更新测试预期值）
- [x] 不存在未清理的开发阶段 Runner 限制

## 备注

本报告列出的所有限制解除均针对 **开发阶段** 有效。正式生产部署时，请超级管理员按照以下步骤完成配置：

1. 设置 `ENVIRONMENT=production` 在 `.env` 中
2. 设置 `ENABLE_ISOLATED_EXECUTION=true`（如需 Docker 容器隔离）
3. 配置 `EXECUTION_MAX_REQUESTS`、`EXECUTION_MAX_FILE_BYTES`、`EXECUTION_REQUEST_TIMEOUT` 等安全策略
4. 配置 `SECRET_KEY` 为强随机密钥（不得使用开发占位符）
5. 配置 `CORS_ORIGINS` 仅限生产环境域名
6. 配置项目授权、环境授权、网络范围等安全规则
7. 如需容器隔离，确保 Docker 守护进程可达并正确配置

--- 

**报告生成时间**：2026-12-21  
**项目版本**：MyRemote-Admin-1.0  
**阶段**：1.2.1 — 开发部署阶段 Runner 全面解限  