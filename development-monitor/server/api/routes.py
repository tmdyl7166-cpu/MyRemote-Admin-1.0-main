"""HTTP / WebSocket 接口。

约定：
- 所有历史数据从 SQLite 读，网页刷新/断线重连都不依赖内存状态；
- 写入类接口返回落库后的事件，由调用方再推送广播，保证"先持久化、再通知"。
"""

import asyncio
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .. import config
from ..services import progress as progress_service
from ..services.store import SEVERITIES

VERSION = "1.0.0"

router = APIRouter()

_matrix_cache: Dict[str, Any] = {}


# ----------------------------------------------------------------- 数据模型
class EventIn(BaseModel):
    event_id: Optional[str] = None
    ts: Optional[str] = None
    category: str = Field(min_length=1, max_length=40)
    type: str = Field(min_length=1, max_length=60)
    severity: str = "info"
    source: str = "api"
    title: str = Field(min_length=1, max_length=300)
    message: str = ""
    payload: Optional[Dict[str, Any]] = None
    task_id: Optional[str] = None


class EventBatchIn(BaseModel):
    events: List[EventIn] = Field(default_factory=list)


class AiTaskIn(BaseModel):
    task_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    phase: str = ""
    description: str = ""
    status: str = "running"
    blocked_reason: str = ""
    verification: str = ""
    started_at: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None


class FailureIn(BaseModel):
    name: str = ""
    detail: str = ""


class TestRunIn(BaseModel):
    run_id: Optional[str] = None
    suite: str = Field(min_length=1, max_length=40)
    status: Optional[str] = None
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration_s: Optional[float] = None
    command: str = ""
    report_path: str = ""
    failures: List[FailureIn] = Field(default_factory=list)
    finished_at: Optional[str] = None


class GitIn(BaseModel):
    is_repo: bool = False
    branch: str = ""
    commit_short: str = ""
    commit_subject: str = ""
    commit_time: str = ""
    dirty_count: int = 0
    dirty_files: List[str] = Field(default_factory=list)
    detail: str = ""


class IssueIn(BaseModel):
    fingerprint: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    category: str = "manual"
    detail: str = ""


# ------------------------------------------------------------------- 工具
def _store(request: Request):
    return request.app.state.store


async def publish(request: Request, event: Dict[str, Any]) -> None:
    await request.app.state.ws.broadcast({"type": "event", "data": event})


def load_matrix(request: Request, force: bool = False) -> Dict[str, Any]:
    path: Path = request.app.state.matrix_path
    key = str(path)
    try:
        stat = path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        return {
            "overall": 0.0,
            "source": str(path),
            "exists": False,
            "warnings": [f"验收矩阵不存在：{path}"],
            "totals": {"features": 0, "done": 0, "partial": 0, "not_started": 0},
            "subsystems": [
                {"key": k, "name": n, "total": 0, "done": 0, "partial": 0, "not_started": 0, "percent": 0.0, "status_counts": {}}
                for k, n in config.SUBSYSTEM_ORDER
            ],
            "formula": progress_service.FORMULA_TEXT,
        }
    cached = _matrix_cache.get(key)
    if cached and cached["stamp"] == stamp and not force:
        return cached["data"]
    data = progress_service.parse_matrix(path)
    data["exists"] = True
    _matrix_cache[key] = {"stamp": stamp, "data": data}
    return data


# ------------------------------------------------------------------- 健康
@router.get("/api/health")
def health(request: Request) -> Dict[str, Any]:
    store = _store(request)
    return {
        "status": "ok",
        "project": config.PROJECT_NAME,
        "version": VERSION,
        "server_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "uptime_s": round(time.time() - request.app.state.started_at, 1),
        "db_path": str(request.app.state.db.path),
        "ws_clients": request.app.state.ws.count,
        "events": store.event_counts(),
        "host": config.HOST,
        "port": config.PORT,
    }


