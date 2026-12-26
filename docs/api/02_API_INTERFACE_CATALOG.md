# 02 · API 接口完整目录（由代码生成）

> 生成脚本：`scripts/audit/gen_api_inventory.py` → `scripts/audit/gen_api_docs.py`（读取 `app.openapi()` 与 SQLite 只读连接）。
> 生成时点：2026-12-26 12:25；OpenAPI 路径 199 条、操作 236 条；数据库 64 张表。

## 使用说明

- 本文件只收录**启动时真实注册**的接口，`/openapi.json` 里没有的路径不会出现在这里。
- 「认证」列：`需要` 表示 OpenAPI 里声明了 security；`无` 表示该接口不声明 security（多数是 health / status / 登录）。
- 预留接口（页面已设计、后端未实现）不在本文件，统一登记在 `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`。
- 改完接口请重跑：`$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py`，再跑 `scripts\audit\gen_api_docs.py` 重写本文件。

## 模块分布

| 模块键 | 模块 | 接口数 |
| --- | --- | --- |
| `tasks` | 任务与审批 | 21 |
| `redteam` | 红方（活动台账 / 信息获取 / 设备） | 19 |
| `tools` | 工具接入中心 | 19 |
| `admin` | 管理中心聚合 | 17 |
| `environments` | 环境与连接 | 14 |
| `projects` | 项目 | 13 |
| `workflows` | （未登记中文名） | 13 |
| `workers` | （未登记中文名） | 12 |
| `developer-center` | 开发管理中心 | 11 |
| `range` | 远程靶场 | 10 |
| `egress` | 出口网络 | 8 |
| `credentials` | 凭据引用 | 7 |
| `execution-nodes` | （未登记中文名） | 7 |
| `analysis` | 目标分析 | 6 |
| `content` | 内容匹配 | 6 |
| `crawler` | 爬虫采集 | 6 |
| `scenarios` | 攻防场景 | 5 |
| `task-queue` | （未登记中文名） | 5 |
| `auth` | 认证与身份 | 4 |
| `capabilities` | 能力目录 | 4 |
| `evidence` | 证据 | 4 |
| `findings` | （未登记中文名） | 4 |
| `platform` | 平台结构 | 4 |
| `attack-tools` | 工具台账 | 3 |
| `laboratories` | 设备测试中心 | 3 |
| `operation-modes` | 攻防模式 | 3 |
| `reports` | 报告 | 3 |
| `events` | 事件 | 2 |
| `health` | 健康检查 | 1 |
| `root` | 根路径 | 1 |
| `status` | 系统状态 | 1 |
| — | **合计** | **236** |

## 任务与审批（`tasks`）· 21 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-171 | GET | `/api/v1/tasks` | List Tasks | tasks | 需要 |
| API-172 | POST | `/api/v1/tasks` | Create Task | tasks | 需要 |
| API-173 | GET | `/api/v1/tasks/{task_ref}` | Get Task | tasks | 需要 |
| API-174 | PUT | `/api/v1/tasks/{task_ref}` | Update Task | tasks | 需要 |
| API-175 | GET | `/api/v1/tasks/{task_ref}/approvals` | List Task Approvals | tasks | 需要 |
| API-176 | POST | `/api/v1/tasks/{task_ref}/approve` | Approve Task | tasks | 需要 |
| API-177 | POST | `/api/v1/tasks/{task_ref}/cancel` | Cancel Task | tasks | 需要 |
| API-178 | GET | `/api/v1/tasks/{task_ref}/events` | List Task Events | tasks | 需要 |
| API-179 | GET | `/api/v1/tasks/{task_ref}/evidence` | List Task Evidence | tasks | 需要 |
| API-180 | POST | `/api/v1/tasks/{task_ref}/execute` | Execute Task Endpoint | tasks | 需要 |
| API-181 | POST | `/api/v1/tasks/{task_ref}/execute-async` | Execute Task Async | tasks | 需要 |
| API-182 | GET | `/api/v1/tasks/{task_ref}/executions` | List Task Executions | tasks | 需要 |
| API-183 | POST | `/api/v1/tasks/{task_ref}/pause` | Pause Task | tasks | 需要 |
| API-184 | GET | `/api/v1/tasks/{task_ref}/policy-evaluations` | List Task Policy Evaluations | tasks | 需要 |
| API-185 | POST | `/api/v1/tasks/{task_ref}/reject` | Reject Task | tasks | 需要 |
| API-186 | POST | `/api/v1/tasks/{task_ref}/reports` | Create Task Report | reports | 需要 |
| API-187 | GET | `/api/v1/tasks/{task_ref}/result` | Get Task Result | tasks | 需要 |
| API-188 | POST | `/api/v1/tasks/{task_ref}/resume` | Resume Task | tasks | 需要 |
| API-189 | GET | `/api/v1/tasks/{task_ref}/status` | Get Task Status | tasks | 需要 |
| API-190 | GET | `/api/v1/tasks/{task_ref}/steps` | List Task Steps | tasks | 需要 |
| API-191 | POST | `/api/v1/tasks/{task_ref}/submit` | Submit Task | tasks | 需要 |

