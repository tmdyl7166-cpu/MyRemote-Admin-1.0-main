"""RBAC 静态目录（纯数据，无数据库依赖）

唯一事实来源：迁移 0024 的种子数据、`backend/core/authz.py` 的判定逻辑、
管理员角色/权限接口的展示，都从这里取角色、权限码与角色-权限矩阵，
避免出现"迁移里一套、代码里又一套"。

四身份（系统角色代码，业务判断只认 code，不认可改的显示名）：

- `superadmin`：GLOBAL 作用域，全局配置 / 用户与角色 / 项目管理 / 授权审批 / 审计。
- `redteam`：PROJECT 作用域，被分配项目的红方工作区。
- `blueteam`：PROJECT 作用域，被分配项目的蓝方工作区。
- `observer`：PROJECT 作用域，被分配项目的跨工作区只读。

注意边界：身份（角色）≠ 项目成员关系 ≠ 权限 ≠ 授权范围。
- 角色决定"是什么身份、能做什么动作"；
- `project_memberships` 决定"能进哪些项目"；
- 权限码决定"在这个项目里能做哪些动作"；
- `test_campaigns.scope.authorization` 决定"具体目标/数据类别是否允许"。
"""

from __future__ import annotations

from typing import Dict, Tuple

# --- 角色 ---

ROLE_SUPERADMIN = "superadmin"
ROLE_REDTEAM = "redteam"
ROLE_BLUETEAM = "blueteam"
ROLE_OBSERVER = "observer"

SCOPE_GLOBAL = "GLOBAL"
SCOPE_PROJECT = "PROJECT"

# code -> (显示名, 作用域, 说明)
ROLES: Dict[str, Tuple[str, str, str]] = {
    ROLE_SUPERADMIN: (
        "超级管理员",
        SCOPE_GLOBAL,
        "全局身份：用户与角色管理、项目管理、授权审批、审计；不通过项目成员分配获得",
    ),
    ROLE_REDTEAM: (
        "红方",
        SCOPE_PROJECT,
        "项目级红方：被分配项目的红方工作区、授权范围内的任务与结果",
    ),
    ROLE_BLUETEAM: (
        "蓝方",
        SCOPE_PROJECT,
        "项目级蓝方：被分配项目的防御数据、告警与响应记录",
    ),
    ROLE_OBSERVER: (
        "观察方",
        SCOPE_PROJECT,
        "项目级只读：被分配项目的红蓝数据、事件与证据，禁止任何写操作",
    ),
}

# 项目级角色（可以出现在 project_memberships 里）
PROJECT_ROLE_CODES: Tuple[str, ...] = (ROLE_REDTEAM, ROLE_BLUETEAM, ROLE_OBSERVER)

