"""正式 llama.cpp / llama-server 运行时适配器（P3A-05 / P3-06）。

这是真实实现，不是接口占位：
- 仅使用管理员配置的绝对可执行文件路径（MODEL_RUNTIME_EXECUTABLE），不在 PATH 中搜索、不接受用户传入命令；
- 子进程使用 `shell=False` + 参数数组 + 白名单运行时配置（context_length/threads/gpu_layers/parallel）；
- 仅绑定回环地址（MODEL_RUNTIME_HOST），端口从受控范围分配；
- 启动后轮询真实 `/health`；推理调用真实 OpenAI 兼容 `/v1/chat/completions`；
- 停止前验证 PID + 进程身份令牌，后端重启后也按身份令牌核验，不误杀其他进程；
- 依赖缺失（未配置 llama-server）时如实返回 NOT_CONFIGURED/UNAVAILABLE，绝不伪造运行成功。
"""
from __future__ import annotations

import hashlib
import ipaddress
import os
import struct
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from backend.core.config import settings as default_settings
from backend.domains.model_runtimes.interfaces.runtime_adapter import RuntimeAdapter
from backend.domains.model_runtimes.process.process_manager import ManagedProcessManager
from backend.domains.model_runtimes.schemas.runtime_schemas import (
    HealthCheckResult,
    InferenceRequest,
    InferenceResult,
    ModelValidation,
    ProcessInspection,
    ResourceMetrics,
    RuntimeDetection,
    RuntimeInferenceError,
    RuntimeStartError,
    RuntimeStopError,
    RuntimeUnavailableError,
    StartedInstance,
    StopResult,
)
from backend.domains.models.constants import (
    INFERENCE_BOUNDS,
    RUNTIME_DEFAULTS,
    RUNTIME_LLAMA_CPP,
    RUNTIME_PARAM_BOUNDS,
)

_SUPPORTED_GGUF_VERSIONS = (1, 2, 3)
_GGUF_MIN_HEADER = 24
_VERSION_TIMEOUT_SECONDS = 5


