"""AI Red Team - FastAPI 主入口

启动方式（从仓库根目录执行，确保 ./test_database.db 指向根目录数据库）：
    python3 -m backend.db.migrate     # 先迁移数据库到 head（部署步骤）
    python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

启动顺序要求：先迁移（migrate），再启动 API。API 启动时只校验数据库结构版本，
不会自动建表 / 改表；数据库未迁移或版本落后时直接拒绝启动并给出明确提示。
"""

from contextlib import asynccontextmanager
import time

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.core.config import settings
from backend.db.base import engine
from backend.db.migrate import MigrationError, verify_database_revision
from backend.services import worker_runtime
from backend.core.authz import AuthzContext
from backend.core.security import decode_token, is_admin_user
from backend.db.base import SessionLocal
from backend.db.models import Users
from backend.api.v1.auth import router as auth_router
from backend.api.v1.projects import router as projects_router
from backend.api.v1.environments import router as environments_router
from backend.api.v1.scenarios import router as scenarios_router
from backend.api.v1.tools import router as tools_router
from backend.api.v1.tasks import router as tasks_router
from backend.api.v1.evidence import router as evidence_router
from backend.api.v1.findings import router as findings_router
from backend.api.v1.execution_nodes import router as execution_nodes_router
from backend.api.v1.task_queue import router as task_queue_router, workers_router
from backend.api.v1.events import router as events_router
from backend.api.v1.credentials import router as credentials_router
from backend.api.v1.admin import router as admin_router
from backend.api.v1.capabilities import router as capabilities_router
from backend.api.v1.tool_intake import router as tool_intake_router
from backend.api.v1.workflows import router as workflows_router
from backend.api.v1.executions import router as executions_router
from backend.api.v1.reports import router as reports_router
from backend.api.v1.operation_modes import lab_router as laboratories_router, router as operation_modes_router
from backend.api.v1.attack_tools import router as attack_tools_router
from backend.api.v1.analysis import router as analysis_router
from backend.api.v1.content_match import router as content_match_router
from backend.api.v1.crawler import router as crawler_router
from backend.api.v1.egress import router as egress_router
from backend.api.v1.redteam import router as redteam_router
from backend.api.v1.developer_center import router as developer_center_router
from backend.api.v1.platform import router as platform_router
from backend.api.v1.range import router as range_router
from backend.api.v1.redteam_info import router as redteam_info_router
from backend.api.v1.models import router as models_router
from backend.api.v1.providers import router as providers_router
from backend.api.v1.model_router import router as model_router_router
from backend.developer_center.monitoring import call_log
from backend.developer_center.registry.api_registry import (
    build_request_index,
    collect_routes,
    match_request,
    request_index_size,
    snapshot_app,
)
from backend.services import platform_limits