# --- 权限码 ---
# code -> (显示名, 说明)
PERMISSIONS: Dict[str, Tuple[str, str]] = {
    # 工作区访问
    "workspace.redteam.read": ("红方工作区读取", "进入红方工作区、查看授权范围内的红方数据"),
    "workspace.redteam.write": ("红方工作区写入", "在红方工作区内创建/修改业务数据"),
    "workspace.blueteam.read": ("蓝方工作区读取", "进入蓝方工作区、查看防御数据"),
    "workspace.blueteam.write": ("蓝方工作区写入", "处理蓝方告警、事件与响应"),
    "workspace.observer.read": ("观察方只读", "跨工作区只读查看红蓝数据与事件"),
    # 项目
    "project.read": ("项目读取", "查看自己有权访问的项目"),
    "project.create": ("项目创建", "新建测试项目"),
    "project.update": ("项目修改", "修改项目基础信息与授权范围"),
    "project.manage_members": ("项目成员管理", "分配/移除项目成员与项目角色"),
    # 任务
    "task.read": ("任务读取", "查看任务、步骤与执行结果"),
    "task.create": ("任务创建", "创建测试任务"),
    "task.update": ("任务修改", "修改任务配置与状态"),
    "task.approve": ("任务审批", "审批任务申请"),
    # 环境与凭据
    "environment.read": ("环境读取", "查看测试环境、目标与检查记录"),
    "environment.manage": ("环境管理", "登记/修改测试环境与目标"),
    "credential.read": ("凭据读取", "查看凭据引用（不返回明文）"),
    "credential.manage": ("凭据管理", "新增/轮换/停用凭据引用"),
    # 靶场 / 设备
    "range.read": ("靶场读取", "查看靶场目标、检查与授权判定"),
    "range.manage": ("靶场管理", "登记靶场目标、发起连接检查"),
    "device.read": ("设备读取", "查看设备测试中心登记的设备与事件"),
    "device.manage": ("设备管理", "登记设备、处理同意与任务"),
    # 信息结果
    "info_record.read": ("信息结果读取", "查看信息获取能力与结果记录"),
    "info_record.review": ("信息结果审核", "审核信息结果是否可以留存"),
    # 证据与报告
    "evidence.read": ("证据读取", "查看证据记录与文件"),
    "report.read": ("报告读取", "查看与导出报告"),
    # 统一发现项（TASK-FIND-001 / 0028）
    "finding.read": ("发现项读取", "查看项目内的统一发现项、生命周期与证据关联"),
    "finding.manage": (
        "发现项处置",
        "更新发现项状态（确认/接受/已修复/复测通过/忽略/误报）、分配处理人与记录处置说明",
    ),
    # 蓝方业务
    "alert.read": ("告警读取", "查看蓝方告警"),
    "incident.read": ("事件读取", "查看蓝方安全事件"),
    "incident.update": ("事件处置", "更新蓝方事件状态与处置记录"),
    "response.read": ("响应读取", "查看响应任务"),
    "response.approve": ("响应审批", "审批响应处置动作"),
    # 工具与执行
    "tool.read": ("工具读取", "查看工具/能力目录"),
    "tool.manage": ("工具管理", "导入与维护工具"),
    "execution.read": ("执行读取", "查看执行任务与步骤结果"),
    "execution.run": ("执行发起", "发起真实工具调用与执行"),
    # 执行节点（TASK-NODE-001 / 0030）
    "node.read": ("执行节点读取", "查看执行节点的注册信息、在线状态、心跳与能力标签"),
    "node.manage": (
        "执行节点管理",
        "注册/停用执行节点、轮换节点令牌、查看节点注册与状态变更历史（平台级基础设施，仅全局管理员）",
    ),
    # 本地模型中心（TASK-LOCAL-AI-P3-001 / 0036）
    "model.read": ("模型读取", "查看自己有权访问的模型制品、版本、实例、能力与测试记录"),
    "model.manage": ("模型管理", "扫描模型存储目录、登记/更新/注销模型与文件校验（平台级管理操作）"),
    "model.execute": ("模型执行", "在已授权项目内创建模型实例、加载/停止实例与发起真实推理测试"),
    # 统一 Provider 与 Model Router（TASK-LOCAL-AI-P4-001）
    "provider.read": ("Provider 读取", "查看 Provider 配置、模型绑定、健康状态与调用记录"),
    "provider.manage": ("Provider 管理", "创建/修改/启用/禁用 Provider 配置与模型绑定（平台级管理操作）"),
    # 平台与审计
    "platform.read": ("平台结构读取", "查看平台结构目录与接口矩阵"),
    # 开发与运维控制中心（TASK-AUTH-002 / 0025）
    "developer.center.read": (
        "开发中心系统监控读取",
        "查看端点快照、全站调用记录、系统审计等**全局系统监控**数据（平台级，不含项目业务数据）",
    ),
    "developer.center.project.read": (
        "开发中心项目业务监控读取",
        "查看自己所属项目的任务、执行、证据、审计与统计（项目级业务监控，按项目范围过滤）",
    ),
    "developer.center.project.manage": (
        "项目源码档案管理",
        "登记/修改项目源码关联与触发**静态**源码扫描（项目级写权限：必须在目标项目上有有效成员关系，"
        "不因拥有全局管理身份而获得其他项目的管理权）",
    ),
    "audit.read": ("审计读取", "查看审计日志"),
    "audit.export": ("审计导出", "导出审计日志"),
    # 用户与角色
    "user.read": ("用户读取", "查看用户列表"),
    "user.manage": ("用户管理", "创建/禁用/修改用户"),
    "role.read": ("角色读取", "查看角色与权限矩阵"),
    "role.manage": ("角色管理", "创建/修改角色"),
    "role.assign": ("角色分配", "为用户分配全局或项目角色"),
    "permission.read": ("权限读取", "查看权限码"),
    "permission.manage": ("权限管理", "维护权限码"),
}

