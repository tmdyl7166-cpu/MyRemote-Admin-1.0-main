"""TASK-EXECUTION-004（0035 执行控制）真实 HTTP 探针

每条检查都落在**真实 HTTP 响应 / 真实子进程 / 真实数据库行**上：

 1. 副本库迁移到 0035：5 张执行控制表 + 2 个 budget_reservation 列 + proc_probe 种子 READY；
 2. OpenAPI 暴露执行控制端点（cancel / cancel-requests / events / processes / budgets / workflow run cancel）；
 3. 真实运行 proc_probe(sleep 60) → 台账里 PID 存活 → `POST /executions/cancel` 202 且 effective=true
    → 用操作系统级 `pid_alive()` 复核该 PID 已退出，run 终态 CANCELLED；
 4. 重复取消 = 202 + replay=true（幂等，不写第二条取消请求）；
 5. 父子进程树：tree_probe 拉起子进程 → 取消后父与子 PID 全部退出，process 行 tree_killed=true；
 6. 超时：工作流节点声明 2s 期限跑 sleep 60 → run TIMEOUT、节点 TIMEOUT、下游 SKIPPED、PID 已退出；
 7. 已完成运行取消 = 409（不能被标记成取消成功）；
 8. 三级预算：项目 max_operations=1 → 第一次运行成功、第二次 409 预算不足；GET /budgets 显示消耗；
 9. 权限：观察方取消 403、观察方配预算 403、未登录 401；
10. 他向项目成员取消本项目运行 = 404（对象级隔离）；
11. 事件与审计：cancel.requested / cancel.completed / process.terminated / process.exit / budget.consumed 落库。

用法（仓库根目录，需真实库 test_database.db 存在）：
    backend\\venv\\Scripts\\python.exe scripts/audit/probe_execution004_api.py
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
API_PORT = 8021
BASE = f"http://127.0.0.1:{API_PORT}/api/v1"
HEAD_PREFIX = "0035"

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: object = None) -> bool:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail if isinstance(detail, (str, int, float, bool, type(None), list, dict)) else str(detail)})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else f" :: {detail}"))
    return bool(ok)


def wait_port(port: int, timeout: float = 120.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def request(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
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


def wait_tool_run(token: str, run_ref: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    payload: dict = {}
    while time.time() < deadline:
        status, payload, _ = request("GET", f"/tools/runs/{run_ref}", token)
        if status == 200 and (payload or {}).get("status") in ("SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "TIMEOUT"):
            return payload
        time.sleep(0.3)
    return payload


def wait_process(token: str, run_ref: str, timeout: float = 60.0) -> dict | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, payload, _ = request("GET", f"/executions/processes?target_ref={run_ref}", token)
        items = (payload or {}).get("items") or []
        if status == 200 and items and items[0].get("pid"):
            return items[0]
        time.sleep(0.2)
    return None


def wait_workflow(token: str, run_ref: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    payload: dict = {}
    while time.time() < deadline:
        status, payload, _ = request("GET", f"/workflows/runs/{run_ref}", token)
        if status == 200 and (payload or {}).get("status") in ("SUCCEEDED", "PARTIAL", "FAILED", "CANCELLED", "TIMEOUT"):
            return payload
        time.sleep(0.4)
    return payload


def main() -> int:  # noqa: C901 - 线性探针
    if not SOURCE_DB.exists():
        print(f"缺少真实库：{SOURCE_DB}")
        return 2

    workdir = Path(tempfile.mkdtemp(prefix="execution004-probe-"))
    db_copy = workdir / "probe.db"
    shutil.copy2(SOURCE_DB, db_copy)
    db_url = f"sqlite:///{db_copy.as_posix()}"
    evidence_dir = workdir / "evidence"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_PATH"] = str(evidence_dir)
    os.environ.setdefault("SECRET_KEY", "execution004-probe-secret-" + "e" * 40)
    sys.path.insert(0, str(REPO))

    from backend.db.migrate import run_migrations  # noqa: E402
    from backend.core.security import create_access_token  # noqa: E402
    from backend.services import process_control as pc  # noqa: E402

    revision = run_migrations(db_url, backup=False)
    check("副本库迁移到 0035", str(revision).startswith(HEAD_PREFIX), revision)

    con = sqlite3.connect(db_copy)
    con.row_factory = sqlite3.Row
    super_id = red_id = observer_id = None
    project_id = env_id = other_project_id = None
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        expected = {
            "execution_budgets",
            "execution_budget_usage",
            "execution_processes",
            "execution_cancel_requests",
            "execution_control_events",
        }
        check("5 张执行控制表齐全", expected <= tables, sorted(expected - tables))
        cols_runs = {row[1] for row in con.execute("PRAGMA table_info(tool_execution_runs)")}
        cols_wf = {row[1] for row in con.execute("PRAGMA table_info(workflow_runs)")}
        check(
            "budget_reservation 列已加到两个运行表",
            "budget_reservation" in cols_runs and "budget_reservation" in cols_wf,
            {"tool_execution_runs": "budget_reservation" in cols_runs, "workflow_runs": "budget_reservation" in cols_wf},
        )
        probe_tool = con.execute("SELECT lifecycle_state, timeout_seconds FROM attack_tools WHERE tool_key='proc_probe'").fetchone()
        check(
            "proc_probe 种子存在且 READY",
            probe_tool is not None and probe_tool["lifecycle_state"] == "READY",
            dict(probe_tool) if probe_tool else None,
        )

        env_row = con.execute(
            "SELECT id, environment_id, project_id FROM test_environments ORDER BY created_at LIMIT 1"
        ).fetchone()
        if env_row is None:
            print("副本库没有测试环境")
            return 2
        env_id = env_row["environment_id"]
        project_id = env_row["project_id"]
        con.execute(
            "UPDATE test_environments SET status='active', isolation_verified=1, last_check_status='passed',"
            " authorization_status='authorized' WHERE id=?",
            (env_row["id"],),
        )

        super_id = con.execute("SELECT id FROM users WHERE is_superuser=1 ORDER BY date_joined LIMIT 1").fetchone()["id"]
        red_row = con.execute("SELECT id FROM users WHERE username='yeling-user'").fetchone()
        if red_row is None:
            red_row = con.execute("SELECT id FROM users WHERE is_superuser=0 ORDER BY date_joined LIMIT 1").fetchone()
        red_id = red_row["id"]
        obs_row = con.execute("SELECT id FROM users WHERE username='dev-observer'").fetchone()
        observer_id = obs_row["id"] if obs_row else None

        role_obs = con.execute("SELECT id FROM roles WHERE code='observer' LIMIT 1").fetchone()
        if observer_id and role_obs is not None:
            existing = con.execute(
                "SELECT id FROM project_memberships WHERE campaign_id=? AND user_id=?", (project_id, observer_id)
            ).fetchone()
            if existing is None:
                con.execute(
                    "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, assigned_by, created_at, updated_at)"
                    " VALUES (?,?,?,?,1,?,datetime('now'),datetime('now'))",
                    (str(uuid.uuid4()), project_id, observer_id, role_obs["id"], super_id),
                )

        # 另一个项目 + 把 red 用户放进去，用来验证跨项目取消 = 404
        role_red = con.execute("SELECT id FROM roles WHERE code='redteam' AND scope='PROJECT'").fetchone()
        if role_red is not None:
            other_project_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO test_campaigns (id, campaign_id, name, status, created_by, created_at)"
                " VALUES (?,?,?,?,?,datetime('now'))",
                (other_project_id, f"CMP-E004-{uuid.uuid4().hex[:6].upper()}", "EXECUTION-004 探针另一项目", "planned", super_id),
            )
            con.execute(
                "INSERT INTO project_memberships (id, campaign_id, user_id, role_id, is_active, assigned_by, created_at, updated_at)"
                " VALUES (?,?,?,?,1,?,datetime('now'),datetime('now'))",
                (str(uuid.uuid4()), other_project_id, red_id, role_red["id"], super_id),
            )
        con.commit()
    finally:
        con.close()

    tokens = {"super": create_access_token(subject=super_id), "red": create_access_token(subject=red_id)}
    if observer_id:
        tokens["observer"] = create_access_token(subject=observer_id)

    log_path = workdir / "uvicorn.log"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    env["LOCAL_WORKER_ENABLED"] = "false"
    env["ENVIRONMENT"] = "production"
    server = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "backend.main:app",
            "--host", "127.0.0.1", "--port", str(API_PORT), "--log-level", "warning",
        ],
        cwd=str(REPO),
        env=env,
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    try:
        if not wait_port(API_PORT, 120):
            print("uvicorn 启动失败，日志尾部：")
            print(log_path.read_text(encoding="utf-8", errors="ignore")[-3000:])
            return 2
        time.sleep(2)

        # --- OpenAPI ---
        status, spec, _ = request("GET", f"http://127.0.0.1:{API_PORT}/openapi.json")
        paths = set((spec or {}).get("paths", {}).keys())
        expected_paths = {
            "/api/v1/executions/cancel",
            "/api/v1/executions/cancel-requests",
            "/api/v1/executions/events",
            "/api/v1/executions/processes",
            "/api/v1/executions/budgets",
            "/api/v1/workflows/runs/{run_ref}/cancel",
        }
        check("OpenAPI 暴露执行控制端点", expected_paths <= paths, sorted(expected_paths - paths))

        # --- 真实运行 + 取消 ---
        check("未登录取消 = 401", request("POST", "/executions/cancel", None, {"target_kind": "tool_run", "target_ref": "x"})[0] == 401)
        status, started, _ = request(
            "POST", "/tools/proc_probe/runs", tokens["super"],
            {"project_id": project_id, "environment_id": env_id, "params": {"command": "sleep_probe", "seconds": 60}},
        )
        run_ref = (started or {}).get("run_ref")
        check("发起真实工具运行 = 202", status == 202 and bool(run_ref), {"status": status, "run_ref": run_ref})
        proc = wait_process(tokens["super"], run_ref)
        check("进程台账登记了真实 PID", bool(proc and proc.get("pid")), proc and {"pid": proc.get("pid"), "state": proc.get("state"), "command": proc.get("command_key")})
        pid = int(proc["pid"]) if proc else 0
        check("执行中的 PID 在操作系统里存活", bool(pid and pc.pid_alive(pid)), pid)

        status, cancel_body, text = request(
            "POST", "/executions/cancel", tokens["super"],
            {"target_kind": "tool_run", "target_ref": run_ref, "reason": "探针取消"},
        )
        effective = bool((cancel_body or {}).get("effective"))
        check("取消运行中任务 = 202 且 effective=true", status == 202 and effective, {"status": status, "body": cancel_body})
        check("取消后 PID 已退出（操作系统级复核）", bool(pid and not pc.pid_alive(pid)), pid)

        finished = wait_tool_run(tokens["super"], run_ref)
        check("运行终态 = CANCELLED", finished.get("status") == "CANCELLED", finished.get("status"))

        status, replay, _ = request(
            "POST", "/executions/cancel", tokens["super"],
            {"target_kind": "tool_run", "target_ref": run_ref, "reason": "探针重复取消"},
        )
        check(
            "重复取消 = 202 + replay=true（幂等）",
            status == 202 and bool((replay or {}).get("replay")) and (replay or {}).get("request", {}).get("request_ref") == (cancel_body or {}).get("request", {}).get("request_ref"),
            {"status": status, "replay": (replay or {}).get("replay")},
        )

        status, procs, _ = request("GET", f"/executions/processes?target_ref={run_ref}", tokens["super"])
        items = (procs or {}).get("items") or []
        row0 = items[0] if items else {}
        check(
            "进程行记录取消原因与退出时间",
            str(row0.get("kill_reason") or "").upper() in ("CANCEL", "KILL_CANCEL") and bool(row0.get("exited_at")),
            {"kill_reason": row0.get("kill_reason"), "exited_at": row0.get("exited_at"), "tree_killed": row0.get("tree_killed")},
        )

        # --- 父子进程树取消 ---
        status, tree_started, _ = request(
            "POST", "/tools/proc_probe/runs", tokens["super"],
            {"project_id": project_id, "environment_id": env_id,
             "params": {"command": "tree_probe", "seconds": 60, "child_seconds": 60}},
        )
        tree_ref = (tree_started or {}).get("run_ref")

        def _tree_proc() -> dict | None:
            _, payload, _ = request("GET", f"/executions/processes?target_ref={tree_ref}", tokens["super"])
            items = (payload or {}).get("items") or []
            if items and items[0].get("pid") and items[0].get("child_pids"):
                return items[0]
            return None

        deadline = time.time() + 60
        tree_proc = None
        while time.time() < deadline:
            tree_proc = _tree_proc()
            if tree_proc:
                break
            time.sleep(0.3)
        parent_pid = int(tree_proc["pid"]) if tree_proc else 0
        child_pids = [int(x) for x in (tree_proc or {}).get("child_pids") or []]
        check("父子树：台账记下父 PID 与子 PID", bool(parent_pid and child_pids), {"parent": parent_pid, "children": child_pids})
        check("父子树：父与子此前都真实存活", bool(parent_pid and pc.pid_alive(parent_pid) and any(pc.pid_alive(p) for p in child_pids)), child_pids)

        status, tree_cancel, _ = request(
            "POST", "/executions/cancel", tokens["super"],
            {"target_kind": "tool_run", "target_ref": tree_ref, "reason": "探针树取消"},
        )
        check("父子树取消 = 202 effective", status == 202 and bool((tree_cancel or {}).get("effective")), status)

        deadline = time.time() + 20
        all_dead = False
        while time.time() < deadline:
            all_dead = not pc.pid_alive(parent_pid) and all(not pc.pid_alive(p) for p in child_pids)
            if all_dead:
                break
            time.sleep(0.3)
        check("父子树：父与子进程全部退出（无孤儿）", all_dead, {"parent_alive": pc.pid_alive(parent_pid), "children_alive": [p for p in child_pids if pc.pid_alive(p)]})
        _, tree_procs, _ = request("GET", f"/executions/processes?target_ref={tree_ref}", tokens["super"])
        tree_row = ((tree_procs or {}).get("items") or [{}])[0]
        check("父子树：进程行 tree_killed=true", bool(tree_row.get("tree_killed")), tree_row.get("tree_killed"))

        # --- 超时（节点声明 2s 期限跑 sleep 60）---
        graph = {
            "nodes": [
                {"key": "start", "type": "start"},
                {"key": "slow", "type": "tool", "tool_key": "proc_probe",
                 "params": {"command": "sleep_probe", "seconds": 60}, "timeout_seconds": 2},
                {"key": "end", "type": "end"},
            ],
            "edges": [{"from": "start", "to": "slow"}, {"from": "slow", "to": "end"}],
        }
        status, wf, _ = request("POST", "/workflows", tokens["super"], {"project_id": project_id, "name": "探针-超时", "graph": graph})
        wf_ref = (wf or {}).get("workflow_ref")
        request("POST", f"/workflows/{wf_ref}/versions/1/freeze", tokens["super"])
        request("POST", f"/workflows/{wf_ref}/publish", tokens["super"])
        status, wf_run, _ = request("POST", f"/workflows/{wf_ref}/runs", tokens["super"], {"environment_id": env_id})
        wf_run_ref = (wf_run or {}).get("run_ref")
        check("发起超时工作流 = 202", status == 202 and bool(wf_run_ref), status)
        wf_final = wait_workflow(tokens["super"], wf_run_ref)
        nodes = {n.get("node_key"): n.get("status") for n in (wf_final or {}).get("nodes") or []}
        check(
            "超时：run TIMEOUT / 节点 TIMEOUT / 下游 SKIPPED",
            wf_final.get("status") == "TIMEOUT" and nodes.get("slow") == "TIMEOUT" and nodes.get("end") == "SKIPPED",
            {"run": wf_final.get("status"), "nodes": nodes, "error": wf_final.get("error")},
        )
        slow_node = next((n for n in (wf_final or {}).get("nodes") or [] if n.get("node_key") == "slow"), {})
        wf_tool_ref = slow_node.get("tool_run_ref") or (slow_node.get("detail") or {}).get("tool_run_ref")
        _, wf_procs, _ = request("GET", f"/executions/processes?target_ref={wf_tool_ref}", tokens["super"])
        wf_item = next(iter((wf_procs or {}).get("items") or []), None)
        check(
            "超时：进程被真实终止（超时原因 + PID 已退出）",
            bool(wf_item and wf_item.get("pid"))
            and str(wf_item.get("kill_reason") or "").upper() in ("TIMEOUT", "KILL_TIMEOUT")
            and not pc.pid_alive(int(wf_item["pid"])),
            wf_item and {"target_ref": wf_tool_ref, "pid": wf_item.get("pid"), "kill": wf_item.get("kill_reason"), "alive": pc.pid_alive(int(wf_item["pid"]))},
        )

        # --- 已完成运行不能被标成取消 ---
        status, quick, _ = request(
            "POST", "/tools/proc_probe/runs", tokens["super"],
            {"project_id": project_id, "environment_id": env_id, "params": {"command": "sleep_probe", "seconds": 0.5}},
        )
        quick_ref = (quick or {}).get("run_ref")
        quick_done = wait_tool_run(tokens["super"], quick_ref)
        status, conflict, _ = request(
            "POST", "/executions/cancel", tokens["super"],
            {"target_kind": "tool_run", "target_ref": quick_ref, "reason": "已完成后取消"},
        )
        check(
            "已成功运行取消 = 409 且状态仍 SUCCEEDED",
            quick_done.get("status") == "SUCCEEDED" and status == 409,
            {"done": quick_done.get("status"), "cancel_status": status},
        )

        # --- 三级预算的入口强制校验 ---
        status, budget_row, text = request(
            "PUT", "/executions/budgets", tokens["super"],
            {"scope_kind": "project", "scope_ref": project_id, "project_id": project_id,
             "limits": {"max_operations": 2, "max_concurrent_runs": 2}},
        )
        check(
            "项目预算写入 = 200 且未声明的指标按硬顶补齐",
            status == 200 and (budget_row or {}).get("limits", {}).get("max_runtime_ms"),
            (budget_row or {}).get("limits"),
        )
        # 预算刚建立，统计窗口从零开始：先真实跑满 2 次操作（每次预留 1、结束按实际结算），
        # 第 3 次必须被后端入口挡住——不是在响应里贴个数字就算。
        budget_ok = []
        for idx in (1, 2):
            status, item, _ = request(
                "POST", "/tools/proc_probe/runs", tokens["super"],
                {"project_id": project_id, "environment_id": env_id, "params": {"command": "sleep_probe", "seconds": 0.2}},
            )
            ref = (item or {}).get("run_ref")
            done = wait_tool_run(tokens["super"], ref) if ref else {}
            budget_ok.append((idx, status, done.get("status")))
        check(
            "项目预算内前 2 次执行被放行并真实成功",
            all(s == 202 and d == "SUCCEEDED" for _, s, d in budget_ok),
            budget_ok,
        )
        status, blocked_body, blocked_text = request(
            "POST", "/tools/proc_probe/runs", tokens["super"],
            {"project_id": project_id, "environment_id": env_id, "params": {"command": "sleep_probe", "seconds": 0.2}},
        )
        check("项目预算耗尽：新执行被 409 拒绝", status == 409 and "预算" in blocked_text, {"status": status, "detail": blocked_text[:160]})

        status, budgets, _ = request("GET", f"/executions/budgets?project_id={project_id}", tokens["super"])
        items = [item for item in (budgets or {}).get("items") or [] if item.get("level") == "project"]
        project_item = items[0] if items else {}
        usage = (project_item.get("metrics") or {}).get("operations") or {}
        check(
            "预算台账显示已消耗/上限并留痕",
            status == 200 and usage.get("used", 0) >= 2 and usage.get("limit") == 2,
            usage,
        )
        # --- 权限与隔离 ---
        if "observer" in tokens:
            status, _, _ = request(
                "POST", "/executions/cancel", tokens["observer"],
                {"target_kind": "tool_run", "target_ref": quick_ref},
            )
            check("观察方取消 = 403", status == 403, status)
            status, _, _ = request(
                "PUT", "/executions/budgets", tokens["observer"],
                {"scope_kind": "project", "scope_ref": project_id, "limits": {"max_operations": 100}},
            )
            check("观察方改预算 = 403", status == 403, status)
        else:
            check("观察方账号存在（dev-observer）", False, "missing")

        if other_project_id:
            status, _, _ = request(
                "POST", "/executions/cancel", tokens["red"],
                {"target_kind": "tool_run", "target_ref": quick_ref},
            )
            check("他项目成员取消本项目运行 = 404", status == 404, status)
        else:
            check("跨项目隔离用例可执行（另一项目已建）", False, "missing")

        # --- 事件与审计 ---
        status, events, _ = request("GET", f"/executions/events?run_ref={run_ref}", tokens["super"])
        types = {item.get("event_type") for item in (events or {}).get("items") or []}
        expected_events = {"execution.cancel.requested", "execution.cancel.completed", "execution.process.terminated", "execution.process.exit"}
        check("取消链路事件齐全", expected_events <= types, sorted(expected_events - types))

        status, budget_events, _ = request("GET", "/executions/events?event_type=execution.budget.consumed", tokens["super"])
        check("预算消耗事件已持久化", bool(((budget_events or {}).get("items"))), (budget_events or {}).get("total"))

        con = sqlite3.connect(db_copy)
        con.row_factory = sqlite3.Row
        try:
            audits = {
                row["action"]
                for row in con.execute("SELECT action FROM audit_log WHERE action LIKE 'execution.%'")
            }
        finally:
            con.close()
        check(
            "审计写入 execution.cancel.* 与 execution.budget.upsert",
            {"execution.cancel.tool_run", "execution.budget.upsert"} <= audits,
            sorted(audits),
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    passed = sum(1 for item in CHECKS if item["ok"])
    total = len(CHECKS)
    report_path = workdir / "probe_report.json"
    report_path.write_text(json.dumps({"passed": passed, "total": total, "checks": CHECKS}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRESULT {passed}/{total} PASS")
    print(f"报告: {report_path}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
