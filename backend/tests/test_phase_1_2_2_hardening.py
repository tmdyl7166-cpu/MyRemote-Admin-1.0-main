"""Phase 1.2.2：HttpBudget、DNS/IP 固定、TLS、Runner 生命周期与执行授权测试"""

import datetime
import hashlib
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509 import KeyUsage
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from backend.db.models import TaskEvents, TaskExecutions
from backend.services.executor import PolicyDenied, execute_task
from backend.services.runners import (
    BaseRunner,
    RunnerBlocked,
    RunnerLimitExceeded,
    RunnerMetadata,
    RunnerResult,
    get_runner,
    has_runner,
    list_runners,
)
from backend.services.runners.base import HttpBudget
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


# --- HttpBudget 基础行为 ---


def test_http_budget_counts_real_requests_and_closes_client(http_target):
    url = http_target["url"]
    with HttpBudget(max_requests=2, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        assert budget.get(url).status_code == 200
        assert budget.last_peer_ip == "127.0.0.1"
        assert budget.requests_sent == 1
        assert budget.get(url).status_code == 200
        assert budget.requests_sent == 2
        with pytest.raises(RunnerLimitExceeded):
            budget.get(url)
    assert budget.requests_sent == 2
    assert budget._client is None


def test_http_budget_real_slow_target_timeout(slow_http_target):
    started = time.monotonic()
    with HttpBudget(max_requests=1, timeout_seconds=0.5, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(httpx.TimeoutException):
            budget.get(slow_http_target["url"])
    assert time.monotonic() - started < 4


def test_http_budget_post_json_and_bearer_token(http_target):
    base = http_target["url"]
    with HttpBudget(max_requests=4, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        unauthenticated = budget.get(f"{base}/protected")
        assert unauthenticated.status_code == 401

        login = budget.post_json(f"{base}/login", dict(TEST_ACCOUNT))
        assert login.status_code == 200
        token = login.json()["token"]
        assert token

        budget.set_bearer_token(token)
        authenticated = budget.get(f"{base}/protected")
        assert authenticated.status_code == 200
        assert authenticated.json()["synthetic"] is True


def test_http_budget_post_files_upload_and_download(http_target):
    base = http_target["url"]
    payload = b"phase-1.2.2 synthetic upload\nmarker=HB-UPLOAD-1\n"
    digest = hashlib.sha256(payload).hexdigest()
    with HttpBudget(max_requests=2, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        upload = budget.post_files(
            f"{base}/upload",
            files={"file": ("hb-upload.txt", payload, "text/plain")},
            data={"marker_id": "HB-UPLOAD-1", "sha256": digest},
        )
        assert upload.status_code == 200
        assert upload.json()["received_hash"] == digest
        download = budget.get(f"{base}/received/HB-UPLOAD-1")
        assert download.status_code == 200
        assert download.content == payload
        assert hashlib.sha256(download.content).hexdigest() == digest


def test_http_budget_rejects_oversized_response(http_target):
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(RunnerLimitExceeded):
            budget.get(http_target["url"], max_response_bytes=4)


# --- DNS / 实际连接 IP 固定 ---


def test_http_budget_rejects_dns_resolution_change(monkeypatch, http_target):
    def changed_resolution(host):
        if host == "localhost":
            return ["127.0.0.2"]
        return ["127.0.0.1"]

    monkeypatch.setattr("backend.services.runners.base.resolve_host_ips", changed_resolution)
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        with pytest.raises(RunnerBlocked) as exc_info:
            budget.get(f"http://localhost:{http_target['port']}/")
    assert "解析地址" in str(exc_info.value)
    assert budget.requests_sent == 0


def test_http_budget_connects_to_pinned_ip_for_localhost(http_target):
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        resp = budget.get(f"http://localhost:{http_target['port']}/")
        assert resp.status_code == 200
        assert budget.last_peer_ip == "127.0.0.1"


def test_http_budget_rejects_peer_ip_mismatch(http_target):
    with HttpBudget(max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"]) as budget:
        assert budget.get(http_target["url"]).status_code == 200
        assert budget.last_peer_ip == "127.0.0.1"
        with pytest.raises(RunnerBlocked) as exc_info:
            budget._check_peer_ip("10.9.9.9", {"127.0.0.1"})
        assert "不一致" in str(exc_info.value)


# --- TLS 主机名与证书验证 ---


def _write_tls_materials(tmp_path):
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "phase-test-ca")])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False
        )
        .add_extension(
            KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    server_cert = (
        x509.CertificateBuilder()
        .subject_name(server_name)
        .issuer_name(ca_name)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(server_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .add_extension(
            KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )
    ca_path = tmp_path / "ca.pem"
    cert_path = tmp_path / "server.pem"
    key_path = tmp_path / "server.key"
    ca_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    cert_path.write_bytes(server_cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        server_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return ca_path, cert_path, key_path


class _TlsTargetHandler(BaseHTTPRequestHandler):
    TLS_BODY = b"tls local test target ok"

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(self.TLS_BODY)))
        self.end_headers()
        self.wfile.write(self.TLS_BODY)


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


def test_http_budget_preserves_tls_hostname_sni_and_cert_verification(https_target):
    port = https_target["port"]
    client_ctx = https_target["client_ctx"]
    with HttpBudget(
        max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"], verify=client_ctx
    ) as budget:
        resp = budget.get(f"https://localhost:{port}/")
        assert resp.status_code == 200
        assert resp.content == _TlsTargetHandler.TLS_BODY
        assert budget.last_peer_ip == "127.0.0.1"

    # 证书仅签发给 localhost；直接以 IP 访问必须因主机名校验失败而被拒绝
    with HttpBudget(
        max_requests=1, timeout_seconds=3, expected_ips=["127.0.0.1"], verify=client_ctx
    ) as wrong_budget:
        with pytest.raises(httpx.HTTPError):
            wrong_budget.get(f"https://127.0.0.1:{port}/")


# --- Runner 生命周期 ---


class _LifecycleRunner(BaseRunner):
    metadata = RunnerMetadata(
        runner_key="lifecycle_test_runner",
        name="Lifecycle Test Runner",
        version="0.0.1",
        purpose="验证 Runner guard -> execute -> cleanup 生命周期",
    )

    def __init__(self, *, block=False, fail=False, cleanup_fail=False):
        self.block = block
        self.fail = fail
        self.cleanup_fail = cleanup_fail
        self.cleanup_calls = 0

    def guard(self, ctx):
        if self.block:
            raise RunnerBlocked("生命周期测试拦截")

    def execute(self, ctx):
        if self.fail:
            raise ValueError("execute failed")
        return RunnerResult(status="executed", summary="ok", evidence=None)

    def cleanup(self, ctx):
        self.cleanup_calls += 1
        if self.cleanup_fail:
            raise RuntimeError("cleanup failed")
        return {"status": "completed", "actions": ["tracked cleanup"]}


def test_runner_lifecycle_calls_cleanup_on_success(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    runner = _LifecycleRunner()
    result = runner.run(ctx)
    assert result.status == "executed"
    assert runner.cleanup_calls == 1
    assert result.cleanup["status"] == "completed"
    assert result.evidence == []


def test_runner_lifecycle_calls_cleanup_on_exception(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    runner = _LifecycleRunner(fail=True)
    with pytest.raises(ValueError):
        runner.run(ctx)
    assert runner.cleanup_calls == 1
    assert runner.last_cleanup["status"] == "completed"


def test_runner_lifecycle_calls_cleanup_on_blocked(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    runner = _LifecycleRunner(block=True)
    with pytest.raises(RunnerBlocked):
        runner.run(ctx)
    assert runner.cleanup_calls == 1
    assert runner.last_cleanup["status"] == "completed"


def test_runner_cleanup_error_does_not_mask_execution_error(db, superuser, http_target):
    ctx = make_runner_context(db, superuser, http_target)
    runner = _LifecycleRunner(fail=True, cleanup_fail=True)
    with pytest.raises(ValueError) as exc_info:
        runner.run(ctx)
    assert "execute failed" in str(exc_info.value)
    assert runner.cleanup_calls == 1
    assert runner.last_cleanup["status"] == "failed"
    assert "cleanup failed" in runner.last_cleanup["error"]


# --- Executor 强制执行 Policy Engine ---


def _approved_web_task(db, owner, http_target, *, approved=True):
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
        approved=approved,
    )
    return task


def test_executor_denies_unauthorized_user(db, superuser, operator, http_target):
    task = _approved_web_task(db, superuser, http_target)
    with pytest.raises(PolicyDenied) as exc_info:
        execute_task(db, task, operator)
    assert any("user_permission" in reason for reason in exc_info.value.result.reasons)

    db.rollback()
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0
    events = (
        db.query(TaskEvents)
        .filter(TaskEvents.task_id == task.task_id, TaskEvents.event_type == "policy_denied")
        .all()
    )
    assert len(events) == 1
    assert events[0].payload["reasons"]
    assert events[0].payload["decision"] == "deny"


def test_executor_denies_unapproved_task(db, superuser, http_target):
    task = _approved_web_task(db, superuser, http_target, approved=False)
    with pytest.raises(PolicyDenied) as exc_info:
        execute_task(db, task, superuser)
    assert any("manual_approval" in reason for reason in exc_info.value.result.reasons)

    db.rollback()
    assert db.query(TaskExecutions).filter(TaskExecutions.task_id == task.id).count() == 0


# --- Runner 注册 ---


def test_builtin_runners_registered_and_instantiable():
    expected = {
        "web_security_runner": "WebSecurityRunner",
        "authz_runner": "AuthzRunner",
        "data_integrity_runner": "DataIntegrityRunner",
    }
    listed = {meta.runner_key for meta in list_runners()}
    assert set(expected) <= listed
    for key, class_name in expected.items():
        assert has_runner(key) is True
        runner = get_runner(key)
        assert runner is not None
        assert type(runner).__name__ == class_name
    assert get_runner("unknown_runner") is None
