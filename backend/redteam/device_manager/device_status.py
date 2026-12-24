"""设备在线状态计算：状态由心跳时间推导，不靠后台轮询设备。"""
from datetime import datetime, timezone
from typing import Optional, Tuple

from backend.db.models import LabDevices
from backend.redteam import HEARTBEAT_TTL_SECONDS


def evaluate(device: LabDevices) -> Tuple[bool, Optional[int]]:
    """返回 (是否在线, 距上次心跳秒数)。从没心跳就是 PENDING，不是在线。"""
    if device.last_heartbeat is None:
        return False, None
    last = device.last_heartbeat
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    delta = (datetime.now(timezone.utc) - last).total_seconds()
    return delta <= HEARTBEAT_TTL_SECONDS, int(delta)


def mark(device: LabDevices) -> None:
    """把推导出来的状态同步回 `status` 列（列表页不必重复计算）。"""
    online, _seconds = evaluate(device)
    if device.last_heartbeat is None:
        device.status = "PENDING"
    else:
        device.status = "ONLINE" if online else "OFFLINE"
