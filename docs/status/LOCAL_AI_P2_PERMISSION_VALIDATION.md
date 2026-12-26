# LOCAL_AI P2 权限验证报告（LOCAL_AI_P2_PERMISSION_VALIDATION）

- 任务：`TASK-LOCAL-AI-P2-001`
- 阶段：P2
- 状态：`VERIFIED`
- 日期：2026-12-26（UTC+8）
- 依据：`frontend/src/config/pageCapabilities.ts`、`frontend/src/config/navigationData.ts`、`frontend/src/router/index.tsx`、`frontend/src/layouts/AdminLayout.tsx`、`docs/status/evidence/local_ai_p2_frontend_audit.json`（`permissions`）、`frontend/src/test/p2Routing.test.tsx`、`frontend/src/test/p2Architecture.test.tsx`
- 边界：**沿用现有用户、角色、权限、项目成员体系、RBAC 与 AuthzContext；未新增/修改权限码、未修改后端授权逻辑、未新建第二套用户或项目权限系统。**

---

## 1. 权限分层与实施

| 层级 | 实现位置 | P2 行为 |
|---|---|---|
| 认证（未登录拦截） | `router/index.tsx` → `RequireAuth` | 无有效认证会话访问受保护路由时跳转 `/login`，携带 `state.from`（含原 pathname/search/hash）；登录成功后回原路径；公开路径仅 `/login` |
| 页面级权限 | `PageRouteGate`（消费 `PageCapability.adminOnly` / `permission`） | 对 10 个 `adminOnly` 页面，非管理员渲染 `PermissionDeniedPage`（`data-testid="permission-denied"`），不渲染目标页面、不发起该页 API 请求；不把隐藏菜单当作授权 |
| 菜单级权限 | `filterNavForUser(isAdmin)` + `AdminLayout` | 非管理员不显示 10 个管理员二级导航项（`/system` 总览也在其中）；12 个一级模块入口仍可见，系统管理中心仅显示非管理员可用子项（如 `/system/projects`、`/system/settings`）；后端仍为权威授权 |
| 操作级权限 | 各既有真实页面与后端 RBAC/AuthzContext | P2 不新增写操作；新 `PLANNED`/`INTERFACE_ONLY` 页均禁用操作且不绑定请求；真实页面原有写操作沿用既有后端检查；`/system/credentials` 只有只读 GET |
| 项目作用域 | `ProjectContext` + `art_current_project` + 顶部项目选择器 + 既有 API | 重定向不丢失项目上下文（旧 `/projects/:id` → `/ai-workbench/repositories/:id` 保留 id 与项目选择）；统计/列表使用当前项目上下文；后端继续按 `project_memberships`/AuthzContext 做最终过滤 |
| 管理员专属接口 | 页面内 `isAdmin` 条件 + 既有接口调用 | 非管理员访问 `/ai-overview` 不请求 `/admin/system`、`/admin/dashboard` 等管理聚合接口；`/system` 总览的非管理员视图不请求管理员接口 |
| 后端权威不变 | `backend/` 零修改 | `git diff -- backend` 为空；现有 RBAC（4 角色/51 权限码）与 AuthzContext、项目授权、审批、工具策略、隔离执行约束原样保留 |

---

## 2. 页面权限统计（实测自审计 JSON）

| 权限类别 | 页面数 | 说明 |
|---|---:|---|
| `public` | **1** | `/login`（`auth-login`，不在 12 模块内，审计已排除模块引用检查） |
| `authenticated`（非管理员页） | **159** | 159 个页面能力 `permission='authenticated'`、`adminOnly=false`；包含普通概览、模型/Provider/Agent/知识库/评估规划入口、研究模块、执行、工作台、工具/能力等 |
| `admin`（管理员专属） | **10** | 与 10 个管理员导航项一一对应；均 `adminOnly=true` 且 `permission='admin'` |
| 公开页数量校验 | 1 | 审计 `public_pages=['/login']`，无其他公开页 |
| 管理员页/导航不一致 | 0 | 10 管理员页 vs 10 管理员导航项，审计检查通过 |

### 2.1 10 个管理员专属页面（`adminOnly=true`）

| 页面 ID | 路由 | 标题 | 权限 | 菜单可见（仅管理员） |
|---|---|---|---|---|
| `system-overview` | `/system` | 系统总览 | admin | 是 |
| `system-users` | `/system/users` | 用户管理 | admin | 是 |
| `system-roles` | `/system/roles` | 角色管理 | admin | 是 |
| `system-permissions` | `/system/permissions` | 权限管理 | admin | 是 |
| `system-project-members` | `/system/project-members` | 项目成员与角色 | admin | 是 |
| `system-credentials` | `/system/credentials` | Provider 凭据管理 | admin | 是 |
| `system-audit` | `/system/audit` | 审计日志 | admin | 是 |
| `system-health` | `/system/health` | 系统健康 | admin | 是 |
| `system-developer-center` | `/system/developer-center` | Developer Center | admin | 是 |
| `system-maintenance` | `/system/maintenance` | 平台维护 | admin | 是 |