## 红方（活动台账 / 信息获取 / 设备）（`redteam`）· 19 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-138 | GET | `/api/v1/redteam/activity-ledger` | Activity Ledger | redteam | 需要 |
| API-139 | GET | `/api/v1/redteam/devices` | List Devices | redteam | 需要 |
| API-140 | POST | `/api/v1/redteam/devices` | Create Device | redteam | 需要 |
| API-141 | GET | `/api/v1/redteam/devices/{ref}` | Device Detail | redteam | 需要 |
| API-142 | POST | `/api/v1/redteam/devices/{ref}/consents` | Set Consent | redteam | 需要 |
| API-143 | POST | `/api/v1/redteam/devices/{ref}/consents/revoke-all` | Revoke All Consents | redteam | 需要 |
| API-144 | POST | `/api/v1/redteam/devices/{ref}/heartbeat` | Device Heartbeat | redteam | 无 |
| API-145 | GET | `/api/v1/redteam/devices/{ref}/tasks` | List Tasks | redteam | 需要 |
| API-146 | POST | `/api/v1/redteam/devices/{ref}/tasks` | Create Task | redteam | 需要 |
| API-147 | POST | `/api/v1/redteam/devices/{ref}/tasks/pull` | Pull Tasks | redteam | 无 |
| API-148 | POST | `/api/v1/redteam/devices/{ref}/tasks/{task_ref}/complete` | Complete Task | redteam | 无 |
| API-149 | GET | `/api/v1/redteam/events` | Recent Events | redteam | 需要 |
| API-150 | GET | `/api/v1/redteam/guide` | Guide | redteam | 无 |
| API-151 | GET | `/api/v1/redteam/info/capabilities` | Info Capabilities Overview | redteam-info | 需要 |
| API-152 | GET | `/api/v1/redteam/info/capabilities/{category_key}` | Info Capability Detail | redteam-info | 需要 |
| API-153 | GET | `/api/v1/redteam/info/records` | Info Capability Records | redteam-info | 需要 |
| API-154 | GET | `/api/v1/redteam/portal/catalog` | Portal Catalog | redteam | 无 |
| API-155 | GET | `/api/v1/redteam/portal/detect` | Portal Detect | redteam | 无 |
| API-156 | GET | `/api/v1/redteam/portal/download/{os_family}` | Portal Download | redteam | 无 |

## 工具接入中心（`tools`）· 19 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-192 | GET | `/api/v1/tools` | List Tools | tools | 需要 |
| API-193 | GET | `/api/v1/tools/health-checks` | List Tool Health Checks | tools | 需要 |
| API-194 | POST | `/api/v1/tools/health-checks` | Run Tool Health Check | tools | 需要 |
| API-195 | GET | `/api/v1/tools/imports` | List Imports | tool-intake | 需要 |
| API-196 | POST | `/api/v1/tools/imports` | Create Import | tool-intake | 需要 |
| API-197 | GET | `/api/v1/tools/imports/{import_ref}` | Get Import | tool-intake | 需要 |
| API-198 | POST | `/api/v1/tools/imports/{import_ref}/health-check` | Run Health Check | tool-intake | 需要 |
| API-199 | POST | `/api/v1/tools/imports/{import_ref}/review` | Review Import | tool-intake | 需要 |
| API-200 | GET | `/api/v1/tools/lifecycle` | Tool Lifecycle List | tools | 需要 |
| API-201 | GET | `/api/v1/tools/lifecycle/{tool_key}` | Tool Lifecycle Detail | tools | 需要 |
| API-202 | GET | `/api/v1/tools/runners` | Registered Runners | tools | 需要 |
| API-203 | GET | `/api/v1/tools/runs` | List Tool Runs | tools | 需要 |
| API-204 | GET | `/api/v1/tools/runs/{run_ref}` | Get Tool Run | tools | 需要 |
| API-205 | GET | `/api/v1/tools/state-machine` | Tool State Machine | tools | 需要 |
| API-206 | POST | `/api/v1/tools/{tool_key}/runs` | Create Tool Run | tools | 需要 |
| API-207 | GET | `/api/v1/tools/{tool_key}/state` | Get Tool State | tools | 需要 |
| API-208 | POST | `/api/v1/tools/{tool_key}/state` | Post Tool State | tools | 需要 |
| API-209 | GET | `/api/v1/tools/{tool_ref}` | Get Tool | tools | 需要 |
| API-210 | PUT | `/api/v1/tools/{tool_ref}` | Update Tool | tools | 需要 |

