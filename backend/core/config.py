"""AI Red Team - 配置管理 (pydantic-settings v2)"""

import os
import re
from pathlib import Path
from typing import Iterable, List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent

# 开发阶段使用的占位密钥，禁止用于任何公开/生产部署
WEAK_SECRET_KEYS = {
    "change-this-to-a-secure-random-key-in-production",
    "dev-only-change-me-before-any-real-deployment",
    "secret",
    "changeme",
}

# 判定"当前运行在云端容器/托管环境"的环境变量。
# 命中时后端默认监听 0.0.0.0（否则端口转发无法把流量送进来），本机则仍只监听 127.0.0.1。
# 布尔型：值必须为真（CODESPACES=false 表示显式关闭）
CLOUD_RUNTIME_FLAG_KEYS = (
    "CODESPACES",
    "REMOTE_CONTAINERS",
)
# 名称型：只要非空即视为云端（例如 CODESPACE_NAME 是工作区名，不是布尔）
CLOUD_RUNTIME_NAME_KEYS = (
    "CODESPACE_NAME",
    "GITPOD_WORKSPACE_ID",
    "GITPOD_WORKSPACE_URL",
    "DEVPOD",
    "RAILWAY_ENVIRONMENT",
    "RENDER",
    "FLY_APP_NAME",
    "K_SERVICE",
)
CLOUD_RUNTIME_ENV_KEYS = CLOUD_RUNTIME_FLAG_KEYS + CLOUD_RUNTIME_NAME_KEYS

# 云端预览域名（前缀匹配到具体工作区子域，不做整段通配）
CLOUD_PREVIEW_HOST_SUFFIXES = (
    r"\.app\.github\.dev",
    r"\.githubpreview\.dev",
    r"\.gitpod\.io",
    r"\.trycloudflare\.com",
    r"\.ngrok-free\.app",
    r"\.devtunnels\.ms",
    r"\.vercel\.app",
)

_TRUTHY = ("1", "true", "yes", "on")


def detect_cloud_runtime(environ: Optional[Iterable[str]] = None) -> bool:
    """当前进程是否运行在云端容器/托管环境（Codespaces、Gitpod、Render…）。

    environ 可传入 dict 便于测试；不传则读真实 os.environ。
    """
    env = os.environ if environ is None else environ
    for key in CLOUD_RUNTIME_FLAG_KEYS:
        if str(env.get(key, "")).strip().lower() in _TRUTHY:
            return True
    for key in CLOUD_RUNTIME_NAME_KEYS:
        if str(env.get(key, "")).strip():
            return True
    return False



class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment - development default, production should override via .env
    ENVIRONMENT: str = "development"

    # Database (relative path resolves against the process CWD -> repo root)
    DATABASE_URL: str = "sqlite:///./test_database.db"

    # Security
    SECRET_KEY: str = "change-this-to-a-secure-random-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # CORS —— 明确列出的前端访问地址（逗号分隔），不再使用通配符 *
    # 开发阶段允许 localhost 访问，生产环境请通过 .env 配置
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"

    # CORS 补充规则：云端预览域名（Codespaces / Gitpod / 隧道）每次分配的域名都不同，
    # 无法写进固定清单，用正则匹配。只放行 https + 已知预览域名后缀，不放行任意站点。
    # 置空可关闭该规则（只用 CORS_ORIGINS 的固定清单）。
    CORS_ORIGIN_REGEX: str = (
        r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        r"|^https://[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?"
        r"(" + "|".join(CLOUD_PREVIEW_HOST_SUFFIXES) + r")$"
    )

    # 监听地址与端口
    # HOST 留空 = 自动：云端环境 0.0.0.0（端口转发才能进来），本机 127.0.0.1（不暴露到局域网）
    HOST: str = ""
    PORT: int = 8000

    # First superuser (bootstrap only; password must be provided via .env)
    FIRST_SUPERUSER_USERNAME: str = "admin"
    FIRST_SUPERUSER_PASSWORD: str = ""

    # Evidence storage
    EVIDENCE_STORAGE_PATH: str = "./evidence"

    # Execution mode
    # 正式部署时请由超级管理员通过 .env 设置 ENABLE_ISOLATED_EXECUTION=true
    # 并配置相应的 Docker/隔离环境参数
    ENABLE_ISOLATED_EXECUTION: bool = False

    # 隔离执行节点（docker）的守护进程地址，仅用于本地连通性验证
    DOCKER_SOCKET_PATH: str = "/var/run/docker.sock"

    # 执行器单次网络请求超时（秒）与默认任务超时
    EXECUTION_REQUEST_TIMEOUT: int = 5
    EXECUTION_MAX_TIMEOUT: int = 30

    # 执行器硬上限（工具 resource_limits / Runner 配置只能收紧，不能突破以下上限）
    EXECUTION_MAX_REQUESTS: int = 10
    EXECUTION_MAX_FILE_BYTES: int = 4096
    # 单个 HTTP 响应体默认 / 系统最大字节数（所有 Runner 统一使用）
    EXECUTION_MAX_RESPONSE_BYTES: int = 65536

    # Logging
    LOG_LEVEL: str = "INFO"

    # 开发管理中心（P1）：启动时把路由快照写入 api_endpoints
    DEVELOPER_CENTER_REGISTRY_ENABLED: bool = True
    # 开发管理中心（P1）：请求级观测（写 api_calls）
    OBSERVABILITY_ENABLED: bool = True
    # 慢请求阈值（毫秒），仅用于总览统计展示，不做拦截
    OBSERVABILITY_SLOW_REQUEST_MS: int = 3000

    # 持久化任务队列（TASK-QUEUE-001）：API 进程内是否自动启动本地 Worker
    # test 环境下即使为 True 也不启动（避免测试进程里出现后台线程）；
    # 关掉它时异步执行请求仍会入队，但不会有 Worker 领取——页面会如实显示 QUEUED 堆积。
    LOCAL_WORKER_ENABLED: bool = True
    LOCAL_WORKER_CONCURRENCY: int = 2

    # OWASP ZAP 服务型适配器（TASK-TOOL-001）：
    # 只从环境变量 / .env 读取 ZAP daemon 地址与 API Key，不写入数据库、不在 API 响应中回显；
    # 留空 = 当前执行节点未配置 ZAP 服务（生命周期「环境检测」会判为 INCOMPATIBLE）。
    ZAP_API_BASE_URL: str = ""
    ZAP_API_KEY: str = ""
    ZAP_API_TIMEOUT_SECONDS: int = 10

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def cors_origin_regex(self) -> Optional[str]:
        value = self.CORS_ORIGIN_REGEX.strip()
        return value or None

    def origin_allowed(self, origin: str) -> bool:
        """给定浏览器 Origin 是否允许（固定清单 + 预览域名正则，二者任一命中即可）。"""
        candidate = (origin or "").strip().rstrip("/")
        if not candidate:
            return False
        if candidate in {item.rstrip("/") for item in self.cors_origins_list}:
            return True
        regex = self.cors_origin_regex
        return bool(regex) and re.fullmatch(regex, candidate) is not None

    @property
    def resolved_host(self) -> str:
        """实际监听地址：显式 HOST 优先，否则按是否云端自动决定。"""
        explicit = self.HOST.strip()
        if explicit:
            return explicit
        return "0.0.0.0" if detect_cloud_runtime() else "127.0.0.1"

    @property
    def is_cloud_runtime(self) -> bool:
        return detect_cloud_runtime()

    @property
    def is_weak_secret_key(self) -> bool:
        return self.SECRET_KEY in WEAK_SECRET_KEYS or len(self.SECRET_KEY) < 32


settings = Settings()
