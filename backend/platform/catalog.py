"""平台结构目录：四个工作台 + 全部模块 + 真实数据/接口核对。

设计原则（与用户口径一致）：
1. 目录本身是**声明**（模块该有哪些表、哪些接口、怎么产生数据、怎么使用），
   不是"已完成"的证明；
2. 接口是否真实注册、表是否真实存在、行数多少，全部在请求时从
   `api_endpoints` 快照与 `sqlite_master` 现场核对，不写死、不猜测；
3. 声明与核对不一致时，返回 `claim_unverified` 之类的结果，前端据此显式提示，
   不允许把"计划中"显示成"已实现"；
4. 蓝方业务在库里确实是 0 张表、0 条接口，目录就如实登记为 `planned`。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db.models import ApiEndpoints

# --- 身份 / 工作台 ---------------------------------------------------------

WORKSPACES: List[Dict[str, str]] = [
    {
        "key": "yeling",
        "account": "yeling",
        "title": "夜灵 · 全局控制中心",
        "subtitle": "唯一超级管理员：全局配置、权限、审批、数据与审计",
    },
    {
        "key": "redteam",
        "account": "redteam",
        "title": "红方工作台",
        "subtitle": "项目、程序、测试对象、授权、测试过程、结果与证据",
    },
    {
        "key": "blueteam",
        "account": "blueteam",
        "title": "蓝方工作台",
        "subtitle": "资产、设备、数据源、告警、事件、策略与响应",
    },
    {
        "key": "observer",
        "account": "observer",
        "title": "观察工作台",
        "subtitle": "仅按夜灵授权的范围查看，不修改、不审批、不执行",
    },
]

# 状态取值（与验收矩阵的分级口径保持同名，避免两套说法）
IMPLEMENTED = "IMPLEMENTED"
PARTIAL = "PARTIAL"
INTERFACE_ONLY = "INTERFACE_ONLY"
PLANNED = "PLANNED"

STATUS_LABEL = {
    IMPLEMENTED: "已实现（有真实数据链路）",
    PARTIAL: "部分实现（底座可用，业务未闭环）",
    INTERFACE_ONLY: "仅接口（无页面/无数据链路）",
    PLANNED: "未实现（仅预留）",
}


def _m(
    key: str,
    workspace: str,
    group: str,
    title: str,
    purpose: str,
    status: str,
    *,
    tables: Iterable[str] = (),
    endpoints: Iterable[str] = (),
    pages: Iterable[str] = (),
    produce: Iterable[str] = (),
    use: Iterable[str] = (),
    blockers: Iterable[str] = (),
) -> Dict[str, Any]:
    return {
        "key": key,
        "workspace": workspace,
        "group": group,
        "title": title,
        "purpose": purpose,
        "declared_status": status,
        "tables": list(tables),
        "endpoints": list(endpoints),
        "pages": list(pages),
        "how_to_produce": list(produce),
        "how_to_use": list(use),
        "blockers": list(blockers),
    }


MODULES: List[Dict[str, Any]] = [
    # ---------------- 夜灵全局控制中心 ----------------
    _m(
        "yl_overview", "yeling", "全局权限", "全局总览",
        "红蓝双方运行状态、待审批、实时事件、系统运行状态的统一入口",
        PARTIAL,
        tables=["test_campaigns", "test_tasks", "users", "lab_devices", "audit_log"],
        endpoints=["GET /api/v1/admin/dashboard", "GET /api/v1/admin/system"],
        pages=["/dashboard"],
        produce=["后端聚合真实表计数（现有 /admin/dashboard 已实现）", "新增按主体（redteam/blueteam/platform）分组的聚合接口"],
        use=["登录后进入 /dashboard 查看真实计数", "点击卡片进入对应业务模块核对明细"],
        blockers=["缺 owner_subject 归属字段，无法把数字按红/蓝主体拆分", "蓝方业务表为 0，蓝方卡片只能显示“未接入”"],
    ),
    _m(
        "yl_identities", "yeling", "全局权限", "固定身份与账户",
        "yeling / redteam / blueteam / observer 四个固定身份的账户、状态与会话",
        PARTIAL,
        tables=["users", "roles", "permissions", "user_roles"],
        endpoints=["GET /api/v1/admin/users", "POST /api/v1/admin/users", "PATCH /api/v1/admin/users/{username}", "GET /api/v1/auth/me"],
        pages=["/access-control", "/settings"],
        produce=["超管经 POST /admin/users 建账号（当前 5 个账号，未收敛为 4 个）", "新增角色映射 redteam/blueteam 与会话撤销接口"],
        use=["/access-control 查看账号与模块权限", "超管禁用账号后旧 Token 必须失效（尚未实现）"],
        blockers=["当前 users 5 行，身份不唯一；无 redteam/blueteam 角色", "无会话撤销/Token 黑名单；/auth/register 仍开放注册"],
    ),
    _m(
        "yl_redteam_mgmt", "yeling", "全局权限", "红方管理中心",
        "跨项目查看红方程序、对象、设备、任务、授权、结果与缓存台账",
        PARTIAL,
        tables=["test_campaigns", "test_tasks", "lab_devices", "lab_consents", "lab_tasks", "lab_events", "evidence_records"],
        endpoints=["GET /api/v1/projects", "GET /api/v1/tasks", "GET /api/v1/redteam/devices", "GET /api/v1/redteam/events"],
        pages=["/projects", "/tasks", "/redteam"],
        produce=["复用现有项目/任务/设备接口，按超管身份返回全量", "补程序档案（program_artifacts）与对象统一视图（test_subjects）"],
        use=["从总览进入红方管理 → 选项目 → 选对象 → 看任务与证据", "所有列表都通过后端权限校验，不靠前端隐藏"],
        blockers=["无程序档案表；对象与设备是两套记录（lab_devices 与 environment_targets）", "接口未按主体过滤，红方账号也能读到全量项目"],
    ),
    _m(
        "yl_blueteam_mgmt", "yeling", "全局权限", "蓝方管理中心",
        "跨项目查看蓝方资产、数据源、告警、事件、检测规则与响应",
        PLANNED,
        tables=["defense_projects", "defense_assets", "defense_devices", "defense_data_sources", "defense_alerts", "defense_incidents", "detection_rules", "response_actions"],
        endpoints=[],
        pages=[],
        produce=["新增 defense_* 业务表与对应迁移（当前 0 张）", "新增蓝方接口：资产/数据源/告警/事件/响应，全部带主体校验"],
        use=["蓝方登记资产与数据源 → 数据源上报 → 规则命中生成告警 → 调查合并为事件 → 处置留痕"],
        blockers=["蓝方 0 张表、0 条接口：不能拿 development-monitor 的 CPU/内存指标冒充蓝方资产监控"],
    ),
    _m(
        "yl_observer_mgmt", "yeling", "全局权限", "观察方管理中心",
        "配置观察方可见的项目、对象、事件、报告与到期时间",
        PLANNED,
        tables=["resource_shares", "subject_scopes"],
        endpoints=[],
        pages=[],
        produce=["新增 resource_shares（资源级共享授权）与 subject_scopes（主体范围）", "共享记录带生效/到期/撤销与访问审计"],
        use=["超管选资源 → 设范围与期限 → 观察方按授权查看 → 到期/撤销即时失效"],
        blockers=["无共享表：当前 observer 只能靠 role 被整体放行或整体拒绝，做不到按对象共享"],
    ),
    _m(
        "yl_projects", "yeling", "全局权限", "全局项目中心",
        "所有主体的项目、负责人、关联设备、环境、版本与状态",
        PARTIAL,
        tables=["test_campaigns"],
        endpoints=["GET /api/v1/projects", "POST /api/v1/projects", "GET /api/v1/projects/{project_id}", "PUT /api/v1/projects/{project_id}", "DELETE /api/v1/projects/{project_id}"],
        pages=["/projects"],
        produce=["复用现有项目 CRUD（真实落库 test_campaigns）", "补 owner_subject / owner_user_id / visibility / classification 字段"],
        use=["超管在 /projects 建项目并指定归属主体", "项目详情展示关联设备、任务、授权与证据"],
        blockers=["test_campaigns 只有 created_by 字符串，无法表达归属主体与可见性"],
    ),
    _m(
        "yl_program_review", "yeling", "全局权限", "程序与工具审核中心",
        "红方提交的程序、源码、依赖、静态分析与隔离分析状态",
        PARTIAL,
        tables=["tool_imports", "attack_tools", "capability_catalog"],
        endpoints=["GET /api/v1/tools/imports", "POST /api/v1/tools/imports", "POST /api/v1/tools/imports/{import_ref}/review", "POST /api/v1/tools/imports/{import_ref}/health-check", "GET /api/v1/attack-tools"],
        pages=["/capabilities", "/tools"],
        produce=["经 /tools/imports 提交导入记录（真实落库 tool_imports）", "新增 program_artifacts：版本、SHA-256、依赖、静态分析结论、批准范围"],
        use=["红方提交 → 超管 review → 批准范围（隔离分析/受限测试）→ 状态对外可见"],
        blockers=["缺 program_artifacts：程序源码没有版本档案，只有工具导入记录", "无静态分析结果字段，风险评估无法留痕"],
    ),
    _m(
        "yl_approvals", "yeling", "全局权限", "审批与授权中心",
        "10 类申请单统一审批，支持部分批准、期限、到期与撤销",
        PARTIAL,
        tables=["task_approvals", "policy_evaluations", "platform_limits"],
        endpoints=["GET /api/v1/tasks/{task_ref}/approvals", "POST /api/v1/tasks/{task_ref}/approve", "POST /api/v1/tasks/{task_ref}/reject", "GET /api/v1/tasks/{task_ref}/policy-evaluations", "GET /api/v1/admin/limits", "PATCH /api/v1/admin/limits"],
        pages=["/tasks", "/policy", "/access-control"],
        produce=["现有任务级审批已真实写入 task_approvals", "新增 approval_requests / approval_decisions / authorization_grants / authorization_revocations"],
        use=["红蓝方提交申请 → 超管在审批中心决定（可部分批准）→ 生成授权记录 → 到期自动失效"],
        blockers=["只有任务级审批：程序/工具/能力/设备/数据/环境/共享/导出 8 类申请单缺失", "无部分批准、无授权有效期与撤销记录"],
    ),
    _m(
        "yl_security_policy", "yeling", "全局权限", "全局安全策略",
        "项目准入、权限上限、执行环境、资源限制、数据留存与策略版本",
        PARTIAL,
        tables=["platform_limits", "mode_policy_versions", "operation_mode_configs", "operation_mode_history", "policy_evaluations"],
        endpoints=["GET /api/v1/operation-modes", "POST /api/v1/operation-modes/switch", "GET /api/v1/operation-modes/history", "GET /api/v1/admin/limits", "PATCH /api/v1/admin/limits"],
        pages=["/operation-modes", "/policy", "/access-control"],
        produce=["三级模式与平台限制已真实落库并留审计", "新增留存策略、停止规则、主体级权限上限配置"],
        use=["超管切换模式/限制 → 任务执行前被 Policy Engine 判定 → 拒绝原因写 policy_evaluations"],
        blockers=["无数据留存与清理策略配置项", "策略只覆盖任务执行，不覆盖观察方共享范围"],
    ),
    _m(
        "yl_tasks", "yeling", "全局权限", "任务与工作流",
        "所有主体任务的状态、执行记录、失败原因与审批节点",
        PARTIAL,
        tables=["test_tasks", "task_executions", "task_steps", "task_events", "task_approvals"],
        endpoints=["GET /api/v1/tasks", "GET /api/v1/tasks/{task_ref}", "GET /api/v1/tasks/{task_ref}/steps", "GET /api/v1/tasks/{task_ref}/executions", "GET /api/v1/tasks/{task_ref}/events", "POST /api/v1/tasks/{task_ref}/execute-async"],
        pages=["/tasks"],
        produce=["现有任务生命周期真实落库（提交→审批→排队→执行→证据）", "新增工作流编排（顺序/条件/重试/人工审批节点）"],
        use=["/tasks 查看状态与步骤；失败任务查看 reject_reason 与事件"],
        blockers=["无工作流编排：任务只能单步执行，不能定义条件分支", "任务未绑定测试对象主体，跨主体统计做不出来"],
    ),
    _m(
        "yl_events", "yeling", "全局权限", "事件与实时监控",
        "全局事件、设备心跳、API 调用、服务状态与异常",
        PARTIAL,
        tables=["task_events", "lab_events", "api_calls", "audit_log"],
        endpoints=["GET /api/v1/events", "GET /api/v1/events/{event_ref}", "GET /api/v1/redteam/events", "GET /api/v1/developer-center/calls"],
        pages=["/developer-center"],
        produce=["事件来自真实任务/设备/请求写入", "新增 WebSocket 推送与服务健康探针"],
        use=["/developer-center 看真实调用与审计；事件详情按 event_ref 打开"],
        blockers=["无实时推送（WS/SSE 未接）；事件未按主体隔离"],
    ),
    _m(
        "yl_nl_center", "yeling", "全局权限", "自然语言信息中心",
        "把真实业务事件翻译成“发生了什么、涉及谁、当前状态、结果、未知项”，并可回链原始记录",
        PARTIAL,
        tables=["analysis_runs", "content_jobs", "crawl_runs", "policy_evaluations"],
        endpoints=["GET /api/v1/analysis/runs/{run_ref}/interpretation", "GET /api/v1/content/jobs/{ref}/interpretation", "GET /api/v1/crawler/runs/{ref}/interpretation"],
        pages=["/target-analysis", "/content-match", "/crawler"],
        produce=["现有三处 interpretation 接口由真实任务结果生成文字", "新增 business_interpretations（带 event_id/object_id/task_id 与可信等级）"],
        use=["在任务/对象详情页读自然语言摘要，点击回链到原始记录", "未取到数据时显示“未检测到/未获取”，不编造"],
        blockers=["解读只覆盖分析/内容/爬虫三类结果，没有统一业务解读层", "无可信等级（已确认/部分确认/推断/未知）字段"],
    ),
    _m(
        "yl_evidence", "yeling", "全局权限", "证据与报告",
        "全部证据、报告、哈希、来源、访问权限与导出记录",
        PARTIAL,
        tables=["evidence_records", "reports"],
        endpoints=["GET /api/v1/evidence", "GET /api/v1/evidence/{evidence_ref}", "GET /api/v1/evidence/{evidence_ref}/verify", "GET /api/v1/evidence/{evidence_ref}/download", "GET /api/v1/reports", "GET /api/v1/reports/{report_ref}", "GET /api/v1/reports/{report_ref}/download"],
        pages=["/evidence", "/reports"],
        produce=["证据由任务执行真实写入并做 SHA-256 校验", "新增导出记录与访问审计（谁在什么时候下载了什么）"],
        use=["/evidence 校验完整性；/reports 生成与下载报告"],
        blockers=["无导出/访问审计记录；证据未按主体与共享范围过滤"],
    ),
    _m(
        "yl_developer", "yeling", "全局权限", "开发管理中心",
        "API 端点快照、真实调用观测、模块统计与管理操作审计（开发/运维治理，不代替业务中心）",
        IMPLEMENTED,
        tables=["api_endpoints", "api_calls", "audit_log"],
        endpoints=["GET /api/v1/developer-center/overview", "GET /api/v1/developer-center/endpoints", "GET /api/v1/developer-center/modules", "POST /api/v1/developer-center/endpoints/scan", "GET /api/v1/developer-center/calls", "GET /api/v1/developer-center/audit"],
        pages=["/developer-center"],
        produce=["启动时自动扫描真实路由并写快照（当前 152 方法级 / 128 路径）", "请求中间件与审计服务真实落库"],
        use=["/developer-center 查看接口清单与调用记录；点“重新扫描”只重写快照，不授予任何调用权限"],
        blockers=["Provider/工具执行/工作流/部署管理仍为显式未实现（页面已标注，无假按钮）"],
    ),
    _m(
        "yl_system", "yeling", "全局权限", "系统配置与审计",
        "数据库、备份、迁移、受控服务重启、全局操作审计与恢复",
        PARTIAL,
        tables=["audit_log", "platform_limits"],
        endpoints=["GET /api/v1/admin/system", "GET /api/v1/developer-center/audit"],
        pages=["/settings", "/developer-center"],
        produce=["审计已真实写入 audit_log（含 source_ip / correlation_id）", "新增备份检查、迁移 verify/upgrade、白名单服务重启的受控接口"],
        use=["/settings 看运行配置；/developer-center 看审计与调用"],
        blockers=["无备份/恢复、无迁移校验、无受控重启接口（当前只能在命令行人工执行）", "审计写失败的独立告警通道仍缺"],
    ),

    _m(
        "yl_platform_structure", "yeling", "全局权限", "平台结构目录与统一 API 表",
        "四身份 / 三业务工作台 / 一个全局管理中心的结构总览：每个模块声明的表与接口、现场核对结果、数据怎么产生、页面怎么用",
        IMPLEMENTED,
        tables=["api_endpoints"],
        endpoints=["GET /api/v1/platform/catalog", "GET /api/v1/platform/api-matrix"],
        pages=["/platform", "/platform/api-matrix"],
        produce=["目录声明在后端 backend/platform/catalog.py（模块 / 表 / 接口 / 产生方式 / 使用方式）", "接口与表由请求时现场核对 api_endpoints 快照与 sqlite_master，不一致只降级不升格"],
        use=["/platform 按工作台浏览全部模块（含预留），点开模块看能做什么、做不到什么、怎么产生、怎么用", "/platform/api-matrix 逐行核对每条声明接口是否真的注册"],
        blockers=["目录只覆盖声明过的接口，未声明的真实端点需到开发管理中心接口清单查看", "四身份账号收敛与对象级隔离尚未落地，目录按登录角色给出可见工作台"],
    ),

    _m(
        "yl_devops_intel", "yeling", "全局权限", "通用项目情报与安全测试能力",
        "开发与运维控制中心下的完整业务模块：能力目录、工具台账、方案分析、图片/名称匹配、爬虫采集与自然语言解读",
        PARTIAL,
        tables=["capability_catalog", "attack_tools", "analysis_runs", "content_jobs", "crawl_runs"],
        endpoints=["GET /api/v1/capabilities", "GET /api/v1/attack-tools", "GET /api/v1/analysis/runs", "GET /api/v1/content/jobs", "GET /api/v1/crawler/runs"],
        pages=["/capabilities", "/tools", "/target-analysis", "/content-match", "/crawler"],
        produce=["能力与工具来自真实目录表和本机安装探测（attack-tools/detect 真实执行 which/版本命令）", "分析/匹配/采集各自建运行记录表，结果与解读由真实证据生成"],
        use=["在 /capabilities 看能力与工具是否可用，在 /target-analysis /content-match /crawler 发起真实执行", "所有执行都需要先过环境授权与目标登记闸门；地区级检索缺外部数据源时给阻断而不是编造结果"],
        blockers=["地区级情报需要外部测绘/图片搜索数据源，未接入前只做阻断说明", "控制中心内的工具管理/工作流/部署管理仍为预留（见对应模块）"],
    ),
    _m(
        "yl_approval_policy", "yeling", "全局权限", "预先授权自动批准策略",
        "范围之内自动批准、超范围/敏感数据/新对象人工审核、已过期或已撤销直接拒绝",
        PARTIAL,
        tables=["test_campaigns", "lab_devices", "lab_consents"],
        endpoints=["GET /api/v1/platform/approval-policy", "POST /api/v1/platform/approval-policy/preview"],
        pages=["/redteam/activity-ledger"],
        produce=["策略评估读真实项目授权 JSON（status/authorized_by/reference/expires_at）与设备逐项同意历史（lab_consents grant/revoke）", "命中规则逐条返回，包含敏感类别、超范围目标、已撤销类别"],
        use=["在“红方活动台账”页的自动批准预演里选项目、填目标与数据类别，即可看到自动批准/人工审核/拒绝与理由"],
        blockers=["当前只做评估，不写 task_approvals、不改任务状态；自动批准落库与 audit_log 留痕尚未接入", "审批中心（10 类申请、部分批准）尚未实现"],
    ),
    _m(
        "yl_range", "yeling", "全局权限", "远程靶场管理",
        "控制中心内的一级业务模块：靶场目标档案、授权范围、真实连通检查、目标切换、观察方摘要；不新建第二个后台",
        PARTIAL,
        tables=["range_targets", "range_checks", "test_campaigns"],
        endpoints=[
            "GET /api/v1/range/overview",
            "GET /api/v1/range/targets",
            "POST /api/v1/range/targets",
            "GET /api/v1/range/targets/{target_ref}",
            "PATCH /api/v1/range/targets/{target_ref}",
            "POST /api/v1/range/targets/{target_ref}/activate",
            "POST /api/v1/range/targets/{target_ref}/check",
            "GET /api/v1/range/targets/{target_ref}/checks",
            "POST /api/v1/range/targets/{target_ref}/authorize",
            "GET /api/v1/range/observer-summary",
        ],
        pages=["/range", "/range/targets", "/range/targets/new", "/range/checks", "/range/authorization", "/range/observer"],
        produce=["目标档案与授权范围经 POST /range/targets 真实写入 range_targets（地址只允许 http/https）", "连通检查真实发起 DNS→TCP→TLS→HTTP 并写 range_checks；地址变更会把状态复位为 UNCHECKED"],
        use=["/range 看总览与切换目标；/range/targets 登记与切换；/range/checks 看真实连通结果；/range/authorization 跑授权判定（只读，不写审批单）"],
        blockers=["执行节点机制未实现：任务仍在控制中心进程内执行，没有节点注册/心跳/派发/回传", "授权采集、安全配置检查、成果分析与独立报告导出尚未实现", "蓝方日志未接入，红蓝对照只能判“不可判定”"],
    ),

    # ---------------- 红方工作台 ----------------
    _m(
        "rt_info_capability", "redteam", "红方业务", "信息获取能力",
        "红方在授权测试环境中理论上具备的信息识别/采集/提取/整理能力目录：12 类信息、统一结果结构、九态状态、逐类授权依据与留存口径",
        INTERFACE_ONLY,
        tables=["info_capability_records", "range_checks", "crawl_runs", "lab_devices", "test_campaigns"],
        endpoints=[
            "GET /api/v1/redteam/info/capabilities",
            "GET /api/v1/redteam/info/capabilities/{category_key}",
            "GET /api/v1/redteam/info/records",
        ],
        pages=["/redteam/info-capabilities", "/redteam/info-capabilities/:key"],
        produce=["统一结果表 info_capability_records（迁移 0023）已建，12 类共用一条结构", "能力状态现场推导：表不存在=未开发、表在无记录=已预留、有记录=按最新结果状态"],
        use=["红方/观察方在“信息获取能力”页看每类能力状态与字段结构", "点进某一类可看统一字段、声明数据来源的真实行数、结果位与管理字段清单"],
        blockers=["没有任何采集器：不部署、不运行、不真实收集，结果位恒为 0 条", "联系人/账号/密钥等高敏类别只有合成样本口径，真实采集需单独授权与审核", "页面结构示例只是字段占位，不是数据"],
    ),
    _m(
        "rt_overview", "redteam", "红方业务", "红方总览",
        "我的项目、对象、设备、授权、运行中任务、待审批与最近事件",
        PARTIAL,
        tables=["test_campaigns", "test_tasks", "lab_devices", "lab_consents"],
        endpoints=["GET /api/v1/projects", "GET /api/v1/tasks", "GET /api/v1/redteam/devices"],
        pages=["/dashboard", "/projects"],
        produce=["复用项目/任务/设备真实计数", "按 owner_subject=redteam 过滤后再聚合"],
        use=["红方登录后只看自己的项目与对象", "卡片数字与列表同源，可点进核对"],
        blockers=["无主体过滤：红方账号当前能读到全部项目", "对象维度未统一（lab_devices / environment_targets 两套）"],
    ),
    _m(
        "rt_projects", "redteam", "红方业务", "我的项目",
        "红方项目列表与项目配置，只提交申请、不自行扩大范围",
        PARTIAL,
        tables=["test_campaigns"],
        endpoints=["GET /api/v1/projects", "POST /api/v1/projects", "GET /api/v1/projects/{project_id}", "PUT /api/v1/projects/{project_id}"],
        pages=["/projects"],
        produce=["现有项目 CRUD 真实落库", "新增归属与可见性字段，红方只能建/改自己的项目"],
        use=["红方建项目 → 填测试范围 → 提交审批"],
        blockers=["项目无归属字段；红方改他人项目当前不会被拒（除超管删除限制外）"],
    ),
    _m(
        "rt_programs", "redteam", "红方业务", "程序与源码档案",
        "每个提交的程序形成独立档案：版本、哈希、依赖、风险与批准范围",
        PLANNED,
        tables=["program_artifacts"],
        endpoints=[],
        pages=[],
        produce=["新增 program_artifacts（含文件 SHA-256、版本、依赖清单、静态分析结论）", "新增提交/审核接口，与 tool_intake 复用同一工具目录"],
        use=["红方上传程序 → 系统算哈希与依赖 → 超管审核 → 档案显示批准范围与有效期"],
        blockers=["无程序档案表：当前只能登记工具导入记录，无法按程序版本追溯"],
    ),
    _m(
        "rt_tools", "redteam", "红方业务", "工具与能力",
        "工具目录、导入审核状态、能力申请与获批能力期限",
        PARTIAL,
        tables=["attack_tools", "capability_catalog", "tool_imports"],
        endpoints=["GET /api/v1/attack-tools", "GET /api/v1/attack-tools/summary", "GET /api/v1/capabilities", "GET /api/v1/capabilities/inventory", "GET /api/v1/tools/imports"],
        pages=["/capabilities", "/tools"],
        produce=["复用现有工具台账（32 条）与能力目录（17 条，10 available）", "新增能力申请单与有效期"],
        use=["红方查看可用能力与工具状态 → 申请使用范围 → 超管批准"],
        blockers=["无能力申请与期限记录；工具启用状态只有开/关，没有按主体授权"],
    ),
    _m(
        "rt_subjects", "redteam", "红方业务", "测试对象与设备档案",
        "对象列表 → 单对象完整档案（授权、程序、任务、结果、数据、缓存、证据、时间线）",
        PARTIAL,
        tables=["lab_devices", "lab_consents", "lab_tasks", "lab_events", "environment_targets"],
        endpoints=["GET /api/v1/redteam/devices", "GET /api/v1/redteam/devices/{ref}", "POST /api/v1/redteam/devices/{ref}/consents", "GET /api/v1/redteam/devices/{ref}/tasks"],
        pages=["/redteam"],
        produce=["现有设备登记、按项授权、任务下发与事件已真实落库", "新增 test_subjects 统一对象档案与 12 个标签页的数据聚合接口"],
        use=["红方在 /redteam 登记自己的设备 → 逐项授权 → 下发合成样本任务 → 看事件与证据"],
        blockers=["12 标签页目前只有设备/授权/任务/事件 4 类真实数据，缺数据记录、缓存台账、报告关联", "对象与设备未统一为主键，做不到“一个对象一页”"],
    ),
    _m(
        "rt_activity_ledger", "redteam", "红方业务", "测试活动全链路台账",
        "每条活动七个维度：测试手段类别、涉及设备、设备影响、当前状态（六态分开）、产出数据、留存缓存、授权依据",
        PARTIAL,
        tables=["lab_tasks", "lab_devices", "lab_consents", "lab_events", "test_tasks", "task_approvals", "evidence_records"],
        endpoints=["GET /api/v1/redteam/activity-ledger"],
        pages=["/redteam/activity-ledger"],
        produce=["只读聚合现有表：设备合成任务取 lab_tasks/lab_events，项目任务取 test_tasks/task_approvals/evidence_records", "授权依据取项目 authorization JSON 与 lab_consents 的 grant/revoke 历史"],
        use=["在 /redteam/activity-ledger 按来源筛选活动，点开一行看六态、授权依据与缺口", "缺口列会明确写“未上报/未入库”，不把未获取当已获取"],
        blockers=["设备影响只有设备侧回传 result.device_impact 才有，未上报显示“未上报”", "设备合成任务不进 evidence_records，留存只到 lab_tasks.result"],
    ),
    _m(
        "rt_devices", "redteam", "红方业务", "设备与节点",
        "测试设备登记、在线判定、心跳与令牌",
        PARTIAL,
        tables=["lab_devices"],
        endpoints=["GET /api/v1/redteam/devices", "POST /api/v1/redteam/devices", "POST /api/v1/redteam/devices/{ref}/heartbeat", "POST /api/v1/redteam/devices/{ref}/tasks/pull", "POST /api/v1/redteam/devices/{ref}/tasks/{task_ref}/complete"],
        pages=["/redteam"],
        produce=["设备代理用设备令牌上报心跳与拉取任务（真实链路已跑通）", "新增在线判定规则与超时告警"],
        use=["设备注册拿令牌 → 定时心跳 → 拉任务 → 回传结果"],
        blockers=["无超时告警与在线状态规则配置；心跳缺失时页面只能显示“最近心跳时间”"],
    ),
    _m(
        "rt_authz", "redteam", "红方业务", "授权与审批",
        "授权申请、审批结果、授权范围、有效期与撤销",
        PARTIAL,
        tables=["lab_consents", "task_approvals", "policy_evaluations"],
        endpoints=["GET /api/v1/projects/{project_id}/authorization", "POST /api/v1/projects/{project_id}/authorization", "POST /api/v1/projects/{project_id}/authorization/revoke", "POST /api/v1/redteam/devices/{ref}/consents", "POST /api/v1/redteam/devices/{ref}/consents/revoke-all"],
        pages=["/redteam", "/projects"],
        produce=["项目授权与设备按项同意已真实落库，可撤销", "新增统一 authorization_grants（有效期）与 revocations（撤销原因）"],
        use=["红方提交范围 → 超管批准 → 任务执行前校验授权仍然有效"],
        blockers=["授权缺统一有效期字段（按项同意是布尔，不是带期限的授权）", "撤销只作用于设备同意，不影响已排队任务"],
    ),
    _m(
        "rt_plans", "redteam", "红方业务", "测试计划",
        "计划名称、测试目的、范围、检查项与审批状态",
        PARTIAL,
        tables=["test_campaigns", "attack_scenarios"],
        endpoints=["GET /api/v1/scenarios", "POST /api/v1/scenarios", "GET /api/v1/scenarios/{scenario_ref}"],
        pages=["/projects", "/attack-simulation"],
        produce=["复用场景库与项目范围字段", "新增 test_plans（计划-对象-能力-时间窗）"],
        use=["红方选场景与对象 → 生成计划 → 提交审批 → 转任务"],
        blockers=["无独立计划表：计划目前只能靠项目 scope + 任务拼出来"],
    ),
    _m(
        "rt_tasks", "redteam", "红方业务", "测试任务",
        "提交、审批、排队、运行、暂停、失败与完成",
        PARTIAL,
        tables=["test_tasks", "task_executions", "task_steps", "task_events"],
        endpoints=["GET /api/v1/tasks", "POST /api/v1/tasks", "POST /api/v1/tasks/{task_ref}/submit", "POST /api/v1/tasks/{task_ref}/execute-async", "POST /api/v1/tasks/{task_ref}/pause", "POST /api/v1/tasks/{task_ref}/resume", "POST /api/v1/tasks/{task_ref}/cancel", "GET /api/v1/tasks/{task_ref}/status"],
        pages=["/tasks"],
        produce=["任务生命周期真实落库（4 步执行记录 + 事件成对）", "补任务与测试对象的关联字段"],
        use=["红方建任务 → 提交审批 → 异步执行 → 看步骤与状态"],
        blockers=["任务未绑定 object_id，无法在对象档案里完整回溯"],
    ),
    _m(
        "rt_results", "redteam", "红方业务", "测试结果与事件",
        "已确认结果、失败原因、风险评估、未知项与事件时间线",
        PARTIAL,
        tables=["task_events", "analysis_runs", "policy_evaluations"],
        endpoints=["GET /api/v1/tasks/{task_ref}/result", "GET /api/v1/tasks/{task_ref}/events", "GET /api/v1/events", "GET /api/v1/events/{event_ref}"],
        pages=["/tasks"],
        produce=["结果与事件由执行过程真实写入", "新增结果确认状态（已确认/部分确认/未知）"],
        use=["任务详情看结果与事件；被策略拦截时看 reasons"],
        blockers=["无结果确认状态字段，无法区分“系统记录到”与“人工确认”"],
    ),
    _m(
        "rt_data", "redteam", "红方业务", "数据与证据档案",
        "明确授权的数据类别、采集状态、样本来源、留存与删除",
        PLANNED,
        tables=["subject_data_records", "retention_records"],
        endpoints=[],
        pages=[],
        produce=["新增 subject_data_records（数据类别/来源/产生时间/样本）", "新增 retention_records（缓存索引、哈希、位置、保留期限、删除状态）"],
        use=["对象详情 → 数据记录：只有获批类别才显示；未授权显示“未授权/未获取”"],
        blockers=["0 张数据留存表：当前只能看到证据文件，看不到“授权了什么数据、实际留下什么”"],
    ),
    _m(
        "rt_reports", "redteam", "红方业务", "报告中心",
        "报告生成、预览与下载（按任务与项目归档）",
        PARTIAL,
        tables=["reports"],
        endpoints=["GET /api/v1/reports", "GET /api/v1/reports/{report_ref}", "GET /api/v1/reports/{report_ref}/download", "POST /api/v1/tasks/{task_ref}/reports"],
        pages=["/reports"],
        produce=["报告由任务结果真实生成并落库", "新增报告与对象/项目的归属关联"],
        use=["任务完成 → 生成报告 → 在 /reports 预览与下载"],
        blockers=["报告无归属主体与共享标记，观察方无法按授权取用"],
    ),
    _m(
        "rt_nl", "redteam", "红方业务", "自然语言助手",
        "把任务、对象、证据翻译成可读摘要，并能点回原始记录",
        PARTIAL,
        tables=["analysis_runs"],
        endpoints=["GET /api/v1/analysis/runs/{run_ref}/interpretation"],
        pages=["/target-analysis"],
        produce=["现有解读接口基于真实运行结果生成文字", "扩展到对象档案与任务结果（需 business_interpretations）"],
        use=["任务或对象详情读摘要 → 点标识跳回记录"],
        blockers=["未覆盖设备/对象/证据；无可信等级与去向标识"],
    ),

    # ---------------- 蓝方工作台 ----------------
    _m(
        "bt_overview", "blueteam", "蓝方业务", "蓝方总览",
        "防御项目、资产、在线设备、数据源、待确认告警、在查事件、待处置",
        PLANNED,
        tables=["defense_projects", "defense_assets", "defense_devices", "defense_data_sources", "defense_alerts", "defense_incidents"],
        endpoints=[],
        pages=[],
        produce=["先建 defense_* 表与汇总接口，数字全部来自真实登记与上报", "没有数据的卡片显示“未接入”而不是 0"],
        use=["蓝方登录 → 看总览 → 进入资产/告警/事件处理"],
        blockers=["蓝方 0 张表：总览没有任何真实数据源"],
    ),
    _m("bt_projects", "blueteam", "蓝方业务", "防御项目", "防御项目的范围、成员、数据源与策略归属", PLANNED,
       tables=["defense_projects"], produce=["新建 defense_projects 与项目-资产-策略关联"], use=["建项目 → 绑资产与数据源 → 挂策略"], blockers=["无表、无接口"]),
    _m("bt_assets", "blueteam", "蓝方业务", "资产中心", "服务器/终端/网络/应用的资产档案与安全状态", PLANNED,
       tables=["defense_assets"], produce=["新建 defense_assets（类型/标识/网络区域/状态/最近上报）"], use=["登记资产 → 关联数据源 → 看告警与事件"], blockers=["无表、无接口；不能用 monitor 指标冒充"]),
    _m("bt_devices", "blueteam", "蓝方业务", "设备与节点", "蓝方设备登记、在线状态与心跳", PLANNED,
       tables=["defense_devices"], produce=["新建 defense_devices 与心跳接口"], use=["设备登记 → 心跳上报 → 状态页显示最近上报时间"], blockers=["无表、无接口"]),
    _m("bt_sources", "blueteam", "蓝方业务", "数据源管理", "日志/事件/监控数据源的接入、接收时间与数据质量", PLANNED,
       tables=["defense_data_sources"], produce=["新建 defense_data_sources 与接入接口（含 last_received_at）"], use=["配置数据源 → 上报 → 看质量与延迟"], blockers=["无表、无接口"]),
    _m("bt_alerts", "blueteam", "蓝方业务", "告警中心", "规则命中产生的告警、优先级与处理状态", PLANNED,
       tables=["defense_alerts"], produce=["由数据源 + 检测规则真实命中生成告警"], use=["告警列表 → 确认/忽略 → 升级为事件"], blockers=["无表、无接口"]),
    _m("bt_incidents", "blueteam", "蓝方业务", "安全事件", "调查确认后的事件、关联资产、证据与时间线", PLANNED,
       tables=["defense_incidents", "incident_evidence_links"], produce=["把多条告警合并为事件并关联证据"], use=["事件详情 → 调查 → 处置 → 关闭并写原因"], blockers=["无表、无接口"]),
    _m("bt_intel", "blueteam", "蓝方业务", "威胁情报", "IP/域名/哈希 IOC 与命中情况", PLANNED,
       tables=["threat_intel_iocs"], produce=["IOC 导入或手工登记，命中时关联告警"], use=["查 IOC → 看命中资产与事件"], blockers=["无表、无接口"]),
    _m("bt_policy", "blueteam", "蓝方业务", "防御策略", "防御配置、策略版本与适用范围", PLANNED,
       tables=["defense_policies"], produce=["策略版本化落库，变更留审计"], use=["编辑策略 → 发布版本 → 应用到资产组"], blockers=["无表、无接口"]),
    _m("bt_rules", "blueteam", "蓝方业务", "检测规则", "规则内容、版本、启停与命中统计", PLANNED,
       tables=["detection_rules"], produce=["规则登记 + 版本 + 测试命中"], use=["启用规则 → 观察命中 → 调参"], blockers=["无表、无接口"]),
    _m("bt_response", "blueteam", "蓝方业务", "响应与处置", "响应计划、审批、执行记录与结果", PLANNED,
       tables=["response_actions"], produce=["响应动作需审批后执行并留痕"], use=["事件 → 选响应 → 审批 → 执行 → 记录结果"], blockers=["无表、无接口"]),
    _m("bt_validate", "blueteam", "蓝方业务", "防御验证", "授权测试与检测覆盖的对照结果", PLANNED,
       tables=["defense_validations"], produce=["读取红方授权测试结果与蓝方告警做覆盖比对"], use=["选测试任务 → 看是否被检出 → 出缺口清单"], blockers=["无表；且红蓝数据尚未按共享授权打通"]),
    _m("bt_monitor", "blueteam", "蓝方业务", "实时监控", "设备状态、服务状态与流量指标", PLANNED,
       tables=["defense_metrics"], produce=["由数据源上报真实指标，保留时间序列"], use=["看板按资产筛选时间窗"], blockers=["无表；development-monitor 只做开发自测，不能冒充"]),
    _m("bt_evidence", "blueteam", "蓝方业务", "证据与报告", "事件证据、调查报告与导出记录", PLANNED,
       tables=["defense_evidence_links"], produce=["事件关联证据并做哈希校验"], use=["事件详情看证据 → 生成报告"], blockers=["无表、无接口"]),
    _m("bt_settings", "blueteam", "蓝方业务", "账户设置", "蓝方自身配置、通知与偏好", PLANNED,
       tables=["users"], produce=["复用 users 表，蓝方只能改自己的偏好"], use=["改通知与显示偏好"], blockers=["无主体级偏好字段"]),

    # ---------------- 观察方工作台 ----------------
    _m("ob_overview", "observer", "观察业务", "观察总览", "授权范围内红蓝双方整体运行情况", PLANNED,
       tables=["resource_shares"], produce=["按 resource_shares 过滤后聚合"], use=["只读看板，进入各授权模块"], blockers=["无共享表：观察方当前没有任何按对象授权的能力"]),
    _m("ob_red", "observer", "观察业务", "红方态势", "授权可见的红方项目、任务与结果摘要", PLANNED,
       tables=["resource_shares"], produce=["资源级共享后按 project 聚合"], use=["只看摘要，点开需二次校验共享范围"], blockers=["无共享表"]),
    _m("ob_blue", "observer", "观察业务", "蓝方态势", "授权可见的蓝方资产、告警与事件摘要", PLANNED,
       tables=["resource_shares"], produce=["蓝方表建好后再谈共享"], use=["只读"], blockers=["蓝方业务为 0，无内容可共享"]),
    _m("ob_progress", "observer", "观察业务", "测试进度", "获批测试计划及其进度", PLANNED,
       tables=["resource_shares", "test_tasks"], produce=["共享测试计划与任务状态摘要"], use=["看进度条与阶段"], blockers=["无共享表"]),
    _m("ob_incidents", "observer", "观察业务", "安全事件", "授权可见事件及关联关系", PLANNED,
       tables=["resource_shares"], produce=["事件级共享"], use=["只读事件时间线"], blockers=["蓝方事件表不存在"]),
    _m("ob_compare", "observer", "观察业务", "结果对比", "测试结果与防御检测结果的对照", PLANNED,
       tables=["resource_shares"], produce=["红蓝结果按共享范围对照"], use=["看覆盖与缺口"], blockers=["两侧数据都未就绪"]),
    _m("ob_reports", "observer", "观察业务", "报告中心", "管理员批准共享的报告", PLANNED,
       tables=["reports", "resource_shares"], produce=["报告级共享与下载授权"], use=["只读下载已共享报告"], blockers=["现有 /reports 对所有登录用户开放，未按共享过滤 → 不能算观察方功能"]),
    _m("ob_history", "observer", "观察业务", "历史记录", "授权范围内的历史业务记录", PLANNED,
       tables=["resource_shares", "audit_log"], produce=["按共享范围回放历史事件"], use=["按时间检索"], blockers=["无共享表；审计未按主体过滤"]),
    _m("ob_scope", "observer", "观察业务", "我的授权范围", "当前可见项目/对象/事件/报告与到期时间", PLANNED,
       tables=["resource_shares", "subject_scopes"], produce=["列出自己的共享记录与到期时间"], use=["查看到期与撤销原因"], blockers=["无表、无接口"]),
    _m("ob_access_log", "observer", "观察业务", "访问历史", "谁在什么时候查看了什么", PLANNED,
       tables=["resource_shares", "audit_log"], produce=["观察方访问写入审计"], use=["自查访问记录"], blockers=["无独立访问审计"]),
]


# --- 真实核对 -------------------------------------------------------------

WORKSPACE_KEYS = [w["key"] for w in WORKSPACES]


def viewer_workspaces(user: Any) -> Tuple[List[str], str]:
    """按当前账号返回可见工作台。当前角色体系只有 admin/operator/observer，
    redteam/blueteam 角色尚未落地，这里如实说明，不假装已隔离。"""
    role = (getattr(user, "role", "") or "").lower()
    if getattr(user, "is_superuser", False) or role == "admin":
        return list(WORKSPACE_KEYS), "当前登录身份是超级管理员：可以查看四个工作台的全部模块（账号收敛与对象级隔离尚未落地）"
    if role == "observer":
        return ["observer"], "当前登录身份是观察方：只能看到观察方工作台；按对象共享尚未实现"
    if role == "blueteam":
        return ["blueteam"], "blueteam：蓝方工作台"
    if role == "redteam":
        return ["redteam"], "redteam：红方工作台"
    return ["redteam"], f"当前角色 {role or 'unknown'} 暂按红方业务处理（四身份映射未落地）"


def _active_endpoint_index(db: Session) -> Tuple[Dict[str, Dict[str, Any]], int]:
    """把真实注册的端点做成查找表，同时返回真实端点行数。

    `api_endpoints.endpoint_identity` 用的是规范化路径（`{ref}` → `{}`），而目录里的声明
    用的是真实路由模板（`{ref}` / `{project_id}`）。两边都要能命中，所以同一行登记三个键：
    identity、`方法 + 原始路径`、`方法 + 规范化路径`。行数单独返回，避免把别名重复计数。
    """
    index: Dict[str, Dict[str, Any]] = {}
    rows = db.query(ApiEndpoints).filter(ApiEndpoints.is_active.is_(True)).all()
    for row in rows:
        info = {
            "module": row.module,
            "func_name": row.func_name,
            "permission_level": row.permission_level,
            "auth_type": row.auth_type,
            "path": row.path,
        }
        for key in {
            (row.endpoint_identity or "").strip(),
            f"{row.method} {row.path}".strip(),
            f"{row.method} {row.normalized_path}".strip() if row.normalized_path else "",
        }:
            if key:
                index.setdefault(key, info)
    return index, len(rows)


def _table_facts(db: Session, names: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    facts: Dict[str, Dict[str, Any]] = {}
    for name in names:
        if name in facts:
            continue
        exists = db.execute(
            text("SELECT count(*) FROM sqlite_master WHERE type='table' AND name=:n"), {"n": name}
        ).scalar()
        rows: Optional[int] = None
        if exists:
            try:
                rows = int(db.execute(text(f'SELECT count(*) FROM "{name}"')).scalar() or 0)
            except Exception:  # pragma: no cover - 表存在但读取失败时如实给 None
                rows = None
        facts[name] = {"name": name, "exists": bool(exists), "rows": rows}
    return facts


def _summarize_status(declared: str, endpoints_ok: int, endpoints_total: int, tables_ok: int, tables_total: int) -> Tuple[str, str]:
    """声明状态 + 现场核对 → 核对后的状态（不一致就降级，绝不升格）。"""
    if declared == PLANNED:
        if endpoints_total == 0 and tables_total == 0:
            return "PLANNED_EMPTY", "声明为未实现，且没有任何声明接口/表"
        return "PLANNED", "声明为未实现"
    all_endpoints = endpoints_total == 0 or endpoints_ok == endpoints_total
    all_tables = tables_total == 0 or tables_ok == tables_total
    if all_endpoints and all_tables:
        if declared == IMPLEMENTED:
            return "VERIFIED", "声明已实现，接口与表全部核对通过"
        return "PARTIAL_VERIFIED", "声明部分实现，声明的接口与表全部存在"
    missing_parts = []
    if not all_endpoints:
        missing_parts.append(f"接口 {endpoints_total - endpoints_ok}/{endpoints_total} 未注册")
    if not all_tables:
        missing_parts.append(f"表 {tables_total - tables_ok}/{tables_total} 不存在")
    return "CLAIM_UNVERIFIED", "；".join(missing_parts)


def _module_payload(module: Dict[str, Any], endpoint_index: Dict[str, Dict[str, Any]], table_facts: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    endpoints: List[Dict[str, Any]] = []
    ok = 0
    for identity in module["endpoints"]:
        hit = endpoint_index.get(identity)
        registered = hit is not None
        ok += 1 if registered else 0
        endpoints.append(
            {
                "identity": identity,
                "method": identity.split(" ", 1)[0],
                "path": identity.split(" ", 1)[1] if " " in identity else identity,
                "registered": registered,
                "permission_level": (hit or {}).get("permission_level"),
                "func_name": (hit or {}).get("func_name"),
                "source_module": (hit or {}).get("module"),
            }
        )
    tables = [table_facts[name] for name in module["tables"] if name in table_facts]
    tables_ok = sum(1 for t in tables if t["exists"])
    status_key, status_reason = _summarize_status(
        module["declared_status"], ok, len(endpoints), tables_ok, len(tables)
    )
    can_do = []
    cannot_do = []
    if endpoints:
        can_do.append(f"{ok}/{len(endpoints)} 条声明的接口已在真实路由中注册")
    if tables:
        can_do.append(f"{tables_ok}/{len(tables)} 张声明的表存在" + ("，且可读到真实行数" if tables_ok else ""))
    if len(module["pages"]):
        can_do.append(f"已有前端页面：{'、'.join(module['pages'])}")
    else:
        cannot_do.append("没有对应前端页面")
    if ok < len(endpoints):
        cannot_do.append(f"{len(endpoints) - ok} 条声明接口未注册，相关按钮/查询不可用")
    if tables_ok < len(tables):
        cannot_do.append(f"{len(tables) - tables_ok} 张表不存在，相关数据无法产生")
    cannot_do.extend(module["blockers"])
    return {
        **module,
        "status": status_key,
        "status_reason": status_reason,
        "status_label": STATUS_LABEL.get(module["declared_status"], module["declared_status"]),
        "endpoint_checks": endpoints,
        "table_checks": tables,
        "counts": {
            "endpoints_declared": len(endpoints),
            "endpoints_registered": ok,
            "tables_declared": len(tables),
            "tables_present": tables_ok,
        },
        "can_do": can_do,
        "cannot_do": cannot_do,
    }


def build_catalog(db: Session, user: Any, include_row_counts: bool = True) -> Dict[str, Any]:
    """平台结构目录。

    `include_row_counts=False`（非全局管理员）时不返回各表的全库行数，
    只回答"表是否存在"，避免通过行数推断其他项目的数据量；
    目录本身是全局静态知识（接口/表/模块声明），登录即可读。
    """
    visible, viewer_note = viewer_workspaces(user)
    endpoint_index, active_endpoint_count = _active_endpoint_index(db)
    all_tables: List[str] = []
    for module in MODULES:
        all_tables.extend(module["tables"])
    table_facts = _table_facts(db, all_tables)
    if not include_row_counts:
        for fact in table_facts.values():
            fact["rows"] = None
            fact["rows_hidden_reason"] = "非全局管理员不展示全库行数（项目级统计请按项目查询）"

    modules = [
        _module_payload(module, endpoint_index, table_facts)
        for module in MODULES
        if module["workspace"] in visible
    ]
    workspaces = []
    for ws in WORKSPACES:
        ws_modules = [m for m in modules if m["workspace"] == ws["key"]]
        workspaces.append(
            {
                **ws,
                "visible": ws["key"] in visible,
                "module_total": len(ws_modules),
                "verified_total": sum(1 for m in ws_modules if m["status"] == "VERIFIED"),
                "planned_total": sum(1 for m in ws_modules if m["status"].startswith("PLANNED")),
            }
        )

    status_counts: Dict[str, int] = {}
    for module in modules:
        status_counts[module["status"]] = status_counts.get(module["status"], 0) + 1

    return {
        "viewer_workspaces": visible,
        "viewer_note": viewer_note,
        "registry": {
            "active_endpoints": active_endpoint_count,
            "endpoint_identity_rule": "HTTP_METHOD + NORMALIZED_PATH",
        },
        "workspaces": workspaces,
        "modules": modules,
        "summary": {
            "module_total": len(modules),
            "status_counts": status_counts,
            "endpoints_declared": sum(m["counts"]["endpoints_declared"] for m in modules),
            "endpoints_registered": sum(m["counts"]["endpoints_registered"] for m in modules),
            "tables_declared": sum(m["counts"]["tables_declared"] for m in modules),
            "tables_present": sum(m["counts"]["tables_present"] for m in modules),
        },
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def build_api_matrix(db: Session, user: Any) -> Dict[str, Any]:
    visible, viewer_note = viewer_workspaces(user)
    endpoint_index, active_endpoint_count = _active_endpoint_index(db)
    rows: List[Dict[str, Any]] = []
    for module in MODULES:
        if module["workspace"] not in visible:
            continue
        for identity in module["endpoints"]:
            hit = endpoint_index.get(identity)
            method, _, path = identity.partition(" ")
            rows.append(
                {
                    "workspace": module["workspace"],
                    "module_key": module["key"],
                    "module_title": module["title"],
                    "module_status": module["declared_status"],
                    "method": method,
                    "path": path,
                    "identity": identity,
                    "registered": hit is not None,
                    "permission_level": (hit or {}).get("permission_level"),
                    "func_name": (hit or {}).get("func_name"),
                    "source_module": (hit or {}).get("module"),
                }
            )
    rows.sort(key=lambda r: (r["workspace"], r["module_key"], r["path"], r["method"]))
    registered = sum(1 for r in rows if r["registered"])
    return {
        "viewer_workspaces": visible,
        "viewer_note": viewer_note,
        "rows": rows,
        "summary": {
            "rows": len(rows),
            "registered": registered,
            "missing": len(rows) - registered,
            "registry_active_endpoints": active_endpoint_count,
            "note": "只统计本目录声明过的接口；未在目录中声明的真实端点请到开发管理中心接口清单查看",
        },
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


