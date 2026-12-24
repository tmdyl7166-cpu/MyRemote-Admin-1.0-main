"""AI Red Team - pytest 公共夹具

在导入任何 backend 模块之前设置隔离环境：
- DATABASE_URL 指向临时 SQLite 文件（绝不触碰仓库根目录 test_database.db）；
- EVIDENCE_STORAGE_PATH 指向临时证据目录；
- 启动时通过 Alembic 迁移到 head，验证全新库迁移可用。
"""

import os
import sys
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="ai-red-team-tests-"))
_DB_PATH = _TMP_ROOT / "test.db"
_EVIDENCE_DIR = _TMP_ROOT / "evidence"

os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["EVIDENCE_STORAGE_PATH"] = str(_EVIDENCE_DIR)
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-" + "x" * 48
os.environ["EXECUTION_REQUEST_TIMEOUT"] = "3"
os.environ["ENABLE_ISOLATED_EXECUTION"] = "false"

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.db.migrate import run_migrations  # noqa: E402
from backend.db.base import SessionLocal  # noqa: E402
from backend.core.security import hash_password  # noqa: E402
from backend.db.models import Users  # noqa: E402

MIGRATION_REVISION = run_migrations(os.environ["DATABASE_URL"])


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture(scope="session")
def migration_revision() -> str:
    return MIGRATION_REVISION


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _make_user(db, *, is_superuser: bool) -> Users:
    suffix = uuid.uuid4().hex[:8]
    user = Users(
        id=str(uuid.uuid4()),
        username=f"{'admin' if is_superuser else 'operator'}-{suffix}",
        email=f"{suffix}@test.local",
        password_hash=hash_password("Test@123456"),
        is_superuser=is_superuser,
        is_active=True,
        date_joined=utcnow(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def superuser(db) -> Users:
    return _make_user(db, is_superuser=True)


@pytest.fixture()
def operator(db) -> Users:
    return _make_user(db, is_superuser=False)


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from backend.main import app

    with TestClient(app) as test_client:
        yield test_client


TEST_ACCOUNT = {"username": "pytest-user", "password": "Pytest@123456"}
TEST_SESSION_TOKEN = "pytest-session-token"


class _TestTargetHandler(BaseHTTPRequestHandler):
    """本地回环合成测试目标：Web 响应头 / 合成登录 / 受限上传下载端点。

    所有账号与数据均为测试内生成的合成数据，不涉及任何真实凭据。
    """

    received: dict = {}

    def log_message(self, format, *args):  # noqa: A002
        return

    def _send(self, status: int, body: bytes, content_type: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        import json

        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/protected":
            if self.headers.get("Authorization") == f"Bearer {TEST_SESSION_TOKEN}":
                self._json(200, {"detail": "synthetic protected resource", "synthetic": True})
            else:
                self._json(401, {"detail": "authentication required"})
            return
        if path.startswith("/received/"):
            marker = path.rsplit("/", 1)[-1]
            data = self.received.get(marker)
            if data is None:
                self._json(404, {"detail": "not found"})
            else:
                self._send(200, data, "text/plain; charset=utf-8")
            return
        self._send(200, b"ai-red-team local test target ok")

    def do_POST(self):  # noqa: N802
        import hashlib
        import json

        path = self.path.split("?", 1)[0]
        body = self._read_body()
        if path == "/login":
            try:
                payload = json.loads(body.decode("utf-8") or "{}")
            except Exception:  # noqa: BLE001
                payload = {}
            if (
                payload.get("username") == TEST_ACCOUNT["username"]
                and payload.get("password") == TEST_ACCOUNT["password"]
            ):
                self._json(200, {"token": TEST_SESSION_TOKEN, "synthetic": True})
            else:
                self._json(401, {"detail": "invalid credentials"})
            return
        if path == "/upload":
            marker_id, content = self._parse_multipart(body)
            if not marker_id or content is None:
                self._json(400, {"detail": "missing marker_id or file"})
                return
            self.received[marker_id] = content
            self._json(
                200,
                {
                    "marker_id": marker_id,
                    "received_hash": hashlib.sha256(content).hexdigest(),
                    "file_size": len(content),
                },
            )
            return
        self._json(404, {"detail": "not found"})

    @staticmethod
    def _parse_multipart(body: bytes):
        """极简 multipart/form-data 解析：仅提取 marker_id 文本字段与 file 字段内容。"""
        marker_id = None
        file_content = None
        for part in body.split(b"--"):
            if b"Content-Disposition" not in part:
                continue
            header_blob, _, payload = part.partition(b"\r\n\r\n")
            if not payload:
                continue
            # 仅去除分段边界前的单个 CRLF，保留文件内容自身的换行
            if payload.endswith(b"\r\n"):
                payload = payload[:-2]
            if b'name="marker_id"' in header_blob:
                marker_id = payload.decode("utf-8", errors="ignore").strip()
            elif b'name="file"' in header_blob:
                file_content = payload
        return marker_id, file_content


class _SlowTargetHandler(BaseHTTPRequestHandler):
    """响应缓慢的本地目标，用于验证执行器超时路径（真实超时，不 mock 异常）。"""

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        import time

        time.sleep(6)
        body = b"slow target"
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return


@pytest.fixture()
def slow_http_target():
    """本地回环慢响应目标（6 秒后响应），用于验证执行器真实超时。"""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SlowTargetHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"host": "127.0.0.1", "port": port, "url": f"http://127.0.0.1:{port}"}
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture()
def http_target():
    """本地回环 HTTP 测试目标（真实可达，用于连通性检查与受限执行器测试）"""
    _TestTargetHandler.received.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TestTargetHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"host": "127.0.0.1", "port": port, "url": f"http://127.0.0.1:{port}"}
    finally:
        server.shutdown()
        server.server_close()
