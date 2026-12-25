"""工具适配器注册表（TASK-TOOL-001）

独立于 `backend.services.runners`（内置受限 Python Runner 注册表）：
适配器只负责"外部工具能不能被平台以受控方式调用"的检测 / 校验 / 解析。

当前已注册（第一批安全工具，与 attack_tools 台账的 tool_key 对齐）：
- nmap（端口可达性检查）
- zaproxy（OWASP ZAP 服务型被动基线）
- syft（源码目录 → SBOM）
- grype（SBOM → 依赖漏洞）

**不**在此注册任何 HTTP 执行入口；调用只发生在生命周期评估与后续任务执行链内部。
"""

from __future__ import annotations

from typing import Dict, List, Optional

from backend.services.tool_adapters.base import (
    AdapterCheck,
    AdapterContext,
    AdapterOutcome,
    ToolAdapter,
    run_subprocess,
)
from backend.services.tool_adapters.grype import GrypeAdapter, validate_sbom_path
from backend.services.tool_adapters.nmap import NmapAdapter, validate_host, validate_port_spec
from backend.services.tool_adapters.syft import SyftAdapter
from backend.services.tool_adapters.zap import ZapAdapter

ADAPTER_CLASSES = (NmapAdapter, ZapAdapter, SyftAdapter, GrypeAdapter)

_ADAPTERS: Dict[str, ToolAdapter] = {cls.tool_key: cls() for cls in ADAPTER_CLASSES}


def get_adapter(tool_key: Optional[str]) -> Optional[ToolAdapter]:
    """按 tool_key 取适配器；不存在返回 None（≠ 无适配器 == 适配检测 MISSING）。"""
    if not tool_key:
        return None
    return _ADAPTERS.get(str(tool_key))


def has_adapter(tool_key: Optional[str]) -> bool:
    return get_adapter(tool_key) is not None


def list_adapters() -> List[ToolAdapter]:
    return list(_ADAPTERS.values())


def adapter_keys() -> List[str]:
    return list(_ADAPTERS.keys())


__all__ = [
    "AdapterCheck",
    "AdapterContext",
    "AdapterOutcome",
    "ToolAdapter",
    "adapter_keys",
    "get_adapter",
    "has_adapter",
    "list_adapters",
    "run_subprocess",
    "validate_host",
    "validate_port_spec",
    "validate_sbom_path",
]