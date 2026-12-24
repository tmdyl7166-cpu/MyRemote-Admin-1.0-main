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


def _synthetic_image(kind: str) -> bytes:
    """生成测试用合成图片：base 与 near 近似、diff 完全不同（确定性，不用随机）。"""
    import io

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (120, 120), (250, 250, 250))
    draw = ImageDraw.Draw(img)
    if kind == "base":
        draw.ellipse((20, 20, 100, 100), fill=(30, 80, 200))
        draw.rectangle((50, 50, 70, 70), fill=(255, 220, 0))
    elif kind == "near":
        draw.ellipse((22, 20, 102, 100), fill=(32, 82, 198))
        draw.rectangle((51, 50, 71, 70), fill=(252, 218, 4))
    else:
        draw.rectangle((0, 0, 60, 60), fill=(10, 10, 10))
        draw.rectangle((60, 60, 120, 120), fill=(200, 30, 30))
        draw.line((0, 120, 120, 0), fill=(255, 255, 255), width=6)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


class _TestTargetHandler(BaseHTTPRequestHandler):
    """本地回环合成测试目标：Web 响应头 / 合成登录 / 受限上传下载端点。

    所有账号与数据均为测试内生成的合成数据，不涉及任何真实凭据。
    """

    received: dict = {}
    image_hits: list = []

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
        if path == "/robots.txt":
            # 爬虫用：/about 允许抓、/private 明确禁止（用于验证 robots 真的被遵守）
            body = (
                "User-agent: *\n"
                "Disallow: /private\n"
                "Allow: /\n"
                "Sitemap: /sitemap.xml\n"
            ).encode("utf-8")
            self._send(200, body, "text/plain; charset=utf-8")
            return
        if path == "/sitemap.xml":
            body = (
                "<urlset>"
                "<url><loc>/</loc></url>"
                "<url><loc>/about</loc></url>"
                "<url><loc>/gallery</loc></url>"
                "</urlset>"
            ).encode("utf-8")
            self._send(200, body, "application/xml")
            return
        if path == "/private":
            self._send(200, b"<html><body>should not be crawled by robots test</body></html>", "text/html; charset=utf-8")
            return
        if path == "/index.html":
            html = (
                "<html><head><title>ACME 测试站点首页</title>"
                '<meta name="description" content="ACME 合成测试站点">'
                "</head><body><h1>ACME 首页</h1>"
                "<p>ACME 提供合成产品与素材，欢迎了解我们的产品线。</p>"
                '<a href="/gallery">产品画廊</a>'
                '<a href="/about">关于我们</a>'
                '<a href="/private">内部页面</a>'
                '<a href="https://example.org/offsite">外站</a>'
                '<img src="/img/base.png" alt="ACME 首页横幅">'
                "<script>var hidden = 'ACME 不该出现在正文里';</script>"
                "</body></html>"
            ).encode("utf-8")
            self._send(200, html, "text/html; charset=utf-8")
            return
        if path == "/protected":
            if self.headers.get("Authorization") == f"Bearer {TEST_SESSION_TOKEN}":
                self._json(200, {"detail": "synthetic protected resource", "synthetic": True})
            else:
                self._json(401, {"detail": "authentication required"})
            return
        if path == "/ip":
            self._json(200, {"ip": "203.0.113.7", "synthetic": True})
            return
        if path in ("/img/base.png", "/img/near.png", "/img/diff.png"):
            kind = path.rsplit("/", 1)[-1].split(".", 1)[0]
            self.image_hits.append(path)
            self._send(200, _synthetic_image(kind), "image/png")
            return
        if path == "/gallery":
            html = (
                "<html><body><h1>ACME 产品画廊</h1>"
                "<p>这里是 ACME 官方产品图片与说明，供内容匹配测试使用。</p>"
                '<img src="/img/base.png" alt="ACME 产品正面图">'
                '<img src="/img/diff.png" alt="无关素材">'
                '<a href="/about">关于我们</a>'
                "</body></html>"
            ).encode("utf-8")
            self._send(200, html, "text/html; charset=utf-8")
            return
        if path == "/about":
            html = (
                "<html><body><h1>关于我们</h1>"
                "<p>ACME 团队成立于测试环境，主营产品为合成素材。</p>"
                '<img src="/img/near.png" alt="ACME 团队合影">'
                "</body></html>"
            ).encode("utf-8")
            self._send(200, html, "text/html; charset=utf-8")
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


class _TinyProxyHandler(BaseHTTPRequestHandler):
    """真实可用的极简 HTTP 正向代理（只做 GET/绝对 URL 转发），用于证明流量确实过代理。

    只在本机回环上跑测试，不缓存、不记日志、不转发非 http 目标。
    """

    hits: list = []

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        import http.client
        from urllib.parse import urlparse

        target = self.path
        if not target.lower().startswith("http://"):
            body = b"tiny proxy only supports absolute http:// GET targets"
            self.send_response(400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        parsed = urlparse(target)
        self.__class__.hits.append(target)
        try:
            conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=5)
            conn.request("GET", parsed.path or "/", headers={"Host": parsed.netloc})
            response = conn.getresponse()
            data = response.read()
            content_type = response.getheader("Content-Type") or "text/plain; charset=utf-8"
            status = response.status
            conn.close()
        except Exception as exc:  # noqa: BLE001 - 代理到目标失败时如实回 502
            body = f"tiny proxy upstream error: {type(exc).__name__}: {exc}".encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Tiny-Proxy", "hit")
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture()
def tiny_proxy():
    """本机真实正向代理：请求经它转发，hits 记录被转发的绝对 URL。"""
    _TinyProxyHandler.hits.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TinyProxyHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"host": "127.0.0.1", "port": port, "url": f"http://127.0.0.1:{port}", "hits": _TinyProxyHandler.hits}
    finally:
        server.shutdown()
        server.server_close()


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
    _TestTargetHandler.image_hits.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TestTargetHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "host": "127.0.0.1",
            "port": port,
            "url": f"http://127.0.0.1:{port}",
            "image_hits": _TestTargetHandler.image_hits,
            "image": lambda kind: _synthetic_image(kind),
        }
    finally:
        server.shutdown()
        server.server_close()
