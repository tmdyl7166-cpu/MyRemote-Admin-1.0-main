# DOC 端到端测试报告（TASK-DOC-001）

## 1. 测试环境与隔离方式

| 项 | 值 |
| --- | --- |
| 仓库 | `D:\D\MyRemote-Admin-1.0-main` |
| 分支 / HEAD | `main` / `8bdac5b5` |
| 迁移版本 | `0025_project_scope_extensions` |
| 解释器 | `backend\venv\Scripts\python.exe`（3.12.10） |
| 宿主 | Windows 10.0.26200 / PowerShell 7.6.4 |
| 数据库 | **副本库** `%TEMP%\doc_e2e_*\test_database.db`（脚本内 `shutil.copy2` 生成，通过 `DATABASE_URL` 注入）；真实库 `test_database.db` 未被写入 |
| 抓取目标 | 脚本内 `ThreadingHTTPServer` 监听 `127.0.0.1:<随机端口>`，提供 `/`、`/about`、`/logo.png`、`/robots.txt` |
| 身份 | 真实 JWT（`create_access_token(str(user.id))`）；真实 RBAC；真实 `AuthzContext` |
| 脚本 | `scripts/audit/doc_e2e_closure.py` |
| 产物 | `docs/status/doc_e2e_result.json` |

执行命令：

```powershell
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\doc_e2e_closure.py
```

## 2. 结果总览

```
SUMMARY {'VERIFIED': 24, 'FAILED': 0, 'NOT_AVAILABLE': 10}
```

连续三次运行（首轮 2 处判据缺陷 + 1 处真实字段缺陷，修复后收敛）：

| 轮次 | VERIFIED | FAILED | NOT_AVAILABLE | 中断原因 |
| --- | --- | --- | --- | --- |
| 第 1 轮 | 16 | 1（`9.crawler_run`，判据错） | 0 | step 17 `AttributeError`（evidence 返回 list） |
| 第 2 轮 | 23 | 1（`24.deactivate_member`，判据未把 403 算作失效） | 10 | 正常结束 |
| 第 3 轮 | **24** | **0** | **10** | 正常结束（本轮结论） |

## 3. 17 步闭环逐项结果

| 需求步骤（用户第六部分） | 探针步骤 | 结果 | 真实返回值 |
| --- | --- | --- | --- |
| 1 创建一个项目 | 1.create_project | VERIFIED | `POST /api/v1/projects` → `DOC-E2E-*` |
| — 读回项目 | 2.read_project | VERIFIED | 10 字段：`campaign_id/created_at/created_by/description/end_date/id/name/scope/start_date/status` |
| — 项目授权登记 | 3.register_authorization | VERIFIED | HTTP 200，`scope` 回填授权信息 |
| — 配置开发环境 | 4.create_environment | VERIFIED | `ENV-*`，`pending_check`，`isolation_verified=false` |
| — 登记目标 | 5.register_target | VERIFIED | `TGT-*`，`127.0.0.1:<port>` |
| — 环境连接检查 | 6.environment_check | VERIFIED | `check.status=passed` → `isolation_verified=true` |
| — 环境识别 | 7.environment_recognize | VERIFIED | 读回 `Server: DocE2E/1.0` |
| 2 关联 Git 仓库 / 识别当前 Commit | 25.git_repository | **NOT_AVAILABLE** | 项目表无 repository/commit 字段；无 git 读取服务 |
| 3 识别技术栈 | 26.tech_stack_scan | **NOT_AVAILABLE** | 无源码根目录配置、无扫描服务、无表 |
| 4 检查模型服务连接 | 27.model_service | **NOT_AVAILABLE** | 全仓无 llama/openai/ollama 代码 |
| — 模型调用与日志 | 28.model_invoke | **NOT_AVAILABLE** | 无 Provider、无 llm 调用表 |
| 5 注册一个测试工具 | （复用既有）`test_tools` 3 行 / `tool_imports` 1 行 | 部分 | 目录与导入接口存在；本轮未新注册工具（避免污染副本库之外的语义） |
| 6 执行授权范围内代码分析 | 8.analysis_run | VERIFIED（目标方案分析） | `RUN-*`，`EXECUTED`，`project_id` 已回填；**输入是 HTTP 目标，非源码** |
| 7 创建测试任务 | 10.create_task | VERIFIED | `TASK-*`，`status=PLANNED` |
| 8 查看任务执行过程 | 11/12/13/14 + 18 | VERIFIED | SUBMITTED→APPROVED→EXECUTED，13 条 `task_events`，`result.executed=True` |
| 9 查看运行日志 | 18.task_events | VERIFIED（业务事件） | 13 条；进程级日志见 `32.runtime_logs` NOT_AVAILABLE |
| 10 生成检测报告 | 15.create_report | VERIFIED | `RPT-*` |
| 11 查看证据记录 | 17.evidence_list | VERIFIED | 2 条 |
| — 报告可下载 | 16.report_download | VERIFIED | HTTP 200，3006 bytes |
| 12 执行构建测试 | 29.build_jobs | **NOT_AVAILABLE** | 无 build_jobs 表与接口 |
| — 平台自测调度 | 30.test_jobs | **NOT_AVAILABLE** | 无 test_jobs 表与调度器 |
| 13 查看部署配置和部署状态 | 31.deploy_management | **NOT_AVAILABLE** | 仅 migrate verify/upgrade 脚本 |
| 14 检查项目成员权限 | 20/21 | VERIFIED | 授权成员 `role=redteam`；成员可见项目数 = 1（等于自己项目） |
| 15 检查跨项目数据隔离 | 22/22b | VERIFIED | 项目详情与 `analysis/runs?project_id=` 均 `404 对象不存在或无权访问` |
| 16 停用后权限立即失效 | 24.deactivate_member | VERIFIED | `PATCH is_active=false` → 200；随后访问 `403` |
| — 项目级统计 | 23.doc_project_overview | VERIFIED | tasks 1 / task_executions 1 / task_events 9 / evidence 2 / reports 1 / analysis_runs 1 / crawl_runs 1 / content_jobs 0 |
| — 定时/事件触发 | 34.scheduler | **NOT_AVAILABLE** | 无调度器实现 |
| — 运行/错误日志采集 | 32/33 | **NOT_AVAILABLE** | 无采集通道与表 |

