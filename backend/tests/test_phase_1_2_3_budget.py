"""Phase 1.2.3：统一 HTTP 响应预算、上传大小限制与执行证据处理测试

所有测试均使用本地回环模拟 HTTP / HTTPS 服务和隔离测试环境，不访问外部网络。
"""

import io
import ssl
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from backend.core.config import settings
from backend.services.executor import _response_limit, execute_task
from backend.services.runners import (
    RunnerBlocked,
    RunnerLimitExceeded,
    RunnerMetadata,
    RunnerResult,
)
from backend.services.runners.authz import AuthzRunner
from backend.services.runners.base import BaseRunner, HttpBudget
from backend.services.runners.data_integrity import DataIntegrityRunner
from backend.services.runners.web_security import WebSecurityRunner
from backend.tests.conftest import TEST_ACCOUNT
from backend.tests.factories import (
    get_scenario,
    get_tool,
    make_environment,
    make_project,
    make_runner_context,
    make_target,
    make_task,
)
from backend.tests.test_phase_1_2_2_hardening import (
    _TlsTargetHandler,
    _write_tls_materials,
)


# --- 本地模拟目标 ---

class _OversizedHandler(BaseHTTPRequestHandler):
    """返回超大响应 / 慢速声明的本地模拟目标。"""

    protocol_version = "HTTP/1.1"
    body = b"A" * 1024
    declared_length = 10_000_000
    stream_bytes_written = 0
    hits = 0

    def log_message(self, format, *args):  # noqa: A002
        return

    def _read_request_body(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)

    def do_GET(self):  # noqa: N802
        type(self).hits += 1
        if self.path.startswith("/stream"):
            # 不声明 Content-Length，持续写出分块数据，用于验证流式读取被及时截断
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            chunk = b"B" * 1024
            for _ in range(512):  # 总潜在响应 512 KiB
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    type(self).stream_bytes_written += len(chunk)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    break
                time.sleep(0.002)
            self.close_connection = True
            return
        if self.path.startswith("/declared"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(self.declared_length))
            self.end_headers()
            self.wfile.flush()
            time.sleep(1.0)
            self.close_connection = True
            return
        body = self.body
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        type(self).hits += 1
        self._read_request_body()
        body = self.body
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # 测试主动截断超大响应 / 超时连接时，忽略服务端预期的断连噪音
        return


@pytest.fixture()
def oversized_target():
    _OversizedHandler.stream_bytes_written = 0
    _OversizedHandler.hits = 0
    server = _QuietServer(("127.0.0.1", 0), _OversizedHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "host": "127.0.0.1",
            "port": port,
            "url": f"http://127.0.0.1:{port}",
            "handler": _OversizedHandler,
        }
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture()
def https_target(tmp_path):
    ca_path, cert_path, key_path = _write_tls_materials(tmp_path)
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TlsTargetHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client_ctx = ssl.create_default_context(cafile=str(ca_path))
    try:
        yield {"port": port, "client_ctx": client_ctx}
    finally:
        server.shutdown()
        server.server_close()


def _approved_web_task(db, owner, http_target):
    project = make_project(db, owner)
    env = make_environment(db, project, owner)
    target = make_target(db, env, owner, port=http_target["port"])
    scenario = get_scenario(db, "SCN-WEB-001")
    tool = get_tool(db, "web_security_runner")
    task = make_task(
        db,
        project,
        env,
        scenario,
        tool,
        target,
        owner,
        status="APPROVED",
        approved=True,
    )
    return task, env, target


# --- 响应大小限制 ---

def test_default_response_limit_comes_from_system_config(monkeypatch, oversized_target):
    assert HttpBudget.system_response_cap() == settings.EXECUTION_MAX_RESPONSE_BYTES
    budget = HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"])
    assert budget.max_response_bytes == settings.EXECUTION_MAX_RESPONSE_BYTES

    monkeypatch.setattr(settings, "EXECUTION_MAX_RESPONSE_BYTES", 16)
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as limited:
        assert limited.max_response_bytes == 16
        with pytest.raises(RunnerLimitExceeded) as exc_info:
            limited.get(oversized_target["url"])
    assert "响应大小" in str(exc_info.value)


