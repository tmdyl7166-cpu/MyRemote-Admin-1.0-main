"""三级攻防模式控制器（L1 普通 / L2 破限 / L3 超限）

设计口径（与项目最终定位一致）：
- 三种模式是**三套可验证的执行策略**，不是三个外观不同的按钮：
  L1 常规资产检查与低影响测试；L2 在已授权实验室内提高覆盖与对抗仿真复杂度；
  L3 在可销毁隔离靶场内做高强度防御压力仿真。
- 模式只突破"强度 / 覆盖 / 仿真复杂度"，不突破授权边界：环境必须是已授权且通过隔离验证的
  已登记环境，目标必须已登记在范围内，L3 还必须有真实的可销毁后端与近期恢复验证。
- 模式切换只能由超级管理员执行，每次切换冻结一份策略版本（MPV-xxxxxxxx）；
  任务在创建时冻结 `operation_mode` + `mode_policy_version`，执行前由策略引擎校验一致性。
- 没有真实后端就不允许 L3：`snapshot_backend=none` 时 L3 直接拒绝，不做口头声明。
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.db.models import (
    Laboratories,
    ModePolicyVersions,
    OperationModeConfigs,
    OperationModeHistory,
    TestEnvironments,
    TestTasks,
)

MODE_ORDER = ("L1", "L2", "L3")

MODE_POLICIES: Dict[str, Dict[str, Any]] = {
    "L1": {
        "label": "普通模式",
        "rank": 1,
        "purpose": "常规资产检查与低影响安全测试",
        "requires_laboratory": False,
        "requires_environment_active": True,
        "requires_snapshot_backend": False,
        "requires_restore_verified_within_hours": None,
        "allowed_isolation_kinds": ["loopback", "container", "isolated_network", "vm"],
        "max_parallel_executions": 1,
        "max_steps_per_task": 12,
        "evidence_policy": "summary",
        "defense_correlation": "optional",
        "requires_reason": False,
        "requires_budget": False,
    },
    "L2": {
        "label": "破限模式",
        "rank": 2,
        "purpose": "在授权实验室内提高测试覆盖与无害对抗仿真复杂度",
        "requires_laboratory": True,
        "requires_environment_active": True,
        "requires_snapshot_backend": False,
        "requires_restore_verified_within_hours": None,
        "allowed_isolation_kinds": ["loopback", "container", "isolated_network", "vm"],
        "max_parallel_executions": 2,
        "max_steps_per_task": 40,
        "evidence_policy": "per_step",
        "defense_correlation": "best_effort",
        "requires_reason": True,
        "requires_budget": True,
    },
    "L3": {
        "label": "超限模式",
        "rank": 3,
        "purpose": "隔离可销毁靶场内的高强度、可恢复防御压力仿真",
        "requires_laboratory": True,
        "requires_environment_active": True,
        "requires_snapshot_backend": True,
        "requires_restore_verified_within_hours": 24,
        "allowed_isolation_kinds": ["container", "isolated_network", "vm"],
        "max_parallel_executions": 4,
        "max_steps_per_task": 80,
        "evidence_policy": "per_step_full",
        "defense_correlation": "required",
        "requires_reason": True,
        "requires_budget": True,
    },
}

SNAPSHOT_BACKENDS = ("none", "docker", "vm")
ISOLATION_KINDS = ("loopback", "container", "isolated_network", "vm")
MODE_REFUSAL_STATUS = 409


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_laboratory_id() -> str:
    return f"LAB-{uuid.uuid4().hex[:8].upper()}"


def new_history_id() -> str:
    return f"OMH-{uuid.uuid4().hex[:10].upper()}"


def new_config_id() -> str:
    return f"OMC-{uuid.uuid4().hex[:8].upper()}"


def new_policy_version() -> str:
    return f"MPV-{uuid.uuid4().hex[:8].upper()}"


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def rank(mode: Optional[str]) -> int:
    return MODE_POLICIES.get(str(mode or "L1"), MODE_POLICIES["L1"])["rank"]


def mode_policy(mode: str) -> Dict[str, Any]:
    if mode not in MODE_POLICIES:
        raise ValueError(f"未知模式: {mode}")
    policy = copy.deepcopy(MODE_POLICIES[mode])
    policy.update({"mode": mode, "format_version": 1})
    return policy


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def policy_hash(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


class ModeSwitchError(Exception):
    """模式切换被拒绝（带可回显的检查明细）。"""

    def __init__(self, status_code: int, detail: str, checks: Optional[List[Dict[str, Any]]] = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.checks = checks or []


# --- 实验室与配置读取 ---

def resolve_laboratory(db: Session, ref: str) -> Optional[Laboratories]:
    if not ref:
        return None
    lab = db.query(Laboratories).filter(Laboratories.laboratory_id == str(ref)).first()
    if lab is None:
        lab = db.query(Laboratories).filter(Laboratories.id == str(ref)).first()
    return lab


def laboratory_for_environment(db: Session, environment_id: Optional[str]) -> Optional[Laboratories]:
    if not environment_id:
        return None
    return (
        db.query(Laboratories)
        .filter(Laboratories.environment_id == environment_id, Laboratories.status == "active")
        .first()
    )


def get_config(db: Session, laboratory: Laboratories) -> Optional[OperationModeConfigs]:
    return (
        db.query(OperationModeConfigs)
        .filter(OperationModeConfigs.laboratory_id == laboratory.id)
        .first()
    )


def _budget_of(laboratory: Laboratories) -> Dict[str, Any]:
    return laboratory.budget if isinstance(laboratory.budget, dict) else {}


# --- 切换前置检查 ---

def evaluate_switch(
    db: Session,
    laboratory: Optional[Laboratories],
    target_mode: str,
    actor,
    reason: Optional[str],
) -> List[Dict[str, Any]]:
    """计算切换到 target_mode 的全部前置检查（不写库）。"""
    checks: List[Dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    mode_ok = target_mode in MODE_POLICIES
    add("mode_known", mode_ok, f"目标模式 {target_mode} 合法" if mode_ok else f"未知模式 {target_mode}")
    if not mode_ok:
        return checks

    policy = MODE_POLICIES[target_mode]
    is_upgrade = rank(target_mode) > 1

    add(
        "actor_is_superuser",
        bool(actor is not None and getattr(actor, "is_superuser", False)),
        "操作者为超级管理员" if getattr(actor, "is_superuser", False) else "仅超级管理员可以切换攻防模式",
    )
    add(
        "laboratory_present",
        laboratory is not None,
        "实验室存在" if laboratory is not None else "实验室不存在，无法切换模式",
    )
    if laboratory is None:
        return checks

    add(
        "laboratory_active",
        laboratory.status == "active",
        f"实验室状态 {laboratory.status}",
    )
    env = db.get(TestEnvironments, laboratory.environment_id) if laboratory.environment_id else None
    env_ready = bool(
        env is not None
        and env.status == "active"
        and env.isolation_verified is True
        and env.last_check_status == "passed"
    )
    add(
        "environment_ready",
        env_ready,
        (
            f"环境 {env.environment_id} 已激活并通过隔离/连通性检查"
            if env_ready
            else "实验室绑定的测试环境未激活或未通过隔离检查"
        ),
    )
    add(
        "laboratory_max_mode",
        rank(target_mode) <= int(laboratory.max_mode or 1),
        f"实验室最高允许模式 L{int(laboratory.max_mode or 1)}，目标 {target_mode}",
    )

    if is_upgrade:
        add(
            "isolation_kind_allowed",
            laboratory.isolation_kind in policy["allowed_isolation_kinds"],
            f"实验室隔离形态 {laboratory.isolation_kind} 在 {target_mode} 允许范围 {policy['allowed_isolation_kinds']} 内",
        )
        budget = _budget_of(laboratory)
        budget_ok = (
            not policy["requires_budget"]
            or bool(budget.get("max_requests_per_task") and budget.get("max_steps"))
        )
        add(
            "budget_declared",
            budget_ok,
            "已声明资源预算（请求上限 / 步骤上限）" if budget_ok else "L2/L3 必须在实验室登记资源预算（max_requests_per_task、max_steps）",
        )
        reason_ok = (not policy["requires_reason"]) or len(str(reason or "").strip()) >= 8
        add(
            "reason_provided",
            reason_ok,
            "已填写切换理由（≥8 字符）" if reason_ok else "L2/L3 切换必须填写切换理由（≥8 字符）",
        )

    if policy["requires_snapshot_backend"]:
        backend_ok = laboratory.snapshot_backend in ("docker", "vm") and bool(laboratory.snapshot_reference)
        add(
            "snapshot_backend_present",
            backend_ok,
            (
                f"可销毁后端 {laboratory.snapshot_backend}（{laboratory.snapshot_reference}）"
                if backend_ok
                else "L3 需要真实可销毁靶场后端（docker/vm）与快照标识；当前为 none 或缺失"
            ),
        )
        window = policy["requires_restore_verified_within_hours"]
        restored = as_utc(laboratory.restore_verified_at)
        fresh = bool(restored is not None and utcnow() - restored <= timedelta(hours=int(window)))
        add(
            "restore_verified_recent",
            fresh,
            (
                f"最近恢复验证 {restored.isoformat()} 在 {window} 小时内"
                if fresh
                else f"L3 要求 {window} 小时内完成过真实恢复验证"
            ),
        )
        add(
            "restore_evidence_present",
            bool(isinstance(laboratory.restore_evidence, dict) and laboratory.restore_evidence.get("restored") is True),
            "存在恢复验证证据" if isinstance(laboratory.restore_evidence, dict) and laboratory.restore_evidence.get("restored") is True else "缺少恢复验证证据",
        )

    return checks


def available_modes(db: Session, laboratory: Laboratories, actor) -> Dict[str, Dict[str, Any]]:
    """返回该实验室三档模式的可切换性（用于控制台预览，不写库）。"""
    result: Dict[str, Dict[str, Any]] = {}
    for mode in MODE_ORDER:
        checks = evaluate_switch(db, laboratory, mode, actor, reason="预览检查" if mode == "L1" else "")
        blockers = [c for c in checks if not c["passed"] and c["name"] != "reason_provided"]
        result[mode] = {
            "mode": mode,
            "label": MODE_POLICIES[mode]["label"],
            "available": not blockers,
            "blockers": [{"name": c["name"], "detail": c["detail"]} for c in blockers],
            "policy": mode_policy(mode),
        }
    return result


# --- 切换与冻结版本 ---

def switch_mode(
    db: Session,
    laboratory: Laboratories,
    target_mode: str,
    actor,
    reason: Optional[str],
    *,
    commit: bool = True,
) -> Dict[str, Any]:
    checks = evaluate_switch(db, laboratory, target_mode, actor, reason)
    failed = [c for c in checks if not c["passed"]]
    if failed:
        raise ModeSwitchError(
            MODE_REFUSAL_STATUS,
            "；".join(f"{c['name']}: {c['detail']}" for c in failed),
            checks,
        )

    policy = mode_policy(target_mode)
    version = ModePolicyVersions(
        id=str(uuid.uuid4()),
        version=new_policy_version(),
        mode=target_mode,
        policy=policy,
        policy_hash=policy_hash(policy),
        created_by=getattr(actor, "id", None),
        created_at=utcnow(),
    )
    db.add(version)

    config = get_config(db, laboratory)
    from_mode = config.current_mode if config is not None else None
    if config is None:
        config = OperationModeConfigs(
            id=str(uuid.uuid4()),
            config_id=new_config_id(),
            laboratory_id=laboratory.id,
            current_mode=target_mode,
            policy_version=version.version,
            mode_since=utcnow(),
            reason=reason,
            updated_by=getattr(actor, "id", None),
            updated_at=utcnow(),
        )
        db.add(config)
    else:
        config.current_mode = target_mode
        config.policy_version = version.version
        config.mode_since = utcnow()
        config.reason = reason
        config.updated_by = getattr(actor, "id", None)
        config.updated_at = utcnow()

    history = OperationModeHistory(
        id=str(uuid.uuid4()),
        history_id=new_history_id(),
        laboratory_id=laboratory.id,
        from_mode=from_mode,
        to_mode=target_mode,
        reason=reason,
        actor_id=getattr(actor, "id", None),
        actor_name=getattr(actor, "username", None),
        policy_version=version.version,
        checks=checks,
        created_at=utcnow(),
    )
    db.add(history)

    laboratory.updated_at = utcnow()
    if commit:
        db.commit()

    return {
        "laboratory_id": laboratory.laboratory_id,
        "from_mode": from_mode,
        "current_mode": target_mode,
        "policy_version": version.version,
        "policy": policy,
        "history_id": history.history_id,
        "checks": checks,
    }


# --- 任务侧闸门（供 policy_engine 调用） ---

def task_mode_checks(db: Session, task: TestTasks, env: Optional[TestEnvironments]) -> List[Tuple[str, bool, str]]:
    """任务模式闸门：任务冻结的模式/版本必须与实验室当前状态一致，L3 还要求恢复验证有效。"""
    results: List[Tuple[str, bool, str]] = []
    mode = task.operation_mode

    if not mode:
        results.append(("operation_mode", True, "历史任务未声明模式，按 L1 口径校验"))
        return results

    if mode not in MODE_POLICIES:
        results.append(("operation_mode", False, f"任务模式 {mode} 非法"))
        return results

    policy = MODE_POLICIES[mode]
    results.append(("operation_mode", True, f"任务模式 {mode}（{policy['label']}）"))

    laboratory = (
        db.get(Laboratories, task.laboratory_id)
        if task.laboratory_id
        else laboratory_for_environment(db, env.id if env is not None else None)
    )

    if policy["requires_laboratory"]:
        bound = bool(
            laboratory is not None
            and laboratory.status == "active"
            and env is not None
            and laboratory.environment_id == env.id
        )
        results.append((
            "mode_laboratory_binding",
            bound,
            (
                f"任务绑定实验室 {laboratory.laboratory_id}"
                if bound
                else "L2/L3 任务必须绑定一个 active 且与任务环境一致的实验室"
            ),
        ))
        if laboratory is None:
            return results
        capacity_ok = rank(mode) <= int(laboratory.max_mode or 1)
        results.append((
            "mode_laboratory_capacity",
            capacity_ok,
            f"实验室最高模式 L{int(laboratory.max_mode or 1)} / 任务模式 {mode}",
        ))
    elif laboratory is None:
        results.append(("mode_laboratory_binding", True, "L1 任务不要求实验室绑定"))
        return results

    if laboratory is None:
        return results

    config = get_config(db, laboratory)
    if config is None:
        results.append((
            "mode_policy_current",
            False if task.mode_policy_version else True,
            "实验室尚未配置模式" if task.mode_policy_version else "实验室未配置模式，历史任务放行",
        ))
    else:
        if task.mode_policy_version:
            same = task.mode_policy_version == config.policy_version
            results.append((
                "mode_policy_current",
                same,
                (
                    "任务冻结的策略版本与实验室当前版本一致"
                    if same
                    else f"模式已切换（任务 {task.mode_policy_version} / 当前 {config.policy_version}），需重新创建或重新审批"
                ),
            ))
        else:
            results.append(("mode_policy_current", True, "历史任务未冻结策略版本，按当前模式校验"))

        if rank(mode) > 1:
            same_mode = config.current_mode == mode
            results.append((
                "mode_config_matches",
                same_mode,
                f"实验室当前模式 {config.current_mode} / 任务模式 {mode}" + ("" if same_mode else "，不一致"),
            ))

    if policy["requires_snapshot_backend"]:
        restored = as_utc(laboratory.restore_verified_at)
        window = policy["requires_restore_verified_within_hours"]
        fresh = bool(restored is not None and utcnow() - restored <= timedelta(hours=int(window)))
        results.append((
            "mode_restore_verified",
            fresh,
            "L3 靶场恢复验证在有效期内" if fresh else f"L3 要求 {window} 小时内完成真实恢复验证",
        ))

    return results


def laboratory_to_dict(db: Session, laboratory: Laboratories) -> Dict[str, Any]:
    env = db.get(TestEnvironments, laboratory.environment_id) if laboratory.environment_id else None
    config = get_config(db, laboratory)
    restore_at = as_utc(laboratory.restore_verified_at)
    return {
        "id": laboratory.id,
        "laboratory_id": laboratory.laboratory_id,
        "project_id": getattr(laboratory, "project_id", None),
        "name": laboratory.name,
        "description": laboratory.description,
        "environment_id": laboratory.environment_id,
        "environment_ref": env.environment_id if env is not None else None,
        "environment_name": env.name if env is not None else None,
        "isolation_kind": laboratory.isolation_kind,
        "max_mode": int(laboratory.max_mode or 1),
        "snapshot_backend": laboratory.snapshot_backend,
        "snapshot_reference": laboratory.snapshot_reference,
        "restore_verified_at": restore_at.isoformat() if restore_at else None,
        "restore_verified_by": laboratory.restore_verified_by,
        "restore_evidence": laboratory.restore_evidence,
        "budget": _budget_of(laboratory),
        "status": laboratory.status,
        "current_mode": config.current_mode if config is not None else None,
        "mode_policy_version": config.policy_version if config is not None else None,
        "mode_since": as_utc(config.mode_since).isoformat() if config is not None and config.mode_since else None,
        "mode_reason": config.reason if config is not None else None,
        "created_at": as_utc(laboratory.created_at).isoformat() if laboratory.created_at else None,
    }