## 管理中心聚合（`admin`）· 17 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-001 | GET | `/api/v1/admin/dashboard` | Admin Dashboard | admin | 需要 |
| API-002 | GET | `/api/v1/admin/limits` | Get Limits | admin | 需要 |
| API-003 | PATCH | `/api/v1/admin/limits` | Update Limits | admin | 需要 |
| API-004 | POST | `/api/v1/admin/limits/reset` | Reset Limits | admin | 需要 |
| API-005 | GET | `/api/v1/admin/members` | List Members | admin | 需要 |
| API-006 | POST | `/api/v1/admin/members` | Assign Member | admin | 需要 |
| API-007 | DELETE | `/api/v1/admin/members/{membership_id}` | Remove Member | admin | 需要 |
| API-008 | PATCH | `/api/v1/admin/members/{membership_id}` | Update Member Status | admin | 需要 |
| API-009 | GET | `/api/v1/admin/permissions` | Permission Catalog | admin | 需要 |
| API-010 | POST | `/api/v1/admin/project-scope/assign` | Assign Scope Owner | admin | 需要 |
| API-011 | GET | `/api/v1/admin/project-scope/handover` | Project Scope Handover | admin | 需要 |
| API-012 | GET | `/api/v1/admin/project-scope/unassigned` | List Unassigned Scope | admin | 需要 |
| API-013 | GET | `/api/v1/admin/roles` | List Roles | admin | 需要 |
| API-014 | GET | `/api/v1/admin/system` | Admin System | admin | 需要 |
| API-015 | GET | `/api/v1/admin/users` | List Admin Users | admin | 需要 |
| API-016 | POST | `/api/v1/admin/users` | Create Admin User | admin | 需要 |
| API-017 | PATCH | `/api/v1/admin/users/{username}` | Update Admin User | admin | 需要 |

## 环境与连接（`environments`）· 14 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-073 | GET | `/api/v1/environments` | List Environments | environments | 需要 |
| API-074 | POST | `/api/v1/environments` | Create Environment | environments | 需要 |
| API-075 | GET | `/api/v1/environments/{env_id}` | Get Environment | environments | 需要 |
| API-076 | PUT | `/api/v1/environments/{env_id}` | Update Environment | environments | 需要 |
| API-077 | POST | `/api/v1/environments/{env_id}/check` | Check Environment | environments | 需要 |
| API-078 | GET | `/api/v1/environments/{env_id}/checks` | List Environment Checks | environments | 需要 |
| API-079 | POST | `/api/v1/environments/{env_id}/connect-test` | Connect Test | environments | 需要 |
| API-080 | DELETE | `/api/v1/environments/{env_id}/credential` | Unbind Environment Credential | environments | 需要 |
| API-081 | POST | `/api/v1/environments/{env_id}/credential` | Bind Environment Credential | environments | 需要 |
| API-082 | POST | `/api/v1/environments/{env_id}/disable` | Disable Environment | environments | 需要 |
| API-083 | POST | `/api/v1/environments/{env_id}/enable` | Enable Environment | environments | 需要 |
| API-084 | POST | `/api/v1/environments/{env_id}/recognize` | Recognize Environment Endpoint | environments | 需要 |
| API-085 | POST | `/api/v1/environments/{env_id}/targets` | Register Target | environments | 需要 |
| API-086 | PUT | `/api/v1/environments/{env_id}/targets/{target_id}` | Update Target | environments | 需要 |