class LlamaCppRuntimeAdapter(RuntimeAdapter):
    runtime_name = RUNTIME_LLAMA_CPP

    def __init__(self, settings_obj: Any = None, process_manager: Optional[ManagedProcessManager] = None) -> None:
        self.settings = settings_obj or default_settings
        self.host = str(self.settings.MODEL_RUNTIME_HOST)
        self._validate_loopback_host(self.host)
        self.port_start, self.port_end = self.settings.model_runtime_port_bounds
        self.executable_path: Optional[Path] = None
        configured = self.settings.model_runtime_executable_path
        if configured is not None:
            cfg_path = Path(configured)
            if cfg_path.is_absolute():
                self.executable_path = cfg_path
        self.start_timeout = float(self.settings.MODEL_RUNTIME_START_TIMEOUT)
        self.health_interval = float(self.settings.MODEL_RUNTIME_HEALTH_INTERVAL)
        self.health_timeout = float(self.settings.MODEL_RUNTIME_HEALTH_TIMEOUT)
        self.inference_timeout = float(self.settings.MODEL_RUNTIME_INFERENCE_TIMEOUT)
        self.stop_timeout = float(self.settings.MODEL_RUNTIME_STOP_TIMEOUT)
        self.poll_interval = float(self.settings.MODEL_RUNTIME_POLL_INTERVAL)
        self.manager = process_manager or ManagedProcessManager()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate_loopback_host(host: str) -> str:
        try:
            address = ipaddress.ip_address((host or "").strip())
        except ValueError as exc:
            raise RuntimeStartError("INVALID_HOST", "模型运行时监听地址必须是回环 IP") from exc
        if not address.is_loopback:
            raise RuntimeStartError("INVALID_HOST", "模型运行时只允许绑定回环地址")
        return str(address)

    @staticmethod
    def _safe_error_text(value: Any, limit: int = 200) -> str:
        text = " ".join(str(value or "").split())
        return text[:limit]

    def _probe_version(self) -> tuple[Optional[str], Optional[str], Optional[str]]:
        """返回 (version, error_code, error_detail)。不输出完整可执行路径。"""
        path = self.executable_path
        if path is None:
            return None, "RUNTIME_NOT_CONFIGURED", "未配置 llama-server 可执行文件（MODEL_RUNTIME_EXECUTABLE 为空或不是绝对路径）"
        try:
            if not path.is_file():
                return None, "RUNTIME_EXECUTABLE_NOT_FOUND", "配置的 llama-server 可执行文件不存在"
            if os.name != "nt" and not os.access(path, os.X_OK):
                return None, "RUNTIME_EXECUTABLE_NOT_EXECUTABLE", "配置的 llama-server 文件不可执行"
        except OSError:
            return None, "RUNTIME_EXECUTABLE_NOT_FOUND", "配置的 llama-server 可执行文件不可访问"
        try:
            proc = subprocess.run(
                [str(path), "--version"],
                capture_output=True,
                text=True,
                timeout=_VERSION_TIMEOUT_SECONDS,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            return None, "RUNTIME_VERSION_TIMEOUT", "llama-server 版本探测超时"
        except OSError:
            return None, "RUNTIME_EXECUTABLE_NOT_FOUND", "无法执行 llama-server 版本探测"
        output = (proc.stdout or "") + "\n" + (proc.stderr or "")
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        if proc.returncode != 0 or not lines:
            return None, "RUNTIME_VERSION_UNEXPECTED", "llama-server 版本探测返回异常"
        first_line = self._safe_error_text(lines[0], 120)
        lowered = output.lower()
        if not ("version" in lowered and ("build" in lowered or "commit" in lowered)):
            return None, "RUNTIME_VERSION_UNEXPECTED", "可执行文件版本输出不符合 llama.cpp 运行时预期"
        return first_line, None, None

    def detect_runtime(self) -> RuntimeDetection:
        configured = self.executable_path is not None
        if not configured:
            return RuntimeDetection(
                runtime=RUNTIME_LLAMA_CPP,
                status="NOT_CONFIGURED",
                available=False,
                version=None,
                executable_configured=False,
                executable_available=False,
                host=self.host,
                port_range=f"{self.port_start}-{self.port_end}",
                detail_code="RUNTIME_NOT_CONFIGURED",
                detail="未配置 llama-server 可执行文件（MODEL_RUNTIME_EXECUTABLE 为空或不是绝对路径）",
            )
        exists = bool(self.executable_path and self.executable_path.is_file())
        version, error_code, detail = self._probe_version()
        available = version is not None
        return RuntimeDetection(
            runtime=RUNTIME_LLAMA_CPP,
            status="READY" if available else "UNAVAILABLE",
            available=available,
            version=version,
            executable_configured=True,
            executable_available=exists,
            host=self.host,
            port_range=f"{self.port_start}-{self.port_end}",
            detail_code=error_code,
            detail=detail or ("llama-server 可用" if available else "llama-server 不可用"),
        )

    def get_runtime_version(self) -> Optional[str]:
        version, _code, _detail = self._probe_version()
        return version

    def get_capabilities(self) -> dict[str, Any]:
        detection = self.detect_runtime()
        return {
            "runtime": RUNTIME_LLAMA_CPP,
            "available": detection.available,
            "detected_version": detection.version,
            "supported_formats": ["GGUF"],
            "supported_inference_types": ["chat_completion"],
            "default_host": self.host,
            "port_range": f"{self.port_start}-{self.port_end}",
            "supported_parameters": {
                key: {"min": bounds[0], "max": bounds[1], "default": RUNTIME_DEFAULTS[key]}
                for key, bounds in RUNTIME_PARAM_BOUNDS.items()
            },
            "inference_limits": dict(INFERENCE_BOUNDS),
            "gpu_acceleration": "optional_via_llama_cpp_gpu_layers_not_verified_in_this_environment",
            "notes": "能力可用性取决于实际 llama-server 与模型文件；未进行真实推理验证的能力不会标记为已通过。",
        }

    def validate_model(self, model_path: Path, *, expected_sha256: Optional[str] = None) -> ModelValidation:
        path = Path(model_path)
        try:
            if not path.is_file():
                return ModelValidation(False, "MODEL_FILE_NOT_FOUND", "模型文件不存在")
        except OSError:
            return ModelValidation(False, "MODEL_FILE_NOT_FOUND", "模型文件不可访问")
        if not path.name.lower().endswith(".gguf"):
            return ModelValidation(False, "MODEL_FORMAT_UNSUPPORTED", "仅支持 GGUF 模型文件")
        try:
            size = path.stat().st_size
            if size < _GGUF_MIN_HEADER:
                return ModelValidation(False, "MODEL_FILE_CORRUPT", "GGUF 文件长度不足以包含完整文件头")
            with path.open("rb") as handle:
                magic, version, _tensors, _meta = struct.unpack("<4sIQQ", handle.read(_GGUF_MIN_HEADER))
        except OSError:
            return ModelValidation(False, "MODEL_FILE_NOT_FOUND", "模型文件无法读取")
        if magic != b"GGUF":
            return ModelValidation(False, "MODEL_FORMAT_UNSUPPORTED", "文件不是 GGUF 格式")
        if version not in _SUPPORTED_GGUF_VERSIONS:
            return ModelValidation(False, "MODEL_FORMAT_UNSUPPORTED", "GGUF 版本不受支持")
        if expected_sha256:
            digest = hashlib.sha256()
            try:
                with path.open("rb") as handle:
                    while True:
                        chunk = handle.read(1024 * 1024)
                        if not chunk:
                            break
                        digest.update(chunk)
            except OSError:
                return ModelValidation(False, "MODEL_FILE_NOT_FOUND", "模型文件无法读取")
            if digest.hexdigest().lower() != expected_sha256.strip().lower():
                return ModelValidation(False, "MODEL_HASH_MISMATCH", "模型文件 SHA-256 校验不一致")
        return ModelValidation(True, None, "模型文件与 GGUF 头结构校验通过")

    def _validated_runtime_config(self, runtime_config: Optional[dict[str, Any]]) -> dict[str, int]:
        raw = dict(runtime_config or {})
        unknown = sorted(set(raw) - set(RUNTIME_PARAM_BOUNDS))
        if unknown:
            raise RuntimeStartError("INVALID_RUNTIME_PARAMETER", f"不支持的模型启动参数：{', '.join(unknown)}")
        result: dict[str, int] = {}
        for key, (low, high) in RUNTIME_PARAM_BOUNDS.items():
            value = raw.get(key, RUNTIME_DEFAULTS[key])
            if isinstance(value, bool):
                raise RuntimeStartError("INVALID_RUNTIME_PARAMETER", f"参数 {key} 必须是整数")
            try:
                int_value = int(value)
            except (TypeError, ValueError) as exc:
                raise RuntimeStartError("INVALID_RUNTIME_PARAMETER", f"参数 {key} 必须是整数") from exc
            if int_value < low or int_value > high:
                raise RuntimeStartError("INVALID_RUNTIME_PARAMETER", f"参数 {key} 超出允许范围 [{low}, {high}]")
            result[key] = int_value
        return result

    def build_launch_argv(
        self,
        executable: Path,
        model_path: Path,
        *,
        host: str,
        port: int,
        runtime_config: Optional[dict[str, Any]] = None,
    ) -> list[str]:
        host = self._validate_loopback_host(host)
        if not isinstance(port, int) or isinstance(port, bool) or port < 1024 or port > 65535:
            raise RuntimeStartError("INVALID_PORT", "模型运行时端口必须在 1024-65535")
        if not Path(model_path).is_absolute():
            raise RuntimeStartError("INVALID_MODEL_PATH", "模型运行时路径必须是受控绝对路径")
        cfg = self._validated_runtime_config(runtime_config)
        return [
            str(Path(executable)),
            "-m", str(Path(model_path)),
            "--host", host,
            "--port", str(port),
            "-c", str(cfg["context_length"]),
            "-t", str(cfg["threads"]),
            "-ngl", str(cfg["gpu_layers"]),
            "--parallel", str(cfg["parallel"]),
        ]

    # ------------------------------------------------------------------ process inspect
    def inspect_process(self, pid: Optional[int], process_identity: Optional[str]) -> ProcessInspection:
        return self.manager.inspect(pid, process_identity)

    # ------------------------------------------------------------------ HTTP helpers
    @staticmethod
    def _validate_endpoint(host: str, port: int) -> tuple[str, int]:
        try:
            address = ipaddress.ip_address((host or "").strip())
        except ValueError as exc:
            raise RuntimeInferenceError("INVALID_RUNTIME_ENDPOINT", "模型服务地址不是合法回环 IP") from exc
        if not address.is_loopback:
            raise RuntimeInferenceError("INVALID_RUNTIME_ENDPOINT", "模型服务地址必须是回环地址")
        if not isinstance(port, int) or isinstance(port, bool) or port < 1 or port > 65535:
            raise RuntimeInferenceError("INVALID_RUNTIME_ENDPOINT", "模型服务端口无效")
        return str(address), int(port)

    def _http_health(self, host: str, port: int) -> tuple[bool, Optional[int], Optional[str], str]:
        try:
            host, port = self._validate_endpoint(host, port)
        except RuntimeInferenceError as exc:
            return False, None, exc.code, exc.message
        url = f"http://{host}:{port}/health"
        try:
            with httpx.Client(timeout=self.health_timeout, trust_env=False, follow_redirects=False) as client:
                response = client.get(url)
        except httpx.TimeoutException:
            return False, None, "HEALTH_CHECK_TIMEOUT", "模型服务健康检查超时"
        except httpx.HTTPError:
            return False, None, "HEALTH_CHECK_UNREACHABLE", "模型服务尚未监听或不可达"
        if response.status_code == 200:
            return True, 200, None, "模型服务健康"
        if response.status_code == 503:
            return False, 503, "MODEL_LOADING", "模型服务正在加载，尚未就绪"
        return False, response.status_code, "HEALTH_CHECK_FAILED", f"模型服务健康检查返回 HTTP {response.status_code}"

    def health_check(
        self,
        host: str,
        port: int,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> HealthCheckResult:
        started = time.perf_counter()
        inspection = self.inspect_process(pid, process_identity)
        if not inspection.alive:
            return HealthCheckResult(False, None, "PROCESS_EXITED", "模型进程已退出")
        if not inspection.identity_matches:
            return HealthCheckResult(False, None, "PID_IDENTITY_MISMATCH", inspection.detail)
        healthy, status_code, error_code, detail = self._http_health(host, int(port) if port else 0)
        latency_ms = int((time.perf_counter() - started) * 1000)
        return HealthCheckResult(healthy, status_code, error_code, detail, latency_ms)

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
        try:
            host, port = self._validate_endpoint(host, port)
        except RuntimeInferenceError as exc:
            return InferenceResult(False, error_code=exc.code, error_message=exc.message)
        prompt = (request.prompt or "").strip()
        if len(prompt) < INFERENCE_BOUNDS["prompt_min_chars"] or len(prompt) > INFERENCE_BOUNDS["prompt_max_chars"]:
            return InferenceResult(False, error_code="INVALID_INFERENCE_REQUEST", error_message="推理提示长度超出允许范围")
        max_tokens = int(request.max_tokens)
        if max_tokens < INFERENCE_BOUNDS["max_tokens_min"] or max_tokens > INFERENCE_BOUNDS["max_tokens_max"]:
            return InferenceResult(False, error_code="INVALID_INFERENCE_REQUEST", error_message="max_tokens 超出允许范围")
        temperature = float(request.temperature)
        if temperature < INFERENCE_BOUNDS["temperature_min"] or temperature > INFERENCE_BOUNDS["temperature_max"]:
            return InferenceResult(False, error_code="INVALID_INFERENCE_REQUEST", error_message="temperature 超出允许范围")
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt.strip()[:2000]})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": "local-model",
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        started = time.perf_counter()
        url = f"http://{host}:{port}/v1/chat/completions"
        try:
            with httpx.Client(timeout=self.inference_timeout, trust_env=False, follow_redirects=False) as client:
                response = client.post(url, json=payload)
        except httpx.TimeoutException:
            latency_ms = int((time.perf_counter() - started) * 1000)
            return InferenceResult(False, latency_ms=latency_ms, error_code="INFERENCE_TIMEOUT", error_message="模型推理请求超时")
        except httpx.HTTPError:
            latency_ms = int((time.perf_counter() - started) * 1000)
            return InferenceResult(False, latency_ms=latency_ms, error_code="INFERENCE_FAILED", error_message="模型推理服务不可达")
        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code != 200:
            return InferenceResult(
                False,
                latency_ms=latency_ms,
                error_code="INFERENCE_FAILED",
                error_message=f"模型推理服务返回 HTTP {response.status_code}",
            )
        try:
            data = response.json()
            choice = data["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("content not string")
            usage = data.get("usage") or {}
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            prompt_tokens = int(prompt_tokens) if isinstance(prompt_tokens, (int, float)) else None
            completion_tokens = int(completion_tokens) if isinstance(completion_tokens, (int, float)) else None
            total_tokens = int(total_tokens) if isinstance(total_tokens, (int, float)) else None
            finish_reason = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError):
            return InferenceResult(
                False,
                latency_ms=latency_ms,
                error_code="INFERENCE_INVALID_RESPONSE",
                error_message="模型推理响应结构无效",
            )
        tps = None
        if completion_tokens is not None and latency_ms > 0:
            tps = round(completion_tokens / (latency_ms / 1000.0), 3)
        return InferenceResult(
            True,
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            # 非流式请求不编造首 Token 延迟；如实保持 None
            first_token_latency_ms=None,
            tokens_per_second=tps,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
        )

    def start_instance(
        self,
        instance_ref: str,
        model_path: Path,
        runtime_config: dict[str, Any],
    ) -> StartedInstance:
        detection = self.detect_runtime()
        if not detection.available or self.executable_path is None:
            raise RuntimeUnavailableError(
                detection.detail_code or "RUNTIME_UNAVAILABLE",
                detection.detail or "llama-server 运行时不可用",
            )
        validation = self.validate_model(Path(model_path))
        if not validation.ok:
            raise RuntimeStartError(validation.error_code or "MODEL_INVALID", validation.detail)
        cfg = self._validated_runtime_config(runtime_config)
        port = self.manager.allocate_port(self.host, self.port_start, self.port_end)
        try:
            argv = self.build_launch_argv(self.executable_path, Path(model_path), host=self.host, port=port, runtime_config=cfg)
            handle = self.manager.spawn(
                instance_ref,
                argv,
                env_extra={"LOCAL_AI_MODEL_INSTANCE": instance_ref},
                port=port,
            )
        except Exception:
            self.manager.registry.release_port(port)
            raise
        deadline = time.monotonic() + self.start_timeout
        last_error_code = "HEALTH_CHECK_TIMEOUT"
        last_detail = "llama-server 启动后健康检查超时"
        try:
            while time.monotonic() < deadline:
                inspection = self.inspect_process(handle.pid, handle.identity)
                if not inspection.alive:
                    raise RuntimeStartError("PROCESS_EXITED_EARLY", "llama-server 在模型加载完成前异常退出")
                healthy, status_code, error_code, detail = self._http_health(self.host, port)
                if healthy:
                    return StartedInstance(
                        runtime=RUNTIME_LLAMA_CPP,
                        pid=handle.pid,
                        host=self.host,
                        port=port,
                        process_identity=handle.identity,
                        version=detection.version,
                    )
                last_error_code = error_code or "HEALTH_CHECK_TIMEOUT"
                last_detail = detail
                time.sleep(self.poll_interval)
            raise RuntimeStartError(last_error_code, last_detail)
        except RuntimeStartError:
            self._cleanup_failed_start(instance_ref, handle.pid, handle.identity)
            raise
        except Exception as exc:  # noqa: BLE001
            self._cleanup_failed_start(instance_ref, handle.pid, handle.identity)
            raise RuntimeStartError("MODEL_START_FAILED", "模型实例启动失败") from exc

    def _cleanup_failed_start(self, instance_ref: str, pid: int, identity: str) -> None:
        try:
            self.manager.stop(instance_ref, pid, identity, timeout=self.stop_timeout)
        except Exception:  # noqa: BLE001 - 清理失败不掩盖主错误；进程由 Job/身份校验兜底
            try:
                self.manager.release_instance_handle(instance_ref)
            except Exception:  # noqa: BLE001
                pass

    def stop_instance(
        self,
        instance_ref: str,
        pid: Optional[int],
        process_identity: Optional[str],
    ) -> StopResult:
        try:
            return self.manager.stop(instance_ref, pid, process_identity, timeout=self.stop_timeout)
        except RuntimeStopError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise RuntimeStopError("STOP_FAILED", "停止模型实例失败") from exc

    def collect_metrics(self, pid: Optional[int], process_identity: Optional[str]) -> ResourceMetrics:
        return self.manager.collect_metrics(pid, process_identity)