"""内存进程句柄/端口登记表（后端重启后清空，不依赖它判断进程存活）。"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Set


@dataclass
class ProcessHandle:
    instance_ref: str
    pid: int
    identity: str
    popen: Any = None
    job: Any = None
    port: Optional[int] = None
    started_at: datetime = field(default_factory=datetime.utcnow)
    extra: dict[str, Any] = field(default_factory=dict)


class ProcessRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._handles: dict[str, ProcessHandle] = {}
        self._reserved_ports: Set[int] = set()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def register(self, handle: ProcessHandle) -> None:
        with self._lock:
            self._handles[handle.instance_ref] = handle
            if handle.port:
                self._reserved_ports.add(int(handle.port))

    def get(self, instance_ref: str) -> Optional[ProcessHandle]:
        with self._lock:
            return self._handles.get(instance_ref)

    def pop(self, instance_ref: str) -> Optional[ProcessHandle]:
        with self._lock:
            handle = self._handles.pop(instance_ref, None)
            if handle and handle.port:
                self._reserved_ports.discard(int(handle.port))
            return handle

    def release_port(self, port: Optional[int]) -> None:
        if port is None:
            return
        with self._lock:
            self._reserved_ports.discard(int(port))

    def try_reserve_port(self, port: int) -> bool:
        with self._lock:
            if int(port) in self._reserved_ports:
                return False
            self._reserved_ports.add(int(port))
            return True

    def reserved_ports(self) -> Set[int]:
        with self._lock:
            return set(self._reserved_ports)

    def active_handles(self) -> list[ProcessHandle]:
        with self._lock:
            return list(self._handles.values())

    def clear(self) -> None:
        with self._lock:
            self._handles.clear()
            self._reserved_ports.clear()