def test_explicit_response_limit_is_enforced(http_target):
    with HttpBudget(max_requests=2, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        resp = budget.get(http_target["url"], max_response_bytes=64)
        assert resp.status_code == 200
        with pytest.raises(RunnerLimitExceeded):
            budget.get(http_target["url"], max_response_bytes=8)


def test_system_response_cap_cannot_be_bypassed_by_runner_config(monkeypatch, oversized_target):
    monkeypatch.setattr(settings, "EXECUTION_MAX_RESPONSE_BYTES", 32)
    budget = HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_response_bytes=10_000_000,
    )
    assert budget.max_response_bytes == 32
    with budget:
        with pytest.raises(RunnerLimitExceeded) as exc_info:
            budget.get(oversized_target["url"], max_response_bytes=10_000_000)
    assert "32" in str(exc_info.value)

    tool = types.SimpleNamespace(resource_limits={"max_response_bytes": 10_000_000})
    assert _response_limit(tool) == 32


def test_oversized_response_is_not_fully_read(oversized_target):
    url = oversized_target["url"]
    handler = oversized_target["handler"]

    # 1) 声明超大 Content-Length：收到响应头后立即拒绝，不等待服务端发送响应体。
    #    这里不断言墙钟耗时（机器负载会让同一逻辑从 1.6s 抖到 9s，属误判源）；
    #    真正的证据是异常类型——若客户端去读那 10MB 响应体，会先撞上 3s 超时抛
    #    httpx.ReadTimeout，而不是 RunnerLimitExceeded。
    with HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_response_bytes=1024,
    ) as budget:
        with pytest.raises(RunnerLimitExceeded) as declared_exc:
            budget.get(f"{url}/declared")
        assert "响应大小" in str(declared_exc.value)
        assert budget._client is None

    # 2) 未声明 Content-Length 的流式响应：达到上限立即停止，只读取一小部分
    handler.stream_bytes_written = 0
    with HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_response_bytes=4096,
    ) as budget:
        with pytest.raises(RunnerLimitExceeded):
            budget.get(f"{url}/stream")
        assert budget._client is None
    assert handler.stream_bytes_written < 64 * 1024
    assert handler.stream_bytes_written < 512 * 1024


def test_get_uses_default_response_limit(monkeypatch, oversized_target):
    monkeypatch.setattr(settings, "EXECUTION_MAX_RESPONSE_BYTES", 64)
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(RunnerLimitExceeded):
            budget.get(oversized_target["url"])


def test_post_json_uses_default_response_limit(monkeypatch, http_target):
    monkeypatch.setattr(settings, "EXECUTION_MAX_RESPONSE_BYTES", 16)
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(RunnerLimitExceeded):
            budget.post_json(f"{http_target['url']}/login", dict(TEST_ACCOUNT))


# --- 文件上传大小限制 ---

def test_post_files_rejects_oversized_file_before_request(http_target):
    payload = b"x" * 100
    with HttpBudget(
        max_requests=2,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_file_bytes=32,
    ) as budget:
        with pytest.raises(RunnerLimitExceeded) as exc_info:
            budget.post_files(
                f"{http_target['url']}/upload",
                files={"file": ("big.txt", payload, "text/plain")},
                data={"marker_id": "PHASE123-BIG"},
            )
        assert budget.requests_sent == 0
    assert "文件大小" in str(exc_info.value) or "上传文件" in str(exc_info.value)


def test_post_files_rejects_multiple_files_exceeding_total_limit(http_target):
    files = [
        ("file", ("a.txt", b"a" * 20, "text/plain")),
        ("file", ("b.txt", b"b" * 20, "text/plain")),
    ]
    with HttpBudget(
        max_requests=2,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_file_bytes=32,
    ) as budget:
        with pytest.raises(RunnerLimitExceeded) as exc_info:
            budget.post_files(f"{http_target['url']}/upload", files=files, data={"marker_id": "MULTI"})
        assert budget.requests_sent == 0
    assert "文件" in str(exc_info.value)


