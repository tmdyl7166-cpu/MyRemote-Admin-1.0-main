# LOCAL_AI P3 权限与项目隔离验证（Permission Validation）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-07）
- 日期：2026-12-26（UTC+8）
- 实现：`backend/core/rbac_catalog.py`、`backend/alembic/versions/0036_local_ai_models.py`、`backend/domains/models/service.py`、`backend/api/v1/models.py`、`backend/main.py`
- 验证：`backend/tests/test_local_ai_p3_models_api.py`（`test_models_endpoints_require_authentication`、`test_rbac_and_project_isolation_for_models_and_instances` 等）+ 既有 RBAC 回归测试
- 状态：`IMPLEMENTED` + `LOGIC_VERIFIED`（pytest，临时库 + 真实 FastAPI TestClient）

---

## 1. RBAC 权限码与角色矩阵（复用既有 RBAC，不建第二套）

- 权限码总数：**54**（P2 时 51 + P3 新增 3）；角色权限条数：**112**（P2 时 105 + 7 条映射）。
- 新增权限码（`PERMISSIONS` + `0036` 幂等种子）：

| 权限码 | 名称 | 说明 |
|---|---|---|
| `model.read` | 模型读取 | 查看自己有权访问的模型制品、版本、实例、能力与测试记录 |
| `model.manage` | 模型管理 | 扫描模型存储目录、登记/更新/注销模型与文件校验（平台级管理操作） |
| `model.execute` | 模型执行 | 在已授权项目内创建模型实例、加载/停止实例与发起真实推理测试 |

- 角色映射（`ROLE_PERMISSIONS` 与 0036 迁移一致）：

| 角色 | `model.read` | `model.manage` | `model.execute` |
|---|:---:|:---:|:---:|
| `superadmin` | ✓ | ✓ | ✓ |
| `redteam` | ✓ | — | ✓ |
| `blueteam` | ✓ | — | — |
| `observer` | ✓ | — | — |

- `WRITE_PERMISSION_CODES` 新增 `model.manage`、`model.execute`（保持既有 observer 只读中间件语义）；`backend/main.py` 的 `RBAC_WRITE_PREFIXES` 追加 `/api/v1/models`，所有写方法（POST/PATCH/DELETE）对 observer 由中间件拒绝 403。

---

## 2. 服务层授权规则（`backend/domains/models/service.py`）

| 对象/动作 | 规则 | 失败语义（实测） |
|---|---|---|
| 认证 | 全部 23 个端点 `Depends(get_current_user)`；未登录/无效 JWT | 401 |
| 模型列表/详情/版本/能力/总览/运行时状态 | `ctx.require("model.read", None)` + 可见性过滤：GLOBAL 模型（`project_id IS NULL`）所有具 `model.read` 用户可见；项目私有模型仅 `project_id` 项目成员可见 | 无权限 403；跨项目不可见/详情/版本 → **404** |
| 扫描 `scan_models` | `ctx.require("model.manage", None)` | redteam/blueteam/observer → 403 |
| 登记 `register_model` | `project_ref` 为空 → 仅全局管理员（`is_admin`）可登记 GLOBAL 模型；带 `project_ref` → `ctx.ensure_project(project_ref, "model.manage")` 后 `ctx.require("model.manage", project_id)`（项目内管理） | 非管理员登记 GLOBAL → 403；redteam 在项目上下文登记 → 404（无项目权限统一 404）；observer → 403 |
| 更新/注销 `update_model`/`delete_model` | `require_artifact_manage(ctx, artifact)`：GLOBAL 模型仅全局管理员可管理；项目模型需 `model.manage` + 项目成员；无 `model.manage` → 403；跨项目 → 404 | redteam 修改 GLOBAL → 403；修改项目 A 模型 → 404；observer → 403 |
| 创建实例 `create_instance` | `_resolve_execution_project_id(ctx, artifact, project_ref)`：<br>• 项目私有模型：实例固定归属模型项目；非成员不能通过（404）；请求 `project_ref` 若指定必须匹配否则 403/404；<br>• GLOBAL 模型：非管理员**必须**指定 `project_ref`（缺失 → 403，要求已授权项目上下文），并在该项目上下文检查 `model.execute`；跨项目未授权 → 404；<br>• 全局管理员可不指定 `project_ref` 创建 GLOBAL 上下文实例（`project_id=None`，仅管理员可见/可操作） | 无 `model.execute`（如 blueteam）→ 路由级 404；observer → 403；未指定项目执行 GLOBAL → 403；跨项目 → 404 |
| 实例读取/状态/列表 | `_require_instance_read`：`ctx.require("model.read", instance.project_id)`；可见实例：管理员全部；非管理员仅 `instance.project_id ∈ 自身项目成员集合`（GLOBAL 上下文实例 `project_id=None` 对非管理员不可见） | 非成员实例详情/加载 → 404 |
| 加载/停止/健康核实 | `_require_instance_execute`：`ctx.require("model.execute", instance.project_id)` | 无执行权限 403/中间件；跨项目 404 |
| 测试记录读取/创建 | `_require_test_run_read` 按 `run.project_id` 校验 `model.read`；创建按实例可见性 + `model.execute` 校验；项目私有模型测试固定项目上下文；GLOBAL 模型按实例 `project_id` 上下文 | 跨项目 404；无执行权限拒绝 |
| 运行时/能力/版本/全局列表 | 需 `model.read`；按模型可见性过滤 | 未登录 401；无权限 403 |

