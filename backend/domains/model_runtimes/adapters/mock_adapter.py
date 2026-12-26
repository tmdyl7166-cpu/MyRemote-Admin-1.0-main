"""测试专用 Mock Runtime Adapter / Fake Process（绝不由生产配置选择）。

仅用于 P3-A 在 Windows 环境验证运行时合同、生命周期与错误分支；
生产解析器 `get_runtime_adapter()` 只返回正式 `LlamaCppRuntimeAdapter`，不会根据环境变量启用本类。
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from backend.domains.model_runtimes.interfaces.runtime_adapter import RuntimeAdapter
from backend.domains.model_runtimes.schemas.runtime_schemas import (
    HealthCheckResult,
    InferenceRequest,
    InferenceResult,
    ModelValidation,
    ProcessInspection,
    ResourceMetrics,
    RuntimeDetection,
    RuntimeStartError,
    RuntimeStopError,
    RuntimeUnavailableError,
    StartedInstance,
    StopResult,
)
from backend.domains.models.constants import RUNTIME_LLAMA_CPP


@dataclass
class FakeProcess:
    pid: int
    identity: str
    port: int
    instance_ref: str
    alive: bool = True
    health_status: int = 200
    exit_code: Optional[int] = None
    stop_calls: int = 0
    health_calls: int = 0
    inference_calls: int = 0


@dataclass
class MockRuntimeAdapter(RuntimeAdapter):
    """用于逻辑测试的 Mock；支持注入启动失败/健康超时/推理失败/非法身份。"""

    runtime_name: str = RUNTIME_LLAMA_CPP
    detection_status: str = "READY"
    detection_version: Optional[str] = "mock-llama 0.0-test"
    host: str = "127.0.0.1"
    port_start: int = 18080
    port_end: int = 18089
    start_timeout_seconds: float = 0.5
    health_timeout_seconds: float = 0.2
    inference_timeout_seconds: float = 0.2
    stop_timeout_seconds: float = 1.0
    processes: dict[str, FakeProcess] = field(default_factory=dict)
    foreign_processes: dict[int, str] = field(default_factory=dict)
    fail_start_code: Optional[str] = None
    fail_start_message: Optional[str] = None
    start_times_out: bool = False
    exit_early: bool = False
    inference_mode: str = "success"  # success / timeout / http_error / invalid_response
    inference_content: str = "mock inference result"
    inference_latency_ms: int = 25
    inference_prompt_tokens: int = 4
    inference_completion_tokens: int = 6
    metrics_memory_bytes: Optional[int] = 128 * 1024 * 1024
    metrics_cpu_seconds: Optional[float] = 0.42
    _pid_seq: itertools.count = field(default_factory=lambda: itertools.count(41000))
    _port_seq: itertools.count = field(default_factory=lambda: itertools.count(1))

    def __post_init__(self) -> None:
        self.processes = {}
        self.foreign_processes = {}
        self._used_ports: set[int] = set()
        self._pid_seq = itertools.count(41000)
        self._port_seq = itertools.count(1)

    def reset(self) -> None:
        self.processes.clear()
        self.foreign_processes.clear()
        self._used_ports.clear()
        self.fail_start_code = None
        self.fail_start_message = None
        self.start_times_out = False
        self.exit_early = False
        self.inference_mode = "success"
        self.detection_status = "READY"

    def detect_runtime(self) -> RuntimeDetection:
        available = self.detection_status == "READY"
        code = None if available else ("RUNTIME_NOT_CONFIGURED" if self.detection_status == "NOT_CONFIGURED" else "RUNTIME_UNAVAILABLE")
        detail = "Mock 运行时可用" if available else "Mock 运行时不可用（测试模拟）"
        return RuntimeDetection(
            runtime=RUNTIME_LLAMA_CPP,
            status=self.detection_status,
            available=available,
            version=self.detection_version if available else None,
            executable_configured=self.detection_status != "NOT_CONFIGURED",
            executable_available=available,
            host=self.host,
            port_range=f"{self.port_start}-{self.port_end}",
            detail_code=code,
            detail=detail,
        )

    def get_runtime_version(self) -> Optional[str]:
        return self.detection_version if self.detection_status == "READY" else None

    def get_capabilities(self) -> dict[str, Any]:
        return {
            "runtime": RUNTIME_LLAMA_CPP,
            "available": self.detection_status == "READY",
            "detected_version": self.get_runtime_version(),
            "supported_formats": ["GGUF"],
            "supported_inference_types": ["chat_completion"],
            "default_host": self.host,
            "port_range": f"{self.port_start}-{self.port_end}",
            "supported_parameters": {
                "context_length": {"min": 128, "max": 131072, "default": 2048},
                "threads": {"min": 1, "max": 64, "default": 2},
                "gpu_layers": {"min": 0, "max": 200, "default": 0},
                "parallel": {"min": 1, "max": 4, "default": 1},
            },
            "gpu_acceleration": "not_available_in_mock",
            "notes": "测试专用 Mock 适配器，不代表真实模型运行能力。",
        }

    def validate_model(self, model_path: Path, *, expected_sha256: Optional[str] = None) -> ModelValidation:
        path = Path(model_path)
        if not path.is_file():
            return ModelValidation(False, "MODEL_FILE_NOT_FOUND", "模型文件不存在")
        if not path.name.lower().endswith(".gguf"):
            return ModelValidation(False, "MODEL_FORMAT_UNSUPPORTED", "仅支持 GGUF 模型文件")
        return ModelValidation(True, None, "Mock 文件校验通过")

    def start_instance(
        self,
        instance_ref: str,
        model_path: Path,
        runtime_config: dict[str, Any],
    ) -> StartedInstance:
        detection = self.detect_runtime()
        if not detection.available:
            raise RuntimeUnavailableError(detection.detail_code or "RUNTIME_UNAVAILABLE", detection.detail)
        if self.fail_start_code:
            raise RuntimeStartError(self.fail_start_code, self.fail_start_message or "模拟启动失败")
        if self.exit_early:
            raise RuntimeStartError("PROCESS_EXITED_EARLY", "llama-server 在模型加载完成前异常退出")
        if self.start_times_out:
            time.sleep(min(self.start_timeout_seconds, 0.05))
            raise RuntimeStartError("HEALTH_CHECK_TIMEOUT", "llama-server 启动后健康检查超时")
        if not Path(model_path).is_file():
            raise RuntimeStartError("MODEL_FILE_NOT_FOUND", "模型文件不存在")
        port = None
        for candidate in range(self.port_start, self.port_end + 1):
            if candidate not in self._used_ports:
                port = candidate
                break
        if port is None:
            raise RuntimeStartError("PORT_RANGE_EXHAUSTED", "配置的模型运行时端口范围内没有可用端口")
        self._used_ports.add(port)
        pid = next(self._pid_seq)
        proc = FakeProcess(
            pid=pid,
            identity=f"fake:{instance_ref}:{pid}",
            port=port,
            instance_ref=instance_ref,
        )
        self.processes[instance_ref] = proc
        return StartedInstance(
            runtime=RUNTIME_LLAMA_CPP,
            pid=pid,
            host=self.host,
            port=port,
            process_identity=proc.identity,
            version=detection.version,
        )

    def inspect_process(self, pid: Optional[int], process_identity: Optional[str]) -> ProcessInspection:
        if not pid:
            return ProcessInspection(False, False, "PROCESS_EXITED", "未记录进程 PID")
        for proc in self.processes.values():
            if proc.pid == pid:
                if not proc.alive:
                    return ProcessInspection(False, False, "PROCESS_EXITED", "进程已退出")
                if proc.identity != process_identity:
                    return ProcessInspection(True, False, "PID_IDENTITY_MISMATCH", "进程身份令牌不匹配")
                return ProcessInspection(True, True, None, "进程存活且身份匹配")
        if pid in self.foreign_processes:
            if self.foreign_processes[pid] == process_identity:
                return ProcessInspection(True, True, None, "外部进程身份匹配（测试模拟）")
            return ProcessInspection(True, False, "PID_IDENTITY_MISMATCH", "PID 属于其他进程")
        return ProcessInspection(False, False, "PROCESS_EXITED", "进程不存在")

    def health_check(
        self,
        host: str,
        port: int,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> HealthCheckResult:
        inspection = self.inspect_process(pid, process_identity)
        if not inspection.alive:
            return HealthCheckResult(False, None, "PROCESS_EXITED", "模型进程已退出")
        if not inspection.identity_matches:
            return HealthCheckResult(False, None, "PID_IDENTITY_MISMATCH", inspection.detail)
        proc = next((p for p in self.processes.values() if p.pid == pid), None)
        if proc is None:
            return HealthCheckResult(False, None, "PROCESS_EXITED", "Mock 进程不存在")
        proc.health_calls += 1
        if proc.health_status == 503:
            return HealthCheckResult(False, 503, "MODEL_LOADING", "模型服务正在加载", 2)
        if proc.health_status != 200:
            return HealthCheckResult(False, proc.health_status, "HEALTH_CHECK_FAILED", "模型服务健康检查失败", 2)
        return HealthCheckResult(True, 200, None, "模型服务健康", 2)

    def inference(
        self,
        host: str,
        port: int,
        pid: Optional[int],
        process_identity: Optional[str],
        request: InferenceRequest,
    ) -> InferenceResult:
        inspection = self.inspect_process(pid, process_identity)
        if not inspection.alive:
            return InferenceResult(False, error_code="PROCESS_EXITED", error_message="模型进程已退出")
        if not inspection.identity_matches:
            return InferenceResult(False, error_code="PID_IDENTITY_MISMATCH", error_message=inspection.detail)
        proc = next((p for p in self.processes.values() if p.pid == pid), None)
        if proc is None:
            return InferenceResult(False, error_code="PROCESS_EXITED", error_message="Mock 进程不存在")
        proc.inference_calls += 1
        if self.inference_mode == "timeout":
            return InferenceResult(
                False,
                latency_ms=int(self.inference_timeout_seconds * 1000),
                error_code="INFERENCE_TIMEOUT",
                error_message="模型推理请求超时",
            )
        if self.inference_mode == "http_error":
            return InferenceResult(False, latency_ms=5, error_code="INFERENCE_FAILED", error_message="模型推理服务返回 HTTP 500")
        if self.inference_mode == "invalid_response":
            return InferenceResult(
                False, latency_ms=5, error_code="INFERENCE_INVALID_RESPONSE", error_message="模型推理响应结构无效"
            )
        completion = self.inference_completion_tokens
        tps = round(completion / (self.inference_latency_ms / 1000.0), 3) if self.inference_latency_ms > 0 else None
        return InferenceResult(
            True,
            content=self.inference_content,
            prompt_tokens=self.inference_prompt_tokens,
            completion_tokens=completion,
            total_tokens=self.inference_prompt_tokens + completion,
            latency_ms=self.inference_latency_ms,
            first_token_latency_ms=None,
            tokens_per_second=tps,
            finish_reason="stop",
        )

    def stop_instance(
        self,
        instance_ref: str,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> StopResult:
        proc = self.processes.get(instance_ref)
        if proc is None:
            # 可能是外部/遗留进程：只允许身份完全匹配时停止，否则拒绝
            if pid and pid in self.foreign_processes:
                if self.foreign_processes[pid] != process_identity:
                    raise RuntimeStopError("PID_IDENTITY_MISMATCH", "进程身份令牌不匹配，已拒绝终止进程")
                self.foreign_processes.pop(pid, None)
                return StopResult(True, False, False, None, None, "外部测试进程已停止")
            return StopResult(True, False, True, None, None, "模型进程已退出")
        if not proc.alive:
            return StopResult(True, False, True, proc.exit_code, None, "模型进程已退出")
        if proc.pid != pid or proc.identity != process_identity:
            raise RuntimeStopError("PID_IDENTITY_MISMATCH", "进程身份令牌不匹配，已拒绝终止进程")
        proc.stop_calls += 1
        proc.alive = False
        proc.exit_code = 0
        self._used_ports.discard(proc.port)
        return StopResult(True, False, False, 0, None, "模型进程已停止")

    def collect_metrics(self, pid: Optional[int], process_identity: Optional[str]) -> ResourceMetrics:
        inspection = self.inspect_process(pid, process_identity)
        if not inspection.alive or not inspection.identity_matches:
            return ResourceMetrics(available=False, detail="进程未运行或身份不匹配")
        return ResourceMetrics(
            available=self.metrics_memory_bytes is not None or self.metrics_cpu_seconds is not None,
            memory_rss_bytes=self.metrics_memory_bytes,
            cpu_time_seconds=self.metrics_cpu_seconds,
            gpu_available=None,
            gpu_memory_bytes=None,
            detail="Mock 资源指标（仅用于逻辑测试）",
        )

    # 测试辅助：模拟异常退出、PID 被其他进程复用
    def crash_instance(self, instance_ref: str, exit_code: int = 137) -> None:
        proc = self.processes[instance_ref]
        proc.alive = False
        proc.exit_code = exit_code

    def make_foreign_pid(self, pid: int, identity: str) -> None:
        self.foreign_processes[pid] = identity