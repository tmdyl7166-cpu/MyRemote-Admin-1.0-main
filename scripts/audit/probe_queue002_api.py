"""TASK-QUEUE-002 真实 HTTP 探针（副本库 → 0032 → 真实 uvicorn → 真实外部 Worker 进程）

验证内容（全部通过真实 HTTP、真实进程、真实 SQLite 行核对，不使用 mock）：

1. 副本库迁移到 0032：`task_queue.generation/requirements`、workers 8 个能力列存在，权限基线 51/105 不变；
2. 服务端本地 Worker **关闭**（LOCAL_WORKER_ENABLED=false）→ 没有外部 Worker 时任务保持真实 QUEUED，
   不会伪造执行结果（这条正是"不能只测接口 200"的底线）；
3. 管理员注册 Worker 并下发令牌（明文只出现一次），能力字段归一（Windows→windows、AMD64→x86_64）；
4. 能力上报端点：无令牌 401、错令牌 401、空体 422、正常 200，落 `capabilities_updated` 事件与审计；
5. **真实外部 Worker 进程**（`worker-agent`）启动 → 上报真实能力（os/arch/核数/内存/工具）
   → 心跳 online → 领到任务 → 真实 HTTP GET 目标 → 带代次回写 SUCCEEDED；
6. 能力不匹配的任务不会被派给该 Worker（要求 linux / 不存在工具 → 一直 QUEUED，generation 不涨）；
7. 执行代次 fencing 走真实 HTTP：旧 generation 的 start / finish 返回 409，条目状态不被改写；
8. 租约过期后条目被重排（worker_pk 清空、generation 不变），旧代次结果写不进；
9. 取消排队条目真实生效且任务状态收敛为 CANCELLED（不再永久挂 QUEUED）；
10. OpenAPI 暴露 Worker 协议端点（capabilities / jobs/claim / start / finish）。

用法（仓库根目录）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_queue002_api.py
"""

from __future__ import annotations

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
PORT = 8017
BASE = f"http://127.0.0.1:{PORT}/api/v1"
HEAD = "0032_node_dispatch_generation"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))


