"""AI Red Team - 受限执行器插件注册表

仅注册三个内置 Python 受限 HTTP 执行器；不加载动态脚本、不执行系统命令。
"""

from typing import Dict, List, Optional, Type

from backend.services.runners.authz import AuthzRunner
from backend.services.runners.base import (
    BaseRunner,
    HttpBudget,
    RunnerBlocked,
    RunnerContext,
    RunnerEvidence,
    RunnerLimitExceeded,
    RunnerMetadata,
    RunnerResult,
)
from backend.services.runners.data_integrity import DataIntegrityRunner
from backend.services.runners.web_security import WebSecurityRunner

_RUNNERS: Dict[str, Type[BaseRunner]] = {
    cls.metadata.runner_key: cls
    for cls in (WebSecurityRunner, AuthzRunner, DataIntegrityRunner)
}


def has_runner(runner_key: Optional[str]) -> bool:
    return bool(runner_key) and runner_key in _RUNNERS


def get_runner(runner_key: Optional[str]) -> Optional[BaseRunner]:
    cls = _RUNNERS.get(runner_key or "")
    return cls() if cls is not None else None


def list_runners() -> List[RunnerMetadata]:
    return [cls.metadata for cls in _RUNNERS.values()]


__all__ = [
    "BaseRunner",
    "HttpBudget",
    "RunnerBlocked",
    "RunnerContext",
    "RunnerEvidence",
    "RunnerLimitExceeded",
    "RunnerMetadata",
    "RunnerResult",
    "get_runner",
    "has_runner",
    "list_runners",
]