## 项目（`projects`）· 13 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-115 | GET | `/api/v1/projects` | List Projects | projects | 需要 |
| API-116 | POST | `/api/v1/projects` | Create Project | projects | 需要 |
| API-117 | DELETE | `/api/v1/projects/{project_id}` | Delete Project | projects | 需要 |
| API-118 | GET | `/api/v1/projects/{project_id}` | Get Project | projects | 需要 |
| API-119 | PUT | `/api/v1/projects/{project_id}` | Update Project | projects | 需要 |
| API-120 | GET | `/api/v1/projects/{project_id}/authorization` | Get Project Authorization | projects | 需要 |
| API-121 | POST | `/api/v1/projects/{project_id}/authorization` | Register Project Authorization | projects | 需要 |
| API-122 | POST | `/api/v1/projects/{project_id}/authorization/revoke` | Revoke Project Authorization | projects | 需要 |
| API-123 | GET | `/api/v1/projects/{project_id}/profile` | Get Project Profile | projects | 需要 |
| API-124 | PUT | `/api/v1/projects/{project_id}/profile` | Upsert Project Profile | projects | 需要 |
| API-125 | GET | `/api/v1/projects/{project_id}/source-scans` | List Project Source Scans | projects | 需要 |
| API-126 | POST | `/api/v1/projects/{project_id}/source-scans` | Create Project Source Scan | projects | 需要 |
| API-127 | GET | `/api/v1/projects/{project_id}/source-scans/{scan_ref}` | Get Project Source Scan | projects | 需要 |

## workflows（`workflows`）· 13 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-223 | GET | `/api/v1/workflows` | List Workflows | workflows | 需要 |
| API-224 | POST | `/api/v1/workflows` | Create Workflow | workflows | 需要 |
| API-225 | GET | `/api/v1/workflows/node-types` | Node Types | workflows | 需要 |
| API-226 | GET | `/api/v1/workflows/runs` | List Runs | workflows | 需要 |
| API-227 | GET | `/api/v1/workflows/runs/{run_ref}` | Get Run | workflows | 需要 |
| API-228 | POST | `/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}` | Decide Approval | workflows | 需要 |
| API-229 | GET | `/api/v1/workflows/{workflow_ref}` | Get Workflow | workflows | 需要 |
| API-230 | PATCH | `/api/v1/workflows/{workflow_ref}` | Update Workflow | workflows | 需要 |
| API-231 | POST | `/api/v1/workflows/{workflow_ref}/publish` | Publish Workflow | workflows | 需要 |
| API-232 | POST | `/api/v1/workflows/{workflow_ref}/runs` | Create Run | workflows | 需要 |
| API-233 | POST | `/api/v1/workflows/{workflow_ref}/versions` | Create Version | workflows | 需要 |
| API-234 | GET | `/api/v1/workflows/{workflow_ref}/versions/{version_no}` | Get Version | workflows | 需要 |
| API-235 | POST | `/api/v1/workflows/{workflow_ref}/versions/{version_no}/freeze` | Freeze Version | workflows | 需要 |

## workers（`workers`）· 12 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-211 | GET | `/api/v1/workers` | List Workers | workers | 需要 |
| API-212 | POST | `/api/v1/workers` | Register Worker | workers | 需要 |
| API-213 | GET | `/api/v1/workers/summary` | Workers Summary | workers | 需要 |
| API-214 | GET | `/api/v1/workers/{worker_ref}` | Get Worker | workers | 需要 |
| API-215 | POST | `/api/v1/workers/{worker_ref}/capabilities` | Report Worker Capabilities | workers | 无 |
| API-216 | GET | `/api/v1/workers/{worker_ref}/events` | Worker Events | workers | 需要 |
| API-217 | POST | `/api/v1/workers/{worker_ref}/heartbeat` | Worker Heartbeat | workers | 无 |
| API-218 | POST | `/api/v1/workers/{worker_ref}/jobs/claim` | Worker Claim Job | workers | 无 |
| API-219 | POST | `/api/v1/workers/{worker_ref}/jobs/{job_ref}/finish` | Worker Finish Job | workers | 无 |
| API-220 | POST | `/api/v1/workers/{worker_ref}/jobs/{job_ref}/start` | Worker Start Job | workers | 无 |
| API-221 | POST | `/api/v1/workers/{worker_ref}/rotate-token` | Rotate Worker Token | workers | 需要 |
| API-222 | POST | `/api/v1/workers/{worker_ref}/status` | Update Worker Status | workers | 需要 |