# ------------------------------------------------------------------- 总览
@router.get("/api/overview")
def overview(request: Request) -> Dict[str, Any]:
    store = _store(request)
    matrix = load_matrix(request)
    current = store.current_ai_task()
    git = store.git_snapshot()
    if current is None:
        dev_status = "IDLE"
    elif current["status"] == "blocked":
        dev_status = "BLOCKED"
    else:
        dev_status = "RUNNING"
    return {
        "project": config.PROJECT_NAME,
        "server_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "uptime_s": round(time.time() - request.app.state.started_at, 1),
        "ws_clients": request.app.state.ws.count,
        "development": {
            "status": dev_status,
            "current_task": current,
            "task_stats": store.ai_task_stats(),
            "last_activity": store.latest_activity_ts(),
        },
        "git": git,
        "progress": {
            "overall": matrix["overall"],
            "totals": matrix["totals"],
            "source": matrix["source"],
            "exists": matrix.get("exists", True),
            "warnings": matrix.get("warnings", []),
            "generated_at": matrix.get("generated_at"),
        },
        "subsystems": matrix["subsystems"],
        "tests": {"summary": store.test_summary(), "latest": store.latest_test_runs()},
        "issues": {"summary": store.issue_summary(), "open": store.list_issues(status="open", limit=10)},
        "events": {"counts": store.event_counts(), "recent": store.list_events(limit=12)},
    }


