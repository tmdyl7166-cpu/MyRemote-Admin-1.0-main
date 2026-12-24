"""公网入口（云端容器 / Codespaces）配置回归。

覆盖三件事，任何一条坏了都会表现为"云端打开是空白 / Blocked request / 接口 502"：
1. 云端环境判定与监听地址自动切换（云端 0.0.0.0，本机 127.0.0.1，显式 HOST 优先）；
2. 预览域名 CORS 放行（只放 https + 已知预览域名后缀，普通站点仍拒）；
3. 真实应用层的 CORS 响应头（允许的来源回显、不允许的来源不带头）。
"""

import os

from fastapi.testclient import TestClient

from backend.core.config import Settings, detect_cloud_runtime
from backend.main import app


def test_detect_cloud_runtime_reads_known_env():
    assert detect_cloud_runtime({"CODESPACES": "true"}) is True
    assert detect_cloud_runtime({"CODESPACE_NAME": "abc"}) is True
    assert detect_cloud_runtime({"GITPOD_WORKSPACE_ID": "ws-1"}) is True
    assert detect_cloud_runtime({"RENDER": "1"}) is True
    assert detect_cloud_runtime({}) is False
    assert detect_cloud_runtime({"CODESPACES": "false"}) is False


def test_resolved_host_auto_and_explicit(monkeypatch):
    settings = Settings()
    monkeypatch.delenv("CODESPACES", raising=False)
    monkeypatch.delenv("CODESPACE_NAME", raising=False)
    monkeypatch.delenv("GITPOD_WORKSPACE_ID", raising=False)
    monkeypatch.delenv("REMOTE_CONTAINERS", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT", raising=False)
    monkeypatch.delenv("FLY_APP_NAME", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("DEVPOD", raising=False)
    monkeypatch.delenv("GITPOD_WORKSPACE_URL", raising=False)
    assert settings.resolved_host == "127.0.0.1"

    monkeypatch.setenv("CODESPACES", "true")
    assert Settings().resolved_host == "0.0.0.0"

    # 显式 HOST 永远优先
    assert Settings(HOST="127.0.0.1").resolved_host == "127.0.0.1"
    assert Settings(HOST="0.0.0.0").resolved_host == "0.0.0.0"


def test_origin_allowed_covers_preview_domains_only():
    settings = Settings()
    allowed = [
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "https://demo-5173.app.github.dev",
        "https://fuzzy-space-giggle-abc123-5173.app.github.dev",
        "https://abc-5173.githubpreview.dev",
        "https://5173-workspace.gitpod.io",
        "https://random-name.trycloudflare.com",
        "https://demo.ngrok-free.app",
    ]
    denied = [
        "",
        "https://evil.example.com",
        "https://app.github.dev.evil.com",
        "http://demo-5173.app.github.dev",  # 预览域名只允许 https
        "https://demo-5173.app.github.devil.io",
    ]
    for origin in allowed:
        assert settings.origin_allowed(origin) is True, origin
    for origin in denied:
        assert settings.origin_allowed(origin) is False, origin


def test_cors_headers_for_preview_origin():
    client = TestClient(app)
    origin = "https://demo-5173.app.github.dev"
    resp = client.get("/api/v1/health", headers={"Origin": origin})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    assert resp.headers.get("access-control-allow-credentials") == "true"

    blocked = client.get("/api/v1/health", headers={"Origin": "https://evil.example.com"})
    assert blocked.status_code == 200
    assert blocked.headers.get("access-control-allow-origin") is None


def test_cors_preflight_for_preview_origin():
    client = TestClient(app)
    origin = "https://demo-5173.app.github.dev"
    resp = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert resp.status_code in (200, 204)
    assert resp.headers.get("access-control-allow-origin") == origin
    assert "POST" in resp.headers.get("access-control-allow-methods", "")


def test_settings_env_file_independent(monkeypatch):
    """CORS_ORIGIN_REGEX 置空时应只认固定清单（便于生产端彻底关掉预览域名）。"""
    monkeypatch.setenv("CORS_ORIGIN_REGEX", "")
    settings = Settings()
    assert settings.cors_origin_regex is None
    assert settings.origin_allowed("https://demo-5173.app.github.dev") is False
    assert settings.origin_allowed("http://localhost:5173") is True
    assert os.environ.get("ENVIRONMENT") in {"test", None}
