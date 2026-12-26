"""TASK-LOCAL-AI-P3-001 (P3A-04/05/09): 模型存储安全与 Runtime 适配器逻辑测试。

说明：本文件不下载/安装真实模型，不运行真实模型推理。
- 正式 LlamaCppRuntimeAdapter 的依赖缺失、命令白名单、GGUF 校验、真实子进程身份/停止
  与 HTTP 客户端合同使用真实代码路径验证；
- 合成回环 HTTP 服务仅校验正式适配器的请求/响应解析，不代表真实 llama-server 推理；
- Mock/Fake 仅存在于测试代码路径，生产解析器不会返回 Mock。
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.domains.models.constants import RUNTIME_DEFAULTS
from backend.domains.models.storage import ModelStorageError, ModelStorageService
from backend.domains.model_runtimes.adapters.llama_cpp_adapter import LlamaCppRuntimeAdapter
from backend.domains.model_runtimes.adapters.mock_adapter import MockRuntimeAdapter
from backend.domains.model_runtimes.interfaces.runtime_adapter import RuntimeAdapter
from backend.domains.model_runtimes.process.process_manager import ManagedProcessManager
from backend.domains.model_runtimes.registry import get_runtime_adapter, set_runtime_adapter_for_tests
from backend.domains.model_runtimes.schemas.runtime_schemas import (
    InferenceRequest,
    ProcessInspection,
    ResourceMetrics,
    RuntimeStartError,
    RuntimeStopError,
    RuntimeUnavailableError,
)


def gguf_bytes(*, version: int = 3, magic: bytes = b"GGUF", payload: bytes = b"p3-synthetic-payload") -> bytes:
    return struct.pack("<4sIQQ", magic, version, 2, 1) + payload


def write_gguf(root: Path, rel: str, **kwargs) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gguf_bytes(**kwargs))
    return path


def make_storage(tmp_path: Path, **kwargs) -> ModelStorageService:
    repo = tmp_path / "fake_repo"
    repo.mkdir(exist_ok=True)
    return ModelStorageService(tmp_path / "models", repo_root=repo, **kwargs)


def runtime_settings(
    exe: str = "",
    *,
    host: str = "127.0.0.1",
    ports: tuple[int, int] = (18210, 18230),
    start_timeout: float = 0.4,
    inference_timeout: float = 0.4,
) -> SimpleNamespace:
    exe_path = Path(exe) if exe else None
    return SimpleNamespace(
        MODEL_RUNTIME_EXECUTABLE=exe,
        model_runtime_executable_path=exe_path if exe_path and exe_path.is_absolute() else None,
        MODEL_RUNTIME_HOST=host,
        model_runtime_port_bounds=ports,
        MODEL_RUNTIME_START_TIMEOUT=start_timeout,
        MODEL_RUNTIME_HEALTH_INTERVAL=0.2,
        MODEL_RUNTIME_HEALTH_TIMEOUT=0.25,
        MODEL_RUNTIME_INFERENCE_TIMEOUT=inference_timeout,
        MODEL_RUNTIME_STOP_TIMEOUT=3.0,
        MODEL_RUNTIME_POLL_INTERVAL=0.02,
    )


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------


def test_storage_describe_valid_gguf_and_sha(tmp_path):
    storage = make_storage(tmp_path)
    write_gguf(tmp_path / "models", "demo/model-v1.gguf")
    info = storage.describe_file("demo/model-v1.gguf")
    data = (tmp_path / "models" / "demo" / "model-v1.gguf").read_bytes()
    assert info.storage_ref == "demo/model-v1.gguf"
    assert info.file_name == "model-v1.gguf"
    assert info.format == "GGUF"
    assert info.format_version == 3
    assert info.file_size == len(data)
    assert info.sha256 == hashlib.sha256(data).hexdigest()
    # 扫描结果不得暴露系统绝对路径
    scan = storage.scan()
    assert scan["storage_available"] is True
    assert str(tmp_path) not in json.dumps(scan, ensure_ascii=False)
    assert scan["items"][0]["valid"] is True


def test_storage_rejects_bad_extension_magic_version_and_corrupt(tmp_path):
    storage = make_storage(tmp_path)
    root = tmp_path / "models"
    root.mkdir(parents=True, exist_ok=True)
    (root / "evil.bin").write_bytes(gguf_bytes())
    (root / "bad-magic.gguf").write_bytes(gguf_bytes(magic=b"NOPE"))
    (root / "bad-version.gguf").write_bytes(gguf_bytes(version=99))
    (root / "short.gguf").write_bytes(b"GGUF" + b"\x00" * 4)
    cases = {
        "evil.bin": "MODEL_FORMAT_UNSUPPORTED",
        "bad-magic.gguf": "MODEL_FORMAT_UNSUPPORTED",
        "bad-version.gguf": "MODEL_FORMAT_UNSUPPORTED",
        "short.gguf": "MODEL_FILE_CORRUPT",
    }
    for ref, code in cases.items():
        with pytest.raises(ModelStorageError) as exc_info:
            storage.describe_file(ref)
        assert exc_info.value.code == code
        assert str(tmp_path) not in exc_info.value.message


def test_storage_rejects_traversal_absolute_backslash_and_missing(tmp_path):
    storage = make_storage(tmp_path)
    write_gguf(tmp_path / "models", "demo.gguf")
    bad_paths = {
        "../outside.gguf": "MODEL_PATH_TRAVERSAL",
        "a/../demo.gguf": "MODEL_PATH_TRAVERSAL",
        "demo.gguf/../x.gguf": "MODEL_PATH_TRAVERSAL",
        "C:/models/demo.gguf": "MODEL_PATH_TRAVERSAL",
        "a\\b.gguf": "MODEL_PATH_TRAVERSAL",
        "/etc/passwd": "MODEL_PATH_TRAVERSAL",
        "": "MODEL_PATH_INVALID",
        " demo.gguf": "MODEL_PATH_INVALID",
        "bad?.gguf": "MODEL_PATH_INVALID",
        "a" * 10 + "/" + "b.gguf": "MODEL_FILE_NOT_FOUND",
        "missing.gguf": "MODEL_FILE_NOT_FOUND",
    }
    for ref, code in bad_paths.items():
        with pytest.raises(ModelStorageError) as exc_info:
            storage.describe_file(ref)
        assert exc_info.value.code == code, (ref, exc_info.value.code)


def test_storage_hash_mismatch_size_limit_and_format(tmp_path):
    storage = make_storage(tmp_path)
    write_gguf(tmp_path / "models", "demo.gguf")
    with pytest.raises(ModelStorageError) as exc_info:
        storage.describe_file("demo.gguf", expected_sha256="0" * 64)
    assert exc_info.value.code == "MODEL_HASH_MISMATCH"
    with pytest.raises(ModelStorageError) as exc_info:
        storage.describe_file("demo.gguf", expected_sha256="not-a-hash")
    assert exc_info.value.code == "MODEL_HASH_INVALID"
    tiny = make_storage(tmp_path, max_file_bytes=10)
    with pytest.raises(ModelStorageError) as exc_info:
        tiny.describe_file("demo.gguf")
    assert exc_info.value.code == "MODEL_FILE_TOO_LARGE"


def test_storage_rejects_root_inside_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    storage = ModelStorageService(repo / "var_models", repo_root=repo)
    with pytest.raises(ModelStorageError) as exc_info:
        storage.ensure_root()
    assert exc_info.value.code == "MODEL_STORAGE_UNSAFE"
    status = storage.public_root_status()
    assert status["available"] is False
    assert status["error_code"] == "MODEL_STORAGE_UNSAFE"
    assert str(tmp_path) not in json.dumps(status, ensure_ascii=False)
    assert not (repo / "var_models").exists()


def test_storage_rejects_symlink_escape_and_scan_skips_symlink(tmp_path):
    storage = make_storage(tmp_path)
    root = tmp_path / "models"
    root.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside.gguf"
    outside.write_bytes(gguf_bytes())
    link = root / "escape.gguf"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"当前系统无法创建符号链接（需要提升权限）：{exc}")
    with pytest.raises(ModelStorageError) as exc_info:
        storage.describe_file("escape.gguf")
    assert exc_info.value.code == "MODEL_SYMLINK_ESCAPE"
    scan = storage.scan()
    assert scan["skipped_symlinks"] >= 1
    assert all(item["storage_ref"] != "escape.gguf" for item in scan["items"])


def test_storage_scan_marks_registered_duplicate_invalid_and_truncated(tmp_path):
    storage = make_storage(tmp_path)
    root = tmp_path / "models"
    a = write_gguf(root, "a.gguf")
    (root / "b.gguf").write_bytes(a.read_bytes())
    (root / "bad.gguf").write_bytes(b"NOTGGUF" + b"x" * 30)
    (root / "note.txt").write_text("not a model", encoding="utf-8")
    sha = hashlib.sha256(a.read_bytes()).hexdigest()
    known = {sha: {"artifact_ref": "MDL-TEST", "version_ref": "MDV-TEST", "storage_ref": "a.gguf"}}
    scan = storage.scan(known_hashes=known)
    items = {item["storage_ref"]: item for item in scan["items"]}
    assert set(items) == {"a.gguf", "b.gguf", "bad.gguf"}
    assert items["a.gguf"]["registered"] is True
    assert items["a.gguf"]["duplicate"] is True
    assert items["a.gguf"]["duplicate_of"]["version_ref"] == "MDV-TEST"
    assert items["b.gguf"]["valid"] is True
    assert items["b.gguf"]["duplicate"] is True
    assert items["b.gguf"]["duplicate_of"]["storage_ref"] == "a.gguf"
    assert items["bad.gguf"]["valid"] is False
    assert items["bad.gguf"]["error_code"] == "MODEL_FORMAT_UNSUPPORTED"
    assert str(tmp_path) not in json.dumps(scan, ensure_ascii=False)
    limited = make_storage(tmp_path, scan_max_files=1)
    truncated = limited.scan()
    assert truncated["truncated"] is True
    assert len(truncated["items"]) == 1


# ---------------------------------------------------------------------------
# Formal LlamaCppRuntimeAdapter
# ---------------------------------------------------------------------------


def test_formal_adapter_detects_not_configured_and_never_fakes_available(tmp_path):
    storage = make_storage(tmp_path)
    write_gguf(tmp_path / "models", "demo.gguf")
    adapter = LlamaCppRuntimeAdapter(runtime_settings(""))
    det = adapter.detect_runtime()
    assert det.status == "NOT_CONFIGURED"
    assert det.available is False
    assert det.executable_configured is False
    assert det.version is None
    assert det.detail_code == "RUNTIME_NOT_CONFIGURED"
    assert adapter.get_runtime_version() is None
    with pytest.raises(RuntimeUnavailableError) as exc_info:
        adapter.start_instance("MDI-TEST", (tmp_path / "models" / "demo.gguf").resolve(), {})
    assert exc_info.value.code == "RUNTIME_NOT_CONFIGURED"
    caps = adapter.get_capabilities()
    assert caps["available"] is False
    assert caps["supported_formats"] == ["GGUF"]


def test_formal_adapter_missing_executable_reports_unavailable_without_path(tmp_path):
    missing = (tmp_path / "bin" / "llama-server.exe").resolve()
    adapter = LlamaCppRuntimeAdapter(runtime_settings(str(missing)))
    det = adapter.detect_runtime()
    assert det.status == "UNAVAILABLE"
    assert det.available is False
    assert det.executable_configured is True
    assert det.executable_available is False
    assert det.detail_code == "RUNTIME_EXECUTABLE_NOT_FOUND"
    assert str(missing) not in (det.detail or "")
    assert str(tmp_path) not in (det.detail or "")


def test_formal_adapter_rejects_non_llama_binary_without_claiming_ready():
    # 使用真实可执行文件（Python 解释器）执行 --version：输出不含 llama，应判 UNAVAILABLE
    adapter = LlamaCppRuntimeAdapter(runtime_settings(sys.executable))
    det = adapter.detect_runtime()
    assert det.status == "UNAVAILABLE"
    assert det.available is False
    assert det.detail_code == "RUNTIME_VERSION_UNEXPECTED"
    assert sys.executable not in (det.detail or "")


def test_formal_adapter_real_subprocess_version_probe_parse(monkeypatch, tmp_path):
    fake_exe = tmp_path / "llama-server"
    fake_exe.write_text("fake", encoding="utf-8")
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="llama-server version 4589 (test-build)\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    adapter = LlamaCppRuntimeAdapter(runtime_settings(str(fake_exe.resolve())))
    det = adapter.detect_runtime()
    assert det.status == "READY"
    assert det.available is True
    assert det.version == "llama-server version 4589 (test-build)"
    assert calls and calls[0][0] == [str(fake_exe.resolve()), "--version"]
    assert calls[0][1].get("shell") is False
    assert "timeout" in calls[0][1]
    assert str(fake_exe.resolve()) not in (det.detail or "无路径")


def test_formal_adapter_build_launch_argv_whitelist_and_rejections(tmp_path):
    adapter = LlamaCppRuntimeAdapter(runtime_settings(""))
    exe = (tmp_path / "llama-server").resolve()
    model = (tmp_path / "models" / "demo.gguf").resolve()
    argv = adapter.build_launch_argv(
        exe,
        model,
        host="127.0.0.1",
        port=18222,
        runtime_config={"context_length": 4096, "threads": 4, "gpu_layers": 0, "parallel": 2},
    )
    assert argv == [
        str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", "18222",
        "-c", "4096", "-t", "4", "-ngl", "0", "--parallel", "2",
    ]
    default_argv = adapter.build_launch_argv(exe, model, host="127.0.0.1", port=18222, runtime_config={})
    assert "2048" in default_argv and RUNTIME_DEFAULTS["threads"] == 2
    for cfg in (
        {"unknown": 1},
        {"context_length": 64},
        {"threads": 999},
        {"gpu_layers": -1},
        {"parallel": 8},
        {"threads": True},
        {"threads": "abc"},
    ):
        with pytest.raises(RuntimeStartError) as exc_info:
            adapter.build_launch_argv(exe, model, host="127.0.0.1", port=18222, runtime_config=cfg)
        assert exc_info.value.code == "INVALID_RUNTIME_PARAMETER"
    with pytest.raises(RuntimeStartError) as exc_info:
        adapter.build_launch_argv(exe, model, host="0.0.0.0", port=18222)
    assert exc_info.value.code == "INVALID_HOST"
    with pytest.raises(RuntimeStartError) as exc_info:
        adapter.build_launch_argv(exe, Path("relative.gguf"), host="127.0.0.1", port=18222)
    assert exc_info.value.code == "INVALID_MODEL_PATH"
    with pytest.raises(RuntimeStartError) as exc_info:
        adapter.build_launch_argv(exe, model, host="127.0.0.1", port=80)
    assert exc_info.value.code == "INVALID_PORT"


def test_formal_adapter_validate_model(tmp_path):
    adapter = LlamaCppRuntimeAdapter(runtime_settings(""))
    model = write_gguf(tmp_path, "models/demo.gguf")
    sha = hashlib.sha256(model.read_bytes()).hexdigest()
    ok = adapter.validate_model(model)
    assert ok.ok is True
    bad_hash = adapter.validate_model(model, expected_sha256="0" * 64)
    assert bad_hash.ok is False and bad_hash.error_code == "MODEL_HASH_MISMATCH"
    bad_ext = tmp_path / "models" / "demo.bin"
    bad_ext.write_bytes(gguf_bytes())
    assert adapter.validate_model(bad_ext).error_code == "MODEL_FORMAT_UNSUPPORTED"
    missing = adapter.validate_model(tmp_path / "models" / "missing.gguf")
    assert missing.error_code == "MODEL_FILE_NOT_FOUND"
    assert str(tmp_path) not in (missing.detail or "")
    corrupt = tmp_path / "models" / "corrupt.gguf"
    corrupt.write_bytes(b"GG")
    assert adapter.validate_model(corrupt).error_code == "MODEL_FILE_CORRUPT"


def test_registry_returns_formal_adapter_by_default():
    set_runtime_adapter_for_tests(None)
    adapter = get_runtime_adapter()
    assert isinstance(adapter, LlamaCppRuntimeAdapter)
    assert not isinstance(adapter, MockRuntimeAdapter)
    # 当前基线环境未配置 llama-server：生产解析结果必须如实不可用
    det = adapter.detect_runtime()
    assert det.available is False
    assert det.status in ("NOT_CONFIGURED", "UNAVAILABLE")


# ---------------------------------------------------------------------------
# Real process manager (no model inference): spawn/inspect/identity/stop
# ---------------------------------------------------------------------------


def test_real_managed_process_lifecycle_identity_and_no_wrong_kill():
    manager = ManagedProcessManager()
    port = manager.allocate_port("127.0.0.1", 18240, 18290)
    ref = "MDI-REAL-PROCESS-TEST"
    handle = manager.spawn(
        ref,
        [sys.executable, "-c", "import time; time.sleep(30)"],
        port=port,
    )
    try:
        time.sleep(0.2)
        alive = manager.inspect(handle.pid, handle.identity)
        assert alive.alive is True and alive.identity_matches is True
        wrong = manager.inspect(handle.pid, "definitely-wrong-identity")
        assert wrong.alive is True and wrong.identity_matches is False
        assert wrong.error_code == "PID_IDENTITY_MISMATCH"
        with pytest.raises(RuntimeStopError) as exc_info:
            manager.stop(ref, handle.pid, "definitely-wrong-identity", timeout=2.0)
        assert exc_info.value.code == "PID_IDENTITY_MISMATCH"
        # 身份不匹配不得终止真实进程
        still = manager.inspect(handle.pid, handle.identity)
        assert still.alive is True and still.identity_matches is True
        metrics = manager.collect_metrics(handle.pid, handle.identity)
        assert isinstance(metrics, ResourceMetrics)
        assert metrics.available is True
        assert metrics.memory_rss_bytes and metrics.memory_rss_bytes > 0
        result = manager.stop(ref, handle.pid, handle.identity, timeout=5.0)
        assert result.stopped is True
        after = manager.inspect(handle.pid, handle.identity)
        assert after.alive is False
        assert port not in manager.registry.reserved_ports()
    finally:
        current = manager.inspect(handle.pid, handle.identity)
        if current.alive:
            try:
                manager.stop(ref, handle.pid, handle.identity, timeout=3.0)
            except Exception:  # noqa: BLE001
                from backend.domains.model_runtimes.process.process_monitor import terminate_os_process

                terminate_os_process(handle.pid, handle.identity, 3.0)


# ---------------------------------------------------------------------------
# Formal adapter HTTP client contract against synthetic loopback stub server
# ---------------------------------------------------------------------------


class _StubLlamaHandler(BaseHTTPRequestHandler):
    config = {"health_status": 200, "slow_seconds": 0.0, "last_body": None, "bad_payload": False}

    def log_message(self, format, *args):  # noqa: A002
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            status = int(self.__class__.config["health_status"])
            if status == 200:
                self._json(200, {"status": "ok"})
            else:
                self._json(status, {"error": {"code": 503, "message": "Loading model"}})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        if self.path != "/v1/chat/completions":
            self._json(404, {"error": "not found"})
            return
        delay = float(self.__class__.config.get("slow_seconds") or 0)
        if delay:
            time.sleep(delay)
        self.__class__.config["last_body"] = json.loads(raw.decode("utf-8"))
        if self.__class__.config.get("bad_payload"):
            self._json(200, {"choices": []})
            return
        self._json(
            200,
            {
                "id": "chatcmpl-stub",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "stub reply"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 5, "total_tokens": 12},
            },
        )


@pytest.fixture()
def stub_llama_server():
    _StubLlamaHandler.config = {"health_status": 200, "slow_seconds": 0.0, "last_body": None, "bad_payload": False}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubLlamaHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"port": server.server_address[1], "config": _StubLlamaHandler.config}
    finally:
        server.shutdown()
        server.server_close()


class _FakeManagerForHttp:
    def __init__(self, pid: int, identity: str) -> None:
        self.pid = pid
        self.identity = identity

    def inspect(self, pid, identity):
        if pid == self.pid and identity == self.identity:
            return ProcessInspection(True, True, None, "存活且身份匹配")
        if pid == self.pid:
            return ProcessInspection(True, False, "PID_IDENTITY_MISMATCH", "身份不匹配")
        return ProcessInspection(False, False, "PROCESS_EXITED", "已退出")

    def collect_metrics(self, pid, identity):
        return ResourceMetrics(available=True, memory_rss_bytes=1024, cpu_time_seconds=0.1)


def test_formal_adapter_health_check_contract_with_stub(stub_llama_server):
    manager = _FakeManagerForHttp(4242, "identity-ok")
    adapter = LlamaCppRuntimeAdapter(runtime_settings("", inference_timeout=0.25), process_manager=manager)
    port = stub_llama_server["port"]
    healthy = adapter.health_check("127.0.0.1", port, 4242, "identity-ok")
    assert healthy.healthy is True and healthy.status_code == 200
    assert healthy.latency_ms is not None
    stub_llama_server["config"]["health_status"] = 503
    loading = adapter.health_check("127.0.0.1", port, 4242, "identity-ok")
    assert loading.healthy is False and loading.error_code == "MODEL_LOADING"
    mismatch = adapter.health_check("127.0.0.1", port, 4242, "identity-wrong")
    assert mismatch.healthy is False and mismatch.error_code == "PID_IDENTITY_MISMATCH"
    exited = adapter.health_check("127.0.0.1", port, 9999, "identity-ok")
    assert exited.healthy is False and exited.error_code == "PROCESS_EXITED"
    invalid = adapter.health_check("10.1.2.3", port, 4242, "identity-ok")
    assert invalid.healthy is False and invalid.error_code == "INVALID_RUNTIME_ENDPOINT"


def test_formal_adapter_inference_contract_with_stub(stub_llama_server):
    manager = _FakeManagerForHttp(4242, "identity-ok")
    adapter = LlamaCppRuntimeAdapter(runtime_settings("", inference_timeout=0.25), process_manager=manager)
    port = stub_llama_server["port"]
    result = adapter.inference(
        "127.0.0.1", port, 4242, "identity-ok",
        InferenceRequest(prompt="hello synthetic stub", max_tokens=32, temperature=0.1, system_prompt="be brief"),
    )
    assert result.ok is True
    assert result.content == "stub reply"
    assert result.prompt_tokens == 7 and result.completion_tokens == 5 and result.total_tokens == 12
    assert result.first_token_latency_ms is None  # 非流式不编造首 token 延迟
    assert result.tokens_per_second and result.tokens_per_second > 0
    body = stub_llama_server["config"]["last_body"]
    assert body["stream"] is False and body["max_tokens"] == 32
    assert body["messages"][0] == {"role": "system", "content": "be brief"}
    assert body["messages"][1] == {"role": "user", "content": "hello synthetic stub"}

    stub_llama_server["config"]["slow_seconds"] = 0.6
    timeout = adapter.inference(
        "127.0.0.1", port, 4242, "identity-ok",
        InferenceRequest(prompt="slow", max_tokens=8, temperature=0.1),
    )
    assert timeout.ok is False and timeout.error_code == "INFERENCE_TIMEOUT"
    assert "hello synthetic stub" not in (timeout.error_message or "")

    stub_llama_server["config"]["slow_seconds"] = 0.0
    stub_llama_server["config"]["bad_payload"] = True
    invalid = adapter.inference(
        "127.0.0.1", port, 4242, "identity-ok",
        InferenceRequest(prompt="bad", max_tokens=8, temperature=0.1),
    )
    assert invalid.ok is False and invalid.error_code == "INFERENCE_INVALID_RESPONSE"

    wrong = adapter.inference(
        "127.0.0.1", port, 4242, "bad-identity",
        InferenceRequest(prompt="x", max_tokens=8, temperature=0.1),
    )
    assert wrong.ok is False and wrong.error_code == "PID_IDENTITY_MISMATCH"

    bad_param = adapter.inference(
        "127.0.0.1", port, 4242, "identity-ok",
        InferenceRequest(prompt="x", max_tokens=99999, temperature=0.1),
    )
    assert bad_param.ok is False and bad_param.error_code == "INVALID_INFERENCE_REQUEST"


# ---------------------------------------------------------------------------
# Mock adapter (tests only)
# ---------------------------------------------------------------------------


def test_mock_adapter_is_not_production_and_supports_error_injection(tmp_path):
    model = write_gguf(tmp_path, "models/demo.gguf")
    mock = MockRuntimeAdapter(port_start=18300, port_end=18300)
    assert isinstance(mock, RuntimeAdapter)
    assert mock.detect_runtime().status == "READY"
    started = mock.start_instance("MDI-MOCK", model.resolve(), {})
    assert started.port == 18300
    with pytest.raises(RuntimeStartError) as exc_info:
        mock.start_instance("MDI-MOCK-2", model.resolve(), {})
    assert exc_info.value.code == "PORT_RANGE_EXHAUSTED"
    assert mock.inspect_process(started.pid, "wrong").error_code == "PID_IDENTITY_MISMATCH"
    assert mock.health_check("127.0.0.1", started.port, started.pid, started.process_identity).healthy is True
    ok = mock.inference("127.0.0.1", started.port, started.pid, started.process_identity, InferenceRequest(prompt="hi"))
    assert ok.ok is True and ok.first_token_latency_ms is None
    for mode, code in (("timeout", "INFERENCE_TIMEOUT"), ("http_error", "INFERENCE_FAILED"), ("invalid_response", "INFERENCE_INVALID_RESPONSE")):
        mock.inference_mode = mode
        failed = mock.inference("127.0.0.1", started.port, started.pid, started.process_identity, InferenceRequest(prompt="hi"))
        assert failed.ok is False and failed.error_code == code
    with pytest.raises(RuntimeStopError) as exc_info:
        mock.stop_instance("MDI-MOCK", started.pid, "wrong")
    assert exc_info.value.code == "PID_IDENTITY_MISMATCH"
    assert mock.processes["MDI-MOCK"].alive is True
    stopped = mock.stop_instance("MDI-MOCK", started.pid, started.process_identity)
    assert stopped.stopped is True and mock.processes["MDI-MOCK"].alive is False
    mock.reset()
    mock.detection_status = "NOT_CONFIGURED"
    with pytest.raises(RuntimeUnavailableError) as exc_info:
        mock.start_instance("MDI-MOCK-3", model.resolve(), {})
    assert exc_info.value.code == "RUNTIME_NOT_CONFIGURED"
    mock.detection_status = "READY"
    mock.fail_start_code = "HEALTH_CHECK_TIMEOUT"
    with pytest.raises(RuntimeStartError) as exc_info:
        mock.start_instance("MDI-MOCK-4", model.resolve(), {})
    assert exc_info.value.code == "HEALTH_CHECK_TIMEOUT"