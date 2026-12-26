"""模型运行时适配器抽象合同（P3A-05）。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

from backend.domains.model_runtimes.schemas.runtime_schemas import (
    HealthCheckResult,
    InferenceRequest,
    InferenceResult,
    ModelValidation,
    ProcessInspection,
    ResourceMetrics,
    RuntimeDetection,
    StartedInstance,
    StopResult,
)


class RuntimeAdapter(ABC):
    """模型运行时统一接口；正式实现：LlamaCppRuntimeAdapter。"""

    runtime_name: str

    @abstractmethod
    def detect_runtime(self) -> RuntimeDetection:
        raise NotImplementedError

    @abstractmethod
    def get_runtime_version(self) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    def get_capabilities(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def validate_model(self, model_path: Path, *, expected_sha256: Optional[str] = None) -> ModelValidation:
        raise NotImplementedError

    @abstractmethod
    def start_instance(
        self,
        instance_ref: str,
        model_path: Path,
        runtime_config: dict[str, Any],
    ) -> StartedInstance:
        raise NotImplementedError

    @abstractmethod
    def inspect_process(self, pid: Optional[int], process_identity: Optional[str]) -> ProcessInspection:
        raise NotImplementedError

    @abstractmethod
    def health_check(
        self,
        host: str,
        port: int,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> HealthCheckResult:
        raise NotImplementedError

    @abstractmethod
    def inference(
        self,
        host: str,
        port: int,
        pid: Optional[int],
        process_identity: Optional[str],
        request: InferenceRequest,
    ) -> InferenceResult:
        raise NotImplementedError

    @abstractmethod
    def stop_instance(
        self,
        instance_ref: str,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> StopResult:
        raise NotImplementedError

    @abstractmethod
    def collect_metrics(self, pid: Optional[int], process_identity: Optional[str]) -> ResourceMetrics:
        raise NotImplementedError