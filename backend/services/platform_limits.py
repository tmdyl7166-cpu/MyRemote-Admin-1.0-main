"""平台级限制开关（迁移 0018）。

设计目标：**写进去就真的生效**。每个 key 都有默认值兜底，读取方必须调
`get_value` / `is_enabled`，而不是自己硬编码，避免出现"页面上关掉了但后端照跑"。

当前真实生效的 key：

- `maintenance.read_only`（bool）：开启后除登录/改密外，所有写方法在中间件被 403；
- `redteam.require_online`（bool）：设备测试任务是否要求设备当前在线；
- `redteam.max_queued_tasks_per_device`（int）：单设备排队中的任务上限，超过直接 409；
- `crawler.max_pages_cap`（int）：爬虫单次页数上限，请求值会被钳制到该值；
- `auth.password_min_length`（int）：改密/建号时的最小密码长度。

只有超级管理员能写（接口层 `get_current_active_superuser`）。
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import PlatformLimits

# key -> (默认值, 中文名, 说明, 分组)
DEFAULTS: Dict[str, tuple] = {
    "maintenance.read_only": (
        False,
        "只读维护模式",
        "开启后除登录与改密外，所有写操作被拒绝（用于演示/维护时冻结平台）",
        "平台",
    ),
    "redteam.require_online": (
        True,
        "设备任务要求在线",
        "关闭后允许给离线设备排队任务；任务仍只使用合成样本",
        "红方设备",
    ),
    "redteam.max_queued_tasks_per_device": (
        3,
        "单设备排队上限",
        "同一设备处于 QUEUED 状态的任务数量上限，超过返回 409",
        "红方设备",
    ),
    "crawler.max_pages_cap": (
        10,
        "爬虫页数上限",
        "请求的 max_pages 会被钳制到该值（服务端硬上限仍是常量）",
        "采集",
    ),
    "auth.password_min_length": (
        8,
        "密码最小长度",
        "创建账号与修改密码时的最小长度校验",
        "账号",
    ),
}


def _row_to_value(row: PlatformLimits) -> Any:
    return row.value


def get_all(db: Session) -> List[Dict[str, Any]]:
    """返回全部限制项的当前值与默认值（默认项即使未落库也返回）。"""
    rows = {row.key: row for row in db.scalars(select(PlatformLimits)).all()}
    items: List[Dict[str, Any]] = []
    for key, (default, label, description, group) in DEFAULTS.items():
        row = rows.get(key)
        current = row.value if row is not None and row.value is not None else default
        items.append(
            {
                "key": key,
                "label": label,
                "description": description,
                "group": group,
                "value": current,
                "default": default,
                "source": "db" if row is not None else "default",
                "updated_by": getattr(row, "updated_by", None),
                "updated_at": row.updated_at.isoformat() if row is not None and row.updated_at else None,
            }
        )
    return items


def get_value(db: Session, key: str) -> Any:
    if key not in DEFAULTS:
        raise KeyError(f"未知的限制项: {key}")
    row = db.get(PlatformLimits, key)
    if row is None or row.value is None:
        return DEFAULTS[key][0]
    return row.value


def is_enabled(db: Session, key: str) -> bool:
    return bool(get_value(db, key))


def set_values(db: Session, updates: Dict[str, Any], actor: Optional[str] = None) -> List[Dict[str, Any]]:
    """写入限制项；类型必须与默认值一致，否则 ValueError（由接口转 422）。"""
    changed: List[str] = []
    for key, value in updates.items():
        if key not in DEFAULTS:
            raise ValueError(f"未知的限制项: {key}")
        default = DEFAULTS[key][0]
        if isinstance(default, bool) and not isinstance(value, bool):
            raise ValueError(f"{key} 需要布尔值")
        if isinstance(default, int) and not isinstance(default, bool):
            if not isinstance(value, int):
                raise ValueError(f"{key} 需要整数")
            if value < 0:
                raise ValueError(f"{key} 不能为负数")
        row = db.get(PlatformLimits, key)
        if row is None:
            row = PlatformLimits(
                key=key,
                value=value,
                label=DEFAULTS[key][1],
                description=DEFAULTS[key][2],
                group_key=DEFAULTS[key][3],
            )
            db.add(row)
        else:
            row.value = value
        row.updated_by = actor
        row.updated_at = datetime.now(timezone.utc)
        changed.append(key)
    db.commit()
    return [item for item in get_all(db) if item["key"] in changed]


def reset_to_defaults(db: Session, actor: Optional[str] = None) -> List[Dict[str, Any]]:
    """解除全部限制：把已落库的值删掉，读取时回到默认值。"""
    rows = db.scalars(select(PlatformLimits)).all()
    for row in rows:
        db.delete(row)
    db.commit()
    return get_all(db)