def test_post_files_rejects_oversized_stream_and_unsupported_type_before_request(http_target):
    with HttpBudget(
        max_requests=2,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_file_bytes=32,
    ) as budget:
        with pytest.raises(RunnerLimitExceeded):
            budget.post_files(
                f"{http_target['url']}/upload",
                files={"file": ("stream.txt", io.BytesIO(b"x" * 100), "text/plain")},
                data={"marker_id": "STREAM"},
            )
        assert budget.requests_sent == 0

        with pytest.raises(RunnerBlocked):
            budget.post_files(
                f"{http_target['url']}/upload",
                files={"file": 12345},
                data={"marker_id": "BADTYPE"},
            )
        assert budget.requests_sent == 0


def test_post_files_within_limit_keeps_multipart_request_working(http_target):
    payload = b"phase-1.2.3 synthetic upload\n"
    with HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        max_file_bytes=256,
    ) as budget:
        resp = budget.post_files(
            f"{http_target['url']}/upload",
            files={"file": ("small.txt", payload, "text/plain")},
            data={"marker_id": "PHASE123-SMALL"},
        )
        assert resp.status_code == 200
        assert resp.json()["marker_id"] == "PHASE123-SMALL"


# --- 三个内置 Runner 统一预算 ---

def test_all_builtin_runners_enforce_unified_response_limit(
    monkeypatch, db, superuser, oversized_target
):
    monkeypatch.setattr(settings, "EXECUTION_MAX_RESPONSE_BYTES", 64)
    cases = [
        (
            WebSecurityRunner,
            make_runner_context(
                db,
                superuser,
                oversized_target,
                max_requests=5,
            ),
        ),
        (
            AuthzRunner,
            make_runner_context(
                db,
                superuser,
                oversized_target,
                runner_key="authz_runner",
                scenario_id="SCN-AUTHZ-001",
                target_type="auth_service",
                env_config={
                    "execution_node": "local-restricted",
                    "test_accounts": [
                        {
                            "username": TEST_ACCOUNT["username"],
                            "password": TEST_ACCOUNT["password"],
                            "login_path": "/login",
                            "protected_path": "/protected",
                        }
                    ],
                },
                max_requests=6,
            ),
        ),
        (
            DataIntegrityRunner,
            make_runner_context(
                db,
                superuser,
                oversized_target,
                runner_key="data_integrity_runner",
                scenario_id="SCN-DATA-001",
                target_type="receiver_endpoint",
                max_requests=4,
            ),
        ),
    ]
    for runner_cls, ctx in cases:
        with pytest.raises(RunnerLimitExceeded) as exc_info:
            runner_cls().run(ctx)
        assert "响应大小" in str(exc_info.value)


def test_request_count_limit_still_enforced(http_target):
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        assert budget.get(http_target["url"]).status_code == 200
        with pytest.raises(RunnerLimitExceeded):
            budget.get(http_target["url"])
    assert budget.requests_sent == 1


# --- DNS / 实际连接 IP / TLS / 超时回归 ---

def test_dns_change_still_rejected(monkeypatch, http_target):
    def changed_resolution(host):
        if host == "localhost":
            return ["127.0.0.2"]
        return ["127.0.0.1"]

    monkeypatch.setattr("backend.services.runners.base.resolve_host_ips", changed_resolution)
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(RunnerBlocked) as exc_info:
            budget.get(f"http://localhost:{http_target['port']}/")
        assert budget.requests_sent == 0
    assert "解析地址" in str(exc_info.value)


def test_peer_ip_mismatch_still_rejected(http_target):
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        assert budget.get(http_target["url"]).status_code == 200
        assert budget.last_peer_ip == "127.0.0.1"
        with pytest.raises(RunnerBlocked) as exc_info:
            budget._check_peer_ip("10.9.9.9", {"127.0.0.1"})
    assert "不一致" in str(exc_info.value)


