"""应用工厂。

监控服务与业务后端完全解耦：独立端口、独立 SQLite、独立日志，进程互不影响。
"""

import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import VERSION, router
from .db import Database
from .services.store import Store
from .services.ws import ConnectionManager

DEV_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    f"http://127.0.0.1:{config.PORT}",
    f"http://localhost:{config.PORT}",
]


def create_app(db_file: Optional[str] = None, matrix_path: Optional[str] = None) -> FastAPI:
    config.ensure_dirs()
    database = Database(Path(db_file) if db_file else config.db_path())
    app = FastAPI(
        title="MyRemote Development Monitor",
        description="Live Development Monitor —— 本地开发环境的实时事件视图（只读业务仓库）",
        version=VERSION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.db = database
    app.state.store = Store(database)
    app.state.ws = ConnectionManager()
    app.state.matrix_path = Path(matrix_path) if matrix_path else config.matrix_path()
    app.state.started_at = time.time()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )
    # 只接受本机 Host：即使被误绑到局域网地址，也会拒绝非同源 Host 头
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "::1", "testserver"],
    )

    app.include_router(router)

    dist = config.FRONTEND_DIST
    if dist.exists() and (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")
    else:

        @app.get("/")
        def index_hint() -> JSONResponse:
            return JSONResponse(
                {
                    "project": config.PROJECT_NAME,
                    "message": "监控前端尚未构建：cd development-monitor/frontend && npm install && npm run build",
                    "api": "/api/overview",
                    "docs": "/api/docs",
                },
                status_code=200,
            )

    return app
