"""授权范围判定：任务只能跑在用户已授予、且未撤销的 scope 上。"""
from typing import Iterable, List

from backend.redteam import SCOPES, TASK_SCOPE


def normalize(scopes: Iterable[str] | None) -> List[str]:
    out: List[str] = []
    for scope in scopes or []:
        if scope in SCOPES and scope not in out:
            out.append(scope)
    return out


def required_scope(kind: str) -> str:
    scope = TASK_SCOPE.get(kind)
    if scope is None:
        raise ValueError(f"不支持的任务类型: {kind}")
    return scope


def has_scope(scopes: Iterable[str] | None, scope: str) -> bool:
    return scope in normalize(scopes)


def describe(scopes: Iterable[str] | None) -> List[str]:
    return [SCOPES[s] for s in normalize(scopes)]
