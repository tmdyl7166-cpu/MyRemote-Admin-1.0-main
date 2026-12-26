"""生产运行时适配器单例解析。

只返回正式 LlamaCppRuntimeAdapter；MockRuntimeAdapter 仅测试直接注入，不提供生产环境变量开关。
"""
from __future__ import annotations

import threading
from typing import Optional

from backend.core.config import settings
from backend.domains.model_runtimes.adapters.llama_cpp_adapter import LlamaCppRuntimeAdapter
from backend.domains.model_runtimes.interfaces.runtime_adapter import RuntimeAdapter

_lock = threading.Lock()
_adapter: Optional[RuntimeAdapter] = None


def get_runtime_adapter() -> RuntimeAdapter:
    global _adapter
    if _adapter is None:
        with _lock:
            if _adapter is None:
                _adapter = LlamaCppRuntimeAdapter(settings)
    return _adapter


def set_runtime_adapter_for_tests(adapter: Optional[RuntimeAdapter]) -> None:
    """仅测试使用：替换/清空生产单例；生产代码不调用。"""
    global _adapter
    with _lock:
        _adapter = adapter