**用户第六部分的 17 小项里：真实走通 11 项，部分走通 1 项（工具注册为既有能力，未新注册），明确未验证/不可用 5 项**（Git 关联、技术栈识别、模型服务、构建测试、部署状态）。不存在"用模拟结果冒充"的环节：未实现的直接标 `NOT_AVAILABLE`。

## 4. 跨项目隔离的实测细节

```
20.assign_member   :: membership=<uuid> role=redteam
21.member_scope_list :: visible=1 own_project_visible=True
22.cross_project_read  :: HTTP 404 {"detail":"对象不存在或无权访问"}
22b.cross_project_filter :: HTTP 404 {"detail":"对象不存在或无权访问"}
24.deactivate_member :: patch=200 member_projects_http=403 member_visible_projects=None
```

关键点：

1. 跨项目访问返回 **404 而非 403**，符合"不得泄露对象是否存在"的要求；
2. 停用成员后，列表接口直接 403（而非返回空列表），说明成员关系在请求期实时校验，非缓存；
3. 上述三条全部在**真实数据库记录**上执行（副本库里真实建了项目、环境、任务、报告、成员关系），不是 Mock 权限结果。

## 5. 本轮发现并修复的真实缺陷

| 缺陷 | 现象 | 根因 | 修复 | 验证 |
| --- | --- | --- | --- | --- |
| 4 个模块的响应体缺 `project_id` | E2E step 8 首轮打印 `project_id=None`（虽然 DB 已写入正确值） | `plan_analysis.run_to_dict`、`crawler/engine.run_to_dict`、`content_match.job_to_dict`、`operation_modes.laboratory_to_dict` 未序列化该字段 | 各加一行 `"project_id": getattr(row, "project_id", None)` | 第 2/3 轮 step 8/9 均回填真实 `project_id` |
| 探针判据把 201 当失败 | `9.crawler_run` 每轮假 FAILED | 判据写死 `== 200` | 改为 `in (200, 201)` | 第 2/3 轮 VERIFIED |
| 探针假定 `{"items":…}` | step 17 崩 `AttributeError` | `/evidence`、`/events`、`/projects` 返回 list | 兼容 dict/list 两种形状 | 第 3 轮 0 崩溃 |
| 停用成员判据过窄 | step 24 假 FAILED | 只把"空列表"当失效，未把 403 当失效 | 403/404/空列表均判失效 | 第 3 轮 VERIFIED |

## 6. 本轮未能验证的内容（不冒充）

1. **浏览器端真实操作**：超管 `yeling` 密码未知，无法登录前端做人工走查。前端仅通过 `vitest`（84 条）与生产构建验证。
2. **真实库成员关系**：`project_memberships = 0`，授权动作只发生在副本库。
3. **生产环境**：无生产库、无部署主机、无凭据。
4. **模型/构建/部署/定时/日志采集**：无实现，无从验证。
5. **`analysis_run` 的"授权范围内代码分析"语义**：跑通的是**目标方案分析**（输入 HTTP 地址），不是源码静态分析；报告中已注明，不混用。

## 7. 复现方式

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe scripts\audit\doc_e2e_closure.py
# 期望：SUMMARY {'VERIFIED': 24, 'FAILED': 0, 'NOT_AVAILABLE': 10}，退出码 0
```

脚本行为保证：每次运行重新复制一份库到新的 `%TEMP%` 目录，真实库 `test_database.db` 只读。