## 开发管理中心（`developer-center`）· 11 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-054 | GET | `/api/v1/developer-center/audit` | List Audit | developer-center | 需要 |
| API-055 | GET | `/api/v1/developer-center/calls` | List Calls | developer-center | 需要 |
| API-056 | GET | `/api/v1/developer-center/endpoints` | List Endpoints | developer-center | 需要 |
| API-057 | POST | `/api/v1/developer-center/endpoints/scan` | Scan Endpoints | developer-center | 需要 |
| API-058 | GET | `/api/v1/developer-center/endpoints/{endpoint_identity}` | Get Endpoint | developer-center | 需要 |
| API-059 | GET | `/api/v1/developer-center/modules` | List Modules | developer-center | 需要 |
| API-060 | GET | `/api/v1/developer-center/overview` | Get Overview | developer-center | 需要 |
| API-061 | GET | `/api/v1/developer-center/project/activity` | Project Activity | developer-center | 需要 |
| API-062 | GET | `/api/v1/developer-center/project/logs` | Project Logs | developer-center | 需要 |
| API-063 | GET | `/api/v1/developer-center/project/overview` | Project Overview | developer-center | 需要 |
| API-064 | GET | `/api/v1/developer-center/project/statistics` | Project Statistics | developer-center | 需要 |

## 远程靶场（`range`）· 10 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-128 | GET | `/api/v1/range/observer-summary` | Observer Summary | range | 需要 |
| API-129 | GET | `/api/v1/range/overview` | Range Overview | range | 需要 |
| API-130 | GET | `/api/v1/range/targets` | List Targets | range | 需要 |
| API-131 | POST | `/api/v1/range/targets` | Create Target | range | 需要 |
| API-132 | GET | `/api/v1/range/targets/{target_ref}` | Get Target | range | 需要 |
| API-133 | PATCH | `/api/v1/range/targets/{target_ref}` | Update Target | range | 需要 |
| API-134 | POST | `/api/v1/range/targets/{target_ref}/activate` | Activate Target | range | 需要 |
| API-135 | POST | `/api/v1/range/targets/{target_ref}/authorize` | Authorize Target | range | 需要 |
| API-136 | POST | `/api/v1/range/targets/{target_ref}/check` | Check Target | range | 需要 |
| API-137 | GET | `/api/v1/range/targets/{target_ref}/checks` | List Target Checks | range | 需要 |

## 出口网络（`egress`）· 8 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-065 | GET | `/api/v1/egress/exit-ip` | Exit Ip | egress | 需要 |
| API-066 | GET | `/api/v1/egress/profiles` | List Profiles | egress | 需要 |
| API-067 | POST | `/api/v1/egress/profiles` | Create Profile | egress | 需要 |
| API-068 | DELETE | `/api/v1/egress/profiles/{ref}` | Delete Profile | egress | 需要 |
| API-069 | PATCH | `/api/v1/egress/profiles/{ref}` | Update Profile | egress | 需要 |
| API-070 | POST | `/api/v1/egress/profiles/{ref}/activate` | Activate Profile | egress | 需要 |
| API-071 | POST | `/api/v1/egress/profiles/{ref}/deactivate` | Deactivate Profile | egress | 需要 |
| API-072 | POST | `/api/v1/egress/profiles/{ref}/test` | Test Profile | egress | 需要 |

## 凭据引用（`credentials`）· 7 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-047 | GET | `/api/v1/credentials` | List Credentials | credentials | 需要 |
| API-048 | POST | `/api/v1/credentials` | Create Credential | credentials | 需要 |
| API-049 | GET | `/api/v1/credentials/{cred_ref}` | Get Credential Detail | credentials | 需要 |
| API-050 | GET | `/api/v1/credentials/{cred_ref}/availability` | Credential Availability | credentials | 需要 |
| API-051 | POST | `/api/v1/credentials/{cred_ref}/disable` | Disable Credential | credentials | 需要 |
| API-052 | POST | `/api/v1/credentials/{cred_ref}/enable` | Enable Credential | credentials | 需要 |
| API-053 | POST | `/api/v1/credentials/{cred_ref}/rotate` | Rotate Credential | credentials | 需要 |

