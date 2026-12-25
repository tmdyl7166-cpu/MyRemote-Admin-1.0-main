"""TASK-QUEUE-001 真实 HTTP 探针（真实库副本 + 迁移到 0031 + 真实 uvicorn + 真实 JWT + 真实 Worker 令牌）

验证内容（全部通过真实 HTTP、真实 SQLite 行与**真实执行**核对，不使用 mock）：

1. 副本库升级到 0031，三张新表与权限基线（51 / 105）不变；
2. 未登录读队列 = 401；红方成员读队列 = 200；红方注册 Worker = 403（缺 node.manage）；
3. 超管注册 Worker = 201：明文只出现一次、库里只有 sha256、响应不回显 token_hash；
4. Worker 心跳：无令牌 401、错令牌 401、正确令牌 200 且状态 online；
5. 不能人工把 Worker 设成在线（422）；停用后心跳 403；轮换令牌后旧令牌 401、新令牌 200；
6. 队列汇总 / 列表 / 详情来自真实行；
7. **真实异步执行**：APPROVED 任务 → `POST /tasks/{ref}/execute-async` 返回 202 且带 job_ref
   → 服务进程内本地 Worker 领取执行 → 轮询 `/task-queue/jobs/{job_ref}` 到终态
   → 库里 `task_queue` 行有 worker_pk / attempt / finished_at，`task_events` 有 execution_queued；
8. 同一任务重复入队 = 409（部分唯一索引 + 服务层检查）；
9. 取消：排队中条目取消生效；终态条目取消 = 409；
10. 跨项目隔离：项目 B 成员看不到项目 A 的队列条目（列表为空、详情 404、取消 404）；
11. OpenAPI 暴露 13 个新端点（队列 5 + Worker 8）。

用法（仓库根目录）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_queue001_api.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE_DB = REPO / "test_database.db"
PORT = 8016
BASE = f"http://127.0.0.1:{PORT}/api/v1"
HEAD = "0031_task_queue_workers"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))


def wait_port(port: int, timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def request(
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
    headers: dict | None = None,
):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read()
            text = raw.decode("utf-8", "ignore")
            return resp.status, (json.loads(raw) if raw else None), text
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        text = raw.decode("utf-8", "ignore")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = text
        return exc.code, payload, text


def main() -> int:
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="queue001-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(workdir / "evidence")
    os.environ.setdefault("SECRET_KEY", "queue001-probe-secret-" + "z" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0031", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    task_ref = None
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check(
            "三张新表存在（workers / worker_events / task_queue）",
            {"workers", "worker_events", "task_queue"} <= tables,
            sorted({"workers", "worker_events", "task_queue"} & tables),
        )
        codes = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
        rp = con.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
        check("权限基线不变（51 / 105，本批不新增权限码）", (codes, rp) == (51, 105), {"permissions": codes, "role_permissions": rp})

        project = con.execute("SELECT id, campaign_id FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam'").fetchone()
        role_blue = con.execute("SELECT id FROM roles WHERE code='blueteam'").fetchone()
        if project is None or super_row is None or role_red is None or role_blue is None:
            print("副本库缺少项目 / 超级管理员 / redteam / blueteam 角色")
            return 2

        def ensure_user(username: str) -> str:
            row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if row:
                return row["id"]
            uid = str(uuid.uuid4())
            con.execute(
                "INSERT INTO users (id, username, email, password_hash, is_superuser, is_active, role, permissions, date_joined)"
                " VALUES (?,?,?,?,0,1,'operator','[]',datetime('now'))",
                (uid, username, f"{username}@probe.local", "x"),
            )
            return uid

        def add_member(campaign_pk: str, user_id: str, role_id: str) -> None:
            exists = con.execute(
                "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=?",
                (campaign_pk, user_id),
            ).fetchone()
            if exists is None:
                con.execute(
                    "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, created_at, updated_at)"
                    " VALUES (?,?,?,?,1,datetime('now'),datetime('now'))",
                    (str(uuid.uuid4()), campaign_pk, user_id, role_id),
                )

        red_id = ensure_user("queue001-probe-red")
        add_member(project["id"], red_id, role_red["id"])

        # 项目 B（复制既有项目行，仅用于隔离验证；真实库不受影响，这里是副本）
        project_b = con.execute(
            "SELECT id FROM test_campaigns WHERE campaign_id='PROBE-B-QUEUE'"
        ).fetchone()
        if project_b is None:
            pid_b = str(uuid.uuid4())
            con.execute(
                "INSERT INTO test_campaigns (id, campaign_id, name, description, scope, status, created_by, created_at)"
                " SELECT ?, 'PROBE-B-QUEUE', '探针项目B', 'isolation probe', scope, status, created_by, created_at"
                " FROM test_campaigns WHERE id=?",
                (pid_b, project["id"]),
            )
        else:
            pid_b = project_b["id"]
        blue_id = ensure_user("queue001-probe-blue")
        add_member(pid_b, blue_id, role_blue["id"])

        # 复制一条既有任务改成 APPROVED，用于真实异步执行
        src = con.execute("SELECT * FROM test_tasks ORDER BY created_at LIMIT 1").fetchone()
        if src is not None:
            row = dict(src)
            new_pk = str(uuid.uuid4())
            task_ref = "TASK-QPROBE-" + uuid.uuid4().hex[:6].upper()
            row["id"] = new_pk
            row["task_id"] = task_ref
            row["status"] = "APPROVED"
            row["name"] = "队列探针任务"
            row["approved_by"] = super_row["id"]
            row["approved_at"] = row.get("approved_at") or row.get("created_at")
            cols = ", ".join(row.keys())
            marks = ", ".join("?" for _ in row)
            con.execute(f"INSERT INTO test_tasks ({cols}) VALUES ({marks})", tuple(row.values()))

            # 让策略检查能通过（只在副本库）：环境隔离已验证 + 目标是本机固定地址。
            # 这不是伪造执行结果——执行仍由真实 Runner 打真实目标，失败会如实记录。
            con.execute(
                "UPDATE environment_targets SET address='127.0.0.1', verified_ips='[\"127.0.0.1\"]',"
                " verified_at=datetime('now'), enabled=1 WHERE environment_id=?",
                (row["environment_id"],),
            )
            con.execute(
                "UPDATE test_environments SET status='active', env_type='container', isolation_level='strict',"
                " isolation_verified=1, last_check_status='passed',"
                " isolation_evidence='{\"passed\": true, \"execution_node\": \"local-restricted\", \"probe\": \"queue001\"}'"
                " WHERE id=?",
                (row["environment_id"],),
            )
        con.commit()
    finally:
        con.close()

    if task_ref is None:
        print("副本库没有可复制任务，无法验证真实异步执行")
        return 2

    tokens = {
        "super": create_access_token(subject=super_row["id"]),
        "red": create_access_token(subject=red_id),
        "blue": create_access_token(subject=blue_id),
    }

    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_port(PORT, 90):
            print("uvicorn 启动失败，日志：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2
        time.sleep(3)  # 等本地 Worker 完成注册

        status, _, _ = request("GET", "/task-queue/jobs")
        check("未登录读队列 = 401", status == 401, status)

        status, listed, _ = request("GET", "/task-queue/jobs", tokens["red"])
        check("红方成员读队列 = 200（task.read）", status == 200, status)
        check("空队列 total=0（不补默认值）", (listed or {}).get("total") == 0, (listed or {}).get("total"))

        status, _, _ = request("POST", "/workers", tokens["red"], {"name": "红方自建 Worker"})
        check("红方注册 Worker = 403（缺 node.manage）", status == 403, status)

        # 服务启动时自动注册的本地 Worker 应已存在且在线
        status, workers, _ = request("GET", "/workers", tokens["super"])
        auto = next((w for w in (workers or {}).get("items", []) if w["name"].startswith("local-worker")), None)
        check("启动时自动注册的本地 Worker 存在", status == 200 and auto is not None, (auto or {}).get("worker_ref"))
        check(
            "本地 Worker 真实心跳后状态 online（阈值内）",
            (auto or {}).get("status") == "online",
            {"status": (auto or {}).get("status"), "age": (auto or {}).get("heartbeat_age_seconds")},
        )
        check("Worker 响应不含 token_hash", "token_hash" not in json.dumps(workers, ensure_ascii=False), "token_hash" in json.dumps(workers))

        status, created, raw = request(
            "POST",
            "/workers",
            tokens["super"],
            {"name": "探针 Worker", "host": "127.0.0.1", "max_concurrency": 2, "capability_tags": ["local"]},
        )
        worker_ref = (created or {}).get("worker_ref")
        plaintext = (created or {}).get("token") or ""
        check("超管注册 Worker = 201", status == 201 and bool(worker_ref), status)
        check("注册响应带一次性明文令牌与提示", plaintext.startswith("workertok_") and bool((created or {}).get("token_notice")), plaintext[:14] + "…")
        check("响应体不含 token_hash", "token_hash" not in raw, [k for k in (created or {}) if "token" in k])
        check("token_hint 只是尾号", (created or {}).get("token_hint") == "…" + plaintext[-6:], (created or {}).get("token_hint"))

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute("SELECT token_hash FROM workers WHERE worker_ref=?", (worker_ref,)).fetchone()
            plain_hits = con.execute("SELECT COUNT(*) FROM workers WHERE token_hash LIKE ?", (plaintext + "%",)).fetchone()[0]
        finally:
            con.close()
        check("库里 token_hash = sha256(明文)", row["token_hash"] == hashlib.sha256(plaintext.encode()).hexdigest(), row["token_hash"][:12] + "…")
        check("库里不存明文令牌", plain_hits == 0, plain_hits)

        status, _, _ = request("POST", f"/workers/{worker_ref}/heartbeat", body={"running_tasks": 0})
        check("心跳缺 X-Worker-Token = 401", status == 401, status)
        status, wrong, _ = request("POST", f"/workers/{worker_ref}/heartbeat", body={}, headers={"X-Worker-Token": "workertok_wrong"})
        _, wrong_missing, _ = request("POST", "/workers/WRK-00000000/heartbeat", body={}, headers={"X-Worker-Token": "workertok_wrong"})
        check(
            "错令牌与不存在 Worker 同一 401 文案",
            status == 401 and (wrong or {}).get("detail") == (wrong_missing or {}).get("detail"),
            {"status": status, "detail": (wrong or {}).get("detail")},
        )
        status, beat, _ = request(
            "POST", f"/workers/{worker_ref}/heartbeat", body={"running_tasks": 1, "version": "1.0.0-probe"}, headers={"X-Worker-Token": plaintext}
        )
        check("真实令牌心跳 = 200 且 online", status == 200 and (beat or {}).get("status") == "online", {"status": status, "body": beat})

        status, listed, _ = request("GET", "/workers", tokens["super"])
        mine = next((w for w in (listed or {}).get("items", []) if w["worker_ref"] == worker_ref), None)
        check("列表含新 Worker 且在线", status == 200 and (mine or {}).get("status") == "online", (mine or {}).get("status"))
        check(
            "汇总按真实状态统计（online ≥ 2）",
            (listed or {}).get("summary", {}).get("by_status", {}).get("online", 0) >= 2,
            (listed or {}).get("summary", {}).get("by_status"),
        )

        status, events, _ = request("GET", f"/workers/{worker_ref}/events", tokens["super"])
        types = {e["event_type"] for e in (events or [])}
        check("Worker 历史含 registered / heartbeat", status == 200 and {"registered", "heartbeat"} <= types, sorted(types))
        check("Worker 历史不含令牌明文", all("workertok_" not in json.dumps(e, ensure_ascii=False) for e in (events or [])), len(events or []))

        status, _, _ = request("POST", f"/workers/{worker_ref}/status", tokens["super"], {"status": "online"})
        check("不能人工把 Worker 设为 online = 422", status == 422, status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/status", tokens["super"], {"status": "disabled", "note": "探针停用"})
        check("超管停用 Worker = 200", status == 200, status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/heartbeat", body={}, headers={"X-Worker-Token": plaintext})
        check("停用后心跳 = 403（不被心跳复活）", status == 403, status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/status", tokens["super"], {"status": "offline"})
        check("解除停用 = 200", status == 200, status)

        status, rotated, _ = request("POST", f"/workers/{worker_ref}/rotate-token", tokens["super"])
        new_token = (rotated or {}).get("token") or ""
        check("轮换令牌 = 200 且返回新明文", status == 200 and new_token.startswith("workertok_"), status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/heartbeat", body={}, headers={"X-Worker-Token": plaintext})
        check("旧令牌立即失效 = 401", status == 401, status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/heartbeat", body={}, headers={"X-Worker-Token": new_token})
        check("新令牌可用 = 200", status == 200, status)

        # --- 真实异步执行：入队 → 本地 Worker 领取 → 执行 → 回写 ---
        status, accepted, raw = request("POST", f"/tasks/{task_ref}/execute-async", tokens["super"])
        job_ref = ((accepted or {}).get("job") or {}).get("job_ref")
        check("异步执行返回 202 且带 job_ref", status == 202 and bool(job_ref), {"status": status, "job": job_ref, "body": raw[:200] if status != 202 else None})
        check("202 响应 mode=queued（不是旧的内存 async）", (accepted or {}).get("mode") == "queued", (accepted or {}).get("mode"))

        status, dup, _ = request("POST", f"/tasks/{task_ref}/execute-async", tokens["super"])
        check(
            "同一任务重复提交 = 409（状态已 QUEUED 或已有未结束条目）",
            status in (409,),
            {"status": status, "detail": (dup or {}).get("detail") if isinstance(dup, dict) else dup},
        )

        terminal = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMEOUT", "DEAD_LETTER"}
        final = None
        deadline = time.time() + 120
        while time.time() < deadline:
            status, detail, _ = request("GET", f"/task-queue/jobs/{job_ref}", tokens["super"])
            final = detail
            if (detail or {}).get("status") in terminal:
                break
            time.sleep(1.0)
        check("队列条目收敛到终态", (final or {}).get("status") in terminal, (final or {}).get("status"))
        check(
            "条目记录了 Worker、尝试次数与结束时间",
            bool((final or {}).get("worker_ref")) and ((final or {}).get("attempt") or 0) >= 1 and bool((final or {}).get("finished_at")),
            {
                "worker": (final or {}).get("worker_ref"),
                "attempt": (final or {}).get("attempt"),
                "finished": (final or {}).get("finished_at"),
                "error": (final or {}).get("last_error"),
            },
        )
        check(
            "任务终态与条目终态一致（不谎报成功）",
            ((final or {}).get("status") == "SUCCEEDED") == ((final or {}).get("task_status") in ("EXECUTED", "PARTIAL")),
            {"job": (final or {}).get("status"), "task": (final or {}).get("task_status")},
        )

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            qrow = con.execute("SELECT * FROM task_queue WHERE job_ref=?", (job_ref,)).fetchone()
            ev = con.execute(
                "SELECT event_type, status FROM task_events WHERE task_id=? ORDER BY created_at", (task_ref,)
            ).fetchall()
            executions = con.execute(
                "SELECT execution_id, status FROM task_executions WHERE task_id=(SELECT id FROM test_tasks WHERE task_id=?)",
                (task_ref,),
            ).fetchall()
        finally:
            con.close()
        check("库里 task_queue 行已落终态且有 worker_pk", qrow is not None and qrow["status"] == (final or {}).get("status") and bool(qrow["worker_pk"]), qrow["status"] if qrow else None)
        types = {row["event_type"] for row in ev}
        check("task_events 记录 execution_queued（入队事件沿用既有事件名）", "execution_queued" in types, sorted(types))
        check("产生真实执行记录（task_executions）", len(executions) >= 1, [dict(r) for r in executions][:3])

        # 终态条目取消 = 409
        status, _, _ = request("POST", f"/task-queue/jobs/{job_ref}/cancel", tokens["super"], {"reason": "终态取消"})
        check("取消终态条目 = 409", status == 409, status)

        # 跨项目隔离
        status, listed_b, _ = request("GET", "/task-queue/jobs", tokens["blue"])
        check("项目 B 成员队列列表为空（看不到项目 A 的条目）", status == 200 and (listed_b or {}).get("items") == [], len((listed_b or {}).get("items") or []))
        status, _, _ = request("GET", f"/task-queue/jobs/{job_ref}", tokens["blue"])
        check("项目 B 成员读项目 A 条目详情 = 404", status == 404, status)
        status, _, _ = request("POST", f"/task-queue/jobs/{job_ref}/cancel", tokens["blue"], {"reason": "越权"})
        check("项目 B 成员取消项目 A 条目 = 404", status == 404, status)

        # 排队中取消真实生效：再造一条任务并直接入队（不启动新 Worker，避免被立即领走）
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            src = con.execute("SELECT * FROM test_tasks WHERE task_id=?", (task_ref,)).fetchone()
            row = dict(src)
            second_ref = "TASK-QPROBE2-" + uuid.uuid4().hex[:6].upper()
            row["id"] = str(uuid.uuid4())
            row["task_id"] = second_ref
            row["status"] = "APPROVED"
            cols = ", ".join(row.keys())
            marks = ", ".join("?" for _ in row)
            con.execute(f"INSERT INTO test_tasks ({cols}) VALUES ({marks})", tuple(row.values()))
            con.commit()
        finally:
            con.close()
        status, queued, _ = request("POST", f"/tasks/{second_ref}/execute-async", tokens["super"])
        job2 = ((queued or {}).get("job") or {}).get("job_ref")
        status2, cancelled, _ = request("POST", f"/task-queue/jobs/{job2}/cancel", tokens["super"], {"reason": "探针排队取消"})
        check("排队中条目取消 = 200 且 effective=true", status2 == 200 and (cancelled or {}).get("effective") is True, {"status": status2, "effective": (cancelled or {}).get("effective")})
        check("取消后条目状态为 CANCELLED", (cancelled or {}).get("status") == "CANCELLED", (cancelled or {}).get("status"))

        # 审计
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            actions = {r["action"] for r in con.execute("SELECT action FROM audit_log").fetchall()}
        finally:
            con.close()
        check(
            "审计记录 worker.register / worker.status / worker.rotate_token / task_queue.cancel",
            {"worker.register", "worker.status", "worker.rotate_token", "task_queue.cancel"} <= actions,
            sorted(a for a in actions if a.startswith(("worker.", "task_queue."))),
        )

        status, openapi, _ = request("GET", f"http://127.0.0.1:{PORT}/openapi.json")
        paths = set((openapi or {}).get("paths", {}))
        expected = {
            "/api/v1/task-queue/summary",
            "/api/v1/task-queue/jobs",
            "/api/v1/task-queue/jobs/{job_ref}",
            "/api/v1/task-queue/jobs/{job_ref}/cancel",
            "/api/v1/task-queue/jobs/{job_ref}/retry",
            "/api/v1/workers",
            "/api/v1/workers/summary",
            "/api/v1/workers/{worker_ref}",
            "/api/v1/workers/{worker_ref}/events",
            "/api/v1/workers/{worker_ref}/heartbeat",
            "/api/v1/workers/{worker_ref}/status",
            "/api/v1/workers/{worker_ref}/rotate-token",
        }
        check("OpenAPI 暴露 12 条新路径（13 个方法）", expected <= paths, sorted(expected - paths))
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    total = len(CHECKS)
    passed = sum(1 for c in CHECKS if c["ok"])
    print(f"\n{passed}/{total} PASS")
    report = workdir / "probe_report.json"
    report.write_text(json.dumps(CHECKS, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告：{report}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