# 启动时校验通过的数据库结构版本（健康检查返回，便于确认实际运行版本）
_SCHEMA_REVISION: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _SCHEMA_REVISION
    # 非开发环境禁止使用开发占位 SECRET_KEY
    if settings.ENVIRONMENT.lower() not in ("development", "test") and settings.is_weak_secret_key:
        raise RuntimeError(
            "SECRET_KEY 仍为开发占位值或强度不足；非开发环境必须在 backend/.env 中配置强随机密钥。"
        )
    # 表结构由 Alembic 迁移管理：启动时仅校验版本，未迁移 / 落后则拒绝启动
    try:
        _SCHEMA_REVISION = verify_database_revision()
    except MigrationError as exc:
        raise RuntimeError(
            f"数据库结构校验失败：{exc}（当前环境 {settings.ENVIRONMENT}）。"
            "请先执行 `python3 -m backend.db.migrate` 完成迁移，再启动 API。"
        ) from exc
    print(f"[startup] database schema revision verified: {_SCHEMA_REVISION}")
    # TASK-QUEUE-001：启动收敛改为"先按租约重排队列，再只把没有队列条目的孤儿任务标 UNKNOWN"。
    # 旧 `reconcile_stale_executions()` 会把排队中的任务一并打死（等于丢队列），只保留为兜底函数。
    try:
        result = worker_runtime.reconcile_startup()
        if any(result.values()):
            print(
                "[startup] queue reconcile: "
                f"requeued={result['requeued']} dead_lettered={result['dead_lettered']} "
                f"orphan_tasks_unknown={result['unknown']}"
            )
    except Exception as exc:  # noqa: BLE001 - 收敛失败不阻塞启动
        print(f"[startup] queue reconcile skipped: {exc.__class__.__name__}: {exc}")
    # TASK-EXECUTION-004：重启后把"还在 RUNNING"的执行收敛成 FAILED 并归还预算预留，
    # 不留下永久占额度的僵尸记录（受监督子进程在重启后必然已不存在）。
    if settings.ENVIRONMENT.lower() not in ("test",):
        try:
            from backend.services import execution_control as execution_control_service

            db = SessionLocal()
            try:
                recovered = execution_control_service.recover_interrupted(db)
            finally:
                db.close()
            if any(recovered.values()):
                print(
                    "[startup] execution recover: "
                    f"tool_runs={recovered['tool_runs']} workflow_runs={recovered['workflow_runs']} "
                    f"released={recovered['released']}"
                )
        except Exception as exc:  # noqa: BLE001 - 收敛失败不阻塞启动
            print(f"[startup] execution recover skipped: {exc.__class__.__name__}: {exc}")
        # TASK-LOCAL-AI-P3-001：本地模型实例启动恢复。不信任数据库状态，逐条核验 PID+身份+健康；
        # 身份不匹配不杀进程，失败只记录安全错误码，不阻塞 API 启动。
        try:
            from backend.domains.models import service as model_service

            db = SessionLocal()
            try:
                model_recovered = model_service.reconcile_instances_on_startup(db)
            finally:
                db.close()
            if model_recovered["checked"]:
                print(
                    "[startup] model runtime reconcile: "
                    f"checked={model_recovered['checked']} changed={model_recovered['changed']} "
                    f"errors={len(model_recovered['errors'])}"
                )
        except Exception as exc:  # noqa: BLE001 - 模型恢复失败不阻塞主启动
            print(f"[startup] model runtime reconcile skipped: {exc.__class__.__name__}: {exc}")
    # 本地 Worker：test 环境不自动起（避免测试进程内后台线程干扰），可用 LOCAL_WORKER_ENABLED 显式开关
    if settings.LOCAL_WORKER_ENABLED and settings.ENVIRONMENT.lower() not in ("test",):
        runtime = worker_runtime.start_local_worker(concurrency=settings.LOCAL_WORKER_CONCURRENCY)
        if runtime is not None:
            print(
                "[startup] local worker started: "
                f"{runtime.worker_ref} concurrency={runtime.concurrency}"
            )
        else:
            print("[startup] local worker not started (see logs); async executions will stay QUEUED")
    # TASK-QUEUE-002：租约巡检是控制面职责，与本机 Worker 是否启用无关。
    # 外部 Worker 掉线后必须有人把过期租约重排，否则条目会永久停在 RUNNING。
    if settings.ENVIRONMENT.lower() not in ("test",):
        sweeper = worker_runtime.start_queue_sweeper()
        print(f"[startup] queue lease sweeper started: interval={sweeper.interval}s")
    # P1-B：端点快照注册（只登记元数据，不授予任何调用权限）
    if settings.DEVELOPER_CENTER_REGISTRY_ENABLED:
        db = SessionLocal()
        try:
            stats = snapshot_app(db, app)
            # 用同一批记录建"请求 → 端点模板"索引：请求期只做一次正则匹配，不解析 AST
            build_request_index(collect_routes(app))
            print(
                "[startup] api endpoint snapshot: "
                f"discovered={stats['discovered']} identities={stats['unique_identities']} "
                f"paths={stats['unique_paths']} inserted={stats['inserted']} updated={stats['updated']} "
                f"changed={stats['changed']} removed={stats['removed']} active={stats['active']} "
                f"request_index={request_index_size()}"
            )
        except Exception as exc:  # noqa: BLE001 - 注册失败不阻塞启动，但必须在日志里可见
            print(f"[startup] api endpoint snapshot failed: {exc.__class__.__name__}: {exc}")
        finally:
            db.close()
    yield
    # 停机：先停本地 Worker（等待在跑的条目走完续租/结束流程，最多等线程 join 超时）
    try:
        worker_runtime.stop_local_worker()
    except Exception as exc:  # noqa: BLE001
        print(f"[shutdown] local worker stop failed: {exc.__class__.__name__}: {exc}")
    try:
        worker_runtime.stop_queue_sweeper()
    except Exception as exc:  # noqa: BLE001
        print(f"[shutdown] queue sweeper stop failed: {exc.__class__.__name__}: {exc}")