## execution-nodes（`execution-nodes`）· 7 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-093 | GET | `/api/v1/execution-nodes` | List Execution Nodes | execution-nodes | 需要 |
| API-094 | POST | `/api/v1/execution-nodes` | Create Execution Node | execution-nodes | 需要 |
| API-095 | GET | `/api/v1/execution-nodes/{node_ref}` | Get Execution Node | execution-nodes | 需要 |
| API-096 | GET | `/api/v1/execution-nodes/{node_ref}/events` | Node Events | execution-nodes | 需要 |
| API-097 | POST | `/api/v1/execution-nodes/{node_ref}/heartbeat` | Node Heartbeat | execution-nodes | 无 |
| API-098 | POST | `/api/v1/execution-nodes/{node_ref}/rotate-token` | Rotate Node Token | execution-nodes | 需要 |
| API-099 | POST | `/api/v1/execution-nodes/{node_ref}/status` | Update Node Status | execution-nodes | 需要 |

## 目标分析（`analysis`）· 6 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-018 | GET | `/api/v1/analysis/inputs` | Supported Inputs | analysis | 需要 |
| API-019 | POST | `/api/v1/analysis/plans` | Create Plan | analysis | 需要 |
| API-020 | GET | `/api/v1/analysis/runs` | List Runs | analysis | 需要 |
| API-021 | POST | `/api/v1/analysis/runs` | Create Run | analysis | 需要 |
| API-022 | GET | `/api/v1/analysis/runs/{run_ref}` | Get Run | analysis | 需要 |
| API-023 | GET | `/api/v1/analysis/runs/{run_ref}/interpretation` | Interpret Run | analysis | 需要 |

## 内容匹配（`content`）· 6 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-035 | GET | `/api/v1/content/jobs` | List Jobs | content-match | 需要 |
| API-036 | POST | `/api/v1/content/jobs` | Create Job | content-match | 需要 |
| API-037 | GET | `/api/v1/content/jobs/{ref}` | Get Job | content-match | 需要 |
| API-038 | GET | `/api/v1/content/jobs/{ref}/interpretation` | Interpret Job | content-match | 需要 |
| API-039 | GET | `/api/v1/content/modes` | List Modes | content-match | 需要 |
| API-040 | POST | `/api/v1/content/preview` | Preview | content-match | 需要 |

## 爬虫采集（`crawler`）· 6 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-041 | GET | `/api/v1/crawler/guide` | Guide | crawler | 需要 |
| API-042 | POST | `/api/v1/crawler/preview` | Preview | crawler | 需要 |
| API-043 | GET | `/api/v1/crawler/runs` | List Runs | crawler | 需要 |
| API-044 | POST | `/api/v1/crawler/runs` | Create Run | crawler | 需要 |
| API-045 | GET | `/api/v1/crawler/runs/{ref}` | Get Run | crawler | 需要 |
| API-046 | GET | `/api/v1/crawler/runs/{ref}/interpretation` | Interpret Run Endpoint | crawler | 需要 |

## 攻防场景（`scenarios`）· 5 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-160 | GET | `/api/v1/scenarios` | List Scenarios | scenarios | 需要 |
| API-161 | POST | `/api/v1/scenarios` | Create Scenario | scenarios | 需要 |
| API-162 | GET | `/api/v1/scenarios/categories` | Scenario Category Summary | scenarios | 需要 |
| API-163 | GET | `/api/v1/scenarios/{scenario_ref}` | Get Scenario | scenarios | 需要 |
| API-164 | PUT | `/api/v1/scenarios/{scenario_ref}` | Update Scenario | scenarios | 需要 |

## task-queue（`task-queue`）· 5 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-166 | GET | `/api/v1/task-queue/jobs` | List Queue Jobs | task-queue | 需要 |
| API-167 | GET | `/api/v1/task-queue/jobs/{job_ref}` | Get Queue Job | task-queue | 需要 |
| API-168 | POST | `/api/v1/task-queue/jobs/{job_ref}/cancel` | Cancel Queue Job | task-queue | 需要 |
| API-169 | POST | `/api/v1/task-queue/jobs/{job_ref}/retry` | Retry Queue Job | task-queue | 需要 |
| API-170 | GET | `/api/v1/task-queue/summary` | Queue Summary | task-queue | 需要 |

