r"""DOC（Developer & Operations Control Center）端到端闭环探针（在数据库副本上执行）。

目的：按 TASK-DOC-001 第六部分列出的闭环步骤，在**真实代码 + 真实数据库副本 + 真实本机 HTTP 目标**
上逐步执行，逐步记录状态。做不到的环节一律标记 NOT_AVAILABLE 并写明原因，不使用模拟结果。

- 数据库：`test_database.db` 的临时副本（真实库不被写入）
- 目标：脚本内起的本地 HTTP 服务（127.0.0.1 随机端口）
- 认证：真实 JWT（`create_access_token`），真实 RBAC 判定

用法（仓库根目录）：
    $env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\doc_e2e_closure.py
输出：
    docs/status/doc_e2e_result.json
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC_DB = REPO / "test_database.db"
TMP_DIR = Path(tempfile.mkdtemp(prefix="doc_e2e_"))
DB = TMP_DIR / "doc_e2e.db"
OUT = REPO / "docs" / "status" / "doc_e2e_result.json"

shutil.copyfile(SRC_DB, DB)
os.environ["DATABASE_URL"] = f"sqlite:///{DB.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from backend.core.security import create_access_token  # noqa: E402
from backend.db.base import SessionLocal  # noqa: E402
from backend.db.models import TestCampaigns, Users  # noqa: E402
from backend.main import app  # noqa: E402

STEPS: list[dict] = []
CONTEXT: dict = {}


def record(step: str, status: str, detail: str, evidence: dict | None = None) -> None:
    STEPS.append(
        {
            "step": step,
            "status": status,
            "detail": detail,
            "evidence": evidence or {},
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    print(f"[{status}] {step} :: {detail}")


class TargetHandler(BaseHTTPRequestHandler):
    server_version = "DocE2E/1.0"
    sys_version = ""

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/robots.txt":
            body = b"User-agent: *\nAllow: /\n"
            ctype = "text/plain; charset=utf-8"
        elif self.path == "/logo.png":
            body = b"\x89PNG\r\n\x1a\n" + b"0" * 32
            ctype = "image/png"
        else:
            body = (
                b"<html><head><title>DOC E2E Target</title></head><body>"
                b"<h1>ACME</h1><p>ACME landing page for DOC end-to-end probe.</p>"
                b"<a href=\"/about\">about</a><img src=\"/logo.png\" alt=\"ACME logo\"/>"
                b"</body></html>"
            )
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # 静默，避免污染审计输出
        return


def start_target() -> tuple[ThreadingHTTPServer, int]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), TargetHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port


def auth(user_id: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


def main() -> int:
    db = SessionLocal()
    try:
        admin = db.query(Users).filter(Users.username == "yeling", Users.is_superuser.is_(True)).first()
        member = db.query(Users).filter(Users.username == "yeling-user").first()
        other_project = db.query(TestCampaigns).first()
    finally:
        db.close()
    if admin is None:
        record("precheck.admin", "BLOCKED", "真实库里没有可用的超级管理员 yeling，无法继续")
        return 2
    if member is None:
        record("precheck.member", "BLOCKED", "真实库里没有 yeling-user，无法验证项目成员视角")
        return 2

    CONTEXT["admin_id"] = admin.id
    CONTEXT["member_id"] = member.id
    CONTEXT["other_project_id"] = getattr(other_project, "id", None)
    CONTEXT["head"] = os.popen("git -C " + str(REPO) + " rev-parse HEAD").read().strip()
    CONTEXT["db_copy"] = str(DB)

    server, port = start_target()
    print(f"target http://127.0.0.1:{port}/")
    client = TestClient(app)
    admin_h = auth(admin.id)
    member_h = auth(member.id)

    tag = uuid.uuid4().hex[:6].upper()

    # 1) 创建项目
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"DOC 闭环项目 {tag}",
            "campaign_id": f"DOC-E2E-{tag}",
            "description": "TASK-DOC-001 端到端闭环探针创建（副本库）",
            "scope": {"purpose": "doc_e2e"},
        },
        headers=admin_h,
    )
    if resp.status_code not in (200, 201):
        record("1.create_project", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")
        return 1
    project = resp.json()
    CONTEXT["project_id"] = project["id"]
    CONTEXT["campaign_id"] = project["campaign_id"]
    record("1.create_project", "VERIFIED", f"project={project['campaign_id']} id={project['id']}")

    # 2) 读取项目（统一档案的字段现状）
    resp = client.get(f"/api/v1/projects/{project['id']}", headers=admin_h)
    if resp.status_code == 200:
        payload = resp.json()
        record(
            "2.read_project",
            "VERIFIED",
            "项目档案字段：" + ", ".join(sorted(payload.keys())),
            {"fields": sorted(payload.keys())},
        )
    else:
        record("2.read_project", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 3) 项目授权登记（任务策略前置）
    resp = client.post(
        f"/api/v1/projects/{project['id']}/authorization",
        json={
            "authorized_by": "DOC E2E 审计",
            "authorization_reference": f"AUTH-{tag}",
            "expires_at": "2099-12-31",
        },
        headers=admin_h,
    )
    record(
        "3.register_authorization",
        "VERIFIED" if resp.status_code in (200, 201) else "FAILED",
        f"HTTP {resp.status_code}: {resp.text[:160]}",
    )

    # 4) 创建开发环境（strict 隔离 + 已授权）
    resp = client.post(
        "/api/v1/environments",
        json={
            "name": f"DOC E2E 环境 {tag}",
            "env_type": "container",
            "isolation_level": "strict",
            "project_id": project["id"],
            "network_cidr": "127.0.0.0/8",
            "authorization_status": "authorized",
            "authorized_by": "DOC E2E 审计",
            "authorization_reference": f"ENV-{tag}",
            "authorization_expires_at": "2099-12-31",
            "config": {"execution_node": "local-restricted"},
        },
        headers=admin_h,
    )
    if resp.status_code != 201:
        record("4.create_environment", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")
        return 1
    env = resp.json()
    CONTEXT["environment_id"] = env["id"]
    record(
        "4.create_environment",
        "VERIFIED",
        f"env={env.get('environment_id')} status={env.get('status')} isolation_verified={env.get('isolation_verified')}",
    )

    # 5) 登记目标
    resp = client.post(
        f"/api/v1/environments/{env['id']}/targets",
        json={
            "name": "DOC E2E 本机目标",
            "target_type": "web_service",
            "address": "127.0.0.1",
            "port": port,
            "protocol": "http",
        },
        headers=admin_h,
    )
    if resp.status_code != 201:
        record("5.register_target", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")
        return 1
    target = resp.json()
    CONTEXT["target_id"] = target.get("target_id") or target.get("id")
    record("5.register_target", "VERIFIED", f"target={CONTEXT['target_id']} address=127.0.0.1:{port}")

    # 6) 环境隔离检查（真实 TCP/HTTP 校验）
    resp = client.post(f"/api/v1/environments/{env['id']}/check", headers=admin_h)
    if resp.status_code == 200:
        body = resp.json()
        check = body.get("check", {})
        record(
            "6.environment_check",
            "VERIFIED" if check.get("status") == "passed" else "FAILED",
            f"check.status={check.get('status')} verified={body.get('environment', {}).get('isolation_verified')}",
            {"checks": [c.get("name") for c in (check.get("checks") or [])]},
        )
    else:
        record("6.environment_check", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 7) 环境识别（真实 HTTP 指纹）
    resp = client.post(f"/api/v1/environments/{env['id']}/recognize", headers=admin_h)
    record(
        "7.environment_recognize",
        "VERIFIED" if resp.status_code == 200 else "FAILED",
        f"HTTP {resp.status_code}: {resp.text[:200]}",
    )

    # 8) 目标分析与执行（真实探测）
    resp = client.post(
        "/api/v1/analysis/runs",
        json={
            "input_value": f"http://127.0.0.1:{port}/",
            "environment_id": env["id"],
            "project_id": project["id"],
        },
        headers=admin_h,
    )
    if resp.status_code == 200:
        run = resp.json()
        CONTEXT["analysis_run"] = run.get("run_id")
        record(
            "8.analysis_run",
            "VERIFIED" if run.get("status") == "EXECUTED" else "FAILED",
            f"run={run.get('run_id')} status={run.get('status')} project_id={run.get('project_id')}",
        )
    else:
        record("8.analysis_run", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 9) 爬虫采集（真实抓取本机目标）
    resp = client.post(
        "/api/v1/crawler/runs",
        json={
            "environment_id": env["id"],
            "seed_url": f"http://127.0.0.1:{port}/",
            "keyword": "ACME",
            "max_pages": 2,
            "max_depth": 1,
            "project_id": project["id"],
        },
        headers=admin_h,
    )
    if resp.status_code in (200, 201):
        crawl = resp.json()
        CONTEXT["crawl_run"] = crawl.get("run_id")
        record(
            "9.crawler_run",
            "VERIFIED" if crawl.get("status") == "EXECUTED" else "FAILED",
            f"run={crawl.get('run_id')} status={crawl.get('status')} pages={crawl.get('pages_crawled')} project_id={crawl.get('project_id')}",
        )
    else:
        record("9.crawler_run", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 10) 创建测试任务
    resp = client.post(
        "/api/v1/tasks",
        json={
            "name": f"DOC E2E 任务 {tag}",
            "campaign_id": project["id"],
            "environment_id": env["id"],
            "scenario_id": "SCN-WEB-001",
            "tool_id": "web_security_runner",
            "target": CONTEXT["target_id"],
        },
        headers=admin_h,
    )
    if resp.status_code != 201:
        record("10.create_task", "FAILED", f"HTTP {resp.status_code}: {resp.text[:300]}")
        task_ref = None
    else:
        task = resp.json()
        task_ref = task.get("task_id")
        CONTEXT["task_ref"] = task_ref
        record("10.create_task", "VERIFIED", f"task={task_ref} status={task.get('status')}")

    if task_ref:
        chain_ok = True
        for step_name, path in (
            ("11.task_submit", f"/api/v1/tasks/{task_ref}/submit"),
            ("12.task_approve", f"/api/v1/tasks/{task_ref}/approve"),
            ("13.task_execute", f"/api/v1/tasks/{task_ref}/execute"),
        ):
            payload = {} if "approve" in path else None
            resp = client.post(path, json=payload, headers=admin_h) if payload is not None else client.post(path, headers=admin_h)
            ok = resp.status_code in (200, 202)
            if not ok:
                chain_ok = False
            record(step_name, "VERIFIED" if ok else "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

        resp = client.get(f"/api/v1/tasks/{task_ref}/result", headers=admin_h)
        if resp.status_code == 200:
            result = resp.json()
            executed = bool(result.get("executed"))
            record(
                "14.task_result",
                "VERIFIED" if executed else "FAILED",
                f"executed={executed} status={(result.get('task') or {}).get('status')}",
            )
        else:
            record("14.task_result", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

        resp = client.post(f"/api/v1/tasks/{task_ref}/reports", json={}, headers=admin_h)
        if resp.status_code in (200, 201):
            report = resp.json()
            ref = report.get("report_id") or report.get("report_ref")
            CONTEXT["report_ref"] = ref
            record("15.create_report", "VERIFIED", f"report={ref} integrity={report.get('integrity', {}).get('passed')}")
            dl = client.get(f"/api/v1/reports/{ref}/download?format=markdown", headers=admin_h)
            record(
                "16.report_download",
                "VERIFIED" if dl.status_code == 200 and len(dl.content) > 200 else "FAILED",
                f"HTTP {dl.status_code} bytes={len(dl.content)}",
            )
        else:
            record("15.create_report", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

        resp = client.get(f"/api/v1/evidence?task_id={task_ref}", headers=admin_h)
        if resp.status_code == 200:
            body = resp.json()
            items = body.get("items", []) if isinstance(body, dict) else body
            record("17.evidence_list", "VERIFIED", f"evidence items={len(items)}")
        else:
            record("17.evidence_list", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

        # 19) 任务事件（运行过程）
        resp = client.get(f"/api/v1/events?task_id={task_ref}", headers=admin_h)
        if resp.status_code == 200:
            body = resp.json()
            items = body.get("items", []) if isinstance(body, dict) else body
            record("18.task_events", "VERIFIED", f"events={len(items)}")
        else:
            record("18.task_events", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 20) 项目成员分配（副本库，真实写审计）
    resp = client.post(
        "/api/v1/admin/members",
        json={"campaign_id": project["id"], "username": "yeling-user", "role_code": "redteam"},
        headers=admin_h,
    )
    membership_id = None
    if resp.status_code in (200, 201):
        membership = resp.json()
        membership_id = membership.get("id")
        CONTEXT["membership_id"] = membership_id
        record("20.assign_member", "VERIFIED", f"membership={membership_id} role={membership.get('role_code')}")
    else:
        record("20.assign_member", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 21) 成员视角：只看得到自己的项目
    resp = client.get("/api/v1/projects", headers=member_h)
    if resp.status_code == 200:
        body = resp.json()
        items = body.get("items", []) if isinstance(body, dict) else body
        ids = {row.get("id") for row in items if isinstance(row, dict)}
        record(
            "21.member_scope_list",
            "VERIFIED" if ids == {project["id"]} else "FAILED",
            f"visible={len(ids)} own_project_visible={project['id'] in ids}",
        )
    else:
        record("21.member_scope_list", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 22) 跨项目访问必须 404
    other_id = CONTEXT.get("other_project_id")
    if other_id and other_id != project["id"]:
        resp = client.get(f"/api/v1/projects/{other_id}", headers=member_h)
        record(
            "22.cross_project_read",
            "VERIFIED" if resp.status_code in (403, 404) else "FAILED",
            f"HTTP {resp.status_code}: {resp.text[:160]}",
        )
        resp = client.get(f"/api/v1/analysis/runs?project_id={other_id}", headers=member_h)
        record(
            "22b.cross_project_filter",
            "VERIFIED" if resp.status_code in (403, 404) else "FAILED",
            f"HTTP {resp.status_code}: {resp.text[:160]}",
        )
    else:
        record("22.cross_project_read", "NOT_AVAILABLE", "副本库中没有第二个项目可用于跨项目验证")

    # 23) DOC 项目总览按项目过滤
    resp = client.get(f"/api/v1/developer-center/project/overview?campaign_id={project['id']}", headers=admin_h)
    if resp.status_code == 200:
        body = resp.json()
        counts = body.get("counts", body)
        record(
            "23.doc_project_overview",
            "VERIFIED",
            "counts=" + json.dumps({k: v for k, v in list(counts.items())[:8]}, ensure_ascii=False)[:220],
        )
    else:
        record("23.doc_project_overview", "FAILED", f"HTTP {resp.status_code}: {resp.text[:200]}")

    # 24) 停用成员后立即失去访问
    if membership_id:
        resp = client.patch(f"/api/v1/admin/members/{membership_id}", json={"is_active": False}, headers=admin_h)
        patch_ok = resp.status_code in (200, 204)
        resp2 = client.get("/api/v1/projects", headers=member_h)
        items = None
        if resp2.status_code == 200:
            body2 = resp2.json()
            items = body2.get("items", []) if isinstance(body2, dict) else body2
        # 停用后访问必须被拒：空列表、403 或 404 都算权限已失效
        revoked = resp2.status_code in (403, 404) or (items is not None and items == [])
        record(
            "24.deactivate_member",
            "VERIFIED" if patch_ok and revoked else "FAILED",
            f"patch={resp.status_code} member_projects_http={resp2.status_code} "
            f"member_visible_projects={None if items is None else len(items)}",
        )

    # 25~ 明确不可用的能力（仓库无表无接口），如实列出
    unavailable = [
        ("25.git_repository", "关联 Git 仓库 / 识别当前 Commit", "项目表无 repository/commit 字段，全仓无 git 读取服务（仅工具探测用 shutil.which('git')）"),
        ("26.tech_stack_scan", "源码目录与技术栈识别", "无源码根目录配置、无扫描服务、无对应表"),
        ("27.model_service", "llama.cpp / OpenAI 兼容模型服务连接与健康检查", "后端全仓无 llama/openai/ollama 代码；Settings 页只有 disabled 占位"),
        ("28.model_invoke", "模型调用与请求响应日志", "无 Provider 接入、无 llm 调用表，DOC 里 llm_call_records 明确 NOT_IMPLEMENTED"),
        ("29.build_jobs", "构建任务（构建记录/状态）", "无 build_jobs 表与接口"),
        ("30.test_jobs", "平台自测调度任务", "无 test_jobs 表与调度器"),
        ("31.deploy_management", "部署配置 / 发布记录 / 回滚状态", "仅 migrate verify/upgrade 脚本，无部署表与接口"),
        ("32.runtime_logs", "进程/容器运行日志采集", "无日志采集通道与 runtime_logs 表"),
        ("33.error_logs", "异常聚合日志", "无异常聚合表与接口"),
        ("34.scheduler", "定时/事件触发任务调度", "无调度器实现（全仓无 apscheduler/cron 实现）"),
    ]
    for step, name, why in unavailable:
        record(f"{step}.{name}", "NOT_AVAILABLE", why)

    server.shutdown()

    summary = {
        "head": CONTEXT.get("head"),
        "db_copy": CONTEXT.get("db_copy"),
        "project": {"id": CONTEXT.get("project_id"), "campaign_id": CONTEXT.get("campaign_id")},
        "counts": {
            "VERIFIED": sum(1 for s in STEPS if s["status"] == "VERIFIED"),
            "FAILED": sum(1 for s in STEPS if s["status"] == "FAILED"),
            "NOT_AVAILABLE": sum(1 for s in STEPS if s["status"] == "NOT_AVAILABLE"),
        },
        "steps": STEPS,
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", summary["counts"], "->", OUT)
    return 0 if summary["counts"]["FAILED"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