**响应脱敏断言**（测试实测）：实例列表响应文本不含 `process_identity`，不含测试存储根的绝对路径字符串；运行时状态只返回 `executable_name`/`configured`/`version` 等布尔/名称字段。

---

## 3. 实测验证结果（临时库 + TestClient）

测试文件：`backend/tests/test_local_ai_p3_models_api.py`（11 个测试函数；最近结果 **11 passed**）：

| 用例 | 覆盖 |
|---|---|
| `test_models_endpoints_require_authentication` | 未认证访问受保护模型端点被拒绝（401） |
| `test_model_admin_register_scan_detail_patch_delete_and_audit` | 管理员登记/扫描/详情/PATCH/注销 + 审计动作/字段；注销不删文件、提示文件未删除 |
| `test_model_register_security_validation` | 登记参数安全校验（路径穿越/绝对路径/非法格式/哈希不一致/重复冲突等真实错误） |
| `test_rbac_and_project_isolation_for_models_and_instances` | 上述全部可见性/权限/项目隔离/observer 只读/无 `process_identity` 与绝对路径断言：observer 仅见 GLOBAL+本项目；跨项目详情 404；observer POST scan/register/instances、PATCH、DELETE 均 403；redteam 无 `model.manage`（scan 403、项目私有管理 404）；GLOBAL 模型无项目上下文执行 403、跨项目 404、本项目上下文 201 且 `project_ref=project_a`；项目私有模型跨项目 404；管理员 GLOBAL 上下文实例对非管理员 404；blueteam 无 `model.execute` 创建实例被拒绝但可读；响应无 `process_identity`/绝对路径 |
| `test_instance_lifecycle_load_health_stop_and_failures` | 创建/加载/健康/停止/失败分支与统一状态派生（使用测试注入 `MockRuntimeAdapter`） |
| `test_instance_load_detects_tampered_model_file` | 登记后篡改文件 → 加载失败并标记版本/制品不可用 |
| `test_test_runs_success_failure_capabilities_and_isolation` | 测试成功/失败、能力核验 `verified=True + verification_ref`、项目隔离、prompt 不落库/不返回审计 |
| `test_startup_reconcile_and_instance_identity_safety` | 启动恢复/身份不匹配置 FAILED 且不杀进程 |
| `test_overview_runtime_status_and_redaction` | 总览/运行时状态真实值、`NOT_CONFIGURED`/`RUNTIME_NOT_TESTED`、脱敏（无绝对路径/无 process_identity） |
| `test_delete_model_blocked_by_instances_and_active_state` | 有关联/活跃实例注销被阻止（409） |
| `test_unused_default_real_runtime_adapter_is_not_mocked_in_production` | 生产默认适配器是正式 `LlamaCppRuntimeAdapter`，不是 Mock |

### 3.1 既有 RBAC 回归（已更新断言并定向通过）

0036 使当前 head 权限/角色权限计数从 51/105 → 54/112。仅更新“当前 head 计数”断言，不改权限行为与历史迁移步骤断言：

| 文件 | 更新内容 |
|---|---|
| `backend/tests/test_authz_rbac_isolation.py` | 当前 head 权限 54 / 角色权限 112；observer 权限计数 17（原 16 + `model.read`）等当前态断言 |
| `backend/tests/test_execution_nodes.py` | 权限计数 51 → 54 |
| `backend/tests/test_task_queue.py` | 当前 head 54 / 112 |
| `backend/tests/test_project_scope_extensions.py` | re-upgrade 到 head 后 54/112；保留 0024 downgrade 历史断言 44/88 不变 |

> 完整回归结果（含旧 RBAC/项目隔离/任务队列/执行节点/工作流/工具等全部旧测试）见 `LOCAL_AI_P3_TEST_REPORT.md` 与 `local_ai_p3_verification.json`。

---

## 4. 前端权限表现（P3A-08，Vitest 验证）

- `ModelsShared.tsx` 的 `useModelViewer()`：`canManage = isAdminUser(user)`；`readOnlyRole = user.role === 'observer' && !canManage`。
- 观察者（observer）：
  - `/models/library`：不显示「登记模型」「注销」；
  - `/models/files`：不显示「手动登记」「扫描受控存储目录」，页面不发起任何写请求（`p3Models.test.tsx` 断言）；
  - `/models/instances`：不显示创建实例/加载/停止/健康核实，仅可「刷新状态」（只读 `GET /instances/{ref}/status`）；`p3Models.test.tsx` 断言按钮不存在或禁用且无写请求；
  - `/models/test-runs`：不显示发起测试表单，提示观察者只读。
- 无 `model.read` 权限（模拟后端 403）：页面显示真实 403 错误文本，不显示空列表冒充成功（`p3Models.test.tsx` 断言）。
- 注意：这些是前端组件层对权限的**展示控制**；真正授权强制在后端（上文 pytest 已覆验证）。

---

## 5. 未验证项

- 真实浏览器 + 真实后端 + 真实数据库账号的端到端权限验收未在 Windows 阶段执行（前端为 mock API 测试）；真实部署后用真实角色账号复测步骤见 `LOCAL_AI_P3_TEST_REPORT.md`。
- 主库 `project_memberships` 当前 0 行（P1 基线）；项目隔离由测试工厂在临时库创建真实成员关系验证，未修改主库数据。

（完）