## 认证与身份（`auth`）· 4 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-027 | POST | `/api/v1/auth/change-password` | Change Password | auth | 需要 |
| API-028 | POST | `/api/v1/auth/login` | Login | auth | 无 |
| API-029 | GET | `/api/v1/auth/me` | Read Current User | auth | 需要 |
| API-030 | POST | `/api/v1/auth/register` | Register | auth | 需要 |

## 能力目录（`capabilities`）· 4 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-031 | GET | `/api/v1/capabilities` | List Capabilities | capabilities | 需要 |
| API-032 | GET | `/api/v1/capabilities/inventory` | Capability Inventory | capabilities | 需要 |
| API-033 | GET | `/api/v1/capabilities/{capability_key}` | Get Capability | capabilities | 需要 |
| API-034 | POST | `/api/v1/capabilities/{capability_key}/invoke` | Invoke Capability | capabilities | 需要 |

## 证据（`evidence`）· 4 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-089 | GET | `/api/v1/evidence` | List Evidence | evidence | 需要 |
| API-090 | GET | `/api/v1/evidence/{evidence_ref}` | Get Evidence | evidence | 需要 |
| API-091 | GET | `/api/v1/evidence/{evidence_ref}/download` | Download Evidence | evidence | 需要 |
| API-092 | GET | `/api/v1/evidence/{evidence_ref}/verify` | Verify Evidence | evidence | 需要 |

## findings（`findings`）· 4 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-100 | GET | `/api/v1/findings` | List Findings | findings | 需要 |
| API-101 | GET | `/api/v1/findings/{finding_ref}` | Get Finding | findings | 需要 |
| API-102 | PATCH | `/api/v1/findings/{finding_ref}` | Update Finding | findings | 需要 |
| API-103 | GET | `/api/v1/findings/{finding_ref}/events` | List Finding Events | findings | 需要 |

## 平台结构（`platform`）· 4 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-111 | GET | `/api/v1/platform/api-matrix` | Get Api Matrix | platform | 需要 |
| API-112 | GET | `/api/v1/platform/approval-policy` | Get Approval Policy | platform | 需要 |
| API-113 | POST | `/api/v1/platform/approval-policy/preview` | Preview Approval | platform | 需要 |
| API-114 | GET | `/api/v1/platform/catalog` | Get Catalog | platform | 需要 |

## 工具台账（`attack-tools`）· 3 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-024 | GET | `/api/v1/attack-tools` | List Attack Tools | attack-tools | 需要 |
| API-025 | POST | `/api/v1/attack-tools/detect` | Detect Attack Tools | attack-tools | 需要 |
| API-026 | GET | `/api/v1/attack-tools/summary` | Attack Tools Summary | attack-tools | 需要 |

## 设备测试中心（`laboratories`）· 3 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-105 | GET | `/api/v1/laboratories` | List Laboratories | operation-modes | 需要 |
| API-106 | POST | `/api/v1/laboratories` | Create Laboratory | operation-modes | 需要 |
| API-107 | POST | `/api/v1/laboratories/{lab_ref}/restore-test` | Restore Test | operation-modes | 需要 |

## 攻防模式（`operation-modes`）· 3 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-108 | GET | `/api/v1/operation-modes` | List Operation Modes | operation-modes | 需要 |
| API-109 | GET | `/api/v1/operation-modes/history` | List Mode History | operation-modes | 需要 |
| API-110 | POST | `/api/v1/operation-modes/switch` | Switch Operation Mode | operation-modes | 需要 |

## 报告（`reports`）· 3 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-157 | GET | `/api/v1/reports` | List Reports | reports | 需要 |
| API-158 | GET | `/api/v1/reports/{report_ref}` | Get Report | reports | 需要 |
| API-159 | GET | `/api/v1/reports/{report_ref}/download` | Download Report | reports | 需要 |

## 事件（`events`）· 2 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-087 | GET | `/api/v1/events` | List Events | events | 需要 |
| API-088 | GET | `/api/v1/events/{event_ref}` | Get Event | events | 需要 |

## 健康检查（`health`）· 1 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-104 | GET | `/api/v1/health` | Api Health Check | — | 无 |

## 根路径（`root`）· 1 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-236 | GET | `/health` | Health Check | — | 无 |

## 系统状态（`status`）· 1 条

| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |
| --- | --- | --- | --- | --- | --- |
| API-165 | GET | `/api/v1/status` | Api Status | — | 无 |