def wait_port(port: int, timeout: float = 120.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def request(method: str, path: str, token: str | None = None, body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None), raw.decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        text = raw.decode("utf-8", "ignore")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = text
        return exc.code, payload, text


def main() -> int:  # noqa: C901 - 探针按顺序线性检查，长函数是有意的
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="queue002-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(workdir / "evidence")
    os.environ.setdefault("SECRET_KEY", "queue002-probe-secret-" + "q" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0032", revision == HEAD, revision)

    from backend.core.security import create_access_token  # noqa: E402

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    task_refs: list[str] = []
    try:
        cols_q = {row[1] for row in con.execute("PRAGMA table_info(task_queue)")}
        cols_w = {row[1] for row in con.execute("PRAGMA table_info(workers)")}
        check("task_queue 有 generation / requirements", {"generation", "requirements"} <= cols_q, sorted({"generation", "requirements"} & cols_q))
        check(
            "workers 有 8 个能力列",
            {"os_name", "arch", "cpu_cores", "memory_mb", "declared_tools", "runtime_versions", "network_caps", "environments"} <= cols_w,
            len(cols_w),
        )
        codes = con.execute("SELECT COUNT(*) FROM permissions").fetchone()[0]
        rp = con.execute("SELECT COUNT(*) FROM role_permissions").fetchone()[0]
        check("权限基线不变（51 / 105，本批不新增权限码）", (codes, rp) == (51, 105), {"permissions": codes, "role_permissions": rp})

        project = con.execute("SELECT id FROM test_campaigns ORDER BY created_at LIMIT 1").fetchone()
        super_row = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()
        if project is None or super_row is None:
            print("副本库缺少项目或超级管理员")
            return 2

        # 复制既有任务作为探针任务（真实行，不造 cfg）
        def clone_task(label: str, target_address: str = "127.0.0.1") -> str:
            src = con.execute("SELECT * FROM test_tasks ORDER BY created_at LIMIT 1").fetchone()
            if src is None:
                raise SystemExit("副本库没有可复制任务")
            row = dict(src)
            ref = f"TASK-Q2-{label}-" + uuid.uuid4().hex[:5].upper()
            row["id"] = str(uuid.uuid4())
            row["task_id"] = ref
            row["status"] = "APPROVED"
            row["name"] = f"QUEUE-002 探针任务 {label}"
            row["approved_by"] = super_row["id"]
            row["approved_at"] = row.get("approved_at") or row.get("created_at")
            row["target"] = target_address
            cols = ", ".join(row.keys())
            marks = ", ".join("?" for _ in row)
            con.execute(f"INSERT INTO test_tasks ({cols}) VALUES ({marks})", tuple(row.values()))
            con.execute(
                "UPDATE environment_targets SET address=?, verified_ips=? , verified_at=datetime('now'), enabled=1"
                " WHERE environment_id=?",
                (target_address, f'["{target_address}"]', row["environment_id"]),
            )
            con.execute(
                "UPDATE test_environments SET status='active', env_type='container', isolation_level='strict',"
                " isolation_verified=1, last_check_status='passed',"
                " isolation_evidence='{\"passed\": true, \"execution_node\": \"local-restricted\", \"probe\": \"queue002\"}'"
                " WHERE id=?",
                (row["environment_id"],),
            )
            con.commit()
            return ref

        matched_ref = clone_task("MATCH", f"127.0.0.1:{PORT}/health")
        mismatch_ref = clone_task("MISMATCH", f"127.0.0.1:{PORT}/health")
        stale_ref = clone_task("STALE", f"127.0.0.1:{PORT}/health")
        cancel_ref = clone_task("CANCEL", f"127.0.0.1:{PORT}/health")
        task_refs = [matched_ref, mismatch_ref, stale_ref, cancel_ref]
    finally:
        con.close()

    tokens = {"super": create_access_token(subject=super_row["id"])}

    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    env["LOCAL_WORKER_ENABLED"] = "false"  # 关键：不给"服务端自己跑完"的机会，必须是外部 Worker 干
    env["ENVIRONMENT"] = "production"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    agent_proc = None
    try:
        if not wait_port(PORT, 120):
            print("uvicorn 启动失败，日志：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2
        time.sleep(2)

        # --- 2. 没有外部 Worker：任务必须保持真实 QUEUED ---
        status, accepted, _ = request("POST", f"/tasks/{matched_ref}/execute-async", tokens["super"])
        job_matched = ((accepted or {}).get("job") or {}).get("job_ref")
        check("异步入队返回 202", status == 202 and bool(job_matched), status)
        check(
            "响应带 generation=1 且 requirements 为空",
            ((accepted or {}).get("job") or {}).get("generation") == 1
            and ((accepted or {}).get("job") or {}).get("requirements") == {},
            (accepted or {}).get("job"),
        )
        time.sleep(4)
        status, detail, _ = request("GET", f"/task-queue/jobs/{job_matched}", tokens["super"])
        check(
            "无 Worker 时保持真实 QUEUED（不伪造执行）",
            (detail or {}).get("status") == "QUEUED" and not (detail or {}).get("worker_ref"),
            {"status": (detail or {}).get("status"), "worker": (detail or {}).get("worker_ref")},
        )

        # --- 3. 注册 Worker + 能力归一 ---
        status, created, raw = request(
            "POST",
            "/workers",
            tokens["super"],
            {
                "name": "probe-external-worker",
                "host": "127.0.0.1",
                "max_concurrency": 1,
                "capabilities": {"os_name": "Windows", "arch": "AMD64", "declared_tools": ["curl"]},
            },
        )
        worker_ref = (created or {}).get("worker_ref")
        token = (created or {}).get("token") or ""
        check("注册 Worker = 201 且带一次性令牌", status == 201 and token.startswith("workertok_"), status)
        check(
            "能力字段归一（Windows→windows / AMD64→x86_64）",
            (created or {}).get("os_name") == "windows" and (created or {}).get("arch") == "x86_64",
            {"os": (created or {}).get("os_name"), "arch": (created or {}).get("arch")},
        )
        check("响应不回显 token_hash", "token_hash" not in raw and "token_hash" not in json.dumps(created or {}))

        # --- 4. 能力上报端点 ---
        assert worker_ref
        status, _, _ = request("POST", f"/workers/{worker_ref}/capabilities", body={"cpu_cores": 2})
        check("能力上报缺令牌 = 401", status == 401, status)
        status, _, _ = request(
            "POST", f"/workers/{worker_ref}/capabilities", body={"cpu_cores": 2}, headers={"X-Worker-Token": "workertok_wrong"}
        )
        check("能力上报错令牌 = 401", status == 401, status)
        status, _, _ = request("POST", f"/workers/{worker_ref}/capabilities", body={}, headers={"X-Worker-Token": token})
        check("能力上报空体 = 422", status == 422, status)
        status, reported, _ = request(
            "POST",
            f"/workers/{worker_ref}/capabilities",
            body={"declared_tools": ["curl", "git"], "environments": ["external-process"]},
            headers={"X-Worker-Token": token},
        )
        check(
            "能力上报 200 且保留已上报字段",
            status == 200 and "curl" in (reported or {}).get("declared_tools", []) and (reported or {}).get("arch") == "x86_64",
            {"status": status, "tools": (reported or {}).get("declared_tools"), "arch": (reported or {}).get("arch")},
        )

        # --- 5. 真实外部 Worker 进程 ---
        agent_dir = REPO / "worker-agent"
        agent_cfg = workdir / "worker.local.yaml"
        agent_cfg.write_text(
            "\n".join(
                [
                    f"base_url: http://127.0.0.1:{PORT}",
                    f"worker_ref: {worker_ref}",
                    f"token: {token}",
                    "name: probe-external-worker",
                    "max_concurrency: 1",
                    "poll_interval: 1.0",
                    f"executor: http_probe",
                    f"executor_timeout: 30",
                    "environments:",
                    "- external-process",
                    "log_level: INFO",
                ]
            ),
            encoding="utf-8",
        )
        agent_log = workdir / "worker-agent.log"
        agent_env = dict(os.environ)
        agent_env["PYTHONPATH"] = str(agent_dir)
        agent_proc = subprocess.Popen(
            [sys.executable, "-m", "worker_agent.main", "--config", str(agent_cfg)],
            cwd=str(agent_dir),
            env=agent_env,
            stdout=open(agent_log, "w", encoding="utf-8"),
            stderr=subprocess.STDOUT,
        )

        terminal = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMEOUT", "DEAD_LETTER"}
        final = None
        deadline = time.time() + 90
        while time.time() < deadline:
            _, detail, _ = request("GET", f"/task-queue/jobs/{job_matched}", tokens["super"])
            final = detail
            if (detail or {}).get("status") in terminal:
                break
            time.sleep(1.0)
        check("外部 Worker 进程真的领走并跑完任务", (final or {}).get("status") in terminal, (final or {}).get("status"))
        check(
            "条目归属外部 Worker（不是服务端本地 Worker）",
            (final or {}).get("worker_ref") == worker_ref,
            (final or {}).get("worker_ref"),
        )
        check(
            "执行代次随领取 +1（generation ≥ 2）",
            ((final or {}).get("generation") or 0) >= 2,
            (final or {}).get("generation"),
        )
        check(
            "结果如实：SUCCEEDED 或带真实失败原因",
            (final or {}).get("status") == "SUCCEEDED" or bool((final or {}).get("last_error")),
            {"status": (final or {}).get("status"), "error": (final or {}).get("last_error")},
        )

        status, workers, _ = request("GET", "/workers", tokens["super"])
        mine = next((w for w in (workers or {}).get("items", []) if w["worker_ref"] == worker_ref), None)
        check(
            "Worker 详情含本机自检到的真实能力",
            (mine or {}).get("capabilities_reported") is True and ((mine or {}).get("cpu_cores") or 0) >= 1,
            {
                "os": (mine or {}).get("os_name"),
                "arch": (mine or {}).get("arch"),
                "cores": (mine or {}).get("cpu_cores"),
                "memory": (mine or {}).get("memory_mb"),
                "tools": (mine or {}).get("declared_tools"),
            },
        )
        check("Worker 心跳后在线", (mine or {}).get("status") == "online", (mine or {}).get("status"))
        status, events, _ = request("GET", f"/workers/{worker_ref}/events", tokens["super"])
        types = {e["event_type"] for e in (events or [])}
        check("Worker 事件含 capabilities_updated", "capabilities_updated" in types, sorted(types))

        # --- 6. 能力不匹配：不派 ---
        status, mism, _ = request(
            "POST",
            f"/tasks/{mismatch_ref}/execute-async",
            tokens["super"],
            {"requirements": {"os": "linux", "tools": ["nmap-does-not-exist"]}},
        )
        job_mism = ((mism or {}).get("job") or {}).get("job_ref")
        check("带能力要求的任务入队 202", status == 202 and bool(job_mism), status)
        time.sleep(8)
        _, detail_m, _ = request("GET", f"/task-queue/jobs/{job_mism}", tokens["super"])
        check(
            "能力不匹配的任务不被领取（仍 QUEUED 且无 worker）",
            (detail_m or {}).get("status") == "QUEUED" and not (detail_m or {}).get("worker_ref"),
            {"status": (detail_m or {}).get("status"), "worker": (detail_m or {}).get("worker_ref")},
        )
        check("没被领取就不能涨代次", ((detail_m or {}).get("generation") or 0) == 1, (detail_m or {}).get("generation"))

        # --- 7. 代次 fencing（真实 HTTP）---
        status, stale_q, _ = request("POST", f"/tasks/{stale_ref}/execute-async", tokens["super"])
        job_stale = ((stale_q or {}).get("job") or {}).get("job_ref")
        # 造一条"已被旧执行者领取、代次=5"的真实行（副本库），用来验证代次栅栏本身，
        # 而不是验证"条目已终态"这种别的拒绝理由
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        stale_lease = "probe-lease-" + uuid.uuid4().hex[:24]
        try:
            con.execute(
                "UPDATE task_queue SET status='LEASED', generation=5, lease_token=?,"
                " lease_expires_at=datetime('now','+600 seconds'), worker_pk=(SELECT id FROM workers WHERE worker_ref=?),"
                " attempt=1, started_at=datetime('now') WHERE job_ref=?",
                (stale_lease, worker_ref, job_stale),
            )
            con.commit()
            row = con.execute("SELECT status, generation FROM task_queue WHERE job_ref=?", (job_stale,)).fetchone()
        finally:
            con.close()
        check("已构造旧代次（G5）执行中的条目", row is not None and row["generation"] == 5 and row["status"] == "LEASED", dict(row) if row else None)

        # 用**真实租约令牌** + 旧代次打协议端：状态与令牌都对，唯一冲突就是代次，
        # 这样 409 的归因只能是 fencing，而不是"状态不对"或"令牌不对"
        status, body, _ = request(
            "POST",
            f"/workers/{worker_ref}/jobs/{job_stale}/start",
            body={"lease_token": stale_lease, "generation": 4},
            headers={"X-Worker-Token": token},
        )
        detail = (body or {}).get("detail") if isinstance(body, dict) else body
        check(
            "旧代次 start = 409 且原因就是代次（fencing）",
            status == 409 and "第 5 代" in str(detail),
            {"status": status, "detail": detail},
        )
        status, body, _ = request(
            "POST",
            f"/workers/{worker_ref}/jobs/{job_stale}/finish",
            body={"lease_token": stale_lease, "generation": 4, "status": "SUCCEEDED"},
            headers={"X-Worker-Token": token},
        )
        detail = (body or {}).get("detail") if isinstance(body, dict) else body
        check(
            "旧代次 finish = 409 且原因就是代次（旧执行者写不进结果）",
            status == 409 and "第 5 代" in str(detail),
            {"status": status, "detail": detail},
        )

        # 栅栏校验：旧代次的两次调用都没写进任何东西
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute("SELECT status, generation FROM task_queue WHERE job_ref=?", (job_stale,)).fetchone()
        finally:
            con.close()
        check(
            "被拒的旧代次回写没有改动条目（仍 LEASED / G5）",
            row is not None and row["generation"] == 5 and row["status"] == "LEASED",
            dict(row) if row else None,
        )

        # --- 8. 租约过期重排 ---
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            before_generation = 5
            con.execute(
                "UPDATE task_queue SET lease_expires_at=datetime('now','-120 seconds'), available_at=datetime('now')"
                " WHERE job_ref=?",
                (job_stale,),
            )
            con.commit()
        finally:
            con.close()
        time.sleep(25)  # 服务端巡检周期 20s
        # 巡检把过期租约放回 QUEUED 后，运行中的外部 Worker 会立刻再领一次（代次 +1）。
        # 两种合法结果都接受：QUEUED 且已断开旧执行者，或已被重新领取且代次上去了。
        row = None
        deadline = time.time() + 90
        while time.time() < deadline:
            con = sqlite3.connect(db_copy)
            con.row_factory = sqlite3.Row
            try:
                row = con.execute("SELECT * FROM task_queue WHERE job_ref=?", (job_stale,)).fetchone()
            finally:
                con.close()
            if row is not None and (
                (row["status"] == "QUEUED" and not row["worker_pk"]) or row["generation"] > before_generation
            ):
                break
            time.sleep(3)
        snapshot = (
            {"status": row["status"], "generation": row["generation"], "worker": row["worker_pk"], "attempt": row["attempt"]}
            if row is not None
            else None
        )
        check(
            "租约过期被巡检重排：旧执行者被断开（QUEUED 无 worker）或代次递增后被重新领取",
            row is not None
            and ((row["status"] == "QUEUED" and not row["worker_pk"]) or row["generation"] > before_generation),
            snapshot,
        )
        check(
            "重排后代次不倒退（≥ 重排前）",
            row is not None and row["generation"] >= before_generation,
            {"before": before_generation, "after": row["generation"] if row else None},
        )

        # --- 9. 取消收敛 ---
        status, cancel_q, _ = request("POST", f"/tasks/{cancel_ref}/execute-async", tokens["super"], {"requirements": {"os": "plan9"}})
        job_cancel = ((cancel_q or {}).get("job") or {}).get("job_ref")
        status, cancelled, _ = request("POST", f"/task-queue/jobs/{job_cancel}/cancel", tokens["super"], {"reason": "探针取消"})
        check("排队条目取消 = 200 且 effective", status == 200 and (cancelled or {}).get("effective") is True, status)
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            trow = con.execute("SELECT status FROM test_tasks WHERE task_id=?", (cancel_ref,)).fetchone()
        finally:
            con.close()
        check("取消后任务状态收敛为 CANCELLED（不再挂 QUEUED）", (trow or {})["status"] == "CANCELLED", (trow or {})["status"])

        # --- 10. 审计 + OpenAPI ---
        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            actions = {r["action"] for r in con.execute("SELECT action FROM audit_log").fetchall()}
        finally:
            con.close()
        check("审计含 worker.capabilities", "worker.capabilities" in actions, sorted(a for a in actions if a.startswith("worker.")))

        status, openapi, _ = request("GET", f"http://127.0.0.1:{PORT}/openapi.json")
        paths = set((openapi or {}).get("paths", {}))
        expected = {
            "/api/v1/workers/{worker_ref}/capabilities",
            "/api/v1/workers/{worker_ref}/jobs/claim",
            "/api/v1/workers/{worker_ref}/jobs/{job_ref}/start",
            "/api/v1/workers/{worker_ref}/jobs/{job_ref}/finish",
        }
        check("OpenAPI 暴露 Worker 协议端点", expected <= paths, sorted(expected - paths))

        if agent_proc is not None and agent_proc.poll() is None:
            check("外部 Worker 进程保持运行（没有崩溃退出）", True, agent_proc.pid)
        else:
            tail = agent_log.read_text(encoding="utf-8", errors="ignore")[-1500:] if agent_log.exists() else ""
            check("外部 Worker 进程保持运行（没有崩溃退出）", False, tail)
    finally:
        if agent_proc is not None and agent_proc.poll() is None:
            agent_proc.terminate()
            try:
                agent_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                agent_proc.kill()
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
