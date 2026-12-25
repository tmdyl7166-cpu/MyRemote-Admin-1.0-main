"""统一鉴权与项目级数据隔离（TASK-AUTH-001 / GAP-01）

设计原则（与 `backend/core/rbac_catalog.py` 配套）：

1. **身份**：`superadmin / redteam / blueteam / observer` 是系统角色。
   `superadmin` 是 GLOBAL 作用域；其余三个是 PROJECT 作用域，靠
   `project_memberships` 分配。旧字段兼容见 `_legacy_identity`。
2. **项目成员关系**决定"能进哪些项目"；**权限码**决定"在里面能做什么"；
   **授权范围**（`test_campaigns.scope.authorization`）决定"具体目标/类别"。
   四者不互相替代。
3. **隔离在 SQL 阶段完成**：`scope_query()` 直接把项目范围条件加到查询上，
   不做"先全查出来再在 Python 里过滤"。
4. **统一 404**：越权读详情时不回显"存在但无权"，避免枚举探测；
   写操作同理（403 仅用于"身份类型不允许这类动作"，如观察方写）。
5. **拒绝留痕**：越权拒绝写 `audit_log`，只记 user / 项目 / 接口 / 原因，
   不写业务数据内容与任何密钥。

本模块只做判定与解析，不实现业务；路由通过 `AuthzContext` 使用。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence, Set

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from backend.core import rbac_catalog as catalog
from backend.core.security import get_current_user
from backend.db.base import get_db
from backend.db.models import (
    Credentials,
    EvidenceRecords,
    InfoCapabilityRecords,
    LabDevices,
    Permissions,
    ProjectMemberships,
    RangeTargets,
    Reports,
    RolePermissions,
    Roles,
    TestCampaigns,
    TestEnvironments,
    TestTasks,
    UserRoles,
    Users,
)

#: 越权读详情统一返回这个 404，避免泄露"对象是否存在"
NOT_FOUND_DETAIL = "对象不存在或无权访问"
#: 身份类型不允许该类动作（如观察方写业务数据）
DENIED_DETAIL = "当前身份没有执行该操作的权限"


def _deny_404() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)


def _deny_403(detail: str = DENIED_DETAIL) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


@dataclass
class AuthzContext:
    """一次请求内的鉴权上下文（含缓存，避免每个判定都打库）。"""

    db: Session
    user: Users
    request: Optional[Request] = None
    _global_role_codes: Optional[Set[str]] = None
    _memberships: Optional[dict] = None  # campaign_id -> set(role_code)
    _global_permissions: Optional[Set[str]] = None
    _role_permission_cache: dict = field(default_factory=dict)

    # --- 身份 ---

    @property
    def legacy_admin(self) -> bool:
        """旧字段 `users.role='admin'`（迁移前唯一的管理员判定）。"""
        return (getattr(self.user, "role", None) or "") == catalog.LEGACY_ADMIN_ROLE

    @property
    def is_superadmin(self) -> bool:
        if bool(self.user.is_superuser):
            return True
        return catalog.ROLE_SUPERADMIN in self.global_role_codes

    @property
    def is_global_admin(self) -> bool:
        """全局管理员 = 超级管理员 或 旧 admin 账号（保持迁移前的管理范围）。"""
        return self.is_superadmin or self.legacy_admin

    @property
    def identity_codes(self) -> Sequence[str]:
        """当前用户的身份代码列表：全局角色 + 项目角色（去重）。"""
        codes = set(self.global_role_codes)
        for roles in self.memberships.values():
            codes |= set(roles)
        if self.is_superadmin:
            codes.add(catalog.ROLE_SUPERADMIN)
        return sorted(codes)

    @property
    def global_role_codes(self) -> Set[str]:
        if self._global_role_codes is None:
            rows = self.db.execute(
                select(Roles.code)
                .join(UserRoles, UserRoles.role_id == Roles.id)
                .where(UserRoles.user_id == self.user.id)
            ).scalars().all()
            self._global_role_codes = {code for code in rows if code}
        return self._global_role_codes

    @property
    def memberships(self) -> dict:
        """有效成员关系：campaign_id -> {role_code, ...}（只算 is_active=True）。"""
        if self._memberships is None:
            rows = self.db.execute(
                select(ProjectMemberships.campaign_id, Roles.code)
                .join(Roles, Roles.id == ProjectMemberships.role_id)
                .where(
                    ProjectMemberships.user_id == self.user.id,
                    ProjectMemberships.is_active.is_(True),
                )
            ).all()
            mapping: dict = {}
            for campaign_id, role_code in rows:
                if not campaign_id or not role_code:
                    continue
                mapping.setdefault(campaign_id, set()).add(role_code)
            self._memberships = mapping
        return self._memberships

    # --- 权限 ---

    def _permissions_of_roles(self, role_codes: Iterable[str]) -> Set[str]:
        codes = tuple(sorted(set(role_codes)))
        if not codes:
            return set()
        if codes in self._role_permission_cache:
            return set(self._role_permission_cache[codes])
        rows = self.db.execute(
            select(Permissions.codename)
            .join(RolePermissions, RolePermissions.permission_id == Permissions.id)
            .join(Roles, Roles.id == RolePermissions.role_id)
            .where(Roles.code.in_(codes))
        ).scalars().all()
        result = {code for code in rows if code}
        self._role_permission_cache[codes] = result
        return set(result)

    @property
    def global_permissions(self) -> Set[str]:
        if self._global_permissions is None:
            granted: Set[str] = set()
            if self.is_superadmin:
                granted |= set(catalog.ALL_PERMISSION_CODES)
            elif self.legacy_admin:
                granted |= set(catalog.LEGACY_ADMIN_PERMISSIONS)
            granted |= self._permissions_of_roles(self.global_role_codes)
            self._global_permissions = granted
        return self._global_permissions

    def permissions_for(self, campaign_id: Optional[str]) -> Set[str]:
        """某项目内可用权限 = 全局权限 ∪ 该项目角色权限。"""
        granted = set(self.global_permissions)
        if campaign_id:
            roles = self.memberships.get(campaign_id) or set()
            granted |= self._permissions_of_roles(roles)
        else:
            for roles in self.memberships.values():
                granted |= self._permissions_of_roles(roles)
        return granted

    def has(self, permission: str, campaign_id: Optional[str] = None) -> bool:
        if self.is_global_admin:
            return permission in self.permissions_for(None)
        if campaign_id is not None and campaign_id not in self.memberships:
            return False
        return permission in self.permissions_for(campaign_id)

    def require(self, permission: str, campaign_id: Optional[str] = None) -> None:
        """权限不足：项目上下文里统一 404（不泄露对象），无项目上下文 403。"""
        if self.has(permission, campaign_id):
            return
        self.audit_denial(permission=permission, campaign_id=campaign_id)
        if campaign_id is not None:
            raise _deny_404()
        raise _deny_403()

    def has_any_write_permission(self) -> bool:
        """当前用户是否在任何作用域内持有写权限（观察方应为 False）。"""
        if self.is_global_admin:
            return True
        granted = self.permissions_for(None)
        return any(code in granted for code in catalog.WRITE_PERMISSION_CODES)

    # --- 项目范围 ---

    @property
    def campaign_ids(self) -> Optional[Set[str]]:
        """可访问项目 id 集合；None 表示全局（超级管理员 / 旧 admin）。"""
        if self.is_global_admin:
            return None
        return set(self.memberships.keys())

    def can_access_campaign(self, campaign_id: Optional[str]) -> bool:
        if self.is_global_admin:
            return True
        if not campaign_id:
            return False
        return campaign_id in self.memberships

    def scope_query(self, query: Select, column, *, include_unassigned: bool = False) -> Select:
        """把项目范围条件加到 SQL 上（不是取回后再过滤）。"""
        allowed = self.campaign_ids
        if allowed is None:
            return query
        if include_unassigned:
            return query.where((column.in_(allowed)) | (column.is_(None)))
        return query.where(column.in_(allowed))

    def ensure_campaign(self, campaign_id: Optional[str], permission: Optional[str] = None) -> None:
        campaign_id = (campaign_id or "").strip()
        if not campaign_id or not self.can_access_campaign(campaign_id):
            self.audit_denial(permission=permission or "project.read", campaign_id=campaign_id)
            raise _deny_404()
        if permission:
            self.require(permission, campaign_id)

    def ensure_project(self, project_ref: str, permission: Optional[str] = None) -> TestCampaigns:
        """按内部 id 或业务编号取项目，并校验访问权（统一 404）。"""
        project = self.db.scalar(
            select(TestCampaigns).where(
                (TestCampaigns.id == project_ref) | (TestCampaigns.campaign_id == project_ref)
            )
        )
        if project is None or not self.can_access_campaign(project.id):
            self.audit_denial(permission=permission or "project.read", campaign_id=project_ref)
            raise _deny_404()
        if permission:
            self.require(permission, project.id)
        return project

    # --- 审计 ---

    def audit_denial(self, *, permission: str, campaign_id: Optional[str] = None, detail: str = "") -> None:
        """越权拒绝留痕：只记身份/项目/接口/原因，不写业务数据。"""
        try:
            from backend.developer_center.security.audit import write_audit

            path = ""
            method = ""
            if self.request is not None:
                path = str(self.request.url.path)
                method = self.request.method
            write_audit(
                action="authz.denied",
                target_type="api",
                target_ref=path or None,
                actor=self.user,
                after={
                    "method": method,
                    "path": path,
                    "permission": permission,
                    "campaign_id": campaign_id or "",
                    "reason": detail or "缺少项目归属或权限码",
                    "identity": self.identity_codes,
                },
                result="failure",
                risk="medium",
                request=self.request,
                campaign_id=campaign_id or None,
            )
        except Exception:  # noqa: BLE001 - 审计失败不能把 403/404 变成 500
            pass


def get_authz(
    request: Request,
    db: Session = Depends(get_db),
    user: Users = Depends(get_current_user),
) -> AuthzContext:
    """FastAPI 依赖：一次请求一个鉴权上下文。"""
    return AuthzContext(db=db, user=user, request=request)


# --- 对象 → 项目解析 -------------------------------------------------------


def campaign_of_task(db: Session, task: TestTasks) -> Optional[str]:
    """任务 → 项目（任务表自带 campaign_id，指向 test_campaigns.id）。"""
    return task.campaign_id


def campaign_of_environment(db: Session, env: TestEnvironments) -> Optional[str]:
    return env.project_id


def campaign_of_report(db: Session, report: Reports) -> Optional[str]:
    if report.project_id:
        return report.project_id
    if report.task_id:
        task = db.get(TestTasks, report.task_id)
        return task.campaign_id if task else None
    return None


def campaign_of_evidence(db: Session, evidence: EvidenceRecords) -> Optional[str]:
    if evidence.task_id:
        task = db.get(TestTasks, evidence.task_id)
        return task.campaign_id if task else None
    return None


def campaign_of_range_target(target: RangeTargets) -> Optional[str]:
    return target.project_id


def campaign_of_info_record(record: InfoCapabilityRecords) -> Optional[str]:
    return record.project_id


def campaign_of_lab_device(db: Session, device: LabDevices) -> Optional[str]:
    """设备 → 环境 → 项目（设备表只存 environment_id 字符串）。"""
    if not device.environment_id:
        return None
    env = db.get(TestEnvironments, device.environment_id)
    return env.project_id if env else None


def campaign_of_credential(credential: Credentials) -> Optional[str]:
    return credential.project_id


# --- 对象级访问检查（读详情 / 写操作共用） ---------------------------------


def ensure_task_access(ctx: AuthzContext, task_ref: str, permission: str = "task.read") -> TestTasks:
    task = ctx.db.scalar(select(TestTasks).where(TestTasks.task_id == task_ref))
    if task is None:
        raise _deny_404()
    campaign_id = campaign_of_task(ctx.db, task)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return task


def ensure_environment_access(
    ctx: AuthzContext, env_id: str, permission: str = "environment.read"
) -> TestEnvironments:
    env = ctx.db.scalar(select(TestEnvironments).where(TestEnvironments.id == env_id))
    if env is None:
        env = ctx.db.scalar(
            select(TestEnvironments).where(TestEnvironments.environment_id == env_id)
        )
    if env is None:
        env = ctx.db.scalar(select(TestEnvironments).where(TestEnvironments.name == env_id))
    if env is None:
        raise _deny_404()
    campaign_id = campaign_of_environment(ctx.db, env)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return env


def ensure_range_target_access(
    ctx: AuthzContext, target_ref: str, permission: str = "range.read"
) -> RangeTargets:
    target = ctx.db.scalar(select(RangeTargets).where(RangeTargets.target_ref == target_ref))
    if target is None:
        raise _deny_404()
    campaign_id = campaign_of_range_target(target)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return target


def ensure_report_access(ctx: AuthzContext, report_ref: str, permission: str = "report.read") -> Reports:
    report = ctx.db.scalar(select(Reports).where(Reports.report_id == report_ref))
    if report is None:
        report = ctx.db.scalar(select(Reports).where(Reports.id == report_ref))
    if report is None:
        raise _deny_404()
    campaign_id = campaign_of_report(ctx.db, report)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return report


def ensure_evidence_access(
    ctx: AuthzContext, evidence_ref: str, permission: str = "evidence.read"
) -> EvidenceRecords:
    evidence = ctx.db.scalar(
        select(EvidenceRecords).where(EvidenceRecords.evidence_id == evidence_ref)
    )
    if evidence is None:
        evidence = ctx.db.scalar(select(EvidenceRecords).where(EvidenceRecords.id == evidence_ref))
    if evidence is None:
        raise _deny_404()
    campaign_id = campaign_of_evidence(ctx.db, evidence)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return evidence


def ensure_device_access(
    ctx: AuthzContext, device_ref: str, permission: str = "device.read"
) -> LabDevices:
    device = ctx.db.scalar(select(LabDevices).where(LabDevices.device_ref == device_ref))
    if device is None:
        raise _deny_404()
    campaign_id = campaign_of_lab_device(ctx.db, device)
    if not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return device


def ensure_credential_access(
    ctx: AuthzContext, cred_ref: str, permission: str = "credential.read"
) -> Credentials:
    credential = ctx.db.scalar(
        select(Credentials).where(Credentials.credential_id == cred_ref)
    )
    if credential is None:
        credential = ctx.db.scalar(select(Credentials).where(Credentials.id == cred_ref))
    if credential is None:
        raise _deny_404()
    campaign_id = campaign_of_credential(credential)
    if campaign_id is None:
        # 未归属项目的凭据只对全局管理员开放
        if not ctx.is_global_admin:
            ctx.audit_denial(permission=permission, campaign_id=None)
            raise _deny_404()
    elif not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return credential


def environment_ids_of(ctx: AuthzContext) -> Optional[Set[str]]:
    """可访问环境 id 集合（设备/环境类列表用）；None 表示全局。"""
    allowed = ctx.campaign_ids
    if allowed is None:
        return None
    if not allowed:
        return set()
    return set(
        ctx.db.execute(
            select(TestEnvironments.id).where(TestEnvironments.project_id.in_(allowed))
        ).scalars().all()
    )


def require_superadmin(ctx: AuthzContext) -> None:
    if not ctx.is_superadmin:
        raise _deny_403("需要超级管理员权限")


# --- 五组业务模块（TASK-AUTH-002 / 0025）-----------------------------------
#
# /analysis、/crawler、/content、/egress、/laboratories 在 0025 之前没有项目维度。
# 这里统一提供「对象 → 项目」解析与「项目范围 → SQL 条件」两件事，路由不再各写一套。
#
# `project_id IS NULL` 一律表示**待归属**：项目成员看不到（他无权访问任何项目），
# 只有全局管理员能在「待归属」清单里看到并显式归属，避免历史数据被自动塞进默认项目。


def campaign_of_analysis_run(run) -> Optional[str]:
    return run.project_id


def campaign_of_crawl_run(run) -> Optional[str]:
    return run.project_id


def campaign_of_content_job(job) -> Optional[str]:
    return job.project_id


def campaign_of_egress_profile(profile) -> Optional[str]:
    return profile.project_id


def campaign_of_laboratory(db: Session, laboratory) -> Optional[str]:
    """实验室 → 项目：优先看自己的列，缺失时经 environment_id 推导（不改数据）。"""
    if laboratory.project_id:
        return laboratory.project_id
    if laboratory.environment_id:
        env = db.get(TestEnvironments, laboratory.environment_id)
        if env is not None:
            return env.project_id
    return None


def _ensure_row_access(ctx: AuthzContext, row, campaign_id: Optional[str], permission: str):
    """对象级检查：不属于任何项目（待归属）时只对全局管理员开放。"""
    if campaign_id is None:
        if not ctx.is_global_admin:
            ctx.audit_denial(permission=permission, campaign_id=None)
            raise _deny_404()
    elif not ctx.can_access_campaign(campaign_id):
        ctx.audit_denial(permission=permission, campaign_id=campaign_id)
        raise _deny_404()
    if permission:
        ctx.require(permission, campaign_id)
    return row


def ensure_analysis_run_access(ctx: AuthzContext, run_ref: str, permission: str = "workspace.redteam.read"):
    from backend.db.models import AnalysisRuns

    run = ctx.db.scalar(
        select(AnalysisRuns).where((AnalysisRuns.run_id == run_ref) | (AnalysisRuns.id == run_ref))
    )
    if run is None:
        raise _deny_404()
    return _ensure_row_access(ctx, run, campaign_of_analysis_run(run), permission)


def ensure_crawl_run_access(ctx: AuthzContext, run_ref: str, permission: str = "workspace.redteam.read"):
    from backend.db.models import CrawlRuns

    run = ctx.db.scalar(
        select(CrawlRuns).where((CrawlRuns.run_id == run_ref) | (CrawlRuns.id == run_ref))
    )
    if run is None:
        raise _deny_404()
    return _ensure_row_access(ctx, run, campaign_of_crawl_run(run), permission)


def ensure_content_job_access(ctx: AuthzContext, job_ref: str, permission: str = "workspace.redteam.read"):
    from backend.db.models import ContentJobs

    job = ctx.db.scalar(
        select(ContentJobs).where((ContentJobs.job_id == job_ref) | (ContentJobs.id == job_ref))
    )
    if job is None:
        raise _deny_404()
    return _ensure_row_access(ctx, job, campaign_of_content_job(job), permission)


def ensure_egress_profile_access(
    ctx: AuthzContext, profile_ref: str, permission: str = "tool.read"
):
    from backend.db.models import EgressProfiles

    profile = ctx.db.scalar(
        select(EgressProfiles).where(
            (EgressProfiles.profile_id == profile_ref) | (EgressProfiles.id == profile_ref)
        )
    )
    if profile is None:
        raise _deny_404()
    return _ensure_row_access(ctx, profile, campaign_of_egress_profile(profile), permission)


def ensure_laboratory_access(ctx: AuthzContext, lab_ref: str, permission: str = "range.read"):
    from backend.db.models import Laboratories

    lab = ctx.db.scalar(
        select(Laboratories).where(
            (Laboratories.laboratory_id == lab_ref) | (Laboratories.id == lab_ref)
        )
    )
    if lab is None:
        raise _deny_404()
    return _ensure_row_access(ctx, lab, campaign_of_laboratory(ctx.db, lab), permission)


def resolve_write_project(
    ctx: AuthzContext,
    project_ref: Optional[str],
    permission: str,
    *,
    fallback_project_id: Optional[str] = None,
) -> Optional[str]:
    """写入时的项目归属判定（五组模块共用）。

    - 显式给了项目：必须是成员且具备该权限码，否则统一 404（不泄露项目是否存在）。
    - 没给项目、但能从关联对象推导（如环境自带 project_id）：用推导值，仍要做成员校验。
    - 都没有：全局管理员可以写入「待归属」（project_id = NULL，稍后显式归属）；
      项目成员不允许，返回 422 说明必须指定项目 —— 否则他建完自己都看不见。
    """
    ref = (project_ref or "").strip() or (fallback_project_id or "").strip() or None
    if ref:
        project = ctx.ensure_project(ref, permission)
        return project.id
    if ctx.is_global_admin:
        return None
    ctx.audit_denial(permission=permission, campaign_id=None, detail="写入未指定项目")
    from fastapi import HTTPException

    raise HTTPException(
        status_code=422,
        detail="必须指定项目（project_id）：项目成员不能创建不属于任何项目的数据",
    )

