"""AI Red Team - ORM 模型

映射到现有 SQLite 表 + Phase 2 新增表。
主键统一为 TEXT (UUID 字符串)，与数据库现有结构一致。
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    String,
    Text,
    Boolean,
    Integer,
    BigInteger,
    DateTime,
    Float,
    JSON,
    ForeignKey,
    UniqueConstraint,
    Index,
    text,
    func,
)
from sqlalchemy.orm import relationship

from backend.db.base import Base


def _utcnow():
    return datetime.now(timezone.utc)


def _new_uuid():
    return str(uuid.uuid4())


# --- 用户 / 权限 ---

class Users(Base):
    """用户表"""
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_new_uuid)
    username = Column(String, unique=True, nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    # 显示名（迁移 0017）：界面展示用的中文名（如「夜灵」），登录仍用 username；可空。
    display_name = Column(String(100), nullable=True)
    is_superuser = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    # 平台角色（迁移 0009 / 0018）：admin = 管理员，observer = 只读观察用户，
    # operator = 普通测试用户（只能在被授予的模块里做测试类写操作）。
    # 历史 is_superuser=True 的用户在迁移中被回填为 admin；新注册用户默认 observer。
    role = Column(String(20), default="observer", nullable=False)
    # 模块权限（迁移 0018）：["redteam", "crawler", "analysis", ...]；
    # 空/None 表示不额外授权（admin 与 superuser 不受此列限制）。
    permissions = Column(JSON, nullable=True)
    date_joined = Column(DateTime, default=_utcnow, nullable=False)
    last_login = Column(DateTime, nullable=True)

    roles = relationship("UserRoles", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User {self.username}>"


class Roles(Base):
    """角色表

    迁移 0024 增补（四身份正式建模）：
    - `code`：稳定的系统角色代码 `superadmin / redteam / blueteam / observer`，
      业务判断只认 code，不认可改的显示名 `name`。
    - `scope`：`GLOBAL` 只用于 superadmin（全局身份）；`PROJECT` 用于
      redteam / blueteam / observer（项目级身份，靠 project_memberships 分配）。
    """
    __tablename__ = "roles"

    id = Column(String, primary_key=True, default=_new_uuid)
    name = Column(String, unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_system_role = Column(Boolean, default=False, nullable=False)
    # 迁移 0024：系统角色代码与作用域（可空，兼容历史数据；种子数据会回填）
    code = Column(String(40), unique=True, nullable=True, index=True)
    scope = Column(String(20), nullable=False, default="PROJECT")

    user_roles = relationship("UserRoles", back_populates="role", cascade="all, delete-orphan")
    permissions = relationship(
        "RolePermissions", back_populates="role", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Role {self.code or self.name}>"


class Permissions(Base):
    """权限表"""
    __tablename__ = "permissions"

    id = Column(String, primary_key=True, default=_new_uuid)
    name = Column(String, unique=True, nullable=False, index=True)
    codename = Column(String, unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)

    roles = relationship("RolePermissions", back_populates="permission", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Permission {self.codename}>"


class RolePermissions(Base):
    """角色-权限关联表（迁移 0024 新建）

    历史三张表（roles / user_roles / permissions）之间**没有**角色到权限的关联，
    只有"用户挂角色"和"权限独立存在"两段，无法表达 RBAC。本表补上这一段。
    """
    __tablename__ = "role_permissions"

    role_id = Column(String, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id = Column(
        String, ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )
    granted_at = Column(DateTime, default=_utcnow, nullable=False)

    role = relationship("Roles", back_populates="permissions")
    permission = relationship("Permissions", back_populates="roles")


class UserRoles(Base):
    """用户-角色关联表（全局角色，如 superadmin）"""
    __tablename__ = "user_roles"

    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id = Column(String, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    assigned_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("Users", back_populates="roles")
    role = relationship("Roles", back_populates="user_roles")


class ProjectMemberships(Base):
    """项目成员关系（迁移 0024 新建）

    身份（角色）与项目分开：同一个用户可以在项目 A 是 redteam、项目 B 是
    blueteam、项目 C 是 observer。访问范围 = 有效成员关系指向的项目。

    - `campaign_id` → `test_campaigns.id`（项目内部 id）
    - `role_id` 只允许 `roles.scope='PROJECT'`（superadmin 不走这张表）
    - `is_active=False` 的成员关系立即失去访问权
    """
    __tablename__ = "project_memberships"
    __table_args__ = (
        UniqueConstraint("campaign_id", "user_id", "role_id", name="uq_project_membership"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    campaign_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id = Column(
        String, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_active = Column(Boolean, default=True, nullable=False)
    assigned_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    campaign = relationship("TestCampaigns")
    user = relationship("Users", foreign_keys=[user_id])
    role = relationship("Roles")

    def __repr__(self):
        return f"<ProjectMembership {self.campaign_id}:{self.user_id}>"


# --- 项目 / 任务 / 环境 ---

class TestCampaigns(Base):
    """测试项目（campaign）表 —— 对应现有 test_campaigns 表"""
    __tablename__ = "test_campaigns"

    id = Column(String, primary_key=True, default=_new_uuid)
    campaign_id = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    scope = Column(JSON, nullable=True)
    status = Column(String(20), default="planned", nullable=False)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    def __repr__(self):
        return f"<TestCampaign {self.campaign_id}>"


class TestTasks(Base):
    """测试任务表 —— 对应现有 test_tasks 表"""
    __tablename__ = "test_tasks"

    id = Column(String, primary_key=True, default=_new_uuid)
    task_id = Column(String(50), unique=True, nullable=False, index=True)
    campaign_id = Column(String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True)
    name = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    platform = Column(String(20), nullable=True)
    scope = Column(JSON, nullable=True)
    technique = Column(String(100), nullable=True)
    status = Column(String(20), default="PLANNED", nullable=False)
    ai_agent_id = Column(String, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approved_by = Column(String, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    evidence_requirements = Column(JSON, nullable=True, default=dict)
    priority = Column(Integer, default=5)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    # --- Phase 2 攻方能力新增字段（由 Alembic 迁移 0002 添加） ---
    environment_id = Column(String, nullable=True)
    scenario_id = Column(String, nullable=True)
    tool_id = Column(String, nullable=True)
    target = Column(String(255), nullable=True)
    created_by = Column(String, nullable=True)
    updated_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    paused_at = Column(DateTime, nullable=True)
    reject_reason = Column(Text, nullable=True)
    policy_decision = Column(String(20), nullable=True)

    # --- 三级攻防模式（Alembic 迁移 0013）：任务创建时冻结当时的模式与策略版本 ---
    laboratory_id = Column(String, nullable=True, index=True)
    operation_mode = Column(String(4), nullable=True)          # L1 / L2 / L3
    mode_policy_version = Column(String(50), nullable=True)    # MPV-XXXXXXXX

    def __repr__(self):
        return f"<TestTask {self.task_id}>"


class TestEnvironments(Base):
    """测试环境表 —— Phase 2 新增表"""
    __tablename__ = "test_environments"

    id = Column(String, primary_key=True, default=_new_uuid)
    environment_id = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    env_type = Column(String(30), nullable=False)  # local / container / node / isolated_network
    isolation_level = Column(String(30), nullable=True)
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), default="inactive", nullable=False)
    config = Column(JSON, nullable=True)
    network_cidr = Column(String(64), nullable=True)
    description = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    # --- Phase 2 攻方能力新增字段（由 Alembic 迁移 0002 添加） ---
    authorization_status = Column(String(20), default="pending", nullable=True)
    authorized_by = Column(String, nullable=True)
    authorization_reference = Column(String(100), nullable=True)
    authorization_expires_at = Column(DateTime, nullable=True)
    isolation_verified = Column(Boolean, default=False, nullable=True)
    last_check_status = Column(String(20), nullable=True)
    last_check_at = Column(DateTime, nullable=True)
    # --- 隔离验证证据（Alembic 迁移 0006）：没有真实证据不得标记 isolation_verified ---
    isolation_evidence = Column(JSON, nullable=True)
    isolation_verified_at = Column(DateTime, nullable=True)
    # --- 环境连接中心（Alembic 迁移 0008）：只保存凭据引用（credentials.id），绝不保存密钥 ---
    credential_ref = Column(String, nullable=True)
    # --- 环境识别（Alembic 迁移 0011）：被动识别到的系统/服务/依赖/可用能力 ---
    recognition = Column(JSON, nullable=True)
    recognized_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<TestEnvironment {self.environment_id}>"


class Credentials(Base):
    """凭据引用表（环境连接中心）——只保存"到哪里取秘密"的引用，不保存秘密本身。

    provider=windows_credential_manager 时 reference 为凭据管理器目标名；
    provider=env 时为环境变量名；provider=file 时为文件路径；provider=external 时为外部说明。
    任何情况下接口都不接受、不回显 password / private_key / token 之类的明文字段。
    """
    __tablename__ = "credentials"

    id = Column(String, primary_key=True, default=_new_uuid)
    credential_id = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    kind = Column(String(30), nullable=False)  # ssh_key / password / api_token / agent_token
    provider = Column(String(40), nullable=False)  # windows_credential_manager / env / file / external
    reference = Column(String(255), nullable=False)  # 指向秘密的引用，不是秘密
    username = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    secret_fingerprint = Column(String(64), nullable=True)  # 管理员提供的 SHA-256，仅用于轮换比对
    status = Column(String(20), default="active", nullable=False)  # active / disabled
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)
    rotated_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    last_used_by = Column(String, nullable=True)

    def __repr__(self):
        return f"<Credential {self.credential_id}>"




# --- Phase 2 攻方能力新增表 ---

class EnvironmentTargets(Base):
    """测试环境登记的测试目标"""
    __tablename__ = "environment_targets"

    id = Column(String, primary_key=True, default=_new_uuid)
    target_id = Column(String(50), unique=True, nullable=False, index=True)
    environment_id = Column(String, ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    target_type = Column(String(30), nullable=False)  # web_service / auth_service / receiver_endpoint
    address = Column(String(255), nullable=False)  # host 或完整 URL
    port = Column(Integer, nullable=True)
    path = Column(String(255), nullable=True)
    protocol = Column(String(10), default="http", nullable=True)
    enabled = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    # --- 检查通过时解析并固定的目标 IP（Alembic 迁移 0006）：执行前用于检测地址漂移 ---
    verified_ips = Column(JSON, nullable=True)
    verified_at = Column(DateTime, nullable=True)


class EnvironmentChecks(Base):
    """环境隔离 / 连通性检查记录"""
    __tablename__ = "environment_checks"

    id = Column(String, primary_key=True, default=_new_uuid)
    check_id = Column(String(50), unique=True, nullable=False, index=True)
    environment_id = Column(String, ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False)  # passed / failed
    checks = Column(JSON, nullable=True)  # 各项检查结果
    results = Column(JSON, nullable=True)  # 各目标连通性结果
    checked_by = Column(String, nullable=True)
    checked_at = Column(DateTime, default=_utcnow, nullable=False)


class AttackScenarios(Base):
    """攻击模拟场景库"""
    __tablename__ = "attack_scenarios"

    id = Column(String, primary_key=True, default=_new_uuid)
    scenario_id = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    category = Column(String(50), nullable=False, index=True)
    version = Column(String(20), default="1.0", nullable=False)
    description = Column(Text, nullable=True)
    execution_conditions = Column(JSON, nullable=True)
    allowed_tools = Column(JSON, nullable=True)
    authorization_requirement = Column(String(30), default="task-approval", nullable=False)
    expected_result = Column(Text, nullable=True)
    evidence_requirements = Column(JSON, nullable=True)
    risk_level = Column(String(20), default="low", nullable=False)
    status = Column(String(20), default="active", nullable=False)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)


class TestTools(Base):
    """已登记的安全测试工具（插件）"""
    __tablename__ = "test_tools"

    id = Column(String, primary_key=True, default=_new_uuid)
    tool_id = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    category = Column(String(50), nullable=True)
    purpose = Column(Text, nullable=True)
    version = Column(String(20), nullable=False)
    plugin_key = Column(String(50), unique=True, nullable=False, index=True)
    runtime = Column(String(50), nullable=True)
    environment_requirements = Column(JSON, nullable=True)
    authorization_requirement = Column(String(30), default="task-approval", nullable=False)
    resource_limits = Column(JSON, nullable=True)
    timeout_seconds = Column(Integer, default=10)
    execution_status = Column(String(20), default="available", nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    risk_level = Column(String(20), default="low", nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)


class PolicyEvaluations(Base):
    """Policy Engine 策略检查记录"""
    __tablename__ = "policy_evaluations"

    id = Column(String, primary_key=True, default=_new_uuid)
    evaluation_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, nullable=True, index=True)
    campaign_id = Column(String, nullable=True)
    stage = Column(String(20), nullable=False)  # create / submit / approve / execute
    decision = Column(String(20), nullable=False)  # allow / deny / requires_approval
    checks = Column(JSON, nullable=True)
    reasons = Column(JSON, nullable=True)
    evaluated_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class TaskApprovals(Base):
    """任务审批记录"""
    __tablename__ = "task_approvals"

    id = Column(String, primary_key=True, default=_new_uuid)
    approval_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(20), nullable=False)  # submitted / approved / rejected
    actor_id = Column(String, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class TaskEvents(Base):
    """统一测试事件记录（计划 / 审批 / 尝试 / 实际执行 / 检测 / 拦截 / 失败）"""
    __tablename__ = "task_events"

    id = Column(String, primary_key=True, default=_new_uuid)
    event_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, nullable=True, index=True)
    campaign_id = Column(String, nullable=True, index=True)
    event_category = Column(String(50), nullable=True)
    event_type = Column(String(50), nullable=True)
    source = Column(String(50), nullable=True)
    action = Column(String(100), nullable=True)
    status = Column(String(20), nullable=True)
    message = Column(Text, nullable=True)
    payload = Column(JSON, nullable=True)
    evidence_ids = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class TaskExecutions(Base):
    """任务实际执行历史"""
    __tablename__ = "task_executions"

    id = Column(String, primary_key=True, default=_new_uuid)
    execution_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    runner_key = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False)  # executed / failed / blocked
    attempt_number = Column(Integer, default=1, nullable=False)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    output_summary = Column(Text, nullable=True)
    output = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class TaskSteps(Base):
    """任务执行步骤（Phase 1.4）：一次执行内的有序步骤状态、耗时与错误

    步骤是"可观测性"的最小单位：策略校验、执行前纵深校验、Runner 执行、证据归档，
    每步独立记录开始/结束时间、状态与错误，任务状态不再只能靠整体 status 推断。
    """
    __tablename__ = "task_steps"

    id = Column(String, primary_key=True, default=_new_uuid)
    step_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(String(50), nullable=True, index=True)
    step_no = Column(Integer, nullable=False)
    name = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False, default="PLANNED")
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    log_ref = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class EvidenceRecords(Base):
    """原始证据记录 —— 映射现有 evidence_records 表（原始文件独立保存，禁止业务覆盖）"""
    __tablename__ = "evidence_records"

    id = Column(String, primary_key=True, default=_new_uuid)
    evidence_id = Column(String(50), unique=True, nullable=False, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=True)
    event_id = Column(String(50), nullable=False)
    marker_id = Column(String(50), nullable=True)
    file_hash = Column(String(64), nullable=False)
    file_size = Column(Integer, nullable=True)
    data_type = Column(String(50), nullable=False)
    access_status = Column(String(20), default="none")
    transfer_status = Column(String(20), default="none")
    received_at = Column(DateTime, nullable=True)
    original_hash_at_capture = Column(String(64), nullable=False)
    hash_verification_status = Column(String(20), default="pending")
    source_platform = Column(String(20), nullable=False)
    source_device_id = Column(String, nullable=False)
    captured_at = Column(DateTime, default=_utcnow)
    captured_by = Column(String(50), nullable=False)
    storage_location = Column(String(100), nullable=False)
    storage_path = Column(String(255), nullable=False)
    # --- 关联具体一次执行（Alembic 迁移 0006）：task_executions.execution_id ---
    execution_id = Column(String(50), nullable=True, index=True)

# --- Alembic 迁移 0010：攻方能力统一接口 + 工具接入中心 ---

class CapabilityCatalog(Base):
    """攻方能力目录（统一接口）。

    每条能力都必须声明：类别、攻击阶段、执行方式（静态检查 / 行为模拟 / 隔离验证）、
    真实的 runner_key 或 None、状态 available / planned。
    `planned` 的能力只是目录占位，接口不会假装它能执行。
    """
    __tablename__ = "capability_catalog"

    id = Column(String, primary_key=True, default=_new_uuid)
    capability_key = Column(String(60), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    category = Column(String(30), nullable=False)  # network / web / data / mobile / malware / vuln / identity / chain
    attack_stage = Column(String(40), nullable=False)  # recon / initial_access / execution / ...
    kind = Column(String(30), nullable=False)  # static_check / behavior_sim / isolated_validation
    risk_level = Column(String(20), default="medium", nullable=False)
    runner_key = Column(String(60), nullable=True)
    status = Column(String(20), default="planned", nullable=False)  # available / planned
    description = Column(Text, nullable=True)
    input_contract = Column(JSON, nullable=True)
    output_contract = Column(JSON, nullable=True)
    evidence_types = Column(JSON, nullable=True)
    requires_authorization = Column(Boolean, default=True, nullable=False)
    # 0014：给执行页面用的自然语言描述（不暴露技术合同给操作者）
    plain_purpose = Column(Text, nullable=True)  # 这条能力用大白话做什么
    plain_results = Column(Text, nullable=True)  # 跑完能拿到什么结果
    requires_tools = Column(JSON, nullable=True)  # 依赖的外部工具 key（缺了就 blocked）
    plan_hint = Column(Text, nullable=True)  # 在方案里的位置说明
    probe_key = Column(String(60), nullable=True)  # 进程内探针（与 runner_key 二选一）
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Capability {self.capability_key}>"


class AttackTools(Base):
    """攻方/防御/靶场/逆向 工具台账（真实探测本机是否存在，不猜）。

    状态只有 installed / not_installed 两种，由 `shutil.which` + 版本命令真实探测得出；
    `plain_purpose` / `plain_results` 用于执行页面用大白话解释“这工具是干什么的、能拿到什么”。
    """
    __tablename__ = "attack_tools"

    id = Column(String, primary_key=True, default=_new_uuid)
    tool_key = Column(String(60), unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    group_key = Column(String(30), nullable=False, index=True)  # offense / defense / lab / reverse / base
    phase = Column(String(40), nullable=False)
    plain_purpose = Column(Text, nullable=True)
    plain_results = Column(Text, nullable=True)
    binary_candidates = Column(JSON, nullable=True)
    exec_mode = Column(String(20), default="cli", nullable=False)  # cli / api / rpc / agent / manual / none
    status = Column(String(20), default="not_installed", nullable=False, index=True)
    detected_path = Column(String, nullable=True)
    detected_version = Column(String(120), nullable=True)
    probe_command = Column(String, nullable=True)
    last_probe_at = Column(DateTime, nullable=True)
    safety_note = Column(Text, nullable=True)
    doc_source = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    # --- TASK-TOOL-001 / 0033：15 态生命周期与元数据 -------------------------------
    # 状态只能由 `services/tool_state.py` 的状态机推进（前端只能提交 action）。
    lifecycle_state = Column(String(24), default="REGISTERED", nullable=False, index=True)
    state_changed_at = Column(DateTime, nullable=True)
    state_changed_by = Column(String(120), nullable=True)
    enabled = Column(Boolean, default=True, nullable=False)  # 人工闸门，独立于 lifecycle_state
    installed_version = Column(String(120), nullable=True)
    install_method = Column(String(32), nullable=True)  # binary / package_manager / container / service / builtin
    platforms = Column(JSON, nullable=True)  # ["windows","linux"]
    dependencies = Column(JSON, nullable=True)  # [{"name","kind","required"}]
    input_schema = Column(JSON, nullable=True)  # JSON Schema
    output_schema = Column(JSON, nullable=True)  # JSON Schema
    timeout_seconds = Column(Integer, nullable=True)
    resource_budget = Column(JSON, nullable=True)  # {"max_output_bytes","max_requests","max_seconds"}
    required_capabilities = Column(JSON, nullable=True)  # ["http","dns","tls","nmap","zap","host_audit"]
    health_check_method = Column(String(40), nullable=True)  # path_probe / http_probe / service_probe / builtin
    artifact_hash = Column(String(128), nullable=True)  # 安装产物校验哈希（无产物时为空，不编造）
    last_error = Column(Text, nullable=True)

    def __repr__(self):
        return f"<AttackTool {self.tool_key}:{self.lifecycle_state}>"


class ToolStateEvents(Base):
    """工具状态迁移账本（只追加；TASK-TOOL-001 / 0033）。

    每次状态推进都留一行：谁（actor）、什么动作、从哪到哪、结果、错误原文。
    前端不能直接改 `attack_tools.lifecycle_state`，只能提交动作，由服务端判定合法性。
    """

    __tablename__ = "tool_state_events"

    id = Column(String, primary_key=True, default=_new_uuid)
    event_ref = Column(String(40), unique=True, nullable=False, index=True)
    tool_pk = Column(String, ForeignKey("attack_tools.id", ondelete="CASCADE"), nullable=False, index=True)
    from_state = Column(String(24), nullable=True)
    to_state = Column(String(24), nullable=False)
    action = Column(String(40), nullable=False)
    result = Column(String(16), nullable=False, default="ok")  # ok / rejected / failed
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(120), nullable=True)
    reason = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class ToolExecutionRuns(Base):
    """工具真实执行记录（只追加；TASK-TOOL-001 / 0033）。

    一行 = 一次通过统一执行引擎发起的工具调用。失败也留行，`error` 记原文。
    `result` 是 `tool-result/1.0` 标准结构；`artifacts` 记原始输出的 SHA-256 与字节数，
    用于事后复核「确实跑过、结果没被改过」。
    """

    __tablename__ = "tool_execution_runs"

    id = Column(String, primary_key=True, default=_new_uuid)
    run_ref = Column(String(40), unique=True, nullable=False, index=True)
    tool_pk = Column(String, ForeignKey("attack_tools.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_key = Column(String(60), nullable=False, index=True)
    tool_version = Column(String(120), nullable=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    environment_id = Column(
        String, ForeignKey("test_environments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_id = Column(String(64), nullable=True)
    status = Column(String(20), nullable=False, index=True)  # QUEUED/RUNNING/SUCCEEDED/FAILED/BLOCKED/TIMEOUT
    state_at_start = Column(String(24), nullable=True)
    params = Column(JSON, nullable=True)
    command = Column(JSON, nullable=True)
    exit_code = Column(Integer, nullable=True)
    raw_stdout = Column(Text, nullable=True)
    raw_stderr = Column(Text, nullable=True)
    result = Column(JSON, nullable=True)
    artifacts = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    worker_ref = Column(String(60), nullable=True)
    requested_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    # TASK-EXECUTION-004：在途预算预留（跨线程/重启结算，结算后清空）
    budget_reservation = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class AnalysisRuns(Base):
    """“输入目标 → 方案分析 → 执行 → 结果”的运行记录。

    plan 保存当时的完整方案快照（自然语言步骤 + 是否可执行 + 缺什么工具），
    results 保存逐步真实执行结果；两者都是 JSON，避免结果结构漂移导致读不出来。
    """
    __tablename__ = "analysis_runs"

    id = Column(String, primary_key=True, default=_new_uuid)
    run_id = Column(String(50), unique=True, nullable=False, index=True)
    # TASK-AUTH-002 / 0025：项目归属；NULL = 待归属（历史数据不自动猜测，由全局管理员确认归属）
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    input_type = Column(String(20), nullable=False)  # url / domain / ip / cidr / region
    input_value = Column(String(500), nullable=False)
    environment_id = Column(String, nullable=True)
    environment_ref = Column(String(50), nullable=True)
    operation_mode = Column(String(4), nullable=True)
    status = Column(String(20), nullable=False, default="PLANNED", index=True)  # PLANNED/EXECUTED/PARTIAL/BLOCKED/ERROR
    plan = Column(JSON, nullable=True)
    results = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)
    step_total = Column(Integer, default=0, nullable=False)
    step_executed = Column(Integer, default=0, nullable=False)
    step_blocked = Column(Integer, default=0, nullable=False)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    finished_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<AnalysisRun {self.run_id}:{self.status}>"


class ToolImports(Base):
    """工具接入单：上传/登记的待审工具与静态分析结论。

    平台只做静态识别（语言、入口、依赖、风险特征、SHA-256），
    不执行上传的代码；健康检查只针对已注册的内置 Runner 适配。
    """
    __tablename__ = "tool_imports"

    id = Column(String, primary_key=True, default=_new_uuid)
    import_id = Column(String(50), unique=True, nullable=False, index=True)
    filename = Column(String, nullable=False)
    stored_path = Column(String, nullable=True)
    size_bytes = Column(Integer, default=0, nullable=False)
    sha256 = Column(String(64), nullable=False)
    language = Column(String(30), nullable=True)
    entrypoint = Column(String, nullable=True)
    dependencies = Column(JSON, nullable=True)
    risk_flags = Column(JSON, nullable=True)
    capability_tags = Column(JSON, nullable=True)
    declared_plugin_key = Column(String(60), nullable=True)
    declared_category = Column(String(40), nullable=True)
    status = Column(String(20), default="pending_review", nullable=False)  # pending_review / approved / rejected
    health_check = Column(JSON, nullable=True)
    reviewer = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    def __repr__(self):
        return f"<ToolImport {self.import_id}>"


# --- Alembic 迁移 0012：测试报告（reports） ---

class Reports(Base):
    """测试报告：由真实任务执行记录与证据生成，不允许手工填写结论。

    设计口径：
    - 一个报告只能来自一次已执行（EXECUTED）的任务执行记录；
    - content 保存结构化快照（项目/环境/目标/任务/执行/步骤/证据/发现/完整性校验），
      生成后不可修改，重新生成会产出新报告（保留历史）；
    - content_hash 是规范化 JSON 的 SHA-256，用于验证报告未被篡改；
    - 报告不复制证据原文，只引用 evidence_id 与 file_hash，避免二次扩散敏感内容。
    """
    __tablename__ = "reports"

    id = Column(String, primary_key=True, default=_new_uuid)
    report_id = Column(String(50), unique=True, nullable=False, index=True)
    report_type = Column(String(30), default="task_execution", nullable=False)
    format_version = Column(Integer, default=1, nullable=False)
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    environment_id = Column(String, ForeignKey("test_environments.id", ondelete="SET NULL"), nullable=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id = Column(String(50), nullable=True, index=True)
    title = Column(String, nullable=False)
    status = Column(String(20), default="generated", nullable=False)  # generated / failed
    content = Column(JSON, nullable=True)
    content_hash = Column(String(64), nullable=True)
    evidence_count = Column(Integer, default=0, nullable=False)
    step_count = Column(Integer, default=0, nullable=False)
    generated_by = Column(String, nullable=True)
    generated_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    notes = Column(Text, nullable=True)

    def __repr__(self):
        return f"<Report {self.report_id}>"


# --- 三级攻防模式（Alembic 迁移 0013） ---

class Laboratories(Base):
    """授权实验室：三级模式的物理/网络边界。

    设计口径：
    - 一个实验室绑定一个已登记测试环境（environment_id），模式只能在该环境范围内生效；
    - max_mode 是该实验室被允许达到的最高模式（1/2/3），由管理员按真实隔离能力登记；
    - snapshot_backend 记录可销毁靶场的真实后端（none/docker/vm），L3 必须要求非 none
      且 restore_verified_at 在有效期内；没有后端就不允许 L3，不允许口头声明。
    """
    __tablename__ = "laboratories"

    id = Column(String, primary_key=True, default=_new_uuid)
    laboratory_id = Column(String(50), unique=True, nullable=False, index=True)
    # TASK-AUTH-002 / 0025：项目归属（同时可从 environment_id 推导，NULL = 待归属）
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    environment_id = Column(String, ForeignKey("test_environments.id", ondelete="CASCADE"), nullable=False, index=True)
    isolation_kind = Column(String(30), default="loopback", nullable=False)  # loopback / container / isolated_network / vm
    max_mode = Column(Integer, default=1, nullable=False)                    # 1 / 2 / 3
    snapshot_backend = Column(String(20), default="none", nullable=False)    # none / docker / vm
    snapshot_reference = Column(String(255), nullable=True)                  # 镜像名或快照标识
    restore_verified_at = Column(DateTime, nullable=True)
    restore_verified_by = Column(String, nullable=True)
    restore_evidence = Column(JSON, nullable=True)
    budget = Column(JSON, nullable=True)  # max_requests_per_task / max_steps / max_parallel / max_duration_seconds
    status = Column(String(20), default="active", nullable=False)  # active / archived
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Laboratory {self.laboratory_id}>"


class ModePolicyVersions(Base):
    """冻结的模式策略版本：每次切换模式生成一条不可变快照，任务引用其版本号。"""
    __tablename__ = "mode_policy_versions"

    id = Column(String, primary_key=True, default=_new_uuid)
    version = Column(String(50), unique=True, nullable=False, index=True)
    mode = Column(String(4), nullable=False, index=True)
    policy = Column(JSON, nullable=False)
    policy_hash = Column(String(64), nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class OperationModeConfigs(Base):
    """每个实验室当前生效的三级模式（一个实验室一行，切换即更新并写历史）。"""
    __tablename__ = "operation_mode_configs"

    id = Column(String, primary_key=True, default=_new_uuid)
    config_id = Column(String(50), unique=True, nullable=False, index=True)
    laboratory_id = Column(String, ForeignKey("laboratories.id", ondelete="CASCADE"), nullable=False, unique=True)
    current_mode = Column(String(4), default="L1", nullable=False)
    policy_version = Column(String(50), nullable=True)
    mode_since = Column(DateTime, default=_utcnow, nullable=False)
    reason = Column(Text, nullable=True)
    updated_by = Column(String, nullable=True)
    updated_at = Column(DateTime, nullable=True)


class OperationModeHistory(Base):
    """模式切换审计：谁、从什么模式到什么模式、依据哪条策略版本、通过了哪些检查。"""
    __tablename__ = "operation_mode_history"

    id = Column(String, primary_key=True, default=_new_uuid)
    history_id = Column(String(50), unique=True, nullable=False, index=True)
    laboratory_id = Column(String, ForeignKey("laboratories.id", ondelete="CASCADE"), nullable=False, index=True)
    from_mode = Column(String(4), nullable=True)
    to_mode = Column(String(4), nullable=False)
    reason = Column(Text, nullable=True)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String, nullable=True)
    policy_version = Column(String(50), nullable=True)
    checks = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class EgressProfiles(Base):
    """攻击方出口网络配置（代理 / 代理池 API / 出口 IP 查询 / 证书）。

    安全约束：数据库只存"引用与路径"，绝不存代理密码、API Key 或私钥内容：
    - auth_ref      指向环境变量名或凭据引用 ID，运行时才取值；
    - ca_bundle_path / client_cert_path / client_key_path 只存文件路径；
    - is_active     同一种 kind 同时只允许一个启用（切换由服务层保证）。
    """
    __tablename__ = "egress_profiles"

    id = Column(String, primary_key=True, default=_new_uuid)
    profile_id = Column(String(50), unique=True, nullable=False, index=True)
    # TASK-AUTH-002 / 0025：NULL = 全局出口（所有项目共用）或待归属；有值 = 该项目专属出口
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name = Column(String(120), nullable=False)
    kind = Column(String(30), nullable=False, index=True)  # proxy / proxy_pool_api / ip_lookup / certificate
    endpoint = Column(String(500), nullable=True)
    auth_ref = Column(String(200), nullable=True)
    ca_bundle_path = Column(String(500), nullable=True)
    client_cert_path = Column(String(500), nullable=True)
    client_key_path = Column(String(500), nullable=True)
    verify_tls = Column(Boolean, default=True, nullable=False)
    waiver_acknowledged = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False, index=True)
    notes = Column(Text, nullable=True)
    status = Column(String(20), default="unverified", nullable=False)  # unverified / passed / failed
    last_test_at = Column(DateTime, nullable=True)
    last_test_result = Column(JSON, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<EgressProfile {self.profile_id}:{self.kind}:{self.status}>"


class ContentJobs(Base):
    """内容匹配任务：上传一张图片或输入一个名称，在指定范围内真实抓取并比对。

    mode=image    用感知哈希比相似度（threshold 为下限）；
    mode=keyword  比对页面文本与图片 alt。
    region 只有接入外部测绘/搜索数据源才能出结果，未接入时任务状态置 BLOCKED 并写明原因。
    """
    __tablename__ = "content_jobs"

    id = Column(String, primary_key=True, default=_new_uuid)
    job_id = Column(String(50), unique=True, nullable=False, index=True)
    # TASK-AUTH-002 / 0025：项目归属；NULL = 待归属
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    mode = Column(String(20), nullable=False, index=True)  # image / keyword
    query_text = Column(String(500), nullable=True)
    scope = Column(String(500), nullable=True)
    region = Column(String(200), nullable=True)
    threshold = Column(Float(), nullable=True)
    environment_id = Column(String, nullable=True)
    environment_ref = Column(String(50), nullable=True)
    image_sha256 = Column(String(64), nullable=True)
    image_hash = Column(String(64), nullable=True)
    status = Column(String(20), default="PLANNED", nullable=False, index=True)
    summary = Column(Text, nullable=True)
    coverage = Column(JSON, nullable=True)
    results = Column(JSON, nullable=True)
    results_hash = Column(String(64), nullable=True)
    error = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    finished_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<ContentJob {self.job_id}:{self.mode}:{self.status}>"


class ContentMatches(Base):
    """内容匹配命中明细（图片或文本），来源 URL 与相似度均可复核。"""
    __tablename__ = "content_matches"

    id = Column(String, primary_key=True, default=_new_uuid)
    match_id = Column(String(50), unique=True, nullable=False, index=True)
    job_id = Column(String(50), nullable=False, index=True)
    match_type = Column(String(20), nullable=False)  # image / text
    source_url = Column(String(1000), nullable=True)
    image_url = Column(String(1000), nullable=True)
    similarity = Column(Float(), nullable=True)
    snippet = Column(Text, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)

    def __repr__(self):
        return f"<ContentMatch {self.match_id}:{self.match_type}>"


class CrawlRuns(Base):
    """爬虫采集任务（真实抓取，不伪造页面）。

    - `seed_url` 是唯一入口，只能爬同源（scheme+host+port 相同）；
    - `robots` 记录 robots.txt 的真实判定（状态码、模式、规则），被拦下的 URL 在 `skipped`；
    - `pages` 是页面清单（状态码、字节数、标题、链接/图片数量），失败的页面也留着并带原因；
    - `assets` 是图片清单（地址 + alt + 来源页），`hits` 是关键词命中（正文片段/图片 alt/链接文本）；
    - `results_hash` 对整个结果做规范化哈希，同一输入同一目标可复现对比。
    """
    __tablename__ = "crawl_runs"

    id = Column(String, primary_key=True, default=_new_uuid)
    run_id = Column(String(50), unique=True, nullable=False, index=True)
    # TASK-AUTH-002 / 0025：项目归属；NULL = 待归属
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    environment_id = Column(String, nullable=True)
    environment_ref = Column(String(50), nullable=True)
    seed_url = Column(String(500), nullable=False)
    keyword = Column(String(200), nullable=True)
    max_pages = Column(Integer, nullable=False, default=10)
    max_depth = Column(Integer, nullable=False, default=1)
    delay_ms = Column(Integer, nullable=False, default=500)
    respect_robots = Column(Boolean, nullable=False, default=True)
    status = Column(String(20), default="PLANNED", nullable=False, index=True)
    summary = Column(Text, nullable=True)
    robots = Column(JSON, nullable=True)
    pages = Column(JSON, nullable=True)
    skipped = Column(JSON, nullable=True)
    assets = Column(JSON, nullable=True)
    hits = Column(JSON, nullable=True)
    coverage = Column(JSON, nullable=True)
    results_hash = Column(String(64), nullable=True)
    error = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    finished_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<CrawlRun {self.run_id}:{self.status}>"


# --- 红方设备测试中心（迁移 0018） ---

class LabDevices(Base):
    """同意优先的设备测试登记（不是远控：只记录设备上报的事实与用户授权范围）。

    - `scopes` 是**用户明确授予**的测试范围（photo / contact / file），撤销即移出；
    - `status` 由心跳驱动（ONLINE / OFFLINE / PENDING），后台不做任何隐蔽保活；
    - `device_token_hash` 只存设备令牌的 sha256，明文令牌只在登记响应里返回一次。
    """
    __tablename__ = "lab_devices"

    id = Column(String, primary_key=True, default=_new_uuid)
    device_ref = Column(String(20), unique=True, nullable=False, index=True)
    os_family = Column(String(20), nullable=False, index=True)
    model = Column(String(120), nullable=True)
    os_version = Column(String(60), nullable=True)
    agent_version = Column(String(40), nullable=True)
    status = Column(String(20), default="PENDING", nullable=False, index=True)
    scopes = Column(JSON, nullable=True)
    device_token_hash = Column(String(128), nullable=False)
    owner = Column(String(100), nullable=True)
    environment_id = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class LabConsents(Base):
    """授权变更历史：谁、什么时候、对哪个设备、授予或撤销了哪一项。"""
    __tablename__ = "lab_consents"

    id = Column(String, primary_key=True, default=_new_uuid)
    device_id = Column(String, ForeignKey("lab_devices.id"), nullable=False, index=True)
    scope = Column(String(40), nullable=False)
    action = Column(String(20), nullable=False)  # grant / revoke
    actor = Column(String(100), nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class LabTasks(Base):
    """设备测试任务：只能是合成样本任务，且执行前必须校验授权范围未撤销。"""
    __tablename__ = "lab_tasks"

    id = Column(String, primary_key=True, default=_new_uuid)
    task_ref = Column(String(20), unique=True, nullable=False, index=True)
    device_id = Column(String, ForeignKey("lab_devices.id"), nullable=False, index=True)
    kind = Column(String(30), nullable=False)  # photo_sample / contact_sample / file_sample
    status = Column(String(20), default="QUEUED", nullable=False, index=True)
    payload = Column(JSON, nullable=True)
    result = Column(JSON, nullable=True)
    reject_reason = Column(Text, nullable=True)
    created_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    completed_at = Column(DateTime, nullable=True)


class LabEvents(Base):
    """设备事件流（注册 / 心跳 / 授权 / 任务 / 结果），供实时监控页读取。"""
    __tablename__ = "lab_events"

    id = Column(String, primary_key=True, default=_new_uuid)
    device_id = Column(String, ForeignKey("lab_devices.id"), nullable=True, index=True)
    event_type = Column(String(40), nullable=False, index=True)
    message = Column(Text, nullable=False)
    payload = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class PlatformLimits(Base):
    """平台级限制开关（迁移 0018）：超级管理员可设置/解除，写入即生效。

    `value` 统一存 JSON（布尔/整数/字符串），读取方按 key 取默认值兜底，
    避免"改了配置但实际没生效"的假开关。
    """
    __tablename__ = "platform_limits"

    key = Column(String(60), primary_key=True)
    value = Column(JSON, nullable=False)
    label = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    group_key = Column(String(40), nullable=False, default="general")
    updated_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=_utcnow, nullable=False)


# --- 开发管理中心（迁移 0020，P1 数据底座） ---

class ApiEndpoints(Base):
    """后端端点快照（启动时注册，迁移 0020 / 0021）。

    身份规则：`endpoint_identity = METHOD + " " + NORMALIZED_PATH`。
    同一个路径的不同方法（GET /users、POST /users）是**两条**记录，不能按路径去重；
    路径参数在 `normalized_path` 里归一为 `{}`，所以 `/users/123` 不会多出一条定义。

    - `status`：active = 本次快照仍存在；removed = 上次有、本次没有（标记失效，不删历史）。
    - `is_active`：与 `status` 同步的布尔视图（0021 新增，便于 SQL 直接过滤）。
    - `auth_type`：认证方式 jwt / device_token / none / unknown（0021 新增）。
    - `permission_level`：SUPERUSER / ADMIN / AUTHENTICATED / DEVICE_TOKEN / PUBLIC / UNKNOWN（0021 新增）。
    - `discovery_source`：startup_scan / manual_scan（0021 新增）。
    - `metadata_json`：扩展信息（列名避开 `Base.metadata` 保留属性）。
    """
    __tablename__ = "api_endpoints"

    id = Column(String, primary_key=True, default=_new_uuid)
    endpoint_identity = Column(String(400), unique=True, nullable=False, index=True)
    method = Column(String(10), nullable=False, index=True)
    path = Column(String(400), nullable=False, index=True)
    normalized_path = Column(String(400), nullable=False, index=True)
    module = Column(String(200), nullable=True, index=True)
    file_path = Column(String(400), nullable=True)
    func_name = Column(String(200), nullable=True)
    summary = Column(Text, nullable=True)
    tags = Column(JSON, nullable=True)
    # superuser / admin / user / device_token / public / unknown
    auth_kind = Column(String(30), nullable=False, default="unknown", index=True)
    # depends / function_body / none / mixed
    permission_source = Column(String(20), nullable=False, default="none")
    # jwt / device_token / none / unknown（0021）
    auth_type = Column(String(30), nullable=False, default="unknown", index=True)
    # SUPERUSER / ADMIN / AUTHENTICATED / DEVICE_TOKEN / PUBLIC / UNKNOWN（0021）
    permission_level = Column(String(30), nullable=False, default="UNKNOWN", index=True)
    # startup_scan / manual_scan（0021）
    discovery_source = Column(String(30), nullable=False, default="startup_scan", index=True)
    has_frontend_page = Column(Boolean, nullable=True)
    route_hash = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, default="active", index=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    metadata_json = Column("metadata_json", JSON, nullable=True)
    first_seen_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    last_seen_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class ApiCalls(Base):
    """API 调用记录（迁移 0020 / 0021）。只存元数据：**不存请求体、不存 Authorization/Cookie/密钥**。"""
    __tablename__ = "api_calls"

    id = Column(String, primary_key=True, default=_new_uuid)
    call_id = Column(String(32), unique=True, nullable=False, index=True)
    correlation_id = Column(String(64), nullable=False, index=True)
    method = Column(String(10), nullable=False, index=True)
    path = Column(String(400), nullable=False, index=True)
    status_code = Column(Integer, nullable=False, index=True)
    ok = Column(Boolean, nullable=False, default=False, index=True)
    duration_ms = Column(Float, nullable=False, default=0.0)
    actor_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    # user / device / anonymous（0021）
    actor_type = Column(String(20), nullable=False, default="anonymous", index=True)
    # api / health / static（0021）：健康检查与静态资源单独分类，不与业务调用混算
    route_class = Column(String(20), nullable=False, default="api", index=True)
    # 关联到的端点快照（0021）：匹配不到模板时为 NULL，不伪造关联
    endpoint_id = Column(String, ForeignKey("api_endpoints.id"), nullable=True, index=True)
    endpoint_identity = Column(String(400), nullable=True, index=True)
    client_ip = Column(String(64), nullable=True)
    req_bytes = Column(Integer, nullable=True)
    resp_bytes = Column(Integer, nullable=True)
    error_type = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class AuditLog(Base):
    """管理操作审计（迁移 0020 / 0021）。before/after 存脱敏后的摘要，超限截断。

    `result`：success / failure。`risk`：low / medium / high。
    `actor_type`：user / system（0021）。`source_ip`：操作来源地址（0021，不含代理链）。
    """
    __tablename__ = "audit_log"

    id = Column(String, primary_key=True, default=_new_uuid)
    audit_id = Column(String(32), unique=True, nullable=False, index=True)
    actor_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    actor_name = Column(String(100), nullable=True, index=True)
    actor_type = Column(String(20), nullable=False, default="user", index=True)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(60), nullable=False)
    target_ref = Column(String(200), nullable=True, index=True)
    # TASK-AUTH-002 / 0025：项目维度审计（NULL = 平台级操作，不属于任何项目）
    campaign_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    before_json = Column(JSON, nullable=True)
    after_json = Column(JSON, nullable=True)
    result = Column(String(20), nullable=False, default="success", index=True)
    risk = Column(String(10), nullable=False, default="low")
    source_ip = Column(String(64), nullable=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# --- 远程靶场登记（迁移 0022） ---

class RangeTargets(Base):
    """远程靶场目标档案（迁移 0022）。

    - `target_type`：virtual_machine / website / domain / ip / api / multi_device / multi_node。
    - `authorization_scope`：该目标自己的授权范围 JSON（范围、允许的测试类型、时间窗、到期、凭证）。
      与项目级 `test_campaigns.scope.authorization` 是两层：项目授权说明"谁允许测什么"，
      目标范围说明"这个具体地址允许测到哪一步"，两者都要满足。
    - `connection_status`：UNCHECKED / REACHABLE / UNREACHABLE / DEGRADED（只由真实检查写入）。
    - `defense_log_status`：NOT_CONNECTED / CONNECTED（蓝方日志是否真的接入，未接入就是未接入）。
    - `is_active`：当前切换中的目标（全局最多一个，切换时把其余置 false）。
    """
    __tablename__ = "range_targets"

    id = Column(String, primary_key=True, default=_new_uuid)
    target_ref = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    target_type = Column(String(32), nullable=False, index=True)
    address = Column(String(500), nullable=False)
    port = Column(Integer, nullable=True)
    environment_note = Column(Text, nullable=True)
    owner = Column(String(100), nullable=True)
    expires_at = Column(DateTime, nullable=True)
    authorization_scope = Column(JSON, nullable=True)
    connection_mode = Column(String(40), nullable=True)
    connection_status = Column(String(20), nullable=False, default="UNCHECKED", index=True)
    defense_log_status = Column(String(20), nullable=False, default="NOT_CONNECTED")
    is_active = Column(Boolean, nullable=False, default=False)
    last_checked_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=True)


class RangeChecks(Base):
    """远程靶场目标连通检查结果（迁移 0022）：DNS / TCP / TLS / HTTP 四段真实结果。"""
    __tablename__ = "range_checks"

    id = Column(String, primary_key=True, default=_new_uuid)
    check_ref = Column(String(32), unique=True, nullable=False, index=True)
    target_id = Column(String, ForeignKey("range_targets.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="FAILED")
    dns = Column(JSON, nullable=True)
    tcp = Column(JSON, nullable=True)
    tls = Column(JSON, nullable=True)
    http = Column(JSON, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# --- 红方信息获取能力（迁移 0023） ---

class InfoCapabilityRecords(Base):
    """信息获取能力的统一结果记录（12 类信息共用一条结构）。

    - `category`：image / contact / identity / credential / document / device /
      network / website / application / security / runtime / business，共 12 类。
    - `source_type`：REAL（真实请求响应）/ SAMPLE（合成样本）/ REDACTED（脱敏）。
      个人资料与凭据只允许 SAMPLE / REDACTED，真实采集必须落在明确授权的测试环境。
    - `status`：IDENTIFIED / ACQUIRED / NOT_FOUND / FAILED / NEEDS_REVIEW（结果级状态）。
    - `payload`：该类信息自己的字段（如文件名、格式、联系人姓名、密钥类型）。
    - 管理字段：目标/项目/任务/设备/工具可追溯；授权依据与审批单；
      是否保存、保存位置、留存期限；证据编号；审核状态与审核人。
    """
    __tablename__ = "info_capability_records"

    id = Column(String, primary_key=True, default=_new_uuid)
    record_ref = Column(String(32), unique=True, nullable=False, index=True)
    category = Column(String(40), nullable=False, index=True)
    sub_type = Column(String(60), nullable=True)
    title = Column(String(300), nullable=False)
    source_type = Column(String(16), nullable=False, default="SAMPLE")
    source_label = Column(String(200), nullable=True)
    summary = Column(Text, nullable=True)
    payload = Column(JSON, nullable=True)
    status = Column(String(20), nullable=False, default="IDENTIFIED", index=True)
    sensitivity = Column(String(16), nullable=False, default="LOW")
    risk_level = Column(String(16), nullable=True)
    target_ref = Column(String(32), nullable=True, index=True)
    project_id = Column(String, nullable=True, index=True)
    task_id = Column(String, nullable=True)
    device_ref = Column(String(64), nullable=True)
    tool_key = Column(String(100), nullable=True)
    authorization_ref = Column(String(200), nullable=True)
    approval_ref = Column(String(200), nullable=True)
    is_stored = Column(Boolean, nullable=False, default=False)
    storage_location = Column(String(500), nullable=True)
    retention_until = Column(DateTime, nullable=True)
    evidence_id = Column(String(64), nullable=True)
    review_status = Column(String(16), nullable=False, default="NOT_REQUIRED")
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)
    discovered_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=True)


# --- 项目源码档案与静态情报（迁移 0026 / TASK-PI-001） ---

class ProjectProfiles(Base):
    """项目源码档案（1:1 挂 `test_campaigns`，迁移 0026）

    设计约束（TASK-PI-001 批准范围）：

    - **只增不改**：`test_campaigns` 一个字段都不动，档案独立成表，靠
      `project_id`（UNIQUE）一对一指向项目；
    - **只读来源**：`repo_path` 必须是本机已存在的目录；`repo_url` 只做登记与
      来源校验，**不**由本表触发任何网络访问（远程克隆不在本轮范围）；
    - **不落凭据**：`credential_ref` 只存凭据引用标识（指向受控凭据存储），
      禁止写 Token / 密码 / 私钥明文，日志与 API 响应同样不回显；
    - `profile_status`：`draft`（仅登记）/ `scanned`（至少有一次成功扫描）/
      `pending_owner`（存在但无法判定归属或识别失败，等待人工处理）/
      `failed`（最近一次扫描失败）。
    """
    __tablename__ = "project_profiles"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_project_profile_project"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_kind = Column(String(24), nullable=False, default="local_repo")
    repo_url = Column(String(512), nullable=True)
    repo_path = Column(String(512), nullable=True)
    branch = Column(String(128), nullable=True)
    commit_sha = Column(String(64), nullable=True)
    credential_ref = Column(String(200), nullable=True)
    tech_stack = Column(JSON, nullable=True)
    entrypoints = Column(JSON, nullable=True)
    build_hint = Column(String(256), nullable=True)
    run_hint = Column(String(256), nullable=True)
    profile_status = Column(String(24), nullable=False, default="draft", index=True)
    pending_reason = Column(Text, nullable=True)
    last_scan_id = Column(String(32), nullable=True)
    last_scanned_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class ProjectSourceScans(Base):
    """项目源码静态扫描记录（迁移 0026）

    只记录**静态读取**结果：语言构成、依赖清单、配置、入口、模块、静态风险。

    明确不做（本轮范围外，且表中不留任何"待执行"字段）：
    执行仓库脚本、安装依赖、运行用户源码、构建、测试、部署。

    `status`：PENDING / RUNNING / SUCCEEDED / FAILED / BLOCKED。
    `BLOCKED` 表示扫描前置条件不满足（如路径不存在、越界、非仓库目录），
    这类结果同样入库并留 `error` 说明，便于项目详情页如实展示。
    """
    __tablename__ = "project_source_scans"

    id = Column(String, primary_key=True, default=_new_uuid)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scan_id = Column(String(32), unique=True, nullable=False, index=True)
    trigger = Column(String(24), nullable=False, default="manual")
    status = Column(String(16), nullable=False, default="PENDING", index=True)
    source_path = Column(String(512), nullable=True)
    commit_sha = Column(String(64), nullable=True)
    branch = Column(String(128), nullable=True)
    file_total = Column(Integer, nullable=True)
    languages = Column(JSON, nullable=True)
    dependencies = Column(JSON, nullable=True)
    configs = Column(JSON, nullable=True)
    entrypoints = Column(JSON, nullable=True)
    modules = Column(JSON, nullable=True)
    risks = Column(JSON, nullable=True)
    build_hint = Column(String(256), nullable=True)
    run_hint = Column(String(256), nullable=True)
    evidence_id = Column(String(64), nullable=True)
    error = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# --- Alembic 迁移 0028：统一发现项（TASK-FIND-001）---

class Findings(Base):
    """统一发现项（迁移 0028）

    设计约束：

    - `project_id` **NOT NULL**：每条发现项必须有项目归属，跨项目读取在 SQL 层
      就被 `AuthzContext.scope_query` 收住，不依赖"反查任务再判断"；
    - `fingerprint` UNIQUE = `sha256(project_id|tool_key|kind|subject)`：同一项目、
      同一工具、同一对象、同一类型只保留一行；重复出现只累加 `occurrences` 与
      `last_seen_at`，并追加 `finding_events(reproduced)`；
    - `status` 是**处置生命周期**（open / triaged / accepted / fixed / verified /
      ignored / false_positive），与执行状态（executed / failed / blocked）无关：
      执行失败不产生发现项，也不改变发现项状态；
    - `evidence_ids` 只存 `evidence_records.evidence_id` 引用，不复制文件内容。
    """

    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("finding_id", name="uq_finding_business_id"),
        UniqueConstraint("fingerprint", name="uq_finding_fingerprint"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    finding_id = Column(String(32), nullable=False, unique=True, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    environment_id = Column(String, nullable=True)
    target_id = Column(String(64), nullable=True, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="SET NULL"), nullable=True)
    execution_id = Column(String(50), nullable=True, index=True)
    tool_key = Column(String(64), nullable=False, index=True)
    tool_version = Column(String(64), nullable=True)
    fingerprint = Column(String(64), nullable=False, unique=True)
    kind = Column(String(64), nullable=False)
    title = Column(String(200), nullable=False)
    severity = Column(String(16), nullable=False, default="info", index=True)
    status = Column(String(24), nullable=False, default="open", index=True)
    subject = Column(String(300), nullable=True)
    detail = Column(Text, nullable=True)
    recommendation = Column(Text, nullable=True)
    occurrences = Column(Integer, nullable=False, default=1)
    first_seen_at = Column(DateTime, default=_utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    assignee_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolution_note = Column(Text, nullable=True)
    ignored_reason = Column(Text, nullable=True)
    evidence_ids = Column(JSON, nullable=True)
    source = Column(String(32), nullable=False, default="execution")
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class FindingEvents(Base):
    """发现项历史（迁移 0028）：只追加，不删除

    `event_type`：created / reproduced / status_changed / assigned / evidence_linked。
    `from_status` → `to_status` 让每次状态变化可回溯（谁、什么时候、为什么）。
    """

    __tablename__ = "finding_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_finding_event_id"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    finding_pk = Column(
        String, ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = Column(String(32), nullable=False, unique=True)
    event_type = Column(String(32), nullable=False)
    from_status = Column(String(24), nullable=True)
    to_status = Column(String(24), nullable=True)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(64), nullable=True)
    note = Column(Text, nullable=True)
    payload = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class ToolHealthChecks(Base):
    """工具健康检查历史（迁移 0029）：只追加

    一次检查一行，记录当时的真实探测结果与相对上一次的差异（`changes`）。
    `ready` 只在六阶段 ①–⑤ 全部通过时为 True；缺安装、缺适配器、环境不兼容都要如实写。
    """

    __tablename__ = "tool_health_checks"
    __table_args__ = (
        UniqueConstraint("check_ref", name="uq_tool_health_check_ref"),
        Index("ix_tool_health_checks_tool_created", "tool_key", "created_at"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    check_ref = Column(String(32), nullable=False, unique=True)
    tool_key = Column(String(128), nullable=False, index=True)
    tool_source = Column(String(16), nullable=False, default="external")
    check_type = Column(String(16), nullable=False, default="api")
    installation_status = Column(String(32), nullable=True)
    version = Column(String(64), nullable=True)
    path = Column(String(512), nullable=True)
    probe_command = Column(String(256), nullable=True)
    adapter_status = Column(String(32), nullable=True)
    compatible = Column(Boolean, nullable=True)
    ready = Column(Boolean, nullable=True)
    blocked_at = Column(String(32), nullable=True)
    detail = Column(Text, nullable=True)
    changes = Column(JSON, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# --- Alembic 迁移 0030：执行节点注册与心跳（TASK-NODE-001）---

class ExecutionNodes(Base):
    """执行节点台账（迁移 0030）

    设计约束：

    - `token_hash` 只存 `sha256(plaintext)`；明文只在注册/轮换的**响应里出现一次**，
      之后无法再取回（节点自己保存）；
    - `last_heartbeat_at` 是事实，读取时按 `HEARTBEAT_TIMEOUT` 计算"在线/离线/心跳超时"，
      **不在读取时改写数据库**（否则数据库会遗忘"最后一次真实心跳"）；
    - `project_id` 为 NULL 表示平台级基础设施节点；非 NULL 表示只属于某项目，
      列表/详情按 `AuthzContext.scope_query(include_unassigned=True)` 过滤；
    - `running_tasks` 是节点自报占用，`available_slots = max(0, max_concurrency - running_tasks)`；
      服务端不会伪造该值。
    """

    __tablename__ = "execution_nodes"
    __table_args__ = (UniqueConstraint("node_ref", name="uq_execution_node_ref"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    node_ref = Column(String(32), nullable=False, unique=True, index=True)
    name = Column(String(128), nullable=False)
    node_type = Column(String(24), nullable=False)
    host = Column(String(255), nullable=True)
    os_name = Column(String(64), nullable=True)
    arch = Column(String(32), nullable=True)
    agent_version = Column(String(64), nullable=True)
    status = Column(String(16), nullable=False, default="offline", index=True)
    capability_tags = Column(JSON, nullable=True)
    declared_tools = Column(JSON, nullable=True)
    max_concurrency = Column(Integer, nullable=False, default=2)
    running_tasks = Column(Integer, nullable=False, default=0)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True, index=True
    )
    token_hash = Column(String(64), nullable=False)
    token_hint = Column(String(16), nullable=False)
    token_rotated_at = Column(DateTime, nullable=True)
    last_heartbeat_at = Column(DateTime, nullable=True, index=True)
    notes = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class ExecutionNodeEvents(Base):
    """执行节点历史（迁移 0030）：只追加

    `event_type`：registered / heartbeat / status_changed / token_rotated。
    `detail` 保存当次可复核的事实（例如 `running_tasks`、旧状态→新状态、令牌尾部提示），
    **绝不保存令牌明文**。
    """

    __tablename__ = "execution_node_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_execution_node_event_id"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    node_pk = Column(
        String, ForeignKey("execution_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = Column(String(32), nullable=False, unique=True)
    event_type = Column(String(32), nullable=False)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(64), nullable=True)
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class Workers(Base):
    """Worker 台账（迁移 0031 / TASK-QUEUE-001）

    与 `execution_nodes` 的分层：**节点是机器，Worker 是跑在机器上的进程**。
    `node_pk` 可空（NULL = 未绑定具体节点，例如同机内联 Worker）。

    约束：

    - `token_hash` 只存 `sha256`；明文只在注册/轮换响应出现一次；
    - `configured_status`（offline / draining / disabled）是人工配置态；
      API 返回的在线态由 `last_heartbeat_at` + 阈值计算，读取不改库；
    - `capability_tags` / `max_concurrency` / `running_tasks` 由 Worker 自报，服务端不伪造。
    """

    __tablename__ = "workers"
    __table_args__ = (UniqueConstraint("worker_ref", name="uq_worker_ref"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    worker_ref = Column(String(32), nullable=False, unique=True, index=True)
    name = Column(String(128), nullable=False)
    host = Column(String(255), nullable=True)
    process_id = Column(Integer, nullable=True)
    version = Column(String(64), nullable=True)
    node_pk = Column(String, ForeignKey("execution_nodes.id", ondelete="SET NULL"), nullable=True, index=True)
    configured_status = Column(String(16), nullable=False, default="offline")
    status = Column(String(16), nullable=False, default="offline", index=True)
    capability_tags = Column(JSON, nullable=True)
    # 0032 / TASK-QUEUE-002：Worker 自检后上报的能力（不由服务端推断）
    os_name = Column(String(32), nullable=True)
    arch = Column(String(32), nullable=True)
    cpu_cores = Column(Integer, nullable=True)
    memory_mb = Column(Integer, nullable=True)
    declared_tools = Column(JSON, nullable=True)
    runtime_versions = Column(JSON, nullable=True)
    network_caps = Column(JSON, nullable=True)
    environments = Column(JSON, nullable=True)
    max_concurrency = Column(Integer, nullable=False, default=2)
    running_tasks = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, nullable=True)
    last_heartbeat_at = Column(DateTime, nullable=True, index=True)
    token_hash = Column(String(64), nullable=False)
    token_hint = Column(String(16), nullable=False)
    token_rotated_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class WorkerEvents(Base):
    """Worker 历史（迁移 0031）：只追加，`detail` 不含令牌明文。"""

    __tablename__ = "worker_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_worker_event_id"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    worker_pk = Column(String, ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id = Column(String(32), nullable=False, unique=True)
    event_type = Column(String(32), nullable=False)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(64), nullable=True)
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class TaskQueue(Base):
    """持久化任务队列（迁移 0031 / TASK-QUEUE-001）

    一条记录 = 一次"对某个任务的执行请求"，不复制任务本体（`task_id` 外键）。
    状态机：

    - `QUEUED` →（Worker 领取）`LEASED` →（确认开始）`RUNNING` → `SUCCEEDED` / `FAILED` / `TIMEOUT`；
    - 任意未结束态可 → `CANCELLED`（`QUEUED` 立即生效；`LEASED/RUNNING` 只登记 `cancel_requested`）；
    - 租约过期（Worker 挂了）→ 若 `attempt < max_attempts` 回到 `QUEUED`（退避），否则 `DEAD_LETTER`。

    `uq_task_queue_open_task`（部分唯一索引）保证同一任务同时只有一个未结束条目，
    这是"不靠内存锁也不会重复执行"的数据库层保证。
    """

    __tablename__ = "task_queue"
    __table_args__ = (
        UniqueConstraint("job_ref", name="uq_task_queue_job_ref"),
        Index(
            "uq_task_queue_open_task",
            "task_id",
            unique=True,
            sqlite_where=text("status IN ('QUEUED', 'LEASED', 'RUNNING')"),
        ),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    job_ref = Column(String(32), nullable=False, unique=True, index=True)
    task_id = Column(String, ForeignKey("test_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True, index=True
    )
    requested_by = Column(String, nullable=True)
    status = Column(String(16), nullable=False, default="QUEUED", index=True)
    priority = Column(Integer, nullable=False, default=100)
    attempt = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    available_at = Column(DateTime, nullable=False, index=True)
    lease_token = Column(String(64), nullable=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)
    worker_pk = Column(String, ForeignKey("workers.id", ondelete="SET NULL"), nullable=True)
    execution_id = Column(String(32), nullable=True)
    cancel_requested = Column(Boolean, nullable=False, default=False)
    # 0032 / TASK-QUEUE-002：执行代次（fencing）。每次领取 +1；回写必须带匹配代次
    generation = Column(Integer, nullable=False, default=1)
    # 派发要求：{os, arch, tools[], env_types[], min_memory_mb}，空字段 = 不限制
    requirements = Column(JSON, nullable=True)
    timeout_seconds = Column(Integer, nullable=False, default=1800)
    lease_seconds = Column(Integer, nullable=False, default=300)
    last_error = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


# --- 工作流引擎（TASK-WORKFLOW-001 / 0034）---

class WorkflowDefinitions(Base):
    """工作流定义（项目内逻辑视图）：指向 ``current_version`` 的已冻结版本。

    工作流必须挂在项目上；`status` 只表达定义可用性，执行永远基于版本快照。
    """

    __tablename__ = "workflow_definitions"

    id = Column(String, primary_key=True, default=_new_uuid)
    workflow_ref = Column(String(40), unique=True, nullable=False, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="DRAFT")  # DRAFT / PUBLISHED / ARCHIVED
    current_version = Column(Integer, nullable=False, default=0)
    enabled = Column(Boolean, nullable=False, default=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=True)


class WorkflowVersions(Base):
    """不可变版本快照：`graph` + `content_hash`；`FROZEN` 之后拒绝修改。"""

    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("definition_id", "version", name="uq_workflow_version"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    definition_id = Column(
        String, ForeignKey("workflow_definitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default="DRAFT")  # DRAFT / FROZEN
    graph = Column(JSON, nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)
    node_count = Column(Integer, nullable=False, default=0)
    frozen_at = Column(DateTime, nullable=True)
    frozen_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class WorkflowRuns(Base):
    """一次真实执行：绑定冻结版本快照 + 幂等键（同定义内唯一）。"""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("definition_id", "idempotency_key", name="uq_workflow_run_idempotency"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    run_ref = Column(String(40), unique=True, nullable=False, index=True)
    definition_id = Column(
        String, ForeignKey("workflow_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_ref = Column(String(40), nullable=False, index=True)
    version_id = Column(String, ForeignKey("workflow_versions.id", ondelete="SET NULL"), nullable=True)
    version_no = Column(Integer, nullable=False, default=0)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    environment_id = Column(
        String, ForeignKey("test_environments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status = Column(String(20), nullable=False, index=True)  # QUEUED/RUNNING/WAITING_APPROVAL/SUCCEEDED/PARTIAL/FAILED/BLOCKED
    idempotency_key = Column(String(120), nullable=True)
    idempotent_replay = Column(Boolean, nullable=False, default=False)
    input = Column(JSON, nullable=True)
    output = Column(JSON, nullable=True)
    node_total = Column(Integer, nullable=False, default=0)
    node_succeeded = Column(Integer, nullable=False, default=0)
    node_failed = Column(Integer, nullable=False, default=0)
    node_skipped = Column(Integer, nullable=False, default=0)
    error = Column(Text, nullable=True)
    triggered_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    # TASK-EXECUTION-004：本次运行的预算预留（结算后清空；取消/超时也走这里归还）
    budget_reservation = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class WorkflowNodeRuns(Base):
    """节点执行记录：每个节点一行，工具节点带 `tool_run_ref`，审批节点带 `approval_ref`。"""

    __tablename__ = "workflow_node_runs"

    id = Column(String, primary_key=True, default=_new_uuid)
    node_run_ref = Column(String(40), unique=True, nullable=False, index=True)
    run_id = Column(String, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    node_key = Column(String(60), nullable=False)
    node_type = Column(String(20), nullable=False)  # start / tool / approval / end
    title = Column(String(160), nullable=True)
    status = Column(String(20), nullable=False, index=True)
    attempt = Column(Integer, nullable=False, default=0)
    depends_on = Column(JSON, nullable=True)
    on_failure = Column(String(20), nullable=True)
    tool_key = Column(String(60), nullable=True)
    params = Column(JSON, nullable=True)
    requires_approval = Column(Boolean, nullable=False, default=False)
    tool_run_ref = Column(String(40), nullable=True)
    approval_ref = Column(String(40), nullable=True)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class WorkflowApprovals(Base):
    """审批单：PENDING → APPROVED / REJECTED（决定人、原因、时间都留痕）。"""

    __tablename__ = "workflow_approvals"

    id = Column(String, primary_key=True, default=_new_uuid)
    approval_ref = Column(String(40), unique=True, nullable=False, index=True)
    run_id = Column(String, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    node_run_id = Column(
        String, ForeignKey("workflow_node_runs.id", ondelete="SET NULL"), nullable=True
    )
    node_key = Column(String(60), nullable=False)
    status = Column(String(16), nullable=False, index=True)
    title = Column(String(160), nullable=True)
    instruction = Column(Text, nullable=True)
    requested_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision_reason = Column(Text, nullable=True)
    requested_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class WorkflowEvents(Base):
    """运行账本（只追加）：run / node 生命周期、审批决定、幂等命中。"""

    __tablename__ = "workflow_events"

    id = Column(String, primary_key=True, default=_new_uuid)
    event_ref = Column(String(40), unique=True, nullable=False, index=True)
    run_id = Column(String, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    node_run_ref = Column(String(40), nullable=True)
    event_type = Column(String(40), nullable=False, index=True)
    from_status = Column(String(20), nullable=True)
    to_status = Column(String(20), nullable=True)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(120), nullable=True)
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# ---------------------------------------------------------------------------
# TASK-EXECUTION-004 / 0035：执行控制（硬取消 / 超时 / 三级预算）
# ---------------------------------------------------------------------------


class ExecutionBudgets(Base):
    """预算配置。三级：node（单节点）/ run（单次运行）/ project（项目级，按窗口统计）。

    `limits` 只允许收紧：最终生效值 = min(本级配置, 上级配置, 模式硬顶)。
    节点预算不能突破所属运行的预算，运行预算不能突破项目预算。
    """

    __tablename__ = "execution_budgets"
    __table_args__ = (UniqueConstraint("scope_kind", "scope_ref", name="uq_execution_budget_scope"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    budget_ref = Column(String(48), unique=True, nullable=False, index=True)
    scope_kind = Column(String(16), nullable=False, index=True)  # node / run / project
    scope_ref = Column(String(120), nullable=False, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="CASCADE"), nullable=True, index=True
    )
    limits = Column(JSON, nullable=True)
    window_seconds = Column(Integer, nullable=False, default=86400)
    enabled = Column(Boolean, nullable=False, default=True)
    note = Column(Text, nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=True)


class ExecutionBudgetUsage(Base):
    """额度账本：每个（预算 × 窗口）一行；扣减用条件 UPDATE，数据库保证不超额。"""

    __tablename__ = "execution_budget_usage"
    __table_args__ = (UniqueConstraint("budget_id", "window_start", name="uq_execution_budget_window"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    budget_id = Column(
        String, ForeignKey("execution_budgets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    window_start = Column(DateTime, nullable=False, index=True)
    used_runtime_ms = Column(BigInteger, nullable=False, default=0)
    used_output_bytes = Column(BigInteger, nullable=False, default=0)
    used_operations = Column(BigInteger, nullable=False, default=0)
    reserved_runtime_ms = Column(BigInteger, nullable=False, default=0)
    reserved_output_bytes = Column(BigInteger, nullable=False, default=0)
    reserved_operations = Column(BigInteger, nullable=False, default=0)
    runs_started = Column(Integer, nullable=False, default=0)
    active_runs = Column(Integer, nullable=False, default=0)
    exhausted_at = Column(DateTime, nullable=True)
    exhausted_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=True)


class ExecutionProcesses(Base):
    """真实子进程生命周期（PID / 进程组 / Job / 退出码 / 终止原因全部留痕）。"""

    __tablename__ = "execution_processes"

    id = Column(String, primary_key=True, default=_new_uuid)
    process_ref = Column(String(48), unique=True, nullable=False, index=True)
    target_kind = Column(String(20), nullable=False, index=True)  # tool_run / task / workflow_node
    target_ref = Column(String(80), nullable=False, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    pid = Column(Integer, nullable=True)
    parent_pid = Column(Integer, nullable=True)
    process_group = Column(String(64), nullable=True)
    job_name = Column(String(120), nullable=True)
    command_key = Column(String(48), nullable=False)
    argv = Column(JSON, nullable=True)
    state = Column(String(20), nullable=False, index=True)
    kill_reason = Column(String(20), nullable=True)
    tree_killed = Column(Boolean, nullable=False, default=False)
    child_pids = Column(JSON, nullable=True)
    exit_code = Column(Integer, nullable=True)
    stdout_bytes = Column(Integer, nullable=True)
    stderr_bytes = Column(Integer, nullable=True)
    started_at = Column(DateTime, nullable=False, index=True)
    deadline_at = Column(DateTime, nullable=True)
    exited_at = Column(DateTime, nullable=True)
    elapsed_ms = Column(Integer, nullable=True)
    detail = Column(JSON, nullable=True)


class ExecutionCancelRequests(Base):
    """取消请求台账：请求与结果分别留痕；同一目标重复请求幂等。"""

    __tablename__ = "execution_cancel_requests"

    id = Column(String, primary_key=True, default=_new_uuid)
    request_ref = Column(String(48), unique=True, nullable=False, index=True)
    target_kind = Column(String(20), nullable=False, index=True)  # task / tool_run / workflow_run
    target_ref = Column(String(80), nullable=False, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status = Column(String(20), nullable=False, index=True)  # PENDING / APPLIED / FAILED / IGNORED
    reason = Column(Text, nullable=True)
    requested_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_name = Column(String(120), nullable=True)
    requested_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    applied_at = Column(DateTime, nullable=True)
    effective = Column(Boolean, nullable=False, default=False)
    detail = Column(JSON, nullable=True)


class ExecutionControlEvents(Base):
    """执行控制事件账本（只追加）：取消 / 超时 / 进程终止 / 预算消耗与耗尽。"""

    __tablename__ = "execution_control_events"

    id = Column(String, primary_key=True, default=_new_uuid)
    event_ref = Column(String(48), unique=True, nullable=False, index=True)
    event_type = Column(String(48), nullable=False, index=True)
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workflow_ref = Column(String(40), nullable=True, index=True)
    run_ref = Column(String(80), nullable=True, index=True)
    node_ref = Column(String(80), nullable=True)
    execution_ref = Column(String(80), nullable=True, index=True)
    actor_id = Column(String, nullable=True)
    actor_name = Column(String(120), nullable=True)
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


# ---------------------------------------------------------------------------
# TASK-LOCAL-AI-P3-001 / 0036：本地模型中心（D02 Model）
# 文件本体不入库、不入 Git；数据库只保存元数据与受控存储相对引用。
# ---------------------------------------------------------------------------


class ModelArtifacts(Base):
    """模型制品（逻辑模型条目，可全局或归属项目）。"""

    __tablename__ = "model_artifacts"
    __table_args__ = (
        UniqueConstraint("artifact_ref", name="uq_model_artifact_ref"),
        Index("ix_model_artifacts_project_status", "project_id", "status"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    artifact_ref = Column(String(48), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    family = Column(String(64), nullable=True)
    source = Column(String(255), nullable=True)
    format = Column(String(16), nullable=False, default="GGUF")
    # 可空 = GLOBAL 元数据；非空 -> test_campaigns.id（项目私有）
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status = Column(String(24), nullable=False, default="REGISTERED", index=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=True)


class ModelVersions(Base):
    """模型版本 + 受控文件引用/大小/哈希/格式头校验结果。"""

    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("version_ref", name="uq_model_version_ref"),
        UniqueConstraint("artifact_id", "version", name="uq_model_version_artifact_version"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    version_ref = Column(String(48), unique=True, nullable=False, index=True)
    artifact_id = Column(
        String, ForeignKey("model_artifacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version = Column(String(64), nullable=False)
    format = Column(String(16), nullable=False, default="GGUF")
    storage_ref = Column(String(512), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    sha256 = Column(String(64), nullable=False, index=True)
    architecture = Column(String(64), nullable=True)
    quantization = Column(String(64), nullable=True)
    context_length = Column(Integer, nullable=True)
    source = Column(String(255), nullable=True)
    model_metadata = Column(JSON, nullable=True)
    status = Column(String(24), nullable=False, default="REGISTERED", index=True)
    file_status = Column(String(24), nullable=False, default="VALID")
    validated_at = Column(DateTime, nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=True)


class ModelInstances(Base):
    """模型运行实例（运行态元数据；不得只凭数据库字段判断进程存活）。"""

    __tablename__ = "model_instances"
    __table_args__ = (UniqueConstraint("instance_ref", name="uq_model_instance_ref"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    instance_ref = Column(String(48), unique=True, nullable=False, index=True)
    version_id = Column(
        String, ForeignKey("model_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # 执行上下文项目：全局模型被某项目成员使用时，实例归属该成员所在项目（隔离边界）
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    runtime = Column(String(32), nullable=False, default="llama.cpp")
    host = Column(String(64), nullable=True)
    port = Column(Integer, nullable=True)
    process_id = Column(Integer, nullable=True)
    # PID + 进程创建时间/身份令牌，防止 PID 复用后误杀其他进程
    process_identity = Column(String(128), nullable=True)
    status = Column(String(16), nullable=False, default="STOPPED", index=True)
    runtime_config = Column(JSON, nullable=True)
    resource_summary = Column(JSON, nullable=True)
    error_code = Column(String(64), nullable=True)
    error_message = Column(String(500), nullable=True)
    started_at = Column(DateTime, nullable=True)
    stopped_at = Column(DateTime, nullable=True)
    last_health_check = Column(DateTime, nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=True)


class ModelCapabilities(Base):
    """模型能力登记；`verified=True` 必须由真实测试记录支撑，不允许凭文件名推断。"""

    __tablename__ = "model_capabilities"
    __table_args__ = (
        UniqueConstraint("version_id", "capability_key", name="uq_model_capability_version_key"),
    )

    id = Column(String, primary_key=True, default=_new_uuid)
    version_id = Column(
        String, ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capability_key = Column(String(64), nullable=False)
    capability_value = Column(JSON, nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    verification_ref = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=True)


class ModelTestRuns(Base):
    """模型测试/推理记录；只保存摘要、时延与资源摘要，不保存完整 prompt 与认证信息。"""

    __tablename__ = "model_test_runs"
    __table_args__ = (UniqueConstraint("test_run_ref", name="uq_model_test_run_ref"),)

    id = Column(String, primary_key=True, default=_new_uuid)
    test_run_ref = Column(String(48), unique=True, nullable=False, index=True)
    version_id = Column(
        String, ForeignKey("model_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    instance_id = Column(
        String, ForeignKey("model_instances.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id = Column(
        String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    trace_id = Column(String(64), nullable=True, index=True)
    test_type = Column(String(32), nullable=False, default="chat_completion")
    status = Column(String(16), nullable=False, index=True)
    latency_ms = Column(Integer, nullable=True)
    first_token_latency_ms = Column(Integer, nullable=True)
    tokens_per_second = Column(Float, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    memory_usage = Column(JSON, nullable=True)
    result_summary = Column(JSON, nullable=True)
    error_code = Column(String(64), nullable=True)
    error_message = Column(String(500), nullable=True)
    evidence_ref = Column(String(64), nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


# --- P4 Provider Domain ---


class ProviderDefinitions(Base):
    __tablename__ = "provider_definitions"

    id = Column(String, primary_key=True, default=_new_uuid)
    provider_key = Column(String(64), unique=True, nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    display_name = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    adapter_key = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False, default="1.0")
    capabilities = Column(JSON, nullable=True)
    builtin = Column(Boolean, default=True, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, nullable=False)


class ProviderConfigurations(Base):
    __tablename__ = "provider_configurations"

    id = Column(String, primary_key=True, default=_new_uuid)
    config_ref = Column(String(48), unique=True, nullable=False, index=True)
    provider_key = Column(String(64), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    base_url = Column(String(512), nullable=False)
    credential_ref = Column(String(128), nullable=True)
    timeout_ms = Column(Integer, nullable=False, default=30000)
    connect_timeout_ms = Column(Integer, nullable=False, default=5000)
    max_retries = Column(Integer, nullable=False, default=1)
    enabled = Column(Boolean, default=True, nullable=False)
    status = Column(String(16), nullable=False, default="DRAFT")
    extra_config = Column(JSON, nullable=True)
    created_by = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, nullable=False)


class ProviderModelBindings(Base):
    __tablename__ = "provider_model_bindings"

    id = Column(String, primary_key=True, default=_new_uuid)
    binding_ref = Column(String(48), unique=True, nullable=False, index=True)
    config_ref = Column(String(48), nullable=False, index=True)
    provider_model_name = Column(String(256), nullable=False)
    model_alias = Column(String(128), nullable=False, index=True)
    model_version_ref = Column(String(48), nullable=True)
    purpose = Column(String(32), nullable=False, default="chat")
    capabilities = Column(JSON, nullable=True)
    priority = Column(Integer, nullable=False, default=100)
    enabled = Column(Boolean, default=True, nullable=False)
    context_length = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, nullable=False)


class ProviderHealthChecks(Base):
    __tablename__ = "provider_health_checks"

    id = Column(String, primary_key=True, default=_new_uuid)
    check_ref = Column(String(48), unique=True, nullable=False, index=True)
    config_ref = Column(String(48), nullable=False, index=True)
    status = Column(String(16), nullable=False)
    latency_ms = Column(Integer, nullable=True)
    error_code = Column(String(64), nullable=True)
    error_summary = Column(String(500), nullable=True)
    checked_at = Column(DateTime, default=_utcnow, nullable=False, index=True)


class ProviderRequests(Base):
    __tablename__ = "provider_requests"

    id = Column(String, primary_key=True, default=_new_uuid)
    request_ref = Column(String(48), unique=True, nullable=False, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    span_id = Column(String(64), nullable=True)
    project_id = Column(String, ForeignKey("test_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    config_ref = Column(String(48), nullable=True, index=True)
    binding_ref = Column(String(48), nullable=True, index=True)
    model_version_ref = Column(String(48), nullable=True)
    request_kind = Column(String(32), nullable=False, default="chat")
    status = Column(String(16), nullable=False, default="PENDING")
    latency_ms = Column(Integer, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)
    error_code = Column(String(64), nullable=True)
    payload_summary = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
    completed_at = Column(DateTime, nullable=True)
