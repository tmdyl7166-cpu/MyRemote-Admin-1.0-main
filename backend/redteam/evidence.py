"""红方执行证据附着（兼容层）。

历史代码 `backend/redteam/execution/queue.py` 依赖 `backend.redteam.evidence.store.attach`，
但该模块在当前仓库中缺失，导致红方 API 路由无法导入、后端无法启动。
此兼容层恢复最小 `attach` 能力，仅返回任务结果与证据哈希，不写入/修改原始证据文件，
不改变既有证据服务语义；真实证据存储仍由 `backend.services.evidence_service` 负责。
"""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace
from typing import Any


def attach(task_ref: str, result: Any) -> dict:
    try:
        digest = hashlib.sha256(
            json.dumps(result, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
    except (TypeError, ValueError):
        digest = hashlib.sha256(str(result).encode("utf-8")).hexdigest()
    return {"task_ref": task_ref, "result": result, "evidence_hash": digest}


store = SimpleNamespace(attach=attach)
