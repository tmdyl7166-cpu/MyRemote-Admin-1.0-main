"""运行时数据结构与领域异常（不包含任何系统绝对路径或秘密）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


class RuntimeAdapterError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class RuntimeUnavailableError(RuntimeAdapterError):
    """llama-server 未配置/不存在/不可执行。"""


class RuntimeStartError(RuntimeAdapterError):
    """启动失败（端口占用、提前退出、健康检查超时等）。"""


class RuntimeStopError(RuntimeAdapterError):
    """停止失败或进程身份校验不通过。"""


class RuntimeInferenceError(RuntimeAdapterError):
    """推理请求失败/超时/响应无效。"""


@dataclass(frozen=True)
class RuntimeDetection:
    runtime: str
    status: str  # READY / NOT_CONFIGURED / UNAVAILABLE
    available: bool
    version: Optional[str]
    executable_configured: bool
    executable_available: bool
    host: str
    port_range: str
    detail_code: Optional[str]
    detail: str


@dataclass(frozen=True)
class ModelValidation:
    ok: bool
    error_code: Optional[str]
    detail: str


@dataclass(frozen=True)
class StartedInstance:
    runtime: str
    pid: int
    host: str
    port: int
    process_identity: str
    version: Optional[str] = None


@dataclass(frozen=True)
class ProcessInspection:
    alive: bool
    identity_matches: bool
    error_code: Optional[str]
    detail: str


@dataclass(frozen=True)
class HealthCheckResult:
    healthy: bool
    status_code: Optional[int]
    error_code: Optional[str]
    detail: str
    latency_ms: Optional[int] = None


@dataclass(frozen=True)
class InferenceRequest:
    prompt: str
    max_tokens: int = 64
    temperature: float = 0.2
    system_prompt: Optional[str] = None


@dataclass(frozen=True)
class InferenceResult:
    ok: bool
    content: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[int] = None
    first_token_latency_ms: Optional[int] = None
    tokens_per_second: Optional[float] = None
    finish_reason: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


@dataclass(frozen=True)
class StopResult:
    stopped: bool
    forced: bool
    already_exited: bool
    exit_code: Optional[int]
    error_code: Optional[str]
    detail: str


@dataclass(frozen=True)
class ResourceMetrics:
    available: bool
    memory_rss_bytes: Optional[int] = None
    cpu_time_seconds: Optional[float] = None
    gpu_available: Optional[bool] = None
    gpu_memory_bytes: Optional[int] = None
    detail: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "memory_rss_bytes": self.memory_rss_bytes,
            "cpu_time_seconds": self.cpu_time_seconds,
            "gpu_available": self.gpu_available,
            "gpu_memory_bytes": self.gpu_memory_bytes,
            "detail": self.detail,
        }