ALL_PERMISSION_CODES: Tuple[str, ...] = tuple(PERMISSIONS.keys())

_REDTEAM_PERMISSIONS = (
    "workspace.redteam.read",
    "workspace.redteam.write",
    "project.read",
    "task.read",
    "task.create",
    "task.update",
    "environment.read",
    "credential.read",
    "range.read",
    "device.read",
    "device.manage",
    "info_record.read",
    "evidence.read",
    "report.read",
    # 发现项：红方既是产出方也是处置方（TASK-FIND-001）
    "finding.read",
    "finding.manage",
    "tool.read",
    "execution.read",
    "execution.run",
    "node.read",
    "platform.read",
    "developer.center.project.read",
    # 本地模型中心：红方在所属项目内可读取并执行模型实例（全局模型管理仍仅全局管理员）
    "model.read",
    "model.execute",
    "provider.read",
)

_BLUETEAM_PERMISSIONS = (
    "workspace.blueteam.read",
    "workspace.blueteam.write",
    "project.read",
    # 蓝方需要看红方任务/事件做红蓝关联，但只有读：不能创建、审批、执行红方任务
    "task.read",
    "alert.read",
    "incident.read",
    "incident.update",
    "response.read",
    "response.approve",
    "evidence.read",
    "report.read",
    # 蓝方只读：做红蓝关联时需要看红方发现项，但不能替红方处置
    "finding.read",
    # 蓝方需要看红方执行记录才能做红蓝关联（只读）
    "execution.read",
    "node.read",
    "platform.read",
    "developer.center.project.read",
    # 本地模型中心：蓝方只读
    "model.read",
    "provider.read",
)

_OBSERVER_PERMISSIONS = (
    "workspace.observer.read",
    "project.read",
    "task.read",
    "range.read",
    "device.read",
    "info_record.read",
    "evidence.read",
    "report.read",
    # 观察方只读发现项
    "finding.read",
    "alert.read",
    "incident.read",
    "response.read",
    # 观察方查看红方活动台账/执行记录（只读）
    "execution.read",
    "node.read",
    "platform.read",
    "developer.center.project.read",
    # 本地模型中心：观察方只读
    "model.read",
    "provider.read",
)

# 角色 -> 权限码
ROLE_PERMISSIONS: Dict[str, Tuple[str, ...]] = {
    ROLE_SUPERADMIN: ALL_PERMISSION_CODES,
    ROLE_REDTEAM: _REDTEAM_PERMISSIONS,
    ROLE_BLUETEAM: _BLUETEAM_PERMISSIONS,
    ROLE_OBSERVER: _OBSERVER_PERMISSIONS,
}

# 旧字段兼容：`users.role='admin'`（非 is_superuser）保留原有管理能力，
# 但**不**获得新增的账号/角色管理能力，也不自动获得任何项目的红/蓝身份。
LEGACY_ADMIN_ROLE = "admin"
LEGACY_ADMIN_PERMISSIONS: Tuple[str, ...] = tuple(
    code
    for code in ALL_PERMISSION_CODES
    if code
    not in {
        "user.manage",
        "role.manage",
        "role.assign",
        "permission.manage",
        "project.manage_members",
        "project.create",
    }
)

# 写操作权限码（观察方永远没有这些码；中间件与依赖共用）
WRITE_PERMISSION_CODES: Tuple[str, ...] = tuple(
    code for code in ALL_PERMISSION_CODES if code.endswith(".write") or code in {
        "project.create",
        "project.update",
        "project.manage_members",
        "task.create",
        "task.update",
        "task.approve",
        "environment.manage",
        "credential.manage",
        "range.manage",
        "device.manage",
        "info_record.review",
        "incident.update",
        "response.approve",
        "finding.manage",
        "tool.manage",
        "execution.run",
        "node.manage",
        "developer.center.project.manage",
        "audit.export",
        "user.manage",
        "role.manage",
        "role.assign",
        "permission.manage",
        "model.manage",
        "model.execute",
    }
)