def test_https_hostname_sni_and_certificate_verification_still_work(https_target):
    port = https_target["port"]
    client_ctx = https_target["client_ctx"]
    with HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        verify=client_ctx,
    ) as budget:
        resp = budget.get(f"https://localhost:{port}/")
        assert resp.status_code == 200
        assert resp.content == _TlsTargetHandler.TLS_BODY
        assert budget.last_peer_ip == "127.0.0.1"

    with HttpBudget(
        max_requests=1,
        timeout_seconds=3,
        expected_ips=["127.0.0.1"],
        verify=client_ctx,
    ) as wrong_budget:
        with pytest.raises(httpx.HTTPError):
            wrong_budget.get(f"https://127.0.0.1:{port}/")


def test_timeout_closes_http_connection(slow_http_target):
    with HttpBudget(max_requests=1, timeout_seconds=0.5, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(httpx.TimeoutException):
            budget.get(slow_http_target["url"])
        assert budget._client is None
    assert budget._client is None


# --- Executor 结果与证据处理 ---

def test_execution_output_links_task_target_runner_and_policy(db, superuser, http_target):
    task, env, target = _approved_web_task(db, superuser, http_target)
    execution = execute_task(db, task, superuser)
    db.refresh(task)
    output = execution.output
    assert output["task_id"] == task.task_id
    assert output["environment_id"] == env.environment_id
    assert output["target_id"] == target.target_id
    assert output["runner_key"] == "web_security_runner"
    assert output["policy_evaluation_id"].startswith("POL-")
    assert output["evidence_errors"] == []
    assert output["cleanup"]["status"] == "completed"


def test_executor_records_evidence_store_failure_instead_of_silent_success(
    db, superuser, http_target, monkeypatch, tmp_path
):
    task, _, _ = _approved_web_task(db, superuser, http_target)
    blocker = tmp_path / "evidence-root-is-a-file"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(settings, "EVIDENCE_STORAGE_PATH", str(blocker))

    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "failed"
    assert task.status == "FAILED"
    assert "证据保存失败" in (execution.error or "")
    assert execution.output["evidence_errors"]
    assert execution.output["evidence"] == []


def test_executor_handles_evidence_none_safely(monkeypatch, db, superuser, http_target):
    task, _, _ = _approved_web_task(db, superuser, http_target)

    class _NoEvidenceRunner:
        metadata = WebSecurityRunner.metadata
        last_cleanup = {"status": "completed", "actions": ["none"]}

        def run(self, ctx):
            return RunnerResult(status="executed", summary="ok", evidence=None, cleanup=self.last_cleanup)

    monkeypatch.setattr("backend.services.executor.get_runner", lambda key: _NoEvidenceRunner())
    execution = execute_task(db, task, superuser)
    assert execution.status == "executed"
    assert execution.output["evidence"] == []
    assert execution.output["evidence_errors"] == []


class _FailingCleanupRunner(BaseRunner):
    metadata = RunnerMetadata(
        runner_key="web_security_runner",
        name="Failing Cleanup Runner",
        version="0.0.1",
        purpose="验证执行异常与清理异常同时发生时的状态记录",
    )

    def execute(self, ctx):
        raise ValueError("original execution failure")

    def cleanup(self, ctx):
        raise RuntimeError("cleanup failure")


def test_executor_keeps_original_error_when_cleanup_also_fails(
    monkeypatch, db, superuser, http_target
):
    task, _, _ = _approved_web_task(db, superuser, http_target)
    runner = _FailingCleanupRunner()
    monkeypatch.setattr("backend.services.executor.get_runner", lambda key: runner)

    execution = execute_task(db, task, superuser)
    db.refresh(task)

    assert execution.status == "failed"
    assert "original execution failure" in (execution.error or "")
    assert execution.output["cleanup"]["status"] == "failed"
    assert "cleanup failure" in execution.output["cleanup"]["error"]