app = FastAPI(
    title="AI Red Team API",
    version="1.0.0",
    description="安全攻防测试平台后端 API",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    """校验失败时不回显提交的值。

    默认 FastAPI 会在 422 的 `input` / `ctx` 里原样回显请求体内容；若调用方误把密码、
    Token 塞进某个字段，错误响应本身就成了泄密渠道（还可能被日志记录下来）。
    这里只保留字段位置与原因，丢弃 `input` / `ctx`。
    """
    errors = []
    for err in exc.errors():
        errors.append({k: v for k, v in err.items() if k not in ("input", "ctx")})
    return JSONResponse(status_code=422, content={"detail": errors})


WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# 观察用户也需要的写操作：登录、（改自己的密码）。其余写操作一律拒绝。
OBSERVER_ALLOWED_WRITE_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/change-password",
}
# 只读维护模式开启后仍然可用的写路径：登录、改密、以及超级管理员解除限制本身。
# 不豁免"解除限制"会导致开了维护模式就再也回不来（只能改库），是假开关。
MAINTENANCE_ALLOWED_WRITE_PATHS = OBSERVER_ALLOWED_WRITE_PATHS | {
    "/api/v1/admin/limits",
    "/api/v1/admin/limits/reset",
}
# 普通测试用户（operator）可执行的写操作：只限设备测试中心的同意优先流程。
OPERATOR_WRITE_PREFIXES = {
    "/api/v1/redteam": "redteam",
}
OPERATOR_WRITE_PATHS = OBSERVER_ALLOWED_WRITE_PATHS


def _operator_module(path: str):
    for prefix, module in OPERATOR_WRITE_PREFIXES.items():
        if path == prefix or path.startswith(prefix + "/"):
            return module
    return None


# 已经接入统一鉴权（路由级 `AuthzContext.require`）的写接口前缀：
# 这些前缀下的写操作由 RBAC + 项目成员关系判定，不再由下面的旧 role 闸门裁定；
# 其余路径保持旧闸门（默认拒绝），避免"新体系还没接到"的写接口被放大。
RBAC_WRITE_PREFIXES = (
    "/api/v1/projects",
    "/api/v1/tasks",
    "/api/v1/environments",
    "/api/v1/credentials",
    "/api/v1/reports",
    "/api/v1/evidence",
    "/api/v1/events",
    "/api/v1/range",
    "/api/v1/redteam",
    "/api/v1/platform",
    "/api/v1/admin/members",
    "/api/v1/admin/roles",
    # TASK-AUTH-002：五组业务模块与待归属归属接口已接入项目级鉴权，
    # 不能再被旧闸门以"尚未接入"为由拦下（否则项目成员永远写不了自己项目的数据）。
    "/api/v1/analysis",
    "/api/v1/crawler",
    "/api/v1/content",
    "/api/v1/egress",
    "/api/v1/laboratories",
    "/api/v1/operation-modes",
    "/api/v1/admin/project-scope",
    # TASK-FIND-001：发现项处置（PATCH）走 RBAC + 项目成员判定，
    # 不能落到旧闸门的"尚未接入"拒绝分支。
    "/api/v1/findings",
    # TASK-NODE-001：执行节点注册/状态/轮换走 RBAC（node.manage 仅全局管理员），
    # 心跳走节点令牌（无 Bearer，不经过本闸门）。
    "/api/v1/execution-nodes",
    # TASK-QUEUE-001：队列取消/重试走 RBAC（task.update），Worker 台账写操作走 node.manage；
    # Worker 心跳走 Worker 令牌（无 Bearer，不经过本闸门）。
    "/api/v1/task-queue",
    "/api/v1/workers",
    # TASK-EXECUTION-004：执行控制（取消走 task.update 项目作用域，预算配置走 tool.manage）
    "/api/v1/executions",
    # TASK-LOCAL-AI-P3-001：本地模型中心（model.read / model.manage / model.execute）
    "/api/v1/models",
    # TASK-LOCAL-AI-P4-001：Provider 与 Model Router
    "/api/v1/providers",
    "/api/v1/model-router",
)


def _is_rbac_write_path(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in RBAC_WRITE_PREFIXES)