# ------------------------------------------------------------------- 事件
@router.get("/api/events")
def list_events(
    request: Request,
    limit: int = Query(100, ge=1, le=1000),
    after_id: int = Query(0, ge=0),
    category: Optional[str] = None,
    severity: Optional[str] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    store = _store(request)
    events = store.list_events(
        limit=limit, after_id=after_id, category=category, severity=severity, source=source
    )
    return {
        "events": events,
        "count": len(events),
        "last_id": store.last_event_id(),
        "server_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


@router.post("/api/events")
async def create_event(request: Request, body: EventIn) -> Dict[str, Any]:
    store = _store(request)
    event, duplicate = store.record_event(
        category=body.category,
        type=body.type,
        title=body.title,
        message=body.message,
        severity=body.severity,
        source=body.source,
        payload=body.payload or {},
        task_id=body.task_id,
        event_id=body.event_id,
        ts=body.ts,
    )
    if not duplicate:
        await publish(request, event)
    return {"ok": True, "duplicate": duplicate, "event": event}


@router.post("/api/events/batch")
async def create_events(request: Request, body: EventBatchIn) -> Dict[str, Any]:
    store = _store(request)
    accepted, duplicates, published = [], 0, []
    for item in body.events:
        event, duplicate = store.record_event(
            category=item.category,
            type=item.type,
            title=item.title,
            message=item.message,
            severity=item.severity,
            source=item.source,
            payload=item.payload or {},
            task_id=item.task_id,
            event_id=item.event_id,
            ts=item.ts,
        )
        if duplicate:
            duplicates += 1
            continue
        accepted.append(event["event_id"])
        published.append(event)
    for event in published:
        await publish(request, event)
    return {"ok": True, "accepted": accepted, "duplicates": duplicates}


@router.get("/api/timeline")
def timeline(
    request: Request,
    limit: int = Query(80, ge=1, le=500),
    after_id: int = Query(0, ge=0),
) -> Dict[str, Any]:
    store = _store(request)
    events = store.list_events(limit=limit, after_id=after_id)
    milestones = {"file", "test", "git", "task", "db", "build", "api"}
    items = [e for e in events if e["category"] in milestones][:limit]
    return {"events": items, "last_id": store.last_event_id()}


# --------------------------------------------------------------- AI 任务
@router.get("/api/ai/status")
def ai_status(request: Request, limit: int = Query(20, ge=1, le=100)) -> Dict[str, Any]:
    store = _store(request)
    current = store.current_ai_task()
    return {
        "current": current,
        "stats": store.ai_task_stats(),
        "recent": store.list_ai_tasks(limit=limit),
        "status": "BLOCKED" if current and current["status"] == "blocked" else ("RUNNING" if current else "IDLE"),
        "last_activity": store.latest_activity_ts(),
    }


@router.post("/api/ai/task")
async def report_task(request: Request, body: AiTaskIn) -> Dict[str, Any]:
    store = _store(request)
    previous = None
    if body.task_id:
        previous = next((t for t in store.list_ai_tasks(limit=100) if t["task_id"] == body.task_id), None)
    task = store.upsert_ai_task(body.model_dump())
    status = task["status"]
    event_type = {
        "running": "task_updated" if previous else "task_started",
        "blocked": "task_blocked",
        "completed": "task_completed",
        "failed": "task_failed",
        "cancelled": "task_cancelled",
    }.get(status, "task_updated")
    severity = {"blocked": "warning", "failed": "error"}.get(status, "success" if status == "completed" else "info")
    title = {
        "task_started": f"AI 开始任务：{task['name']}",
        "task_updated": f"AI 任务进行中：{task['name']}",
        "task_blocked": f"AI 任务阻塞：{task['name']}",
        "task_completed": f"AI 完成任务：{task['name']}",
        "task_failed": f"AI 任务失败：{task['name']}",
        "task_cancelled": f"AI 任务取消：{task['name']}",
    }.get(event_type, f"AI 任务更新：{task['name']}")
    message = task["blocked_reason"] if status == "blocked" else (task["verification"] if status == "completed" else task["description"])
    event, _ = store.record_event(
        category="task",
        type=event_type,
        title=title,
        message=message,
        severity=severity,
        source="ai",
        payload={"task_id": task["task_id"], "phase": task["phase"], "status": status},
        task_id=task["task_id"],
    )
    if status == "blocked":
        store.ensure_issue(f"task:{task['task_id']}", f"任务阻塞：{task['name']}", "task_blocked", task["blocked_reason"])
    elif status in {"completed", "cancelled"}:
        store.resolve_issue(f"task:{task['task_id']}")
    await publish(request, event)
    await request.app.state.ws.broadcast({"type": "ai_task", "data": task})
    return {"ok": True, "task": task, "event": event}


@router.get("/api/tasks")
def list_tasks(request: Request, limit: int = Query(30, ge=1, le=200)) -> Dict[str, Any]:
    store = _store(request)
    return {"tasks": store.list_ai_tasks(limit=limit), "stats": store.ai_task_stats()}


# ------------------------------------------------------------------- 测试
@router.get("/api/tests")
def tests(request: Request) -> Dict[str, Any]:
    store = _store(request)
    return {
        "latest": store.latest_test_runs(),
        "summary": store.test_summary(),
        "history": store.test_history(limit=20),
    }


@router.post("/api/tests/run")
async def report_test_run(request: Request, body: TestRunIn) -> Dict[str, Any]:
    store = _store(request)
    data = body.model_dump()
    data["failures"] = [f for f in data.get("failures") or []]
    run = store.add_test_run(data)
    total = run["passed"] + run["failed"] + run["skipped"]
    summary = f"通过 {run['passed']} / 失败 {run['failed']} / 跳过 {run['skipped']}，共 {total}"
    if run["failed"] > 0:
        event_type, severity = "test_failed", "error"
        title = f"测试失败：{run['suite']}（{run['failed']} 项）"
        message = summary + "；" + "；".join(str(f.get("name", "")) for f in run["failures"][:5])
    else:
        event_type, severity = "test_passed", "success"
        title = f"测试通过：{run['suite']}（{run['passed']} 项）"
        message = summary
    event, _ = store.record_event(
        category="test",
        type=event_type,
        title=title,
        message=message,
        severity=severity,
        source="test-collector",
        payload={
            "run_id": run["run_id"],
            "suite": run["suite"],
            "passed": run["passed"],
            "failed": run["failed"],
            "skipped": run["skipped"],
            "duration_s": run["duration_s"],
            "failures": run["failures"][:20],
            "report_path": run["report_path"],
        },
    )
    await publish(request, event)
    await request.app.state.ws.broadcast({"type": "test_run", "data": run})
    return {"ok": True, "run": run, "event": event}


# --------------------------------------------------------------------- Git
@router.get("/api/git")
def git_status(request: Request) -> Dict[str, Any]:
    store = _store(request)
    return {"snapshot": store.git_snapshot(), "commits": store.commit_history()}


@router.post("/api/git")
async def report_git(request: Request, body: GitIn) -> Dict[str, Any]:
    store = _store(request)
    previous = store.git_snapshot()
    snapshot = store.set_git_snapshot(body.model_dump())
    events = []
    if snapshot["is_repo"]:
        if snapshot["commit_short"] and (previous is None or previous["commit_short"] != snapshot["commit_short"]):
            event, _ = store.record_event(
                category="git",
                type="commit",
                title=f"Git 提交 {snapshot['commit_short']}",
                message=snapshot["commit_subject"],
                severity="success",
                source="git-monitor",
                payload={
                    "branch": snapshot["branch"],
                    "commit": snapshot["commit_short"],
                    "commit_time": snapshot["commit_time"],
                    "dirty_count": snapshot["dirty_count"],
                },
            )
            events.append(event)
        if previous is not None and previous["dirty_count"] != snapshot["dirty_count"]:
            event, _ = store.record_event(
                category="git",
                type="working_tree",
                title=f"工作区变更：{snapshot['dirty_count']} 个文件",
                message=", ".join(snapshot["dirty_files"][:5]),
                severity="info",
                source="git-monitor",
                payload={"dirty_count": snapshot["dirty_count"], "files": snapshot["dirty_files"][:50]},
            )
            events.append(event)
    for event in events:
        await publish(request, event)
    await request.app.state.ws.broadcast({"type": "git", "data": snapshot})
    return {"ok": True, "snapshot": snapshot, "events": events}


# ---------------------------------------------------------------- 进度/差距
@router.get("/api/progress")
def progress(request: Request, force: bool = False) -> Dict[str, Any]:
    return load_matrix(request, force=force)


@router.get("/api/matrix")
def matrix(request: Request) -> Dict[str, Any]:
    path: Path = request.app.state.matrix_path
    try:
        rows = progress_service.matrix_rows(path)
    except progress_service.MatrixError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"rows": rows, "count": len(rows), "source": str(path)}


@router.get("/api/gaps")
def gaps(request: Request) -> Dict[str, Any]:
    path: Path = request.app.state.matrix_path
    try:
        rows = progress_service.matrix_rows(path)
    except progress_service.MatrixError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    verified = [r for r in rows if r["score"] >= 1.0]
    partial = [r for r in rows if 0 < r["score"] < 1.0]
    missing = [r for r in rows if r["score"] == 0]
    blocked = [r for r in rows if r["acceptance"] == "BLOCKED"]
    return {
        "summary": {
            "total": len(rows),
            "verified": len(verified),
            "partial": len(partial),
            "not_started": len(missing),
            "blocked": len(blocked),
        },
        "verified": verified,
        "partial": partial,
        "not_started": missing,
        "blocked": blocked,
        "formula": progress_service.FORMULA_TEXT,
    }


# ------------------------------------------------------------------- 问题
@router.get("/api/issues")
def issues(request: Request, status: Optional[str] = None, limit: int = Query(100, ge=1, le=500)) -> Dict[str, Any]:
    store = _store(request)
    return {"issues": store.list_issues(status=status, limit=limit), "summary": store.issue_summary()}


@router.post("/api/issues")
async def create_issue(request: Request, body: IssueIn) -> Dict[str, Any]:
    store = _store(request)
    issue = store.ensure_issue(body.fingerprint, body.title, body.category, body.detail)
    event, _ = store.record_event(
        category="issue",
        type="issue_opened",
        title=f"新问题：{issue['title']}",
        message=issue["detail"],
        severity="warning",
        source="api",
        payload={"fingerprint": issue["fingerprint"], "category": issue["category"]},
    )
    await publish(request, event)
    return {"ok": True, "issue": issue}


@router.post("/api/issues/{fingerprint}/resolve")
async def resolve_issue(request: Request, fingerprint: str) -> Dict[str, Any]:
    store = _store(request)
    store.resolve_issue(fingerprint)
    event, _ = store.record_event(
        category="issue",
        type="issue_fixed",
        title="问题已修复",
        message=fingerprint,
        severity="success",
        source="api",
        payload={"fingerprint": fingerprint},
    )
    await publish(request, event)
    return {"ok": True, "fingerprint": fingerprint}


# ------------------------------------------------------------------- WS
@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    app = websocket.app
    store = app.state.store
    manager = app.state.ws
    await websocket.accept()
    cid, queue = manager.register()

    async def _sender() -> None:
        while True:
            message = await queue.get()
            await websocket.send_json(message)

    sender = asyncio.create_task(_sender())
    try:
        # 浏览器关闭标签页时 receive 立即抛 WebSocketDisconnect，连接随之注销
        await websocket.send_json(
            {
                "type": "hello",
                "data": {
                    "project": config.PROJECT_NAME,
                    "version": VERSION,
                    "server_time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "last_event_id": store.last_event_id(),
                    "resume_hint": "断线后用 GET /api/events?after_id=<last_id> 补拉",
                },
            }
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except RuntimeError:
        pass
    finally:
        sender.cancel()
        manager.unregister(cid)
        try:
            await websocket.close()
        except Exception:
            pass