> 注：`SystemCenterPage`（`/system`）内部也会读取管理员聚合接口；非管理员访问时页面经 `PageRouteGate` 被拒绝，不请求管理聚合。`/ai-overview` 是所有登录用户可见的非管理员页，但其中“管理聚合接口仅管理员可见”，非管理员不会触发 `/admin/system`、`/admin/dashboard` 调用（`p2Routing.test.tsx` 验证）。

### 2.2 非管理员可见/不可见范围

- **可见**：12 个一级模块入口；非管理员二级项（121 - 10 = 111 项，系统管理中心内保留 `/system/projects`、`/system/settings` 等 authenticated 子页）；所有真实业务/研究页面（研究模块 55 页均 authenticated，无管理员专属）。
- **不可见（菜单隐藏 + 路由拒绝）**：上述 10 个管理员页；非管理员即使直接输入 URL，也会被 `PageRouteGate` 拦截并展示权限拒绝页，且不请求管理员接口。
- **旧路由权限穿透**：旧 `/access-control` 重定向到 `/system/users` 后，仍经过 `PageRouteGate`；非管理员访问旧 `/access-control` 被拒绝（`p2Routing.test.tsx` 验证），不会因重定向绕过权限。

---

## 3. 统一状态中的权限呈现

- `UnifiedStatus` 包含 `PERMISSION_DENIED`、`NOT_CONFIGURED`、`NOT_IMPLEMENTED`、`PLANNED`、`READY`、`RUNNING`、`STOPPED`、`FAILED`、`DEGRADED` 9 态；权限拒绝页 `PermissionDeniedPage` 使用独立、统一的状态呈现；
- `UnifiedStatusTag` 与 `PageStates` 在页面中统一呈现，不改写后端原始状态值（`mapBackendStatus` 对未知后端状态返回 `null`，页面保留原始值并回退显示）。

---

## 4. 权限相关自动化与审计验证

| 验证点 | 用例/检查 | 结果 |
|---|---|---|
| 未登录访问受保护页面被拦截，登录后回原路径（含 query/hash） | `p2Routing.test.tsx` | PASS（见 `LOCAL_AI_P2_TEST_REPORT.md` 最终全量结果） |
| 管理员可加载 12 个一级模块路由（含 `/system` 管理员总览） | `p2Routing.test.tsx` `it.each` 12 项 | PASS |
| 非管理员不能访问管理员页面（`/system/users`），菜单不含管理员项，不请求 admin 接口 | `p2Routing.test.tsx` | PASS |
| 非管理员访问普通受保护页（`/ai-overview`）不请求 `/admin/*` | `p2Routing.test.tsx` | PASS |
| 旧 `/access-control` 非管理员仍被拒绝 | `p2Routing.test.tsx` | PASS |
| 管理员页均有权限声明、公开页仅 `/login`、管理员导航与页面一一对应 | `p2Architecture.test.tsx` + 审计脚本检查 11 | PASS |
| 所有页面能力权限枚举合法，`PLANNED`/`INTERFACE_ONLY` 页面无可用写操作 | `p2Architecture.test.tsx` + 审计检查 8/9/10 | PASS |
| 后端等保护目录 diff 为空（未修改 RBAC/Authz） | 审计检查 13：`protected_dirs_diff_vs_head=[]` | PASS |
| 主数据库 SHA-256 不变（无权限数据/成员数据变更） | 审计检查 16 | PASS |

> 统计：页面权限分布 159 authenticated / 10 admin / 1 public；审计 18/18 PASS；自动化权限拒绝场景全部通过（详细通过数见 `LOCAL_AI_P2_TEST_REPORT.md`）。

---

## 5. 残余风险与说明

1. **前端菜单隐藏/路由拦截不是安全边界**：真正的授权仍由后端 RBAC/AuthzContext、项目授权、审批与工具策略强制；P2 未放宽或绕过任何后端检查。若后端某接口未做管理员校验，前端拦截无法替代，应作为后端缺陷另案修复（不在 P2 改后端范围）。
2. **`/system/settings` 为 authenticated 且 `allowOperations=false`**：该页保留旧 `SettingsPage`，仅 GET `/health`，不存在配置写入；旧 `/settings` 重定向不丢失原 query/hash。
3. **项目成员当前数据库 0 行**（P1 已知事实）：非项目成员看不到项目数据属既有后端预期；P2 未写入/预置成员数据，管理界面通过既有接口真实配置。
4. **凭据页面**：`CredentialsPage` 仅调用 `GET /api/v1/credentials` 与只读 availability；页面只显示脱敏状态，不输出完整 `secret_ref` 或密钥（`p2Pages.test.tsx` 验证），不修改凭据/不轮换密钥。

（完）