@app.middleware("http")
async def observer_read_only_guard(request, call_next):
    """写操作的统一闸门，按顺序判四件事：

    1. 只读维护模式（平台级开关，超级管理员可开可关）；
    2. 超级管理员 / 旧 admin：放行（新体系里它们有全局权限）；
    3. 已有 RBAC 身份（项目成员或全局角色）的用户：
       - 没有任何写权限码（例如纯观察方）→ 全站拦写，即使手动构造请求也拦；
       - 有写权限码且命中已接入统一鉴权的路径 → 放行，交给路由级判到项目与对象；
       - 其余路径 → 仍按旧规则拒绝（新体系未覆盖的写接口默认拒绝）；
    4. 旧 operator / observer 字段规则（迁移兼容期保留）。

    为什么放在中间件：写接口分布在 60+ 条路由上，逐个加依赖容易漏；
    未认证/无效令牌仍由各接口的鉴权依赖返回 401。
    """
    path = request.url.path
    if request.method in WRITE_METHODS and path.startswith("/api/v1"):
        auth_header = request.headers.get("authorization") or ""
        if not auth_header.lower().startswith("bearer "):
            return await call_next(request)
        payload = decode_token(auth_header[7:].strip())
        subject = payload.get("sub")
        if not subject:
            return await call_next(request)
        db = SessionLocal()
        try:
            if path not in MAINTENANCE_ALLOWED_WRITE_PATHS and platform_limits.is_enabled(
                db, "maintenance.read_only"
            ):
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "平台处于只读维护模式，写操作已冻结；超级管理员可在「限制中心」解除"
                    },
                )
            user = db.get(Users, subject)
            if user is None or is_admin_user(user):
                return await call_next(request)
            ctx = AuthzContext(db=db, user=user)
            if ctx.identity_codes:
                if path in OBSERVER_ALLOWED_WRITE_PATHS:
                    return await call_next(request)
                if not ctx.has_any_write_permission():
                    ctx.audit_denial(permission="write", detail="观察方写操作被中间件拒绝")
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "观察方仅有查看权限，不能执行管理或写操作"},
                    )
                if _is_rbac_write_path(path):
                    return await call_next(request)
                return JSONResponse(
                    status_code=403,
                    content={"detail": "该写接口尚未接入项目级鉴权，普通项目成员暂不可写"},
                )
            if user.role == "operator":
                module = _operator_module(path)
                granted = set(user.permissions or [])
                if module is None or module not in granted:
                    if path in OPERATOR_WRITE_PATHS:
                        return await call_next(request)
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": "普通测试用户没有该模块的写权限；请由超级管理员在「权限分配」中授予"
                        },
                    )
                return await call_next(request)
            if path not in OBSERVER_ALLOWED_WRITE_PATHS:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "观察用户仅有查看权限，不能执行管理或写操作"},
                )
        finally:
            db.close()
    return await call_next(request)

# CORS —— 固定清单来自 backend/.env；云端预览域名（Codespaces/Gitpod/隧道）每次分配的域名不同，
# 由 CORS_ORIGIN_REGEX 放行（仅 https + 已知预览域名后缀），仍不使用 *
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
)


@app.middleware("http")
async def observability_middleware(request, call_next):
    """P1-E：请求级观测（外层中间件，最先生成 correlation_id）。

    - 只记录元数据（方法 / 路径 / 状态 / 耗时 / 来源）；**不读请求体，不落 Authorization 与 Cookie**；
    - 记录失败只计数 + ERROR 日志，异常时 `finally` 里照样写一条，绝不改变业务响应；
    - 观测接口自身（/api/v1/developer-center）不落库，避免自我放大；
      但 correlation_id 仍然生成并注入 `request.state`，这样这些请求里写的审计也有关联 ID。
    """
    path = request.url.path
    method = request.method.upper()
    correlation_id = call_log.correlation_id_for(request)
    request.state.correlation_id = correlation_id
    if not call_log.should_record(method, path):
        response = await call_next(request)
        response.headers["X-Request-ID"] = correlation_id
        return response

    start = time.perf_counter()
    status_code = 500
    error_type = None
    resp_bytes = None
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = correlation_id
        raw_len = response.headers.get("content-length")
        resp_bytes = int(raw_len) if raw_len and raw_len.isdigit() else None
        return response
    except Exception as exc:  # noqa: BLE001 - 记录后继续抛出，业务语义不变
        error_type = type(exc).__name__
        raise
    finally:
        duration_ms = (time.perf_counter() - start) * 1000
        actor_id = call_log.actor_from_request(request)
        call_log.enqueue(
            correlation_id=correlation_id,
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
            actor_id=actor_id,
            actor_type=call_log.actor_type_of(request, actor_id),
            endpoint_identity=match_request(method, path),
            route_class=call_log.classify_path(path),
            client_ip=request.client.host if request.client else None,
            req_bytes=call_log.header_int(request, "content-length"),
            resp_bytes=resp_bytes,
            error_type=error_type,
        )


