"""LOCAL_AI P0 能力盘点 / 新旧模块映射 / 缺口清单（带证据校验的机器可读产物）。

读取 local_ai_p0_audit.py 生成的 evidence，校验每条盘点引用的文件、接口路径、表名确实存在，
再输出：
  docs/status/evidence/local_ai_p0_module_inventory.json
  docs/status/evidence/local_ai_p0_migration_matrix.json
  docs/status/evidence/local_ai_p0_gap_list.json

状态枚举（任务书）：
  REAL_IMPLEMENTED / INTERFACE_ONLY / PARTIAL / MOCK / UNUSED / BROKEN / NOT_EXIST
新旧映射枚举（任务书）：
  KEEP / EXTEND / MIGRATE / MERGE / RETIRE / ISOLATE
  （对当前不存在、需要从零建设的新领域模块用 NEW 标记，不计入旧模块映射统计。）

用法：
  $env:PYTHONPATH="."; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\local_ai_p0_assessment.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "docs" / "status" / "evidence"


def load(name: str) -> dict:
    return json.loads((E / name).read_text(encoding="utf-8"))


backend = load("local_ai_p0_backend_inventory.json")
frontend = load("local_ai_p0_frontend_inventory.json")
database = load("local_ai_p0_database_inventory.json")
hygiene = load("local_ai_p0_repo_hygiene.json")

route_paths = {r["path"] for r in backend["routes"]}
table_names = set(database["actual_tables"])
table_counts = database["table_counts"]

STATUS_ENUM = [
    "REAL_IMPLEMENTED", "INTERFACE_ONLY", "PARTIAL", "MOCK", "UNUSED", "BROKEN", "NOT_EXIST",
]
ACTION_ENUM = ["KEEP", "EXTEND", "MIGRATE", "MERGE", "RETIRE", "ISOLATE"]

# ---------------------------------------------------------------------------
# 能力盘点（按任务书要求逐项 + 当前仓库实际存在的支撑模块）
# 每条 evidence: files / api / tables / tests 都会被真实校验。
# ---------------------------------------------------------------------------
MODULES = [
    {
        "key": "auth_rbac_project_scope",
        "name": "用户认证 / RBAC / 项目成员与隔离",
        "category": "管理底座",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 用户、Agent 身份、项目隔离与权限判定底座",
        "summary": "JWT 登录、角色-权限码、项目成员关系、AuthzContext.require 与写闸门均已落地并有 403/隔离测试；当前 5 用户 / 4 角色 / 51 权限码 / 105 授权行，project_memberships 为 0 行（尚未初始化项目成员）。",
        "evidence": {
            "files": [
                "backend/core/authz.py", "backend/core/rbac_catalog.py", "backend/core/security.py",
                "backend/api/v1/auth.py", "backend/api/v1/admin.py",
                "backend/tests/test_authz_rbac_isolation.py", "backend/tests/test_authz_runner.py",
            ],
            "api": ["/api/v1/auth/login", "/api/v1/auth/me", "/api/v1/admin/permissions", "/api/v1/admin/users", "/api/v1/admin/roles", "/api/v1/admin/members"],
            "tables": ["users", "roles", "permissions", "role_permissions", "user_roles", "project_memberships"],
            "tests": ["backend/tests/test_authz_rbac_isolation.py"],
        },
        "gap_to_target": "缺少 Agent/模型身份的权限主体与能力级授权；project_memberships 0 行需初始化策略。",
    },
    {
        "key": "project_management",
        "name": "项目管理与项目范围授权",
        "category": "管理底座",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 多项目统一调度与隔离",
        "summary": "项目 CRUD、项目授权/撤销、项目作用域筛选已落地；旧域仍使用 test_campaigns 表承载项目，共 9 行。",
        "evidence": {
            "files": ["backend/api/v1/projects.py", "backend/core/authz.py", "frontend/src/pages/ProjectsPage.tsx", "backend/tests/test_project_scope_extensions.py"],
            "api": ["/api/v1/projects", "/api/v1/projects/{project_id}/authorization", "/api/v1/admin/project-scope/unassigned"],
            "tables": ["test_campaigns", "test_environments", "environment_targets"],
            "tests": ["backend/tests/test_project_scope_extensions.py"],
        },
        "gap_to_target": "领域命名仍是 test_campaigns；新 AI 项目/工作区模型需映射，不能把 AI 任务塞进旧测试任务表。",
    },
    {
        "key": "project_profile_scan",
        "name": "项目扫描 / 项目画像 / 源码静态识别（PI-001）",
        "category": "AI 项目理解基础",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 项目理解、代码库索引与开发工作台输入",
        "summary": "只读 Git/目录扫描、12 类技术栈识别、依赖/入口/模块/风险静态扫描与证据留存已实现；无 LLM、无向量索引、无语义代码检索。主库 project_profiles / project_source_scans 目前 0 行。",
        "evidence": {
            "files": ["backend/services/project_profile/scanner.py", "backend/services/project_profile/profile.py", "backend/services/project_profile/detectors.py", "backend/services/project_profile/git_reader.py", "backend/api/v1/projects.py"],
            "api": ["/api/v1/projects/{project_id}/profile", "/api/v1/projects/{project_id}/source-scans"],
            "tables": ["project_profiles", "project_source_scans"],
            "tests": ["backend/tests/test_project_profile.py"],
        },
        "gap_to_target": "缺少代码分块、Embedding、向量索引与模型侧代码理解。",
    },
    {
        "key": "developer_center",
        "name": "Developer Center（API 注册 / 调用观测 / 审计）",
        "category": "观测与总览",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 系统运行总览与统一可观测性入口",
        "summary": "FastAPI 路由快照、api_calls 观测、audit_log、模块统计与 403 守卫均已实现；主库 api_endpoints 185 行、api_calls 2765 行、audit_log 13 行。当前 api_endpoints 快照落后于实时代码（244 操作），下次真实启动会重扫对齐。",
        "evidence": {
            "files": ["backend/developer_center/registry/api_registry.py", "backend/developer_center/monitoring/call_log.py", "backend/developer_center/security/audit.py", "backend/api/v1/developer_center.py", "frontend/src/pages/DeveloperCenterPage.tsx"],
            "api": ["/api/v1/developer-center/overview", "/api/v1/developer-center/calls", "/api/v1/developer-center/audit", "/api/v1/developer-center/endpoints", "/api/v1/developer-center/modules"],
            "tables": ["api_endpoints", "api_calls", "audit_log"],
            "tests": ["backend/tests/test_developer_center.py"],
        },
        "gap_to_target": "只覆盖 HTTP 调用级观测；缺模型请求/Agent 步骤/DAG 节点统一 trace_id 关联。",
    },
    {
        "key": "tool_registry",
        "name": "工具注册中心（Tool Registry）",
        "category": "工具与能力",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 工具与执行器中心",
        "summary": "attack_tools 台账 39 行（lifecycle_state: INSTALLED 4 / READY 1 / REGISTERED 34）；工具台账、分组、探测与导入审查接口真实存在。",
        "evidence": {
            "files": ["backend/api/v1/tools.py", "backend/api/v1/attack_tools.py", "backend/api/v1/tool_intake.py", "frontend/src/pages/ToolRegistryPage.tsx"],
            "api": ["/api/v1/tools", "/api/v1/tools/lifecycle", "/api/v1/tools/imports", "/api/v1/attack-tools"],
            "tables": ["attack_tools", "test_tools", "tool_imports"],
            "tests": ["backend/tests/test_tool_lifecycle.py"],
        },
        "gap_to_target": "缺少统一工具参数 Schema 版本、依赖声明、能力档案绑定（模型/Agent/知识库）与 AI 调用策略。",
    },
    {
        "key": "tool_lifecycle",
        "name": "工具生命周期（15 态状态机 + 健康检查）",
        "category": "工具与能力",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "工具安装、检测、启用与健康管理",
        "summary": "15 态状态机、仅 READY 可执行、非法迁移写账本、健康检查与历史均实现；主库 tool_state_events / tool_health_checks 目前 0 行。",
        "evidence": {
            "files": ["backend/services/tool_state.py", "backend/services/tool_lifecycle.py", "backend/services/tool_health.py", "frontend/src/pages/ToolLifecyclePage.tsx"],
            "api": ["/api/v1/tools/state-machine", "/api/v1/tools/{tool_key}/state", "/api/v1/tools/health-checks"],
            "tables": ["tool_state_events", "tool_health_checks"],
            "tests": ["backend/tests/test_tool_state_and_runs.py", "backend/tests/test_tool_health.py"],
        },
        "gap_to_target": "状态机可复用；需增加 AI 工具调用权限策略与依赖安装管理。",
    },
    {
        "key": "tool_adapters",
        "name": "工具适配器（HTTP / DNS / TLS / 本机审计 / 外部 CLI）",
        "category": "工具与能力",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "专业工具执行接口与内容分析能力",
        "summary": "注册 9 个适配器：http_probe / dns_probe / tls_probe / host_audit / proc_probe（内置 Python）+ nmap / zap / syft / grype（外部 CLI/服务）。外部二进制存在性由生命周期探测如实反映。",
        "evidence": {
            "files": ["backend/services/tool_adapters/__init__.py", "backend/services/tool_adapters/http_probe.py", "backend/services/tool_adapters/dns_probe.py", "backend/services/tool_adapters/tls_probe.py", "backend/services/tool_adapters/host_audit.py"],
            "api": ["/api/v1/tools/runs"],
            "tables": ["tool_execution_runs"],
            "tests": ["backend/tests/test_tool_state_and_runs.py"],
        },
        "gap_to_target": "面向研究工具；AI 开发所需的代码解析、静态分析、测试执行器、浏览器执行器尚未纳入适配器体系。",
    },
    {
        "key": "tool_execution_control",
        "name": "统一工具执行引擎 + 执行控制（预算/进程/取消/超时）",
        "category": "执行与监控",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "Worker 执行、结果验证、证据与回滚底座",
        "summary": "统一 tool_run 引擎（预检→执行→契约校验→证据双 SHA-256→终态）与 0035 执行控制（三级预算、受监督进程台账、取消/超时/恢复）已落地；主库 tool_execution_runs 7、execution_budgets 18、execution_control_events 64、execution_processes 7。",
        "evidence": {
            "files": ["backend/services/tool_run.py", "backend/services/execution_control.py", "backend/services/process_control.py", "backend/api/v1/executions.py"],
            "api": ["/api/v1/tools/runs", "/api/v1/tools/runs/{run_ref}", "/api/v1/executions/cancel", "/api/v1/executions/budgets", "/api/v1/executions/processes"],
            "tables": ["tool_execution_runs", "execution_budgets", "execution_budget_usage", "execution_processes", "execution_cancel_requests", "execution_control_events"],
            "tests": ["backend/tests/test_execution_control.py", "backend/tests/test_tool_state_and_runs.py"],
        },
        "gap_to_target": "尚未接模型调用预算/Token 限额与代码修改回滚事务。",
    },
    {
        "key": "task_queue_workers",
        "name": "任务队列 / Worker / 执行节点 / 外部 worker-agent",
        "category": "执行与监控",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI Agent Worker、模型任务 Worker、知识库处理 Worker 的统一调度底座",
        "summary": "持久化队列（CAS 领取、租约、代次栅栏、能力匹配、死信、取消/重试）、Worker 令牌协议、执行节点台账与独立 worker-agent 部署包已实现；主库 task_queue / workers / execution_nodes 当前均 0 行（无预置假 Worker）。",
        "evidence": {
            "files": ["backend/services/task_queue.py", "backend/services/worker_runtime.py", "backend/api/v1/task_queue.py", "backend/api/v1/execution_nodes.py", "worker-agent/worker_agent/main.py"],
            "api": ["/api/v1/task-queue/jobs", "/api/v1/workers", "/api/v1/workers/{worker_ref}/jobs/claim", "/api/v1/execution-nodes"],
            "tables": ["task_queue", "workers", "worker_events", "execution_nodes", "execution_node_events"],
            "tests": ["backend/tests/test_task_queue.py", "backend/tests/test_task_queue_dispatch.py", "backend/tests/test_execution_nodes.py"],
        },
        "gap_to_target": "队列任务类型目前绑定旧任务域；需扩展 AI 任务/模型推理/知识库任务类型与超时租约策略。",
    },
    {
        "key": "workflow_engine",
        "name": "DAG 工作流引擎（Workflow Engine）",
        "category": "编排核心",
        "status": "PARTIAL",
        "action": "EXTEND",
        "new_platform_role": "DAG 编排与执行监控核心（在现有引擎上扩展，不另建）",
        "summary": "真实具备图结构校验/拓扑排序与环路检测、版本冻结与发布、tool 节点复用 tool_run、approval 挂起/恢复、运行/节点状态与事件、幂等、取消/超时；实测节点类型仅 start/tool/approval/end；缺条件分支、并行扇出、循环、子工作流、Agent 动态规划、节点重试策略、局部重跑与结果对比。主库 workflow_definitions 6 / workflow_versions 6 / workflow_runs 5 / workflow_node_runs 16 / workflow_events 36。",
        "evidence": {
            "files": ["backend/services/workflow_engine.py", "backend/api/v1/workflows.py", "frontend/src/services/workflowEngine.ts", "frontend/src/pages/RangeWorkflowsPage.tsx"],
            "api": ["/api/v1/workflows", "/api/v1/workflows/node-types", "/api/v1/workflows/{workflow_ref}/versions", "/api/v1/workflows/{workflow_ref}/versions/{version_no}/freeze", "/api/v1/workflows/{workflow_ref}/runs", "/api/v1/workflows/runs/{run_ref}/cancel"],
            "tables": ["workflow_definitions", "workflow_versions", "workflow_runs", "workflow_node_runs", "workflow_approvals", "workflow_events"],
            "tests": ["backend/tests/test_workflow_engine.py"],
        },
        "gap_to_target": "条件/并行/循环/子工作流/动态规划/节点级重试/局部重跑/结果对比未实现（P6）。",
    },
    {
        "key": "approvals_policy",
        "name": "审批流程 / 策略引擎 / 攻防模式",
        "category": "安全与治理",
        "status": "REAL_IMPLEMENTED",
        "action": "KEEP",
        "new_platform_role": "AI 写操作确认、审批挂起与安全闸门",
        "summary": "策略评估、任务审批、工作流审批、攻防模式与平台限制（维护只读）均已落地并有多组测试；主库 task_approvals 4、policy_evaluations 14、operation_mode_configs 1。",
        "evidence": {
            "files": ["backend/services/policy_engine.py", "backend/services/operation_modes.py", "backend/services/platform_limits.py", "backend/platform/approval_policy.py", "backend/api/v1/operation_modes.py"],
            "api": ["/api/v1/tasks/{task_ref}/approve", "/api/v1/workflows/runs/{run_ref}/approvals/{approval_ref}", "/api/v1/operation-modes", "/api/v1/admin/limits"],
            "tables": ["task_approvals", "workflow_approvals", "policy_evaluations", "operation_mode_configs", "mode_policy_versions", "operation_mode_history", "platform_limits"],
            "tests": ["backend/tests/test_policy_engine.py", "backend/tests/test_operation_modes.py"],
        },
        "gap_to_target": "需为 AI 代码修改/工具调用增加“计划→Diff→确认→备份→应用→测试→回滚”审批链。",
    },
    {
        "key": "findings",
        "name": "统一发现项（Findings / FindingEvents）",
        "category": "结果与质量",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 研究结果、缺陷与质量评估记录",
        "summary": "发现项模型、服务、处置/事件接口与测试已落地；主库 findings / finding_events 目前 0 行。",
        "evidence": {
            "files": ["backend/services/findings.py", "backend/api/v1/findings.py", "frontend/src/pages/FindingsPage.tsx"],
            "api": ["/api/v1/findings", "/api/v1/findings/{finding_ref}/events"],
            "tables": ["findings", "finding_events"],
            "tests": ["backend/tests/test_findings.py"],
        },
        "gap_to_target": "需关联到 AI 能力档案、DAG 运行与模型/工具证据链。",
    },
    {
        "key": "reports",
        "name": "报告中心",
        "category": "结果与质量",
        "status": "REAL_IMPLEMENTED",
        "action": "EXTEND",
        "new_platform_role": "AI 评估报告与任务成果输出",
        "summary": "报告生成、完整性自检、Markdown/HTML 下载已实现；主库 reports 1 行。",
        "evidence": {
            "files": ["backend/services/reports.py", "backend/api/v1/reports.py", "frontend/src/pages/ReportsPage.tsx"],
            "api": ["/api/v1/reports", "/api/v1/reports/{report_ref}/download"],
            "tables": ["reports"],
            "tests": ["backend/tests/test_reports.py"],
        },
        "gap_to_target": "模板仍面向攻防测试报告，需增加模型/Agent/DAG 评估报告模板。",
    },
    {
        "key": "evidence",
        "name": "证据中心与哈希校验",
        "category": "结果与质量",
        "status": "REAL_IMPLEMENTED",
        "action": "KEEP",
        "new_platform_role": "AI 执行证据、产物与可追溯记录",
        "summary": "证据落盘、双 SHA-256、完整性验证与下载接口存在；主库 evidence_records 4 行；另有 0 行且无 ORM 模型的 network_evidence 表（见缺口）。",
        "evidence": {
            "files": ["backend/services/evidence_service.py", "backend/api/v1/evidence.py", "backend/api/v1/evidence.py"],
            "api": ["/api/v1/evidence", "/api/v1/evidence/{evidence_ref}/verify", "/api/v1/evidence/{evidence_ref}/download"],
            "tables": ["evidence_records"],
            "tests": ["backend/tests/test_evidence_service.py"],
        },
        "gap_to_target": "证据模型需增加模型请求/响应、工具调用摘要、DAG 节点输出类型。",
    },
    {
        "key": "capability_catalog",
        "name": "现有能力目录与统一调用（攻方能力）",
        "category": "工具与能力",
        "status": "PARTIAL",
        "action": "MIGRATE",
        "new_platform_role": "迁移为统一 AI 能力档案注册中心（模型+Agent+工具+知识库+工作流）",
        "summary": "capability_catalog 17 行（available 10 / planned 7），具备目录/调用接口；字段面向攻防能力（kind/runner_key/risk），无依赖模型、工具、知识库、输入输出 Schema 版本、验证结果、最近调用、性能指标、能力版本等 AI 能力档案字段；invoke 仅 web_security_runner 可直连，其余走任务链路。",
        "evidence": {
            "files": ["backend/services/capabilities.py", "backend/api/v1/capabilities.py", "backend/db/models.py"],
            "api": ["/api/v1/capabilities", "/api/v1/capabilities/inventory", "/api/v1/capabilities/{capability_key}/invoke"],
            "tables": ["capability_catalog"],
            "tests": ["backend/tests/test_capability_registry.py"],
        },
        "gap_to_target": "P7 需新增统一能力档案模型（含模型/工具/知识库依赖、Schema、状态、验证结果、最近调用、性能、版本），旧表作为攻防能力来源迁移。",
    },
    {
        "key": "crawler",
        "name": "爬虫与网页研究",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（爬虫与网页研究）",
        "summary": "爬取、提取、请求策略、robots 策略、运行记录与解读已实现并测试；主库 crawl_runs 6 行。",
        "evidence": {
            "files": ["backend/services/crawler/engine.py", "backend/services/crawler/fetch.py", "backend/services/crawler/policy.py", "backend/api/v1/crawler.py", "frontend/src/pages/CrawlerPage.tsx"],
            "api": ["/api/v1/crawler/runs", "/api/v1/crawler/preview"],
            "tables": ["crawl_runs"],
            "tests": ["backend/tests/test_crawler.py"],
        },
        "gap_to_target": "保留为专业研究能力；接入新导航“专业研究能力”，数据继续独立项目隔离。",
    },
    {
        "key": "content_match",
        "name": "内容匹配（图片/名称相似）",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（内容分析）",
        "summary": "内容匹配任务与命中记录已实现；主库 content_jobs 3 / content_matches 10。",
        "evidence": {
            "files": ["backend/services/content_match.py", "backend/api/v1/content_match.py", "frontend/src/pages/ContentMatchPage.tsx"],
            "api": ["/api/v1/content/jobs", "/api/v1/content/modes"],
            "tables": ["content_jobs", "content_matches"],
            "tests": ["backend/tests/test_egress_and_content_match.py"],
        },
        "gap_to_target": "作为内容理解类研究能力包保留，不占主产品首页。",
    },
    {
        "key": "target_analysis",
        "name": "目标分析与执行方案（规则驱动）",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（目标分析），规则能力可被 AI 工具封装调用",
        "summary": "自然语言输入→规则生成方案→执行可执行步骤→自然语言解读已实现；主库 analysis_runs 15 行；非 LLM 代码分析。",
        "evidence": {
            "files": ["backend/services/plan_analysis.py", "backend/services/interpret.py", "backend/api/v1/analysis.py", "frontend/src/pages/TargetAnalysisPage.tsx"],
            "api": ["/api/v1/analysis/plans", "/api/v1/analysis/runs"],
            "tables": ["analysis_runs"],
            "tests": ["backend/tests/test_attack_tools_and_plans.py"],
        },
        "gap_to_target": "不能冒充 AI 代码分析；P7 后作为工具/能力接入。",
    },
    {
        "key": "redteam_device_lab",
        "name": "红方设备测试中心（同意优先）",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（红蓝对抗与防御验证）",
        "summary": "设备登记、显式授权、合成样本任务、事件与证据链已实现；主库 lab_devices 1 / lab_consents 2 / lab_tasks 2 / lab_events 11。",
        "evidence": {
            "files": ["backend/api/v1/redteam.py", "backend/redteam/device_manager/registration.py", "frontend/src/pages/RedteamDevicesPage.tsx"],
            "api": ["/api/v1/redteam/devices", "/api/v1/redteam/devices/{ref}/consents", "/api/v1/redteam/devices/{ref}/heartbeat"],
            "tables": ["lab_devices", "lab_consents", "lab_tasks", "lab_events"],
            "tests": ["backend/tests/test_redteam_lab.py"],
        },
        "gap_to_target": "保留为专业能力包，不再作为主导航与首页主体。",
    },
    {
        "key": "redteam_info_capability",
        "name": "红方信息获取能力目录与记录",
        "category": "专业研究能力",
        "status": "PARTIAL",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（信息面目录）",
        "summary": "12 类信息能力目录与记录结构已实现；主库 info_capability_records 0 行（无采集记录）；接口与页面存在。",
        "evidence": {
            "files": ["backend/redteam/info_capability.py", "backend/api/v1/redteam_info.py", "frontend/src/pages/RedteamInfoCapabilityPage.tsx"],
            "api": ["/api/v1/redteam/info/capabilities", "/api/v1/redteam/info/records"],
            "tables": ["info_capability_records"],
        },
        "gap_to_target": "无自动采集器，且平台/软件档案多数未构建；保持如实展示，不虚构。",
    },
    {
        "key": "redteam_activity_ledger",
        "name": "红方活动台账",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（活动审计）",
        "summary": "活动台账服务与接口、测试存在。",
        "evidence": {
            "files": ["backend/redteam/activity_ledger.py", "backend/api/v1/redteam.py", "frontend/src/pages/RedteamActivityLedgerPage.tsx"],
            "api": ["/api/v1/redteam/activity-ledger"],
            "tables": ["lab_events"],
            "tests": ["backend/tests/test_redteam_activity_ledger.py"],
        },
        "gap_to_target": "保留为红方工作台内部台账。",
    },
    {
        "key": "range_registry",
        "name": "远程靶场目标 / 检查 / 授权",
        "category": "专业研究能力",
        "status": "PARTIAL",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（隔离研究靶场）",
        "summary": "靶场目标登记、激活、检查、授权与概览已实现；主库 range_targets 3 / range_checks 2；无完整远程执行闭环。",
        "evidence": {
            "files": ["backend/range/registry.py", "backend/api/v1/range.py", "frontend/src/pages/RangeOverviewPage.tsx"],
            "api": ["/api/v1/range/overview", "/api/v1/range/targets", "/api/v1/range/targets/{target_ref}/check"],
            "tables": ["range_targets", "range_checks"],
            "tests": ["backend/tests/test_range_registry.py"],
        },
        "gap_to_target": "作为研究环境管理保留，不主导产品导航。",
    },
    {
        "key": "carrier_center",
        "name": "测试载体生成中心",
        "category": "专业研究能力",
        "status": "INTERFACE_ONLY",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（仅预览，保留不删）",
        "summary": "前端 4 个预览页面（/app-factory、preview/html、records、sessions）与导航 preview 标记存在，无对应后端表/接口；页面无后端 API 调用。",
        "evidence": {
            "files": ["frontend/src/pages/CarrierCenterPage.tsx", "frontend/src/pages/CarrierRecordsPage.tsx", "frontend/src/pages/CarrierSessionsPage.tsx", "frontend/src/config/carrier.ts"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "如需保留为研究能力需在 P9 评估真实后端；P0 不删不改。",
    },
    {
        "key": "blueteam",
        "name": "蓝方防御工作台",
        "category": "专业研究能力",
        "status": "INTERFACE_ONLY",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（防御验证，当前仅声明）",
        "summary": "蓝方 4 个页面与导航 preview 标记存在；后端无蓝方业务表与专用写接口，页面读取 /platform/catalog 的模块声明并如实显示未接入/未回传。",
        "evidence": {
            "files": ["frontend/src/pages/BlueTeamPage.tsx", "frontend/src/pages/BlueTeamLogsPage.tsx", "frontend/src/pages/BlueTeamAreaPage.tsx", "backend/api/v1/platform.py"],
            "api": ["/api/v1/platform/catalog"],
            "tables": [],
        },
        "gap_to_target": "防御日志采集/规则/告警/事件表均未建；不能宣称已实现。",
    },
    {
        "key": "egress",
        "name": "出口与证书配置",
        "category": "专业研究能力",
        "status": "REAL_IMPLEMENTED",
        "action": "ISOLATE",
        "new_platform_role": "专业研究能力包（网络出口配置）",
        "summary": "出口配置、激活/停用、测试接口已实现；主库 egress_profiles 2 行。",
        "evidence": {
            "files": ["backend/services/egress.py", "backend/api/v1/egress.py", "frontend/src/pages/EgressPage.tsx"],
            "api": ["/api/v1/egress/profiles"],
            "tables": ["egress_profiles"],
            "tests": ["backend/tests/test_egress_and_content_match.py"],
        },
        "gap_to_target": "保留为研究能力的环境配置。",
    },
    {
        "key": "credentials",
        "name": "凭据管理",
        "category": "管理底座",
        "status": "REAL_IMPLEMENTED",
        "action": "KEEP",
        "new_platform_role": "AI Provider 密钥 / 凭据安全引用",
        "summary": "凭据登记、启停、轮换、可用性接口与测试存在；主库 credentials 0 行。",
        "evidence": {
            "files": ["backend/services/credentials.py", "backend/api/v1/credentials.py"],
            "api": ["/api/v1/credentials", "/api/v1/credentials/{cred_ref}/rotate"],
            "tables": ["credentials"],
            "tests": ["backend/tests/test_credentials.py"],
        },
        "gap_to_target": "需加模型 Provider 密钥类型与只引用不回显策略。",
    },
    {
        "key": "development_monitor",
        "name": "development-monitor 独立开发监控子项目",
        "category": "开发辅助",
        "status": "UNUSED",
        "action": "ISOLATE",
        "new_platform_role": "开发期辅助工具（不并入产品运行监控数据）",
        "summary": "独立 FastAPI+WS+SQLite+React 子项目，有自己的测试；主后端/前端未引用它，数据也不进主库。结论：它是开发期辅助工具，不是主产品运行监控模块。",
        "evidence": {
            "files": ["development-monitor/README.md", "development-monitor/server/api/routes.py", "development-monitor/agent/run.py"],
            "api": [],
            "tables": [],
            "tests": ["development-monitor/tests/test_endpoints.py"],
        },
        "gap_to_target": "保持独立；后续只统一事件字段约定，不把两套监控数据混为一谈。",
    },
    {
        "key": "uda_manager",
        "name": "UDA-Manager 外部关联项目",
        "category": "外部项目",
        "status": "UNUSED",
        "action": "ISOLATE",
        "new_platform_role": "外部关联项目（不参与主产品构建）",
        "summary": "UDA-Manager 目录含独立前后端/部署文件，主后端无 import、主前端仅状态页文本提及，无集成代码。",
        "evidence": {
            "files": ["UDA-Manager/README.md", "UDA-Manager/docker-compose.yml"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "不并入主仓库构建；后续如集成需单独立项。",
    },
    {
        "key": "frontend_shell_components",
        "name": "前端外壳（布局 / 路由守卫 / AntD 组件 / HTTP 封装）",
        "category": "前端基础",
        "status": "REAL_IMPLEMENTED",
        "action": "KEEP",
        "new_platform_role": "新 AI 控制台复用外壳与组件库",
        "summary": "AdminLayout、AuthContext、apiRequest 封装、通用组件与 61 个页面文件存在；61 页面中 51 个通过服务层绑定后端（10 个无后端调用，多为占位/预览页）。",
        "evidence": {
            "files": ["frontend/src/layouts/AdminLayout.tsx", "frontend/src/services/http.ts", "frontend/src/contexts/AuthContext.tsx", "frontend/src/components/PageHeader.tsx"],
            "api": ["/api/v1/health"],
            "tables": [],
            "tests": ["frontend/src/test/auth.test.tsx"],
        },
        "gap_to_target": "导航信息架构需整体替换为 11 个 AI 控制中心；旧页面重新归组。",
    },
    {
        "key": "frontend_navigation_ia",
        "name": "前端导航信息架构（红/蓝/工具/靶场/观察方五区）",
        "category": "前端基础",
        "status": "REAL_IMPLEMENTED",
        "action": "MIGRATE",
        "new_platform_role": "迁移为 LOCAL AI CONTROL CENTER 11 区导航",
        "summary": "navigation.tsx 定义 5 个工作区 + 62 个导航项（12 个 preview）；当前默认落地 /control/overview。",
        "evidence": {
            "files": ["frontend/src/config/navigation.tsx", "frontend/src/router/index.tsx", "frontend/src/pages/ControlOverviewPage.tsx"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "需按任务书 01–11 新导航重排，旧红蓝并入 08 专业研究能力。",
    },
    {
        "key": "legacy_test_domain",
        "name": "旧红蓝任务领域模型（test_campaigns / test_tasks / attack_tools 等）",
        "category": "旧领域模型",
        "status": "REAL_IMPLEMENTED",
        "action": "MIGRATE",
        "new_platform_role": "保留给专业研究能力包；AI 新领域另建模型，不塞旧表",
        "summary": "旧域表仍在真实执行链路中被任务/执行器/工具使用：test_campaigns 9、test_tasks 3、task_executions 2、task_steps 8、task_events 29、attack_scenarios 8、test_tools 3、test_environments 9、environment_targets 4、environment_checks 8、policy_evaluations 14、task_approvals 4。",
        "evidence": {
            "files": ["backend/db/models.py", "backend/api/v1/tasks.py", "backend/services/execution_runner.py", "backend/services/executor.py"],
            "api": ["/api/v1/tasks", "/api/v1/tasks/{task_ref}/execute"],
            "tables": ["test_campaigns", "test_tasks", "task_executions", "task_steps", "task_events", "attack_scenarios", "test_tools", "test_environments", "environment_targets"],
            "tests": ["backend/tests/test_task_workflow_api.py"],
        },
        "gap_to_target": "需设计新旧领域映射（AI model/agent/workflow 新表），旧表不承载 AI 新概念。",
    },
    {
        "key": "bare_sql_migrations",
        "name": "仓库根目录 13 个钱包裸 SQL（未纳管 Alembic）",
        "category": "历史遗留",
        "status": "UNUSED",
        "action": "RETIRE",
        "new_platform_role": "候选退役（需用户确认后再处理，P0 不动文件）",
        "summary": "migrations/*.sql 共 13 个 CREATE TABLE 钱包相关表，均不在 Alembic 链、也不存在于当前业务库；迁移脚本未引用。",
        "evidence": {
            "files": ["migrations/001_wallet_test_accounts.sql", "migrations/013_wallet_allowance_snapshots.sql"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "P1/P12 确认是否归档或正式退役；不得在无确认下删除。",
    },
    # ---- 当前不存在、需要新建的 AI 核心模块（action=NEW） ----
    {
        "key": "ai_model_runtime",
        "name": "本地模型中心（llama.cpp / GGUF / 模型加载 / 推理 / Embedding / Reranker）",
        "category": "AI 核心（缺失）",
        "status": "NOT_EXIST",
        "action": "NEW",
        "new_platform_role": "02 本地模型中心 + Model Runtime",
        "summary": "全仓无 llama.cpp/GGUF/embedding/模型加载/推理请求/模型路由代码；backend/api/v1/projects.py 把 ai_inference 标为 NOT_IMPLEMENTED；SettingsPage 仅 disabled 占位。",
        "evidence": {
            "files": ["backend/api/v1/projects.py", "frontend/src/pages/SettingsPage.tsx", "frontend/src/pages/DashboardPage.tsx"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "P3/P4 新建模型仓库、GGUF 管理、llama.cpp 服务管理、加载/卸载、参数与性能记录、Embedding/Reranker。",
    },
    {
        "key": "ai_provider_call_layer",
        "name": "AI Provider 与统一调用层（模型路由 / 请求日志 / 性能）",
        "category": "AI 核心（缺失）",
        "status": "NOT_EXIST",
        "action": "NEW",
        "new_platform_role": "04 Model Provider + 统一调用日志",
        "summary": "无 OpenAI/Anthropic/Ollama 等 Provider、无统一推理调用封装、无模型请求响应记录表。",
        "evidence": {
            "files": ["backend/api/v1/projects.py", "frontend/src/pages/SettingsPage.tsx"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "P4 新建 Provider 抽象、模型路由、统一调用日志与性能指标。",
    },
    {
        "key": "ai_agent_engine",
        "name": "Agent 核心引擎（自然语言理解 / 任务规划 / 工具选择 / 记忆 / 协作）",
        "category": "AI 核心（缺失）",
        "status": "NOT_EXIST",
        "action": "NEW",
        "new_platform_role": "03 Agent 智能体中心 + Orchestrator",
        "summary": "无 Agent 模型/表/服务/API/页面；无规划器、记忆、工具选择与多 Agent 调度。",
        "evidence": {
            "files": ["backend/api/v1/projects.py", "frontend/src/pages/SettingsPage.tsx"],
            "api": [],
            "tables": [],
        },
        "gap_to_target": "P5 新建 Agent 定义、能力绑定、运行状态、记忆上下文与 Orchestrator 规划链。",
    },
    {
        "key": "knowledge_base",
        "name": "知识库与向量索引（文档 / 代码 / 项目 / 研究资料 / RAG）",
        "category": "AI 核心（缺失）",
        "status": "NOT_EXIST",
        "action": "NEW",
        "new_platform_role": "06 知识库中心 + Knowledge Engine",
        "summary": "无知识库表、文档分块、Embedding 存储、向量检索或 RAG 代码；仅有静态项目扫描 project_source_scans。",
        "evidence": {
            "files": ["backend/services/project_profile/scanner.py", "backend/api/v1/projects.py"],
            "api": ["/api/v1/projects/{project_id}/source-scans"],
            "tables": ["project_source_scans"],
        },
        "gap_to_target": "P8 新建文档/代码知识库、切分与索引、检索接口、知识版本更新。",
    },
    {
        "key": "ai_dev_workspace",
        "name": "AI 开发工作台（自然语言开发 / 代码生成 / Diff / 测试 / 回滚）",
        "category": "AI 核心（缺失主体）",
        "status": "PARTIAL",
        "action": "EXTEND",
        "new_platform_role": "07 AI 开发工作台",
        "summary": "仅有可复用的基础件：项目静态扫描、工具执行、执行控制/预算、证据、工作流与审批；缺 LLM 代码生成/修改计划、Diff 确认、备份/应用/测试/回滚闭环。",
        "evidence": {
            "files": ["backend/services/project_profile/scanner.py", "backend/services/execution_control.py", "backend/services/workflow_engine.py", "backend/services/evidence_service.py"],
            "api": ["/api/v1/projects/{project_id}/source-scans", "/api/v1/workflows", "/api/v1/evidence"],
            "tables": ["project_source_scans", "workflow_runs", "evidence_records"],
            "tests": ["backend/tests/test_workflow_engine.py", "backend/tests/test_execution_control.py"],
        },
        "gap_to_target": "P2/P7 新建计划→Diff→确认→备份→应用→测试→回滚链路，复用执行控制/审批/证据。",
    },
    {
        "key": "capability_evaluation",
        "name": "能力评估中心（基准 / 成功率 / 退化分析）",
        "category": "AI 核心（缺失）",
        "status": "NOT_EXIST",
        "action": "NEW",
        "new_platform_role": "10 能力评估中心 + Observability & Evaluation",
        "summary": "无基准测试、能力成功率统计、DAG 完成率/工具调用成功率聚合、退化分析接口；仅有零散运行记录表可作数据源。",
        "evidence": {
            "files": ["backend/db/models.py", "backend/api/v1/developer_center.py"],
            "api": ["/api/v1/developer-center/overview", "/api/v1/workflows/runs"],
            "tables": ["workflow_runs", "tool_execution_runs", "api_calls"],
        },
        "gap_to_target": "P10/P11 在统一能力档案与运行事件上增加评估指标、基准与失败案例。",
    },
    {
        "key": "unified_observability",
        "name": "统一事件与链路追踪（跨 API/Worker/工作流/工具/模型）",
        "category": "观测与总览",
        "status": "PARTIAL",
        "action": "EXTEND",
        "new_platform_role": "全平台统一 trace_id、事件模型与执行过程可视化",
        "summary": "存在 api_calls(2765)/audit_log(13)/task_events(29)/workflow_events(36)/execution_control_events(64)/worker_events(0)/tool_state_events(0)/finding_events(0) 多套事件表；correlation_id 仅在 HTTP 观测/审计侧；development-monitor 用独立 SQLite。",
        "evidence": {
            "files": ["backend/developer_center/monitoring/call_log.py", "backend/developer_center/security/audit.py", "backend/services/workflow_engine.py", "backend/services/events.py"],
            "api": ["/api/v1/events", "/api/v1/developer-center/calls", "/api/v1/executions/events"],
            "tables": ["api_calls", "audit_log", "task_events", "workflow_events", "execution_control_events", "worker_events", "tool_state_events"],
        },
        "gap_to_target": "P1/P10 统一事件模型与 trace_id（含模型请求、Agent 步骤、DAG 节点、工具调用）。",
    },
    {
        "key": "local_execution_env",
        "name": "执行与实验环境（本地运行环境 / 隔离测试 / 浏览器自动化）",
        "category": "执行与监控",
        "status": "PARTIAL",
        "action": "EXTEND",
        "new_platform_role": "09 执行与实验环境",
        "summary": "本机 Worker、受监督子进程与取消/超时已落地；ENABLE_ISOLATED_EXECUTION 默认 false，无 Docker/VM 隔离实测，无浏览器自动化执行环境接入。",
        "evidence": {
            "files": ["backend/core/config.py", "backend/services/process_control.py", "backend/services/worker_runtime.py", "backend/services/execution_runner.py"],
            "api": ["/api/v1/executions/processes", "/api/v1/task-queue/jobs"],
            "tables": ["execution_processes", "execution_nodes"],
            "tests": ["backend/tests/test_environment_isolation.py", "backend/tests/test_executor.py"],
        },
        "gap_to_target": "P10 新建/验证沙箱隔离、Python/Node/浏览器环境与结果验证。",
    },
    {
        "key": "win_local_deployment",
        "name": "Windows 本地部署 / 备份 / 升级 / 恢复",
        "category": "部署交付",
        "status": "PARTIAL",
        "action": "EXTEND",
        "new_platform_role": "12 Windows 本地部署交付",
        "summary": "有 Alembic 迁移自动备份与 verify、start_cloud.sh（云容器启动）和 worker-agent Dockerfile；无 Windows 一键安装/启动/诊断/升级/恢复脚本。",
        "evidence": {
            "files": ["scripts/start_cloud.sh", "backend/db/migrate.py", "worker-agent/Dockerfile"],
            "api": [],
            "tables": ["alembic_version"],
            "tests": ["backend/tests/test_migrations.py"],
        },
        "gap_to_target": "P12 增加 Windows 本地安装/启动/诊断/备份/升级/恢复闭环。",
    },
]

# 证据校验
missing: list[str] = []
for m in MODULES:
    ev = m.get("evidence", {})
    for f in ev.get("files", []):
        if not (ROOT / f).exists():
            missing.append(f"{m['key']}:file:{f}")
    for p in ev.get("api", []):
        if p not in route_paths:
            missing.append(f"{m['key']}:api:{p}")
    for t in ev.get("tables", []):
        if t not in table_names:
            missing.append(f"{m['key']}:table:{t}")
    for t in ev.get("tests", []):
        if not (ROOT / t).exists():
            missing.append(f"{m['key']}:test:{t}")
    if m["status"] not in STATUS_ENUM:
        missing.append(f"{m['key']}:status:{m['status']}")
    if m["action"] not in ACTION_ENUM + ["NEW"]:
        missing.append(f"{m['key']}:action:{m['action']}")

if missing:
    print("EVIDENCE VALIDATION FAILED:")
    for x in missing:
        print(" -", x)
    sys.exit(1)

now = datetime.now(timezone.utc).isoformat()
module_inventory = {
    "generated_at": now,
    "task": "TASK-LOCAL-AI-P0-001",
    "status_enum": STATUS_ENUM,
    "action_enum_for_existing": ACTION_ENUM,
    "action_enum_extension": "NEW = 当前不存在、需在 P1-P12 新建的能力（不计入旧模块六类映射统计）",
    "module_count": len(MODULES),
    "status_counts": dict(sorted(Counter(m["status"] for m in MODULES).items())),
    "action_counts": dict(sorted(Counter(m["action"] for m in MODULES).items())),
    "evidence_ref_counts": {
        "files": sum(len(m["evidence"].get("files", [])) for m in MODULES),
        "api": sum(len(m["evidence"].get("api", [])) for m in MODULES),
        "tables": sum(len(m["evidence"].get("tables", [])) for m in MODULES),
        "tests": sum(len(m["evidence"].get("tests", [])) for m in MODULES),
    },
    "validation": {"resolved": True, "missing": []},
    "modules": MODULES,
}
(E / "local_ai_p0_module_inventory.json").write_text(
    json.dumps(module_inventory, ensure_ascii=False, indent=1), encoding="utf-8"
)

# ---------------------------------------------------------------------------
# 新旧模块映射矩阵（仅旧模块六类；NEW 不进入映射统计）
# ---------------------------------------------------------------------------
STAGE_HINT = {
    "auth_rbac_project_scope": "P1/P5",
    "project_management": "P1",
    "project_profile_scan": "P8/P7",
    "developer_center": "P2/P10",
    "tool_registry": "P7",
    "tool_lifecycle": "P7",
    "tool_adapters": "P7/P9",
    "tool_execution_control": "P10",
    "task_queue_workers": "P10",
    "workflow_engine": "P6",
    "approvals_policy": "P5/P7",
    "findings": "P10/P11",
    "reports": "P10/P11",
    "evidence": "P10",
    "capability_catalog": "P7",
    "crawler": "P9",
    "content_match": "P9",
    "target_analysis": "P9",
    "redteam_device_lab": "P9",
    "redteam_info_capability": "P9",
    "redteam_activity_ledger": "P9",
    "range_registry": "P9",
    "carrier_center": "P9",
    "blueteam": "P9",
    "egress": "P9",
    "credentials": "P4/P7",
    "development_monitor": "P10（仅事件字段约定）",
    "uda_manager": "不纳入",
    "frontend_shell_components": "P2",
    "frontend_navigation_ia": "P2",
    "legacy_test_domain": "P1/P5",
    "bare_sql_migrations": "P1/P12",
    "ai_dev_workspace": "P2/P7",
    "unified_observability": "P1/P10",
    "local_execution_env": "P10",
    "win_local_deployment": "P12",
}
TARGET_AREA = {
    "auth_rbac_project_scope": "API Gateway / Auth / RBAC + Agent 权限",
    "project_management": "多项目统一调度与隔离",
    "project_profile_scan": "项目知识库 / AI 开发工作台输入",
    "developer_center": "01 AI 系统总览 + Observability",
    "tool_registry": "05 工具与能力中心",
    "tool_lifecycle": "05 工具与能力中心",
    "tool_adapters": "05 工具与能力中心 / 专业能力执行接口",
    "tool_execution_control": "09 执行与实验环境 + Execution Runtime",
    "task_queue_workers": "09 执行与实验环境 / Worker 基础设施",
    "workflow_engine": "04 DAG 工作流中心（DAG Engine）",
    "approvals_policy": "安全治理与审批（保留）",
    "findings": "10 能力评估中心 / 研究结果",
    "reports": "10 能力评估中心 / 成果输出",
    "evidence": "09/10 证据与可追溯",
    "capability_catalog": "05 工具与能力中心（统一能力档案）",
    "crawler": "08 专业研究能力（能力包）",
    "content_match": "08 专业研究能力（能力包）",
    "target_analysis": "08 专业研究能力（能力包）",
    "redteam_device_lab": "08 专业研究能力（红蓝对抗与防御验证）",
    "redteam_info_capability": "08 专业研究能力",
    "redteam_activity_ledger": "08 专业研究能力",
    "range_registry": "08/09 专业研究能力与环境",
    "carrier_center": "08 专业研究能力（保留预览）",
    "blueteam": "08 专业研究能力（当前仅声明）",
    "egress": "08 专业研究能力（环境配置）",
    "credentials": "11 系统管理中心 / Provider 密钥",
    "development_monitor": "开发辅助工具（非产品运行监控）",
    "uda_manager": "外部项目（不参与主构建）",
    "frontend_shell_components": "前端外壳（复用）",
    "frontend_navigation_ia": "02-11 新导航（替换）",
    "legacy_test_domain": "专业研究能力包旧域模型（AI 新领域另建表）",
    "bare_sql_migrations": "历史遗留（候选退役）",
    "ai_dev_workspace": "07 AI 开发工作台",
    "unified_observability": "01 AI 系统总览 / Observability & Evaluation",
    "local_execution_env": "09 执行与实验环境",
    "win_local_deployment": "12 Windows 本地部署交付",
}

migration_rows = []
for m in MODULES:
    if m["action"] == "NEW":
        continue
    migration_rows.append({
        "module_key": m["key"],
        "name": m["name"],
        "classification": m["action"],
        "target_platform_area": TARGET_AREA.get(m["key"], ""),
        "stage_hint": STAGE_HINT.get(m["key"], ""),
        "basis": m["summary"],
        "gap_to_target": m["gap_to_target"],
        "affected_files": m["evidence"].get("files", []),
        "affected_tables": m["evidence"].get("tables", []),
        "affected_api": m["evidence"].get("api", []),
    })

allowed_map = set(ACTION_ENUM)
bad_rows = [r["module_key"] for r in migration_rows if r["classification"] not in allowed_map]
if bad_rows:
    print("INVALID MIGRATION CLASSIFICATION:", bad_rows)
    sys.exit(1)

migration_matrix = {
    "generated_at": now,
    "task": "TASK-LOCAL-AI-P0-001",
    "classification_enum": ACTION_ENUM,
    "row_count": len(migration_rows),
    "counts": dict(sorted(Counter(r["classification"] for r in migration_rows).items())),
    "unused_categories": sorted(allowed_map - set(r["classification"] for r in migration_rows)),
    "unused_category_note": "本轮无确定 MERGE 项：重复能力（capability_catalog 与 attack_tools/工具生命周期）在 P7 建设统一能力档案时合并评估，不在 P0 直接改表。",
    "rows": migration_rows,
}
(E / "local_ai_p0_migration_matrix.json").write_text(
    json.dumps(migration_matrix, ensure_ascii=False, indent=1), encoding="utf-8"
)

# ---------------------------------------------------------------------------
# 缺口清单（按任务书阶段映射，全部带可复核证据）
# ---------------------------------------------------------------------------
GAPS = [
    {
        "id": "G-01", "severity": "P1", "stage": "P1",
        "title": "产品定义与文档入口仍以红蓝攻防为主体",
        "evidence": ["README.md（项目概述仍为“AI 驱动的安全测试与攻防模拟平台”）", "backend/main.py（FastAPI title=AI Red Team API）", "frontend/src/config/navigation.tsx（五区导航：控制中心/红方/蓝方/工具/靶场）"],
        "impact": "新平台定位、导航与权限模型无法统一；P1 必须先重写 README / 架构文档入口。",
        "recommendation": "P1 重写 README、ARCHITECTURE、PROJECT_DESCRIPTION 与导航基线为 Local AI Developer & Research Control Center。",
    },
    {
        "id": "G-02", "severity": "P1", "stage": "P1",
        "title": "状态文档与真实代码/数据库存在版本漂移",
        "evidence": [
            "docs/status/CURRENT_PROJECT_STATE.md §0-J 记录迁移 head=0034_workflow_engine、64 表、236 操作/199 paths、50 页面",
            "本次实测：迁移 head=0035_execution_control、69 表、244 操作/206 唯一路径、61 页面文件、68 前端路由",
            "主库 api_endpoints 仅 185 行（上次启动快照，未覆盖当前 244 操作）",
        ],
        "impact": "沿用旧数字会误判系统规模与迁移状态；P1 文档与验收基线必须以实测为准。",
        "recommendation": "P1 用本次 evidence 更新 CURRENT_PROJECT_STATE / FEATURE_ACCEPTANCE_MATRIX，并统一文档口径。",
    },
    {
        "id": "G-03", "severity": "P0", "stage": "P3/P4",
        "title": "本地模型中心与 Provider 调用层完全缺失",
        "evidence": ["全仓无 llama.cpp/GGUF/embedding/Provider 代码（本次扫描 0 命中）", "backend/api/v1/projects.py 将 ai_inference 标为 NOT_IMPLEMENTED", "frontend/src/pages/SettingsPage.tsx 仅 disabled 的本地模型服务占位"],
        "impact": "新平台“模型能运行、能调用、有性能记录”的核心定位无法成立。",
        "recommendation": "P3 建模型仓库/GGUF/llama.cpp 服务管理与性能记录；P4 建统一 Provider 调用与请求日志。",
    },
    {
        "id": "G-04", "severity": "P0", "stage": "P5",
        "title": "Agent 引擎与 Orchestrator 缺失",
        "evidence": ["无 Agent 表/服务/API/页面", "无任务规划、记忆、工具选择、多 Agent 调度代码"],
        "impact": "无法实现自然语言任务规划与 Agent 自主编排。",
        "recommendation": "P5 新建 Agent 定义/角色/能力绑定/运行状态/记忆上下文与 Orchestrator 计划链（复用 RBAC、任务队列、工作流、审批）。",
    },
    {
        "id": "G-05", "severity": "P0", "stage": "P6",
        "title": "DAG 工作流引擎能力不足（仅可执行基础）",
        "evidence": [
            "HTTP 实测 /api/v1/workflows/node-types 仅 start/tool/approval/end",
            "backend/services/workflow_engine.py NODE_TYPES 仅 4 类；无条件分支/并行扇出/循环/子工作流/动态规划/节点重试策略/局部重跑/结果对比",
            "已有：拓扑排序、环路检测、版本冻结发布、tool 节点复用 tool_run、审批挂起恢复、取消/超时、幂等、事件",
        ],
        "impact": "无法表达“分析项目→检查依赖→发现问题→生成修复计划→运行测试”等条件/并行流程与 Agent 动态 DAG。",
        "recommendation": "P6 在现有 workflow_engine 上扩展节点类型与调度（不另建引擎），补 DAG 可视化与节点详情。",
    },
    {
        "id": "G-06", "severity": "P1", "stage": "P7",
        "title": "缺少统一 AI 能力档案模型",
        "evidence": [
            "capability_catalog 17 行（available 10 / planned 7）字段只有攻防能力属性；缺依赖模型/工具/知识库、输入输出 Schema、状态、验证结果、最近调用、性能指标、版本",
            "invoke 仅 web_security_runner 支持直连，其余 blocked/not_implemented",
        ],
        "impact": "管理面板只能显示“功能标签”，无法证明某项能力真实可用及依赖链路。",
        "recommendation": "P7 新增统一能力档案表/服务/API，自动汇聚模型、工具、知识库、Agent、工作流与验证/调用/性能记录。",
    },
    {
        "id": "G-07", "severity": "P0", "stage": "P8",
        "title": "知识库与向量索引缺失",
        "evidence": ["无知识库/分块/Embedding/向量检索/RAG 代码与表", "只有 project_source_scans 静态扫描"],
        "impact": "模型无法获得项目源码与专业知识上下文。",
        "recommendation": "P8 新建文档/代码/项目知识库、切分与索引、检索接口、知识更新版本管理。",
    },
    {
        "id": "G-08", "severity": "P1", "stage": "P2/P7",
        "title": "AI 开发工作台闭环缺失（计划/Diff/确认/备份/应用/测试/回滚）",
        "evidence": ["有项目扫描、执行控制、审批、证据基础件", "无 LLM 代码生成、修改计划、Diff 展示、备份/应用/回滚闭环与对应 API/表/页面"],
        "impact": "无法安全地让 AI 修改代码并可回滚。",
        "recommendation": "P2/P7 以“计划→Diff→确认→备份→应用→测试→回滚”为合同在现有执行/审批/证据之上实现。",
    },
    {
        "id": "G-09", "severity": "P1", "stage": "P9",
        "title": "专业研究能力包不完整且多为 preview/声明",
        "evidence": [
            "蓝方：0 张业务表、0 专用后端接口，4 个页面仅展示模块声明（INTERFACE_ONLY）",
            "载体中心：4 个页面无后端调用（INTERFACE_ONLY）",
            "info_capability_records 0 行；project_profiles / project_source_scans 0 行",
            "漏洞研究/逆向工程/金融风控无独立模块代码（仅 attack_tools 目录条目）",
        ],
        "impact": "旧红蓝模块转为专业能力包时仍有空壳页面，不能用 UI 宣称能力已实现。",
        "recommendation": "P9 逐项评估保留/补后端/标记 preview；主导航不得再让红蓝决定。",
    },
    {
        "id": "G-10", "severity": "P1", "stage": "P1/P10",
        "title": "实时监控/事件模型不统一，缺跨模块 trace_id",
        "evidence": [
            "存在 api_calls / audit_log / task_events / workflow_events / worker_events / tool_state_events / tool_state_events? / execution_control_events / finding_events 多套事件",
            "correlation_id 仅 HTTP 观测与审计链路；workflow/worker/tool 事件无统一 trace_id",
            "development-monitor 使用独立 SQLite 与独立前端，未接入主后端",
        ],
        "impact": "无法在一个任务视图串起“模型→Agent→工具→DAG 节点→结果”的全链路。",
        "recommendation": "P1/P10 统一事件模型与 trace_id，并将 development-monitor 明确定位为开发期工具（仅统一字段约定）。",
    },
    {
        "id": "G-11", "severity": "P1", "stage": "P10/P11",
        "title": "能力评估中心缺失",
        "evidence": ["无基准测试/成功率/退化分析接口与表；仅有 workflow_runs/tool_execution_runs/api_calls 等原始运行数据"],
        "impact": "无法持续验证能力是否退化或真实可用。",
        "recommendation": "P10/P11 在能力档案与统一事件上增加指标聚合、基准用例与失败案例。",
    },
    {
        "id": "G-12", "severity": "P1", "stage": "P10",
        "title": "隔离执行环境未验证（Docker/VM/浏览器自动化）",
        "evidence": ["ENABLE_ISOLATED_EXECUTION 默认 false", "现有本地 Worker + 受监督子进程；operation_modes 文档记录无 Docker 时 restore-test 409", "无浏览器自动化执行环境接入"],
        "impact": "AI 自主执行的隔离边界不足，无法证明安全执行环境。",
        "recommendation": "P10 真实验证隔离沙箱与 Python/Node/浏览器环境，失败如实 BLOCKED。",
    },
    {
        "id": "G-13", "severity": "P1", "stage": "P12",
        "title": "Windows 本地部署/升级/备份恢复脚本缺失",
        "evidence": ["scripts/ 仅有 start_cloud.sh（云容器）与审计/探针脚本", "backend/db/migrate.py 有迁移自动备份与 verify", "无 Windows 安装/启动/诊断/升级/恢复脚本"],
        "impact": "无法满足“Windows 本地部署交付”验收。",
        "recommendation": "P12 补 Windows 本地部署、诊断、备份、升级、恢复脚本与验收。",
    },
    {
        "id": "G-14", "severity": "P0", "stage": "P1（卫生前置）",
        "title": "Git 跟踪了大量 node_modules 与构建产物",
        "evidence": [
            "git ls-files 共 20523 个文件；development-monitor 占 19809 个",
            "其中 node_modules 19759 个、dist/build 149 个、tsconfig.tsbuildinfo 1 个",
            ".gitignore 只忽略 frontend/node_modules 与 frontend/dist，未覆盖 development-monitor/",
        ],
        "impact": "仓库体积/克隆/审计噪声巨大，且隐藏真实源码变更。",
        "recommendation": "P1 先补 .gitignore 并在用户确认后用 git rm --cached 清理索引（不改写历史前先确认），不删除本地文件。",
    },
    {
        "id": "G-15", "severity": "P0", "stage": "P1（安全前置）",
        "title": "Git 跟踪了疑似有效 JWT / 会话文件（凭据泄漏）",
        "evidence": [
            "tracked: p1c_token.txt / p2c_token.txt / p2d_token.txt（内容形态为 JWT）",
            "tracked: p1c_session.json（含 token 与 user 字段）",
            "backend/scripts/smoke_live_api.py L34 命中硬编码凭据赋值（medium）",
            "测试夹具中的高/中命中均为测试数据（development-monitor/tests/test_redaction.py、frontend tests、auth.test.tsx）",
        ],
        "impact": "若这些令牌对应真实账号/密钥仍有效，可被直接重放；审计报告不复制密文。",
        "recommendation": "立即轮换 SECRET_KEY 与相关账号密码/令牌；在用户确认后从 Git 跟踪与历史中清除（P0 不删除、不改写历史）；审查 smoke 脚本凭据来源。",
    },
    {
        "id": "G-16", "severity": "P2", "stage": "P1",
        "title": "数据库存在无 ORM 模型的 network_evidence 表",
        "evidence": ["69 实际表 vs 67 ORM 表；network_evidence 仅出现在 0001_baseline_core.py，无 ORM 模型、当前 0 行", "其余表无缺表/列差异（column_mismatches=0）"],
        "impact": "模型与实际结构出现旁路，后续迁移/清理易漏。",
        "recommendation": "P1 确认是保留（补 ORM 模型与迁移）还是归档（单独迁移 drop，需备份与确认）。",
    },
    {
        "id": "G-17", "severity": "P2", "stage": "P1/P12",
        "title": "根目录 13 个钱包裸 SQL 未纳入 Alembic 且表不存在于当前库",
        "evidence": ["migrations/*.sql 13 个文件；对应表均不在当前 69 表中；Alembic 链不含它们"],
        "impact": "存在两套迁移来源，容易误执行/误判数据库状态。",
        "recommendation": "确认后归档或正式退役；迁移入口统一 backend/db/migrate.py。",
    },
    {
        "id": "G-18", "severity": "P2", "stage": "P1",
        "title": "仓库根目录遗留历史文件与大量本地运行产物",
        "evidence": [
            "tracked 根目录遗留：image.png(389 KB)、full_rename.py、rename_project.py、项目最终效果全说明.md、红方实时内容呈现系统md 等 9 个",
            "磁盘未跟踪运行产物：test_database.db 3.98 MB + 27 个备份 58 MB、36 个根日志 0.36 MB、backend/venv 85 MB、frontend/node_modules 191 MB、development-monitor/.venv 27.5 MB、var 9 MB",
        ],
        "impact": "污染仓库入口，增加误提交与磁盘占用风险。",
        "recommendation": "P1 将仍有价值的根文档归档进 docs/，其余按确认清理；本地运行产物保持 .gitignore 并定期清理。",
    },
    {
        "id": "G-19", "severity": "P1", "stage": "P2",
        "title": "前端存在 10 个无后端调用的页面 / 12 个 preview 导航项 / 1 个未引用页面",
        "evidence": [
            "pages_without_backend_call: BlockchainWalletPage, CarrierHtmlPreviewPage, CarrierRecordsPage, CarrierSessionsPage, DefenseIntelligencePage, LinkSimulationPage, OptimizationCenterPage, SettingsPage, TestApplicationFactoryPage, VulnerabilityAnalysisPage",
            "nav preview=true 12 项（载体 4+软件档案 1、蓝方 7）",
            "unused_pages: frontend/src/pages/TestApplicationFactoryPage.tsx",
        ],
        "impact": "页面看似存在但无真实数据；新导航必须如实标注状态，不能将 preview 页包装为已完成能力。",
        "recommendation": "P2 导航重构时统一改造成“AI 控制中心 11 区”，旧 preview 页收编到专业研究能力并明确标注，不伪造数据。",
    },
    {
        "id": "G-20", "severity": "P2", "stage": "P6/P7/P10",
        "title": "多个已实现子系统的业务表在主库为空（需初始化策略而非造数）",
        "evidence": [
            "0 行：task_queue, workers, execution_nodes, worker_events, execution_node_events, tool_state_events, tool_health_checks, findings, finding_events, credentials, project_memberships, project_profiles, project_source_scans, workflow_approvals, info_capability_records",
        ],
        "impact": "接口真实但缺初始业务数据/配置，页面可能显示空态；不能用演示数据填充冒充完成。",
        "recommendation": "各阶段验收时用真实操作产生数据并留存证据；初始化仅创建必要配置/权限，不预置假业务记录。",
    },
]

gap_list = {
    "generated_at": now,
    "task": "TASK-LOCAL-AI-P0-001",
    "gap_count": len(GAPS),
    "by_severity": dict(sorted(Counter(g["severity"] for g in GAPS).items())),
    "by_stage": dict(sorted(Counter(g["stage"] for g in GAPS).items())),
    "gaps": GAPS,
}
(E / "local_ai_p0_gap_list.json").write_text(
    json.dumps(gap_list, ensure_ascii=False, indent=1), encoding="utf-8"
)

print(json.dumps({
    "modules": len(MODULES),
    "status_counts": module_inventory["status_counts"],
    "action_counts": module_inventory["action_counts"],
    "migration_rows": migration_matrix["row_count"],
    "migration_counts": migration_matrix["counts"],
    "unused_categories": migration_matrix["unused_categories"],
    "gaps": len(GAPS),
    "gap_severity": gap_list["by_severity"],
    "validation_missing": [],
}, ensure_ascii=False, indent=1))