def _db_ok() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _health_payload():
    ok = _db_ok()
    if ok:
        return {"status": "ok", "database": "ok", "schema_revision": _SCHEMA_REVISION}
    return {"status": "unavailable", "database": "unavailable", "schema_revision": _SCHEMA_REVISION}


@app.get("/health")
def health_check():
    """健康检查（根路径）—— 真实探测数据库连接"""
    payload = _health_payload()
    if payload["status"] == "ok":
        return payload
    return JSONResponse(status_code=503, content=payload)


@app.get("/api/v1/health")
def api_health_check():
    """健康检查（前端 checkBackend() 实际请求路径）"""
    payload = _health_payload()
    if payload["status"] == "ok":
        return payload
    return JSONResponse(status_code=503, content=payload)


@app.get("/api/v1/status")
def api_status():
    """API 状态 —— 反映真实已注册的服务（不硬编码占位）"""
    return {
        "api_version": "v1",
        "services": [
            "auth", "projects", "environments", "scenarios",
            "tools", "tasks", "evidence", "events", "credentials", "admin",
            "capabilities", "tool_intake", "reports", "operation_modes",
            "attack_tools", "analysis", "egress", "content-match", "crawler", "redteam",
        ],
        "database": "ok" if _db_ok() else "unavailable",
        "environment": settings.ENVIRONMENT,
    }


# 挂载业务路由
app.include_router(auth_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(environments_router, prefix="/api/v1")
app.include_router(scenarios_router, prefix="/api/v1")
# 工具接入中心必须先于 tools_router：否则 /tools/imports 会被 /tools/{tool_ref} 抢先匹配
app.include_router(tool_intake_router, prefix="/api/v1")
app.include_router(tools_router, prefix="/api/v1")
app.include_router(workflows_router, prefix="/api/v1")
app.include_router(executions_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")
app.include_router(operation_modes_router, prefix="/api/v1")
app.include_router(laboratories_router, prefix="/api/v1")
app.include_router(evidence_router, prefix="/api/v1")
app.include_router(findings_router, prefix="/api/v1")
app.include_router(execution_nodes_router, prefix="/api/v1")
app.include_router(task_queue_router, prefix="/api/v1")
app.include_router(workers_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(credentials_router, prefix="/api/v1")
app.include_router(capabilities_router, prefix="/api/v1")
app.include_router(attack_tools_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(egress_router, prefix="/api/v1")
app.include_router(content_match_router, prefix="/api/v1")
app.include_router(crawler_router, prefix="/api/v1")
app.include_router(redteam_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(developer_center_router, prefix="/api/v1/developer-center", tags=["developer-center"])
app.include_router(platform_router, prefix="/api/v1/platform", tags=["platform"])
app.include_router(range_router, prefix="/api/v1/range", tags=["range"])
app.include_router(redteam_info_router, prefix="/api/v1/redteam/info", tags=["redteam-info"])
app.include_router(models_router, prefix="/api/v1")
app.include_router(providers_router, prefix="/api/v1")
app.include_router(model_router_router, prefix="/api/v1")


if __name__ == "__main__":
    # 监听地址自动判定：云端容器（Codespaces/Gitpod/云主机）→ 0.0.0.0，本机 → 127.0.0.1；
    # 也可用 HOST / PORT 环境变量显式覆盖（云平台常注入 PORT）。
    _host = settings.resolved_host
    _port = settings.PORT
    print(
        f"[start] 监听 http://{_host}:{_port}（云端运行={settings.is_cloud_runtime}，"
        f"HOST 显式值={settings.HOST or '<自动>'}）"
    )
    uvicorn.run("backend.main:app", host=_host, port=_port)
